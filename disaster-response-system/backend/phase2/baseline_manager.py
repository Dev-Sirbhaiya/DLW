"""Manage CSI baseline calibration for each ESP32 node"""
import asyncio
import time
import numpy as np
import logging
from pathlib import Path
from backend.config import CSI_BASELINE_SECONDS

logger = logging.getLogger(__name__)


class BaselineManager:
    """
    Collects 30s of CSI data per node to establish a "clean room" baseline.
    After calibration, deviation from baseline indicates changes.
    """

    def __init__(self):
        self._collecting: dict[int, bool] = {}
        self._baseline_data: dict[int, dict] = {}
        self._collection_buffers: dict[int, list] = {}
        self._rssi_buffers: dict[int, list] = {}

    def has_baseline(self, node_id: int) -> bool:
        return node_id in self._baseline_data

    def get_baseline(self, node_id: int) -> dict | None:
        return self._baseline_data.get(node_id)

    async def start_calibration(self, node_id: int):
        """Begin collecting baseline CSI for this node"""
        logger.info(f"Starting baseline calibration for node {node_id}")
        self._collecting[node_id] = True
        self._collection_buffers[node_id] = []
        self._rssi_buffers[node_id] = []

        from backend.fusion.state_manager import state_manager
        node = state_manager.nodes.get(node_id)
        if node:
            node.status = "calibrating"
        await state_manager.broadcast({
            "type": "calibration_started",
            "node_id": node_id,
            "duration_s": CSI_BASELINE_SECONDS,
        })

        # After baseline_seconds, finalize
        asyncio.create_task(self._finalize_after(node_id, CSI_BASELINE_SECONDS))

    def ingest_for_baseline(self, node_id: int, amplitudes: np.ndarray, rssi: int):
        """Called for each CSI frame while calibrating"""
        if not self._collecting.get(node_id):
            return
        self._collection_buffers[node_id].append(amplitudes)
        self._rssi_buffers[node_id].append(rssi)

    async def _finalize_after(self, node_id: int, delay: float):
        await asyncio.sleep(delay)
        await self._finalize_calibration(node_id)

    async def _finalize_calibration(self, node_id: int):
        """Compute mean + std baseline from collected data"""
        self._collecting[node_id] = False
        frames = self._collection_buffers.pop(node_id, [])
        rssis = self._rssi_buffers.pop(node_id, [])

        if not frames:
            logger.warning(f"No data collected for node {node_id} baseline")
            return

        # Align subcarrier counts (some may differ)
        min_subs = min(len(f) for f in frames)
        aligned = np.array([f[:min_subs] for f in frames])

        mean_amp = aligned.mean(axis=0)
        std_amp = aligned.std(axis=0) + 1e-6  # avoid division by zero
        mean_rssi = float(np.mean(rssis))
        std_rssi = float(np.std(rssis)) + 0.5

        baseline = {
            "node_id": node_id,
            "num_frames": len(frames),
            "num_subcarriers": min_subs,
            "mean_amp": mean_amp.tolist(),
            "std_amp": std_amp.tolist(),
            "mean_rssi": mean_rssi,
            "std_rssi": std_rssi,
            "timestamp": time.time(),
        }

        self._baseline_data[node_id] = baseline

        # Save to disk
        from backend.fusion.state_manager import state_manager
        if state_manager.session_id:
            from backend.config import SESSIONS_DIR
            session_dir = SESSIONS_DIR / state_manager.session_id
            session_dir.mkdir(exist_ok=True)
            import json
            with open(session_dir / f"csi_baseline_{node_id}.json", "w") as f:
                json.dump(baseline, f)

        quality = "good" if len(frames) > 50 else "poor"
        node = state_manager.nodes.get(node_id)
        if node:
            node.status = "active"
            node.baseline_quality = quality

        await state_manager.broadcast({
            "type": "calibration_complete",
            "node_id": node_id,
            "baseline_quality": quality,
            "frames_collected": len(frames),
        })
        logger.info(f"Node {node_id} calibrated: {len(frames)} frames, quality={quality}")

    def compute_deviation(self, node_id: int, amplitudes: np.ndarray, rssi: int) -> dict:
        """
        Compute deviation from baseline.
        Returns {amp_deviation, rssi_deviation, is_anomalous}
        """
        baseline = self._baseline_data.get(node_id)
        if baseline is None:
            # No baseline — use simple variance as proxy
            return {
                "amp_deviation": float(np.std(amplitudes)),
                "rssi_deviation": 0.0,
                "is_anomalous": False,
                "normalized_score": 0.0,
            }

        min_subs = min(len(amplitudes), baseline["num_subcarriers"])
        amps = amplitudes[:min_subs]
        mean = np.array(baseline["mean_amp"][:min_subs])
        std = np.array(baseline["std_amp"][:min_subs])

        # Z-score deviation per subcarrier
        z_scores = np.abs(amps - mean) / std
        amp_deviation = float(z_scores.mean())

        rssi_dev = abs(rssi - baseline["mean_rssi"]) / baseline["std_rssi"]

        # Combine into normalized anomaly score 0-1
        score = float(np.clip(
            0.7 * (amp_deviation / 5.0) + 0.3 * (rssi_dev / 5.0),
            0, 1
        ))

        return {
            "amp_deviation": amp_deviation,
            "rssi_deviation": float(rssi_dev),
            "is_anomalous": score > 0.3,
            "normalized_score": score,
        }


# Global instance
baseline_manager = BaselineManager()
