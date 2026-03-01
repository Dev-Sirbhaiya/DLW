"""Central state manager — singleton holding all system state"""
import asyncio
import time
import logging
from dataclasses import dataclass, field, asdict
from typing import Any
from enum import Enum

logger = logging.getLogger(__name__)


class SystemMode(str, Enum):
    IDLE = "idle"
    PHASE1_PROCESSING = "phase1_processing"
    PHASE1_COMPLETE = "phase1_complete"
    PHASE2_ACTIVE = "phase2_active"
    FALLBACK_ONLY = "fallback_only"


@dataclass
class NodeInfo:
    node_id: int
    ip: str
    status: str = "connected"  # connected | calibrating | active | offline
    last_seen: float = field(default_factory=time.time)
    position_x: float = 0.0   # meters in room space
    position_y: float = 0.0
    baseline_quality: str = "uncalibrated"


@dataclass
class ObstructionZone:
    zone_id: str
    x_m: float
    y_m: float
    width_m: float
    height_m: float
    confidence: float
    confirmed: bool = False
    timestamp: float = field(default_factory=time.time)
    appearance_count: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class HumanMarker:
    marker_id: str
    node_id: int
    x_m: float
    y_m: float
    probability: float
    activity: str  # breathing | moving | stationary | none
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TimelineSnapshot:
    timestamp: float
    obstructions: list[dict]
    humans: list[dict]
    mode: str


