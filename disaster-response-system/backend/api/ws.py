"""WebSocket endpoints for real-time communication"""
import json
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from backend.fusion.state_manager import state_manager

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/updates")
async def websocket_updates(websocket: WebSocket):
    """
    Main WebSocket endpoint for frontend real-time updates.
    Frontend subscribes here to receive:
    - phase1_progress
    - scene_update (obstructions + humans)
    - node_connected / node_disconnected
    - calibration_complete
    - mode_change
    - baseline_ready
    """
    await websocket.accept()
    state_manager.add_ws_connection(websocket)
    logger.info("Frontend WebSocket connected")

    try:
        # Send current state immediately on connect
        await websocket.send_text(json.dumps({
            "type": "init",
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
            "nodes": [
                {"node_id": n.node_id, "ip": n.ip, "status": n.status,
                 "position_x": n.position_x, "position_y": n.position_y}
                for n in state_manager.nodes.values()
            ],
            "obstructions": [z.to_dict() for z in state_manager.obstructions.values() if z.confirmed],
            "humans": [h.to_dict() for h in state_manager.humans.values()],
        }))

        # Keep connection alive, handle client messages
        while True:
            try:
                data = await websocket.receive_text()
                msg = json.loads(data)
                await _handle_client_message(websocket, msg)
            except WebSocketDisconnect:
                break
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        state_manager.remove_ws_connection(websocket)
        logger.info("Frontend WebSocket disconnected")


async def _handle_client_message(websocket: WebSocket, msg: dict):
    """Handle incoming messages from frontend"""
    msg_type = msg.get("type")

    if msg_type == "ping":
        await websocket.send_text(json.dumps({"type": "pong"}))

    elif msg_type == "get_timeline":
        index = msg.get("index", -1)
        snap = state_manager.get_timeline_at(index)
        if snap:
            await websocket.send_text(json.dumps({
                "type": "timeline_snapshot",
                "index": index,
                **snap
            }))

    elif msg_type == "set_node_position":
        node_id = msg.get("node_id")
        x_m = msg.get("x_m", 0.0)
        y_m = msg.get("y_m", 0.0)
        if node_id is not None and node_id in state_manager.nodes:
            state_manager.nodes[node_id].position_x = x_m
            state_manager.nodes[node_id].position_y = y_m
            from backend.phase2.rti_mapper import rti_mapper
            rti_mapper.set_node_position(node_id, x_m, y_m)


@router.websocket("/ws/esp32-raw/{node_id}")
async def websocket_esp32_passthrough(websocket: WebSocket, node_id: int):
    """
    Debug WebSocket: streams raw CSI data for a node to frontend.
    Useful for debugging and visualization.
    """
    await websocket.accept()
    logger.info(f"ESP32 raw stream WebSocket for node {node_id}")

    try:
        # This WebSocket receives raw CSI frames from the pipeline
        # Register as an observer for node_id packets
        import asyncio
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)

        # Monkey-patch csi_pipeline to send to this queue
        from backend.phase2.csi_pipeline import csi_pipeline
        orig_ingest = csi_pipeline.ingest_packet

        async def patched_ingest(raw_packet):
            if raw_packet.get("node_id") == node_id:
                try:
                    queue.put_nowait({
                        "rssi": raw_packet.get("rssi"),
                        "num_subcarriers": raw_packet.get("num_subcarriers"),
                        "amp_mean": sum(raw_packet.get("amplitudes", [0])) / max(1, len(raw_packet.get("amplitudes", [1]))),
                    })
                except asyncio.QueueFull:
                    pass
            await orig_ingest(raw_packet)

        csi_pipeline.ingest_packet = patched_ingest

        while True:
            try:
                frame_data = await asyncio.wait_for(queue.get(), timeout=5.0)
                await websocket.send_text(json.dumps({"type": "csi_frame", **frame_data}))
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "keepalive"}))
            except WebSocketDisconnect:
                break

    except Exception as e:
        logger.error(f"ESP32 raw WS error: {e}")
    finally:
        # Restore original ingest
        from backend.phase2.csi_pipeline import csi_pipeline
        from backend.phase2.csi_pipeline import csi_pipeline as cp
        logger.info(f"ESP32 raw stream disconnected for node {node_id}")
