"""3D model serving API"""
import json
import logging
from pathlib import Path
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.fusion.state_manager import state_manager

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/baseline.ply")
async def get_baseline_ply():
    """Serve the baseline PLY point cloud"""
    if not state_manager.baseline_ply_path:
        raise HTTPException(404, "No baseline model available — run Phase 1 first")
    ply_path = Path(state_manager.baseline_ply_path)
    if not ply_path.exists():
        raise HTTPException(404, "Baseline PLY file not found on disk")
    return FileResponse(str(ply_path), media_type="application/octet-stream",
                        filename="baseline.ply")


@router.get("/floorplan.json")
async def get_floorplan():
    """Serve the 2D floor plan JSON"""
    if not state_manager.floorplan_json_path:
        raise HTTPException(404, "No floor plan available — run Phase 1 first")
    fp_path = Path(state_manager.floorplan_json_path)
    if not fp_path.exists():
        raise HTTPException(404, "Floor plan file not found on disk")
    with open(fp_path) as f:
        return json.load(f)


@router.get("/current")
async def get_current_state():
    """Get current scene state including overlays"""
    return {
        "mode": state_manager.mode.value,
        "has_baseline": state_manager.has_baseline,
        "session_id": state_manager.session_id,
        "ply_url": (
            f"/data/sessions/{state_manager.session_id}/baseline.ply"
            if state_manager.session_id else None
        ),
        "floorplan_url": (
            f"/data/sessions/{state_manager.session_id}/floorplan.json"
            if state_manager.session_id else None
        ),
        "obstructions": [z.to_dict() for z in state_manager.obstructions.values() if z.confirmed],
        "humans": [h.to_dict() for h in state_manager.humans.values()],
        "node_count": len(state_manager.nodes),
        "metadata": state_manager.metadata,
    }


@router.get("/timeline")
async def get_timeline():
    """Get timeline snapshot list"""
    timeline = state_manager.timeline
    return {
        "count": len(timeline),
        "snapshots": [
            {"index": i, "timestamp": s.timestamp, "mode": s.mode}
            for i, s in enumerate(timeline)
        ]
    }


@router.get("/timeline/{index}")
async def get_timeline_snapshot(index: int):
    """Get specific timeline snapshot"""
    snap = state_manager.get_timeline_at(index)
    if snap is None:
        raise HTTPException(404, f"Timeline snapshot {index} not found")
    return snap
