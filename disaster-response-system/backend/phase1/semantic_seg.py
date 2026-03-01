"""Semantic segmentation using YOLOv8 + SAM to identify doors, windows, walls"""
import cv2
import numpy as np
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def segment_frames(
    frame_paths: list[str],
    max_frames: int = 30,
) -> list[dict]:
    """
    Run YOLOv8 (+ SAM if available) on a sample of frames.
    Returns list of detection results per frame.
    """
    from backend.models_loader import yolo_model, sam_model
    from backend.config import USE_SAM

    # Sample frames evenly
    if len(frame_paths) > max_frames:
        step = len(frame_paths) // max_frames
        sampled = frame_paths[::step][:max_frames]
    else:
        sampled = frame_paths

    all_results = []
    for frame_path in sampled:
        detections = yolo_model.detect(frame_path)

        if USE_SAM and sam_model.is_available() and detections:
            img_bgr = cv2.imread(frame_path)
            img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
            detections = sam_model.refine_masks(img_rgb, detections)

        # Remove mask arrays from JSON-serializable result (too large)
        for det in detections:
            if "mask" in det:
                # Store bounding box of mask instead
                mask = det.pop("mask")
                ys, xs = np.where(mask)
                if len(xs) > 0:
                    det["mask_bbox"] = [
                        int(xs.min()), int(ys.min()),
                        int(xs.max()), int(ys.max())
                    ]

        all_results.append({
            "frame": frame_path,
            "detections": detections,
        })

    logger.info(f"Segmented {len(all_results)} frames")
    return all_results


def build_passable_mask(
    semantics_results: list[dict],
    image_width: int,
    image_height: int,
) -> np.ndarray:
    """
    Build a combined passable zone mask from all frame detections.
    Returns H×W bool array where True = door/window (passable zone).
    """
    mask = np.zeros((image_height, image_width), dtype=bool)

    for frame_result in semantics_results:
        for det in frame_result.get("detections", []):
            if det.get("is_passable", False):
                x1, y1, x2, y2 = [int(v) for v in det["bbox"]]
                x1, x2 = max(0, x1), min(image_width, x2)
                y1, y2 = max(0, y1), min(image_height, y2)
                mask[y1:y2, x1:x2] = True

    return mask


def extract_passable_zones_for_rti(semantics_results: list[dict]) -> list[dict]:
    """
    Extract passable zones as normalized [x1,y1,x2,y2] in 0-1 range
    for use by RTI mapper to exclude from obstruction detection.
    """
    zones = []
    seen = set()

    for frame_result in semantics_results:
        for det in frame_result.get("detections", []):
            if not det.get("is_passable", False):
                continue
            x1, y1, x2, y2 = det["bbox"]
            # Round to 10px grid to deduplicate across frames
            key = (round(x1, -1), round(y1, -1), round(x2, -1), round(y2, -1))
            if key not in seen:
                seen.add(key)
                zones.append({
                    "label": det["semantic_label"],
                    "bbox": det["bbox"],
                    "confidence": det["confidence"],
                })

    return zones
