import io
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps


@lru_cache(maxsize=1)
def _try_load_open_clip():
    try:
        import open_clip

        model, _, preprocess = open_clip.create_model_and_transforms(
            "ViT-B-32", pretrained="laion2b_s34b_b79k"
        )
        model.eval()
        return model, preprocess
    except Exception:
        return None, None


def _fallback_embedding(image_bytes: bytes) -> list[float]:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img = ImageOps.exif_transpose(img)
    small = img.resize((13, 13), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32).reshape(-1) / 255.0
    vec = np.zeros(512, dtype=np.float32)
    vec[: arr.size] = arr
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return vec.astype(float).tolist()


def image_to_embedding(image_bytes: bytes) -> list[float]:
    model, preprocess = _try_load_open_clip()
    if model is not None and preprocess is not None:
        try:
            import torch

            img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            tensor = preprocess(img).unsqueeze(0)
            with torch.no_grad():
                feats = model.encode_image(tensor)
                feats = feats / feats.norm(dim=-1, keepdim=True)
            return feats[0].cpu().numpy().astype(float).tolist()
        except Exception:
            pass
    return _fallback_embedding(image_bytes)
