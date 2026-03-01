"""Phase 2 pipeline orchestrator — processes CSI packets and emits scene updates"""
import asyncio
import time
import logging
import numpy as np
from backend.config import CSI_UPDATE_INTERVAL_S

logger = logging.getLogger(__name__)


class CSIPipeline:
    """
    Orchestrates Phase 2 processing:
    1. Receive CSI packet from ESP32
    2. Parse and clean (CSIParser)
    3. If calibrating: feed to baseline_manager
    4. Otherwise: compute deviation, run RTI, detect humans
    5. Every CSI_UPDATE_INTERVAL_S: emit scene update via WebSocket
    """

    def __init__(self):
        self._last_update_time = 0.0
        self._packet_counts: dict[int, int] = {}
        self._running = True

    async def ingest_packet(self, raw_packet: dict):
        """Entry point: receives a raw packet dict from TCP server"""
        from backend.phase2.csi_parser import CSIParser
        from backend.phase2.baseline_manager import baseline_manager
        from backend.phase2.human_detector import human_detector
        from backend.phase2.rti_mapper import rti_mapper
        from backend.fusion.state_manager import state_manager

        parser = _get_parser()

        frame = parser.parse_packet(raw_packet)
        if frame is None:
            return

        frame = parser.smooth(frame)
        frame.amplitudes = parser.apply_hampel_filter(frame.amplitudes)

        node_id = frame.node_id

        # Track packet counts
        self._packet_counts[node_id] = self._packet_counts.get(node_id, 0) + 1

        # Feed to baseline if calibrating
        if baseline_manager._collecting.get(node_id):
            baseline_manager.ingest_for_baseline(node_id, frame.amplitudes, frame.rssi)
            return

        # Feed to human detector buffer
        human_detector.ingest(node_id, frame.amplitudes, frame.rssi)

        # Store full CSI amplitude array per node (52+ subcarriers → richer deviation)
        rti_mapper.ingest_csi(node_id, frame.amplitudes)
        # Maintain RSSI history as fallback for uncalibrated nodes
        node_positions = state_manager.get_node_positions()
        for other_id in node_positions:
            if other_id != node_id:
                rti_mapper.ingest_rssi_pair(node_id, other_id, frame.rssi)

        # Emit scene update at configured interval
        now = time.time()
        if now - self._last_update_time >= CSI_UPDATE_INTERVAL_S:
            await self._emit_update()
            self._last_update_time = now

    async def _emit_update(self):
        """Compute RTI + human detection and push to state_manager"""
        from backend.phase2.baseline_manager import baseline_manager
        from backend.phase2.human_detector import human_detector
        from backend.phase2.rti_mapper import rti_mapper
        from backend.fusion.state_manager import state_manager, ObstructionZone, HumanMarker

        node_positions = state_manager.get_node_positions()

        if len(node_positions) < 1:
            return

        # ── RTI obstruction update (per-subcarrier CSI z-scores) ─────────
        # Compute per-node deviation using all 52+ CSI subcarriers (52× more info than RSSI alone)
        node_deviations: dict[int, float] = {}
        for node_id, (nx, ny) in node_positions.items():
            rti_mapper.set_node_position(node_id, nx, ny)
            latest_csi = rti_mapper.get_latest_csi(node_id)
            if latest_csi is not None:
                rssi_hist = []
                for pair, hist in rti_mapper._rssi_history.items():
                    if node_id in pair and hist:
                        rssi_hist = hist
                        break
                current_rssi = int(rssi_hist[-1]) if rssi_hist else 0
                result = baseline_manager.compute_deviation(node_id, latest_csi, current_rssi)
                node_deviations[node_id] = result["normalized_score"]

        # Build pair deviation scores: pair(A,B) = mean of A and B individual deviations
        deviation_scores: dict[tuple, float] = {}
        node_ids = list(node_positions.keys())
        for i, node_id in enumerate(node_ids):
            for other_id in node_ids[i + 1:]:
                dev = (node_deviations.get(node_id, 0.0) + node_deviations.get(other_id, 0.0)) / 2.0
                deviation_scores[(node_id, other_id)] = dev

        # Fallback to RSSI-only if no calibrated baselines yet
        if not deviation_scores:
            for node_id, (nx, ny) in node_positions.items():
                bl = baseline_manager.get_baseline(node_id)
                if bl:
                    for other_id in node_positions:
                        if other_id > node_id:
                            hist = rti_mapper._rssi_history.get((node_id, other_id), [])
                            if hist:
                                dev = rti_mapper.compute_pair_deviation(
                                    node_id, other_id, hist[-1], bl["mean_rssi"]
                                )
                                deviation_scores[(node_id, other_id)] = dev

        shadow_grid = rti_mapper.update(deviation_scores)
        raw_zones = rti_mapper.get_obstruction_zones(threshold=0.5)

        obstruction_zones = [
            ObstructionZone(
                zone_id=z["zone_id"],
                x_m=z["x_m"], y_m=z["y_m"],
                width_m=z["width_m"], height_m=z["height_m"],
                confidence=z["confidence"],
                timestamp=time.time(),
            )
            for z in raw_zones
        ]

        # ── Human detection ───────────────────────────────────────────────
        human_markers = []
        for node_id, (nx, ny) in node_positions.items():
            result = human_detector.detect(node_id)
            if result["probability"] > 0.4 and result["activity"] != "none":
                human_markers.append(HumanMarker(
                    marker_id=f"human_{node_id}",
                    node_id=node_id,
                    x_m=nx,
                    y_m=ny,
                    probability=result["probability"],
                    activity=result["activity"],
                    timestamp=time.time(),
                ))

        # ── Push update ───────────────────────────────────────────────────
        await state_manager.update_scene(obstruction_zones, human_markers)

        # Also send fallback grid for ESP32-only mode
        if state_manager.mode.value == "fallback_only":
            await state_manager.broadcast({
                "type": "rti_grid_update",
                "grid": shadow_grid.tolist(),
                "resolution_m": RTI_GRID_RESOLUTION_M,
                "grid_w": rti_mapper.grid_w,
                "grid_h": rti_mapper.grid_h,
                "node_positions": {str(k): list(v) for k, v in node_positions.items()},
            })

    async def update_room_size_from_floorplan(self):
        """Update RTI grid dimensions from Phase 1 floor plan metadata"""
        from backend.fusion.state_manager import state_manager
        fp_meta = state_manager.metadata.get("floorplan_meta", {})
        bounds = fp_meta.get("room_bounds", {})
        if bounds:
            w = bounds.get("x_max", 10) - bounds.get("x_min", 0)
            h = bounds.get("y_max", 10) - bounds.get("y_min", 0)
            from backend.phase2.rti_mapper import rti_mapper
            rti_mapper.update_room_size(max(1, w), max(1, h))


# Lazy parser singleton
_parser_instance = None

def _get_parser():
    global _parser_instance
    if _parser_instance is None:
        from backend.phase2.csi_parser import CSIParser
        _parser_instance = CSIParser(window_size=5)
    return _parser_instance


# Global pipeline instance
csi_pipeline = CSIPipeline()

# Import here to avoid circular issues
from backend.config import RTI_GRID_RESOLUTION_M
