"""ESP32 node management API"""
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from backend.fusion.state_manager import state_manager

router = APIRouter()
logger = logging.getLogger(__name__)


class NodePositionUpdate(BaseModel):
    node_id: int
    x_m: float
    y_m: float


class CalibrationRequest(BaseModel):
    node_id: int


@router.get("/nodes")
async def get_nodes():
    """List all connected ESP32 nodes"""
    return {
        "nodes": [
            {
                "node_id": n.node_id,
                "ip": n.ip,
                "status": n.status,
                "last_seen": n.last_seen,
                "position_x": n.position_x,
                "position_y": n.position_y,
                "baseline_quality": n.baseline_quality,
            }
            for n in state_manager.nodes.values()
        ]
    }


@router.post("/nodes/{node_id}/position")
async def update_node_position(node_id: int, pos: NodePositionUpdate):
    """Set the physical position of an ESP32 node in room space (meters)"""
    if node_id not in state_manager.nodes:
        raise HTTPException(404, f"Node {node_id} not connected")

    node = state_manager.nodes[node_id]
    node.position_x = pos.x_m
    node.position_y = pos.y_m

    # Update RTI mapper
    from backend.phase2.rti_mapper import rti_mapper
    rti_mapper.set_node_position(node_id, pos.x_m, pos.y_m)

    # Update coordinate aligner
    await state_manager.broadcast({
        "type": "node_position_updated",
        "node_id": node_id,
        "x_m": pos.x_m,
        "y_m": pos.y_m,
    })

    logger.info(f"Node {node_id} position set to ({pos.x_m}, {pos.y_m})")
    return {"status": "ok", "node_id": node_id}


@router.post("/calibrate")
async def calibrate_node(req: CalibrationRequest):
    """Trigger 30-second baseline calibration for a node"""
    node_id = req.node_id
    if node_id not in state_manager.nodes:
        raise HTTPException(404, f"Node {node_id} not connected")

    from backend.phase2.baseline_manager import baseline_manager
    await baseline_manager.start_calibration(node_id)
    return {"status": "calibrating", "node_id": node_id,
            "duration_s": 30, "message": "Calibration started — keep room clear for 30 seconds"}


@router.post("/calibrate-all")
async def calibrate_all():
    """Trigger calibration for all connected nodes"""
    from backend.phase2.baseline_manager import baseline_manager
    node_ids = list(state_manager.nodes.keys())
    for node_id in node_ids:
        await baseline_manager.start_calibration(node_id)
    return {"status": "calibrating", "node_ids": node_ids}


@router.get("/status")
async def get_status():
    """Get overall Phase 2 status"""
    from backend.phase2.baseline_manager import baseline_manager
    from backend.phase2.rti_mapper import rti_mapper

    nodes_status = {}
    for nid, node in state_manager.nodes.items():
        nodes_status[nid] = {
            "status": node.status,
            "has_baseline": baseline_manager.has_baseline(nid),
            "baseline_quality": node.baseline_quality,
            "position": [node.position_x, node.position_y],
        }

    return {
        "mode": state_manager.mode.value,
        "nodes": nodes_status,
        "rti_grid_size": [rti_mapper.grid_h, rti_mapper.grid_w],
    }


@router.put("/room-size")
async def set_room_size(width_m: float = 5.0, height_m: float = 5.0):
    """Configure RTI grid room size"""
    from backend.phase2.rti_mapper import rti_mapper
    rti_mapper.update_room_size(width_m, height_m)
    return {"status": "ok", "width_m": width_m, "height_m": height_m}