class StateManager:
    """Central singleton managing all system state and WebSocket broadcast"""

    def __init__(self):
        self.mode: SystemMode = SystemMode.IDLE
        self.nodes: dict[int, NodeInfo] = {}
        self.obstructions: dict[str, ObstructionZone] = {}
        self.humans: dict[str, HumanMarker] = {}
        self.timeline: list[TimelineSnapshot] = []

        self.session_id: str | None = None
        self.baseline_ply_path: str | None = None
        self.current_ply_path: str | None = None        # Modified by Phase 2; None = unchanged
        self.floorplan_json_path: str | None = None
        self.metadata: dict = {}
        self._confirmed_zone_ids: set[str] = set()      # Zones that already had PLY invalidation

        # WebSocket connections
        self._ws_connections: set = set()
        self._lock = asyncio.Lock()

    @property
    def has_baseline(self) -> bool:
        return self.baseline_ply_path is not None

    def add_ws_connection(self, ws):
        self._ws_connections.add(ws)

    def remove_ws_connection(self, ws):
        self._ws_connections.discard(ws)

    async def broadcast(self, message: dict):
        """Send message to all connected frontend WebSocket clients"""
        import json
        dead = set()
        for ws in self._ws_connections:
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                dead.add(ws)
        for ws in dead:
            self._ws_connections.discard(ws)

    async def set_mode(self, mode: SystemMode):
        self.mode = mode
        await self.broadcast({"type": "mode_change", "mode": mode.value})
        logger.info(f"Mode changed to: {mode.value}")

    async def register_node(self, node_id: int, ip: str):
        self.nodes[node_id] = NodeInfo(node_id=node_id, ip=ip)
        await self.broadcast({"type": "node_connected", "node_id": node_id, "ip": ip})
        self._update_mode_from_state()
        logger.info(f"Node {node_id} registered from {ip}")

    async def unregister_node(self, node_id: int):
        if node_id in self.nodes:
            self.nodes[node_id].status = "offline"
        await self.broadcast({"type": "node_disconnected", "node_id": node_id})
        self._update_mode_from_state()

    def _update_mode_from_state(self):
        """Auto-detect mode based on what's available"""
        if self.mode == SystemMode.PHASE1_PROCESSING:
            return
        has_nodes = any(n.status != "offline" for n in self.nodes.values())
        if self.has_baseline and has_nodes:
            asyncio.create_task(self.set_mode(SystemMode.PHASE2_ACTIVE))
        elif self.has_baseline:
            asyncio.create_task(self.set_mode(SystemMode.PHASE1_COMPLETE))
        elif has_nodes:
            asyncio.create_task(self.set_mode(SystemMode.FALLBACK_ONLY))

    async def set_baseline(self, session_id: str, ply_path: str, floorplan_path: str, metadata: dict):
        self.session_id = session_id
        self.baseline_ply_path = ply_path
        self.current_ply_path = None            # Reset: new session, no crisis changes yet
        self._confirmed_zone_ids = set()
        self.floorplan_json_path = floorplan_path
        self.metadata = metadata
        self._update_mode_from_state()
        await self.broadcast({
            "type": "baseline_ready",
            "session_id": session_id,
            "ply_url": f"/data/sessions/{session_id}/baseline.ply",
            "floorplan_url": f"/data/sessions/{session_id}/floorplan.json",
            "metadata": metadata,
        })

    async def update_scene(
        self,
        new_obstructions: list[ObstructionZone],
        new_humans: list[HumanMarker]
    ):
        """Apply Phase 2 update — merge and confirm zones, then broadcast"""
        from backend.config import OBSTRUCTION_CONFIRMATION_COUNT

        # Update obstruction confidence; collect zones newly confirmed this cycle
        newly_confirmed: list[ObstructionZone] = []
        seen_ids = set()
        for zone in new_obstructions:
            seen_ids.add(zone.zone_id)
            if zone.zone_id in self.obstructions:
                existing = self.obstructions[zone.zone_id]
                existing.appearance_count += 1
                existing.confidence = zone.confidence
                existing.timestamp = zone.timestamp
                if (existing.appearance_count >= OBSTRUCTION_CONFIRMATION_COUNT
                        and not existing.confirmed):
                    existing.confirmed = True
                    if zone.zone_id not in self._confirmed_zone_ids:
                        newly_confirmed.append(existing)
                        self._confirmed_zone_ids.add(zone.zone_id)
            else:
                self.obstructions[zone.zone_id] = zone

        # Decay zones not seen this round
        for zid in list(self.obstructions.keys()):
            if zid not in seen_ids:
                self.obstructions[zid].appearance_count = max(
                    0, self.obstructions[zid].appearance_count - 1
                )
                if self.obstructions[zid].appearance_count == 0:
                    del self.obstructions[zid]

        # Update humans (always fresh)
        self.humans = {h.marker_id: h for h in new_humans}

        # Take timeline snapshot
        snapshot = TimelineSnapshot(
            timestamp=time.time(),
            obstructions=[z.to_dict() for z in self.obstructions.values() if z.confirmed],
            humans=[h.to_dict() for h in self.humans.values()],
            mode=self.mode.value,
        )
        self.timeline.append(snapshot)
        if len(self.timeline) > 3600:  # Keep 2 hours at 2s intervals
            self.timeline.pop(0)

        # Broadcast to frontend
        await self.broadcast({
            "type": "scene_update",
            "obstructions": snapshot.obstructions,
            "humans": snapshot.humans,
            "timestamp": snapshot.timestamp,
        })

        # Trigger PLY geometry modification for newly confirmed zones
        # This makes ESP32 detections actually update the 3D point cloud, not just overlays
        if newly_confirmed and self.baseline_ply_path:
            from backend.fusion.scene_updater import invalidate_confirmed_zones
            asyncio.create_task(invalidate_confirmed_zones(newly_confirmed))

    def get_node_positions(self) -> dict[int, tuple[float, float]]:
        return {nid: (n.position_x, n.position_y) for nid, n in self.nodes.items()}

    def get_timeline_at(self, index: int) -> dict | None:
        if 0 <= index < len(self.timeline):
            snap = self.timeline[index]
            return {
                "obstructions": snap.obstructions,
                "humans": snap.humans,
                "timestamp": snap.timestamp,
            }
        return None


# Global singleton
state_manager = StateManager()
