import structlog
import torch
from sentence_transformers import SentenceTransformer

logger = structlog.get_logger()

class Embedder:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        import os
        device_env = os.getenv("EMBEDDING_DEVICE", "cuda")
        
        if device_env == "cuda" and torch.cuda.is_available():
            self.device = "cuda"
        else:
            self.device = "cpu"
            if device_env == "cuda":
                logger.warning("CUDA requested but not available. Falling back to CPU for embeddings.")
                
        logger.info("loading embedding model", model=model_name, device=self.device)
        self.model = SentenceTransformer(model_name, device=self.device)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
            
        # batch_size=64 to stay well within 4GB VRAM
        embeddings = self.model.encode(texts, batch_size=64, convert_to_numpy=True)
        return embeddings.tolist()
