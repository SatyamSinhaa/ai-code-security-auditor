# Distributed Asynchronous Code Analysis & Security Auditor

A high-performance, containerized, asynchronous code analysis platform that leverages both local embeddings (via a 4GB CUDA GPU) and Cloud LLMs (Gemini Flash) to perform comprehensive security audits of GitHub repositories.

## Architecture

```text
GitHub URL → Go Orchestrator (:8080)
                   │
                   ▼
             Redis Queue (Task Broker)
                   │
                   ▼
            Python AI Worker (Consumer)
                   │
         ├──► Local Embeddings (all-MiniLM-L6-v2 via CUDA)
         │         ▼
         │   Qdrant Vector DB (Storage)
         │         │
         └──► Cloud LLM API (Gemini 2.5 Flash)
                   │
                   ▼
         Structured Security Report (.json & .md)
```

1. **Orchestrator Backend (Go)**: Exposes a REST API (`/analyze`) that accepts a GitHub repository URL, clones the repository into a shared scratch volume, and pushes an analysis task to Redis.
2. **Message Broker (Redis)**: Acts as an asynchronous task queue.
3. **Vector Database (Qdrant)**: Stores AST-aware code chunks and their embeddings for semantic similarity search. Runs locally via Docker with a strict memory limit.
4. **AI Worker Engine (Python)**: Listens to the Redis queue, chunks the cloned codebase using `tree-sitter` (AST-aware), generates vector embeddings utilizing a local 4GB CUDA GPU, and orchestrates calls to the Gemini API.
5. **Cloud LLM**: Analyzes the retrieved code chunks for security vulnerabilities, bugs, and potential optimizations, returning structured JSON findings.

## Prerequisites

- **Docker** and **Docker Compose (v2)**
- **NVIDIA Container Toolkit** (if utilizing a local GPU for embeddings)
- **Go 1.22+** (if building the orchestrator locally)
- **Python 3.11+** (if running the worker locally)

## Quick Start

1. **Clone the repository:**
   ```bash
   git clone <this-repo>
   cd <this-repo>
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and add your `GEMINI_API_KEY`. 
   If you have a CUDA-enabled GPU, leave `EMBEDDING_DEVICE=cuda`. Otherwise, change it to `cpu`.

3. **Start the infrastructure and services:**
   ```bash
   docker compose up -d --build
   ```

4. **Submit a repository for analysis:**
   ```bash
   curl -X POST http://localhost:8080/analyze \
        -H "Content-Type: application/json" \
        -d '{"repo_url": "https://github.com/torvalds/linux", "branch": "master"}'
   ```
   *Note: This will return a `task_id`.*

5. **Check the status of the task:**
   ```bash
   curl "http://localhost:8080/status?id=<task_id>"
   ```

6. **View the generated reports:**
   Once completed, reports will be saved in the `./analyzer/reports/` directory.

## Local Quick Start (Native Windows without Docker)

If you cannot use Docker, you can run all components natively. You will need 4 separate terminals.

### Prerequisites (Windows)
- **Go 1.22+**
- **Python 3.11 or 3.12** (Python 3.13+ is not recommended as it lacks pre-compiled wheels for PyTorch and Numpy)
- **Git**

### 1. Start Redis
Redis is not native to Windows. The easiest way is to use Windows Subsystem for Linux (WSL):
```bash
wsl
sudo apt update && sudo apt install redis-server -y
redis-server
```

### 2. Start Qdrant
Download the Windows executable (`qdrant-x86_64-pc-windows-msvc.zip`) from the [Qdrant GitHub Releases](https://github.com/qdrant/qdrant/releases). Extract it and run:
```powershell
.\qdrant.exe
```

### 3. Configure Environments
You will need to configure environment variables for both the Go orchestrator and the Python worker.
- **Python Worker**: Create an `analyzer/.env` file with the following:
  ```env
  REDIS_URL=redis://localhost:6379
  QDRANT_URL=http://localhost:6333
  EMBEDDING_DEVICE=cpu   # Use 'cuda' if you have an NVIDIA GPU
  GEMINI_API_KEY=your_gemini_api_key_here
  ```

### 4. Start the Python AI Worker
Open a PowerShell terminal:
```powershell
cd analyzer
# Create and activate a virtual environment using Python 3.11/3.12
py -3.11 -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### 5. Start the Go Orchestrator
Open another PowerShell terminal:
```powershell
cd orchestrator
$env:REDIS_URL="redis://localhost:6379"
$env:QDRANT_URL="http://localhost:6333"
go mod tidy
go run main.go
```

## Configuration Reference

The application is configured primarily through environment variables in the `.env` file:

- `GEMINI_API_KEY`: Your Google Gemini API Key.
- `GITHUB_TOKEN`: (Optional) Used for cloning private repositories.
- `WORKER_CONCURRENCY`: Number of concurrent Python workers (default: 2).
- `EMBEDDING_DEVICE`: Set to `cuda` for GPU or `cpu` for CPU execution.
- `REDIS_URL`: Redis connection string (default: `redis://redis:6379`).
- `QDRANT_URL`: Qdrant connection string (default: `http://qdrant:6333`).

## Memory Budget Allocation

To comfortably fit within a 16GB RAM constraint, the system components are budgeted as follows:

| Component | Soft/Hard Limit | Notes |
|-----------|-----------------|-------|
| **Redis** | 256 MB | LRU eviction, no persistence. |
| **Qdrant** | 512 MB | Soft limit, uses mmap for vectors. |
| **Orchestrator** | 128 MB | Stateless Go API. |
| **Analyzer** | 2 GB per worker | PyTorch model + Gemini context processing. |

With 2 workers, the total budgeted footprint is `~5.5 GB`, leaving plenty of headroom. The GPU VRAM footprint for `all-MiniLM-L6-v2` with `batch_size=64` is `~350 MB`.
