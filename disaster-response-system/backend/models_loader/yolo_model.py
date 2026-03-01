"""YOLOv8 model singleton for semantic detection (doors, windows, furniture)"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_model = None

# COCO class names that map to passable zones (doors/windows)
PASSABLE_CLASSES = {"door", "window"}

# COCO class names to detect for semantic labels
SEMANTIC_CLASSES = {
    "door": ["door"],
    "window": ["window"],
    "furniture": [
        "chair", "couch", "bed", "dining table", "toilet", "tv",
        "laptop", "refrigerator", "sink", "microwave", "oven",
        "book", "clock", "vase", "potted plant",
    ],
    "person": ["person"],
}


def _get_model():
    global _model
    if _model is not None:
        return _model

    from backend.config import MODELS_DIR
    from ultralytics import YOLO

    yolo_path = MODELS_DIR / "yolov8n.pt"
    if yolo_path.exists():
        logger.info(f"Loading YOLOv8n from {yolo_path}")
        _model = YOLO(str(yolo_path))
    else:
        # Download automatically
        logger.info("Downloading YOLOv8n from ultralytics...")
        _model = YOLO("yolov8n.pt")
        # Save to models dir
        import shutil
        shutil.copy("yolov8n.pt", str(yolo_path))

    logger.info("YOLOv8n loaded")
    return _model


def detect(image_path: str, conf_threshold: float = 0.35) -> list[dict]:
    """
    Run YOLOv8 on image. Returns list of detection dicts:
    {class_name, semantic_label, confidence, bbox: [x1,y1,x2,y2], is_passable}
    """
    model = _get_model()
    results = model(image_path, conf=conf_threshold, verbose=False)[0]

    detections = []
    for box in results.boxes:
        cls_id = int(box.cls.item())
        class_name = results.names[cls_id].lower()
        conf = float(box.conf.item())
        x1, y1, x2, y2 = box.xyxy[0].tolist()

        semantic_label = _map_semantic(class_name)
        is_passable = class_name in PASSABLE_CLASSES or semantic_label == "door"

        detections.append({
            "class_name": class_name,
            "semantic_label": semantic_label,
            "confidence": conf,
            "bbox": [x1, y1, x2, y2],
            "is_passable": is_passable,
        })

    return detections


def _map_semantic(class_name: str) -> str:
    for label, names in SEMANTIC_CLASSES.items():
        if class_name in names:
            return label
    return "unknown"


def is_loaded() -> bool:
    return _model is not None
