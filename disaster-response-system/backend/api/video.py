"""Video upload and Phase 1 reconstruction API — supports model selection"""
import asyncio
import json
import logging
import uuid
from pathlib import Path
from fastapi import APIRouter, File, UploadFile, HTTPException, BackgroundTasks, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional
import aiofiles

from backend.config import (
    SESSIONS_DIR, Reconstruction3DModel, Reconstruction2DModel, BuildMode,
    DEFAULT_3D_MODEL, DEFAULT_2D_MODEL, DEFAULT_BUILD_MODE,
)
from backend.fusion.state_manager import state_manager, SystemMode

router = APIRouter()
logger = logging.getLogger(__name__)

# Track active sessions
_active_sessions: dict[str, dict] = {}


class BuildRequest(BaseModel):
    """Build configuration for reconstruction"""
    build_mode: str = DEFAULT_BUILD_MODE.value
    model_3d: str = DEFAULT_3D_MODEL.value
    model_2d: str = DEFAULT_2D_MODEL.value
    quality: str = "high"  # fast | medium | high | ultra


@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    """Upload a video file and create a new session"""
    session_id = str(uuid.uuid4())[:8]
    session_dir = SESSIONS_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    # Validate file type
    allowed_extensions = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}
    ext = Path(file.filename or "video.mp4").suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(400, f"Unsupported video format: {ext}")

    video_path = session_dir / f"video{ext}"

    # Save uploaded file
    async with aiofiles.open(str(video_path), "wb") as f:
        while chunk := await file.read(1024 * 1024):  # 1MB chunks
            await f.write(chunk)

    _active_sessions[session_id] = {
        "session_id": session_id,
        "status": "uploaded",
        "video_path": str(video_path),
        "session_dir": str(session_dir),
        "progress": {},
    }

    logger.info(f"Video uploaded: {session_id} ({file.filename})")
    return {"session_id": session_id, "status": "uploaded", "filename": file.filename}


@router.post("/build/{session_id}")
async def build_reconstruction(
    session_id: str,
    config: BuildRequest,
    background_tasks: BackgroundTasks,
):
    """
    Start reconstruction with full model selection.

    Body:
    - build_mode: "3d_only" | "2d_only" | "both"
    - model_3d: "nerfstudio_splatfacto" | "gaussian_splatting" | "pointcloud"
    - model_2d: "nerfstudio_projection" | "neural_floorplan" | "open3d_ransac"
    - quality: "fast" | "medium" | "high" | "ultra"
    """
    return await _start_pipeline(
        session_id, background_tasks,
        build_mode=config.build_mode,
        model_3d=config.model_3d,
        model_2d=config.model_2d,
        quality=config.quality,
    )


@router.post("/build-3d/{session_id}")
async def build_3d(
    session_id: str,
    background_tasks: BackgroundTasks,
    model: str = Query(DEFAULT_3D_MODEL.value, description="3D model to use"),
    quality: str = Query("high", description="Quality preset"),
):
    """Start 3D-only reconstruction"""
    return await _start_pipeline(
        session_id, background_tasks,
        build_mode="3d_only", model_3d=model, quality=quality,
    )


@router.post("/build-2d/{session_id}")
async def build_2d(
    session_id: str,
    background_tasks: BackgroundTasks,
    model: str = Query(DEFAULT_2D_MODEL.value, description="2D model to use"),
    quality: str = Query("high", description="Quality preset"),
):
    """Start 2D-only floor plan reconstruction"""
    return await _start_pipeline(
        session_id, background_tasks,
        build_mode="2d_only", model_2d=model, quality=quality,
    )


@router.post("/build-both/{session_id}")
async def build_both(
    session_id: str,
    background_tasks: BackgroundTasks,
    model_3d: str = Query(DEFAULT_3D_MODEL.value, description="3D model"),
    model_2d: str = Query(DEFAULT_2D_MODEL.value, description="2D model"),
    quality: str = Query("high", description="Quality preset"),
):
    """Start both 3D and 2D reconstruction"""
    return await _start_pipeline(
        session_id, background_tasks,
        build_mode="both", model_3d=model_3d, model_2d=model_2d, quality=quality,
    )


@router.get("/models")
async def get_available_models():
    """Get all available reconstruction models and their status"""
    from backend.phase1.pipeline import get_available_models
    return get_available_models()


