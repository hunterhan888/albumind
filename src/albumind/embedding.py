"""CLIP embedding generation for photo semantic search.

Uses open_clip with ViT-B-32 model to generate 512-dim
float32 embeddings for each photo.
"""

import io
import logging
from typing import Optional

from PIL import Image

logger = logging.getLogger(__name__)

# Lazy-loaded model to avoid import overhead when not needed
_model = None
_preprocess = None
_MODEL_NAME = "ViT-B-32"
_DATASET_NAME = "laion400m_e32"
_EMBEDDING_DIM = 512


def _load_model():
    """Load the CLIP model and preprocessing pipeline."""
    global _model, _preprocess
    if _model is not None:
        return _model, _preprocess

    try:
        import open_clip
        import torch
    except ImportError as e:
        raise ImportError(
            "open-clip-torch and torch are required for embedding "
            "generation. Install with: pip install open-clip-torch torch"
        ) from e

    try:
        logger.info(
            "Loading CLIP model: %s (dataset: %s)",
            _MODEL_NAME, _DATASET_NAME
        )
        _model, _, _preprocess = open_clip.create_model_and_transforms(
            _MODEL_NAME, pretrained=_DATASET_NAME
        )
        _model.eval()
        logger.info("CLIP model loaded successfully")
        return _model, _preprocess
    except Exception as e:
        logger.error(
            "Failed to load CLIP model: %s. "
            "Vector search will be unavailable. "
            "Try: pip install 'numpy<2'",
            e,
        )
        raise ImportError(
            f"CLIP model loading failed: {e}. "
            f"Try: pip install 'numpy<2'"
        ) from e


def generate_embedding(image_path: str) -> Optional[bytes]:
    """Generate a CLIP embedding for a photo.

    Args:
        image_path: Absolute path to the image file.

    Returns:
        2048 bytes (512 × float32, little-endian) embedding vector,
        or None if the model fails to load.
    """
    try:
        model, preprocess = _load_model()
        import torch
    except ImportError:
        logger.warning(
            "CLIP embedding unavailable (open-clip not installed)"
        )
        return None
    except Exception as e:
        logger.error("Failed to load CLIP model: %s", e)
        return None

    try:
        image = Image.open(image_path).convert("RGB")
        image_tensor = preprocess(image).unsqueeze(0)

        with torch.no_grad():
            embedding = model.encode_image(image_tensor)

        # Normalize the embedding
        embedding = embedding / embedding.norm(dim=-1, keepdim=True)

        # Convert to bytes (512 × float32, little-endian)
        return embedding[0].cpu().numpy().tobytes()

    except Exception as e:
        logger.error(
            "Failed to generate embedding for %s: %s",
            image_path,
            e,
        )
        return None


def embed_query(query: str) -> Optional[bytes]:
    """Generate a CLIP text embedding for a search query.

    Args:
        query: Text query string.

    Returns:
        2048 bytes (512 × float32, little-endian) query embedding,
        or None if the model fails to load.
    """
    try:
        model, _ = _load_model()
        import torch
        import open_clip
    except ImportError:
        logger.warning(
            "CLIP text embedding unavailable (open-clip not installed)"
        )
        return None
    except Exception as e:
        logger.error("Failed to load CLIP model: %s", e)
        return None

    try:
        tokenizer = open_clip.get_tokenizer(_MODEL_NAME)
        text_tokens = tokenizer([query])

        with torch.no_grad():
            embedding = model.encode_text(text_tokens)

        # Normalize the embedding
        embedding = embedding / embedding.norm(dim=-1, keepdim=True)

        # Convert to bytes (512 × float32, little-endian)
        return embedding[0].cpu().numpy().tobytes()

    except Exception as e:
        logger.error(
            "Failed to generate query embedding: %s",
            e,
        )
        return None
