"""Depth Anything V2 model singleton"""
import logging
import numpy as np
from pathlib import Path

logger = logging.getLogger(__name__)

_pipe = None
_model_path_used = None


def _get_pipe():
    global _pipe, _model_path_used
    if _pipe is not None:
        return _pipe

    from backend.config import DEPTH_ANYTHING_MODEL, DEPTH_ANYTHING_MODEL_LARGE, DEVICE, USE_GPU
    import torch

    # Choose model size based on GPU availability and model presence
    large_path = Path(DEPTH_ANYTHING_MODEL_LARGE)
    small_path = Path(DEPTH_ANYTHING_MODEL)

    if USE_GPU and large_path.exists():
        model_path = str(large_path)
        logger.info("Loading Depth Anything V2 Large (GPU)")
    elif small_path.exists():
        model_path = str(small_path)
        logger.info("Loading Depth Anything V2 Small (CPU)")
    elif large_path.exists():
        model_path = str(large_path)
        logger.info("Loading Depth Anything V2 Large (CPU — slow)")
    else:
        # Try loading from HuggingFace Hub directly
        model_path = "depth-anything/Depth-Anything-V2-Small-hf"
        logger.warning(f"No local model found. Downloading from HuggingFace: {model_path}")

    from transformers import pipeline as hf_pipeline
    device = 0 if USE_GPU else -1
    _pipe = hf_pipeline(
        task="depth-estimation",
        model=model_path,
        device=device,
    )
    _model_path_used = model_path
    logger.info(f"Depth model loaded: {model_path}")
    return _pipe


def predict_depth(image_path: str) -> np.ndarray:
    """Run depth estimation on a single image. Returns H×W float32 depth array."""
    from PIL import Image
    pipe = _get_pipe()
    img = Image.open(image_path).convert("RGB")
    result = pipe(img)
    depth = np.array(result["depth"], dtype=np.float32)
    return depth


def unproject_to_pointcloud(
    image_path: str,
    depth: np.ndarray,
    intrinsics: dict,
    scale_factor: float = 1.0,
    max_depth: float = 10.0,
) -> np.ndarray:
    """
    Unproject depth + image RGB to 3D point cloud.
    Returns Nx6 array: [x, y, z, r, g, b] (rgb in 0-1 range).
    intrinsics: {fx, fy, cx, cy}
    """
    import cv2
    img_bgr = cv2.imread(image_path)
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

    # Resize image to match depth if needed
    h, w = depth.shape
    if img_rgb.shape[:2] != (h, w):
        img_rgb = cv2.resize(img_rgb, (w, h))

    fx = intrinsics.get("fx", 800.0)
    fy = intrinsics.get("fy", 800.0)
    cx = intrinsics.get("cx", w / 2)
    cy = intrinsics.get("cy", h / 2)

    u = np.arange(w)
    v = np.arange(h)
    uu, vv = np.meshgrid(u, v)

    z = depth * scale_factor
    x = (uu - cx) * z / fx
    y = (vv - cy) * z / fy

    points = np.stack([x, y, z], axis=-1).reshape(-1, 3)
    colors = img_rgb.reshape(-1, 3).astype(np.float32) / 255.0

    valid = (z.reshape(-1) > 0.05) & (z.reshape(-1) < max_depth)
    return np.concatenate([points[valid], colors[valid]], axis=1)


def is_loaded() -> bool:
    return _pipe is not None
