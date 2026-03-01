"""Session management API"""
import json
import logging
from pathlib import Path
from fastapi import APIRouter, HTTPException

from backend.config import SESSIONS_DIR

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("")
async def list_sessions():
    """List all sessions on disk"""
    sessions = []
    for session_dir in SESSIONS_DIR.iterdir():
        if session_dir.is_dir():
            meta_file = session_dir / "metadata.json"
            if meta_file.exists():
                with open(meta_file) as f:
                    meta = json.load(f)
                sessions.append({
                    "session_id": session_dir.name,
                    "status": meta.get("status", "unknown"),
                    "has_ply": (session_dir / "baseline.ply").exists(),
                    "has_floorplan": (session_dir / "floorplan.json").exists(),
                })
            else:
                sessions.append({
                    "session_id": session_dir.name,
                    "status": "incomplete",
                    "has_ply": (session_dir / "baseline.ply").exists(),
                    "has_floorplan": (session_dir / "floorplan.json").exists(),
                })
    return {"sessions": sessions}


@router.get("/{session_id}")
async def get_session(session_id: str):
    """Get session metadata"""
    session_dir = SESSIONS_DIR / session_id
    if not session_dir.exists():
        raise HTTPException(404, f"Session {session_id} not found")

    meta_file = session_dir / "metadata.json"
    if meta_file.exists():
        with open(meta_file) as f:
            return json.load(f)
    return {"session_id": session_id, "status": "no_metadata"}


@router.post("/{session_id}/load")
async def load_session(session_id: str):
    """Load a previously processed session as the active baseline"""
    from backend.fusion.state_manager import state_manager
    from backend.fusion.coordinate_aligner import coordinate_aligner

    session_dir = SESSIONS_DIR / session_id
    if not session_dir.exists():
        raise HTTPException(404, f"Session {session_id} not found")

    ply_path = session_dir / "baseline.ply"
    if not ply_path.exists():
        raise HTTPException(400, f"Session {session_id} has no baseline PLY")

    meta_file = session_dir / "metadata.json"
    meta = {}
    if meta_file.exists():
        with open(meta_file) as f:
            meta = json.load(f)

    fp_path = session_dir / "floorplan.json"
    fp_str = str(fp_path) if fp_path.exists() else None

    await state_manager.set_baseline(session_id, str(ply_path), fp_str, meta)
    coordinate_aligner.configure_from_metadata(meta)

    logger.info(f"Session {session_id} loaded as active baseline")
    return {"status": "loaded", "session_id": session_id}


@router.delete("/{session_id}")
async def delete_session(session_id: str):
    """Delete a session from disk"""
    import shutil
    session_dir = SESSIONS_DIR / session_id
    if not session_dir.exists():
        raise HTTPException(404, f"Session {session_id} not found")
    shutil.rmtree(str(session_dir))
    return {"status": "deleted", "session_id": session_id}