async def _start_pipeline(
    session_id: str,
    background_tasks: BackgroundTasks,
    build_mode: str = "both",
    model_3d: str = DEFAULT_3D_MODEL.value,
    model_2d: str = DEFAULT_2D_MODEL.value,
    quality: str = "high",
):
    if session_id not in _active_sessions:
        raise HTTPException(404, f"Session {session_id} not found")

    session = _active_sessions[session_id]
    if session["status"] == "processing":
        raise HTTPException(409, "Session is already processing")

    session["status"] = "processing"
    session["build_config"] = {
        "build_mode": build_mode,
        "model_3d": model_3d,
        "model_2d": model_2d,
        "quality": quality,
    }
    await state_manager.set_mode(SystemMode.PHASE1_PROCESSING)

    background_tasks.add_task(
        _run_pipeline_task, session_id, session,
        build_mode, model_3d, model_2d, quality,
    )

    return {
        "session_id": session_id,
        "status": "processing",
        "build_mode": build_mode,
        "model_3d": model_3d,
        "model_2d": model_2d,
        "quality": quality,
    }


async def _run_pipeline_task(
    session_id: str,
    session: dict,
    build_mode: str,
    model_3d: str,
    model_2d: str,
    quality: str,
):
    from backend.phase1.pipeline import run_phase1_pipeline

    async def progress_cb(stage: str, pct: float, message: str = ""):
        session["progress"][stage] = pct
        await state_manager.broadcast({
            "type": "phase1_progress",
            "session_id": session_id,
            "stage": stage,
            "pct": pct,
            "message": message,
        })

    result = await run_phase1_pipeline(
        video_path=session["video_path"],
        session_id=session_id,
        session_dir=session["session_dir"],
        progress_cb=progress_cb,
        build_mode=build_mode,
        model_3d=model_3d,
        model_2d=model_2d,
        quality=quality,
    )

    session["status"] = result.get("status", "complete")
    session["result"] = result


@router.get("/status/{session_id}")
async def get_status(session_id: str):
    if session_id not in _active_sessions:
        raise HTTPException(404, f"Session {session_id} not found")
    session = _active_sessions[session_id]
    return {
        "session_id": session_id,
        "status": session["status"],
        "progress": session.get("progress", {}),
        "build_config": session.get("build_config"),
        "result": session.get("result"),
    }


@router.post("/webcam/capture")
async def capture_webcam(camera_index: int = 0, duration_seconds: float = 30.0,
                          background_tasks: BackgroundTasks = None):
    """Capture video from webcam and start Phase 1 pipeline"""
    session_id = str(uuid.uuid4())[:8]
    session_dir = SESSIONS_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    session = {
        "session_id": session_id,
        "status": "capturing",
        "video_path": None,
        "session_dir": str(session_dir),
        "progress": {},
    }
    _active_sessions[session_id] = session

    if background_tasks:
        background_tasks.add_task(
            _capture_and_process, session_id, session, camera_index, duration_seconds
        )

    return {"session_id": session_id, "status": "capturing",
            "duration_seconds": duration_seconds}


async def _capture_and_process(session_id: str, session: dict,
                                 camera_index: int, duration_seconds: float):
    from backend.phase1.video_ingest import capture_webcam_frames
    from backend.phase1.pipeline import run_phase1_pipeline

    await state_manager.broadcast({
        "type": "phase1_progress",
        "stage": "webcam_capture",
        "pct": 0.0,
        "message": f"Capturing webcam for {duration_seconds}s...",
    })

    try:
        frames = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: capture_webcam_frames(session["session_dir"], camera_index, duration_seconds)
        )
        session["status"] = "processing"
        session["video_path"] = "webcam_capture"

        # No video file — use frames directly (create dummy path)
        await state_manager.set_mode(SystemMode.PHASE1_PROCESSING)

        async def progress_cb(stage, pct, msg=""):
            session["progress"][stage] = pct
            await state_manager.broadcast({
                "type": "phase1_progress",
                "stage": stage, "pct": pct, "message": msg
            })

        # Skip video extraction, use captured frames directly
        # Inject frames into pipeline by creating video from frames
        video_path = _frames_to_video(frames, session["session_dir"])
        session["video_path"] = video_path

        result = await run_phase1_pipeline(
            video_path=video_path,
            session_id=session_id,
            session_dir=session["session_dir"],
            progress_cb=progress_cb,
        )
        session["status"] = result.get("status", "complete")
    except Exception as e:
        logger.error(f"Webcam capture failed: {e}")
        session["status"] = "failed"


def _frames_to_video(frames: list[str], session_dir: str) -> str:
    """Convert captured frames to video file"""
    import cv2
    if not frames:
        raise ValueError("No frames to convert")
    img = cv2.imread(frames[0])
    h, w = img.shape[:2]
    video_path = str(Path(session_dir) / "webcam_video.mp4")
    out = cv2.VideoWriter(video_path, cv2.VideoWriter_fourcc(*"mp4v"), 2.0, (w, h))
    for f in frames:
        frame = cv2.imread(f)
        if frame is not None:
            out.write(frame)
    out.release()
    return video_path
