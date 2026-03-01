"""SAM (Segment Anything Model) singleton for precise mask refinement"""
import logging
import numpy as np
from pathlib import Path

logger = logging.getLogger(__name__)

_predictor = None


def _get_predictor():
    global _predictor
    if _predictor is not None:
        return _predictor

    from backend.config import SAM_CHECKPOINT, SAM_TYPE, USE_GPU, DEVICE
    import torch

    sam_path = Path(SAM_CHECKPOINT)
    if not sam_path.exists():
        logger.warning(f"SAM checkpoint not found at {sam_path}. SAM disabled.")
        return None

    try:
        from segment_anything import SamPredictor, sam_model_registry
        sam = sam_model_registry[SAM_TYPE](checkpoint=str(sam_path))
        sam.to(device=DEVICE)
        _predictor = SamPredictor(sam)
        logger.info(f"SAM {SAM_TYPE} loaded on {DEVICE}")
    except ImportError:
        logger.warning("segment_anything not installed. SAM disabled.")
        _predictor = None

    return _predictor


def refine_masks(image_rgb: np.ndarray, detections: list[dict]) -> list[dict]:
    """
    For each detection with a bbox, run SAM to get a precise mask.
    Adds 'mask' key (H×W bool array) to each detection.
    Falls back gracefully if SAM not available.
    """
    predictor = _get_predictor()
    if predictor is None:
        # No SAM — use bbox as mask approximation
        h, w = image_rgb.shape[:2]
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            mask = np.zeros((h, w), dtype=bool)
            mask[int(y1):int(y2), int(x1):int(x2)] = True
            det["mask"] = mask
        return detections

    predictor.set_image(image_rgb)

    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        input_box = np.array([[x1, y1, x2, y2]])
        try:
            masks, scores, _ = predictor.predict(
                box=input_box,
                multimask_output=False,
            )
            det["mask"] = masks[0]  # H×W bool
        except Exception as e:
            logger.debug(f"SAM failed for detection: {e}")
            h, w = image_rgb.shape[:2]
            mask = np.zeros((h, w), dtype=bool)
            mask[int(y1):int(y2), int(x1):int(x2)] = True
            det["mask"] = mask

    return detections


def is_available() -> bool:
    """Check if SAM is available and loaded"""
    from backend.config import SAM_CHECKPOINT
    return Path(SAM_CHECKPOINT).exists()
