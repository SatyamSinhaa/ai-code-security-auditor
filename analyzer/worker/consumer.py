import json
import os
import redis
import structlog
import time

from worker.chunker import Chunker
from worker.embedder import Embedder
from worker.vector_store import VectorStore
from worker.llm_client import LLMClient
from worker.reporter import Reporter

logger = structlog.get_logger()

class Consumer:
    def __init__(self):
        redis_url = os.getenv("REDIS_URL")
        if not redis_url:
            raise EnvironmentError("REDIS_URL is required")
            
        self.redis = redis.from_url(redis_url)
        self.queue_name = "code_analysis_queue"
        
        qdrant_url = os.getenv("QDRANT_URL", "http://qdrant:6333")
        qdrant_collection = os.getenv("QDRANT_COLLECTION", "code_chunks")
        
        self.chunker = Chunker()
        self.embedder = Embedder()
        self.vector_store = VectorStore(url=qdrant_url, collection_name=qdrant_collection)
        self.llm_client = LLMClient()
        self.reporter = Reporter()

    def run(self):
        logger.info("starting queue consumer", queue=self.queue_name)
        while True:
            try:
                # Block until a task is available
                result = self.redis.blpop(self.queue_name, timeout=0)
                if result:
                    _, task_json = result
                    task = json.loads(task_json)
                    self._process_task(task)
            except Exception as e:
                logger.error("error processing task", error=str(e))
                time.sleep(5) # Backoff on error

    def _process_task(self, task: dict):
        task_id = task.get("task_id")
        repo_url = task.get("repo_url")
        clone_path = task.get("clone_path")
        
        logger.info("processing task", task_id=task_id, repo=repo_url, path=clone_path)
        self._update_status(task_id, "processing")
        
        if not clone_path or not os.path.exists(clone_path):
            logger.error("clone path does not exist", path=clone_path)
            self._update_status(task_id, "failed")
            return
            
        try:
            # 1. Chunking & Embedding
            all_chunks = []
            for root, _, files in os.walk(clone_path):
                # Ignore .git directory
                if '.git' in root:
                    continue
                    
                for file in files:
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path, clone_path)
                    
                    chunks = self.chunker.chunk_file(file_path)
                    if not chunks:
                        continue
                        
                    # Update paths to relative for DB and LLM
                    for c in chunks:
                        c['file_path'] = rel_path
                        
                    all_chunks.extend(chunks)
            
            logger.info("repository chunked", count=len(all_chunks))
            
            if not all_chunks:
                logger.warning("no code chunks found in repository")
                self._update_status(task_id, "completed")
                return

            # Batch embed
            texts = [c["chunk_text"] for c in all_chunks]
            embeddings = self.embedder.embed_batch(texts)
            
            # Upsert to Qdrant
            self.vector_store.upsert_chunks(task_id, all_chunks, embeddings)
            
            # 2. LLM Analysis per file (for simplicity, we group chunks by file)
            file_chunks = {}
            for c in all_chunks:
                file_chunks.setdefault(c["file_path"], []).append(c)
                
            report_results = {}

            # Only send actual source code files to the LLM — skip binary/config/data files
            SKIP_EXTENSIONS = {
                '.md', '.txt', '.rst', '.json', '.yaml', '.yml', '.toml', '.ini',
                '.cfg', '.conf', '.lock', '.sum', '.mod', '.env',
                '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico',
                '.woff', '.woff2', '.ttf', '.eot',
                '.csv', '.tsv', '.xml', '.html', '.css', '.scss', '.less',
            }
            SKIP_NAMES = {
                'LICENSE', 'LICENCE', 'CHANGELOG', 'AUTHORS', 'CONTRIBUTING',
                'NOTICE', 'Makefile', 'Dockerfile',
            }

            for file_path, chunks in file_chunks.items():
                basename = os.path.basename(file_path)
                _, ext = os.path.splitext(basename)
                ext = ext.lower()
                # Dotfiles like .editorconfig, .gitignore have no extension;
                # their full basename starts with '.' — skip all of them.
                if basename.startswith('.') or ext in SKIP_EXTENSIONS or basename in SKIP_NAMES:
                    continue
                logger.info("analyzing file", file_path=file_path)
                analysis = self.llm_client.analyze_chunks(repo_url, file_path, chunks)
                report_results[file_path] = analysis
                
                # Respect Google Gemini free tier rate limit of 15 Requests Per Minute (1 request every 4 seconds)
                time.sleep(4.1)
                
            # 3. Generate Report
            self.reporter.generate_report(task_id, repo_url, report_results)
            
            self._update_status(task_id, "completed")
            logger.info("task completed successfully", task_id=task_id)
            
        except Exception as e:
            logger.exception("task failed", error=str(e), task_id=task_id)
            self._update_status(task_id, "failed")
            
    def _update_status(self, task_id: str, status: str):
        try:
            self.redis.hset(f"task:{task_id}", "status", status)
        except Exception as e:
            logger.error("failed to update task status", error=str(e))
