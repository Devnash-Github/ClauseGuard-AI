import os
import sys
from functools import lru_cache

from app.core.config import BACKEND_DIR, get_settings
from app.database.models import EMBEDDING_DIM


class EmbeddingConfigError(RuntimeError):
    pass


def embedding_model_id() -> str:
    settings = get_settings()
    return f"{settings.embedding_provider}:{settings.embedding_model}"


@lru_cache
def _load_local_model():
    """Runs sentence-transformers models locally through ONNX, without PyTorch."""
    if sys.platform == "win32":
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from fastembed import TextEmbedding

    model = get_settings().embedding_model
    supported = {m["model"]: m["dim"] for m in TextEmbedding.list_supported_models()}
    if supported.get(model) != EMBEDDING_DIM:
        raise EmbeddingConfigError(
            f"EMBEDDING_MODEL '{model}' is not a supported {EMBEDDING_DIM}-dimensional model."
        )
    cache_dir = str(BACKEND_DIR / ".cache" / "embeddings")
    try:
        # Use the downloaded copy without contacting the network.
        return TextEmbedding(model, cache_dir=cache_dir, local_files_only=True)
    except Exception:
        return TextEmbedding(model, cache_dir=cache_dir)


def _embed_local(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in _load_local_model().embed(texts)]


# To add a provider, register a function that returns EMBEDDING_DIM-long vectors.
PROVIDERS = {"local": _embed_local}


def embed_texts(texts: list[str]) -> list[list[float]]:
    provider = get_settings().embedding_provider
    if provider not in PROVIDERS:
        raise EmbeddingConfigError(
            f"EMBEDDING_PROVIDER '{provider}' is not supported. Available: {', '.join(PROVIDERS)}."
        )
    return PROVIDERS[provider](texts)
