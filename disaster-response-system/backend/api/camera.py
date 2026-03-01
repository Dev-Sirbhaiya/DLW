"""Camera connection API (webcam, IP camera, CCTV)"""
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()
logger = logging.getLogger(__name__)


class CameraConnectRequest(BaseModel):
    camera_type: str  # "webcam" | "ip_camera" | "rtsp"
    camera_index: int = 0  # For webcam
    url: str = ""           # For IP camera / RTSP


@router.get("/list")
async def list_cameras():
    """List available webcam devices"""
    import cv2
    available = []
    for i in range(4):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            available.append({"index": i, "resolution": f"{w}x{h}"})
            cap.release()
    return {"cameras": available}


@router.post("/connect")
async def connect_camera(req: CameraConnectRequest):
    """Test camera connection"""
    import cv2

    if req.camera_type == "webcam":
        cap = cv2.VideoCapture(req.camera_index)
        connected = cap.isOpened()
        if connected:
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            cap.release()
            return {"status": "connected", "type": "webcam",
                    "index": req.camera_index, "resolution": f"{w}x{h}"}
        else:
            raise HTTPException(400, f"Cannot open webcam {req.camera_index}")

    elif req.camera_type in ("ip_camera", "rtsp"):
        if not req.url:
            raise HTTPException(400, "URL required for IP camera")
        cap = cv2.VideoCapture(req.url)
        connected = cap.isOpened()
        cap.release()
        if connected:
            return {"status": "connected", "type": req.camera_type, "url": req.url}
        else:
            raise HTTPException(400, f"Cannot connect to camera: {req.url}")

    raise HTTPException(400, f"Unknown camera type: {req.camera_type}")


@router.post("/snapshot")
async def take_snapshot(camera_index: int = 0):
    """Take a single frame snapshot from webcam (for testing)"""
    import cv2, base64, numpy as np
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise HTTPException(400, "Camera not available")
    ret, frame = cap.read()
    cap.release()
    if not ret:
        raise HTTPException(500, "Failed to capture frame")

    _, buffer = cv2.imencode(".jpg", frame)
    img_b64 = base64.b64encode(buffer.tobytes()).decode()
    return {"image_b64": img_b64, "format": "jpeg"}
