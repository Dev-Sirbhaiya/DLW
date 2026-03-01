"""Radio Tomographic Imaging (RTI) for obstruction detection"""
import numpy as np
import logging
from backend.config import RTI_GRID_RESOLUTION_M

logger = logging.getLogger(__name__)


class RTIMapper:
    """
    Radio Tomographic Imaging using RSSI deviation between ESP32 node pairs.

    Physical principle: objects between nodes attenuate WiFi signal.
    By combining multiple node-pair measurements, we can localize obstructions.

    The grid covers the room floor (XY plane).
    Each cell gets a "shadow value" proportional to signal attenuation.
    """

    def __init__(self, room_width_m: float = 10.0, room_height_m: float = 10.0):
        self.res = RTI_GRID_RESOLUTION_M
        self.room_w = room_width_m
        self.room_h = room_height_m
        self.grid_w = max(4, int(room_width_m / self.res))
        self.grid_h = max(4, int(room_height_m / self.res))

        self.grid = np.zeros((self.grid_h, self.grid_w), dtype=np.float32)
        self.node_positions: dict[int, tuple[float, float]] = {}
        self._weight_matrices: dict[tuple, np.ndarray] = {}
        self._rssi_history: dict[tuple, list] = {}          # node pair → list of RSSI (legacy)
        self._csi_by_node: dict[int, list] = {}             # node_id → list of amplitude arrays
        self.passable_mask: np.ndarray | None = None        # From semantic segmentation

    def update_room_size(self, width_m: float, height_m: float):
        self.room_w = width_m
        self.room_h = height_m
        self.grid_w = max(4, int(width_m / self.res))
        self.grid_h = max(4, int(height_m / self.res))
        self.grid = np.zeros((self.grid_h, self.grid_w), dtype=np.float32)
        self._weight_matrices = {}

    def set_node_position(self, node_id: int, x_m: float, y_m: float):
        self.node_positions[node_id] = (x_m, y_m)
        # Invalidate cached weights for this node
        self._weight_matrices = {
            k: v for k, v in self._weight_matrices.items()
            if node_id not in k
        }
        logger.info(f"Node {node_id} positioned at ({x_m:.1f}, {y_m:.1f}) m")

    def set_passable_mask(self, mask: np.ndarray):
        """Set passable zones (doors/windows) that should not be flagged as obstructions"""
        self.passable_mask = mask

    def _compute_weight_matrix(self, node_a: int, node_b: int) -> np.ndarray:
        """
        Elliptical weight matrix for node pair A-B.
        Grid cells near the line-of-sight have high weight.
        Defined by: d_pa + d_pb < d_ab + lambda (ellipse interior)
        """
        pair = (min(node_a, node_b), max(node_a, node_b))
        if pair in self._weight_matrices:
            return self._weight_matrices[pair]

        ax, ay = self.node_positions[node_a]
        bx, by = self.node_positions[node_b]
        dist_ab = max(0.01, np.sqrt((bx - ax) ** 2 + (by - ay) ** 2))
        lam = max(0.1, 0.1 * dist_ab)  # Ellipse width parameter

        W = np.zeros((self.grid_h, self.grid_w), dtype=np.float32)
        for gy in range(self.grid_h):
            py = gy * self.res
            for gx in range(self.grid_w):
                px = gx * self.res
                d_a = np.sqrt((px - ax) ** 2 + (py - ay) ** 2)
                d_b = np.sqrt((px - bx) ** 2 + (py - by) ** 2)
                if d_a + d_b < dist_ab + lam:
                    W[gy, gx] = 1.0 / max(0.01, d_a + d_b - dist_ab + 0.01)

        # Normalize
        w_sum = W.sum()
        if w_sum > 0:
            W /= w_sum

        self._weight_matrices[pair] = W
        return W

    def update(self, deviation_scores: dict[tuple, float]) -> np.ndarray:
        """
        Update shadow grid from per-node-pair deviation scores.

        Args:
            deviation_scores: {(node_a, node_b): normalized_deviation (0-1)}

        Returns:
            Updated shadow grid (0-1 values, higher = more obstructed)
        """
        if len(self.node_positions) < 2:
            return self.grid

        # Temporal smoothing: decay existing grid
        self.grid *= 0.7

        node_pairs = [
            (i, j)
            for i in self.node_positions
            for j in self.node_positions
            if i < j
        ]

        for pair in node_pairs:
            node_a, node_b = pair
            dev = deviation_scores.get(pair, deviation_scores.get((node_b, node_a), 0.0))

            if dev < 0.1:
                continue

            W = self._compute_weight_matrix(node_a, node_b)
            self.grid += W * dev

        # Normalize to 0-1
        g_max = self.grid.max()
        if g_max > 0:
            self.grid = np.clip(self.grid / g_max, 0, 1)

        return self.grid.copy()

    def get_obstruction_zones(self, threshold: float = 0.5) -> list[dict]:
        """
        Extract binary obstruction zones from the shadow grid.
        Excludes passable zones (doors/windows) from semantic segmentation.
        """
        binary = self.grid > threshold

        # Remove passable zones
        if self.passable_mask is not None:
            pm = self.passable_mask
            if pm.shape != binary.shape:
                from scipy.ndimage import zoom
                scale_h = binary.shape[0] / pm.shape[0]
                scale_w = binary.shape[1] / pm.shape[1]
                pm = zoom(pm.astype(float), (scale_h, scale_w)) > 0.5
            binary = binary & ~pm

        try:
            from skimage.measure import label, regionprops
            labeled = label(binary)
        except ImportError:
            # Fallback: whole grid as one zone if threshold exceeded
            if binary.any():
                return [self._grid_to_zone_dict(0, 0, self.grid_h - 1, self.grid_w - 1, float(self.grid.mean()))]
            return []

        zones = []
        for region in regionprops(labeled):
            if region.area < 4:
                continue
            minr, minc, maxr, maxc = region.bbox
            confidence = float(np.mean(self.grid[minr:maxr, minc:maxc]))
            zones.append(self._grid_to_zone_dict(minr, minc, maxr, maxc, confidence))

        return zones

    def _grid_to_zone_dict(self, minr, minc, maxr, maxc, confidence) -> dict:
        return {
            "zone_id": f"obs_{minr}_{minc}",
            "x_m": float(minc * self.res),
            "y_m": float(minr * self.res),
            "width_m": float((maxc - minc) * self.res),
            "height_m": float((maxr - minr) * self.res),
            "confidence": confidence,
        }

    def ingest_csi(self, node_id: int, amplitudes: list):
        """Store the latest CSI amplitude array for a node (per-subcarrier, 52+ values)."""
        hist = self._csi_by_node.setdefault(node_id, [])
        hist.append(np.array(amplitudes, dtype=np.float32))
        if len(hist) > 200:
            hist.pop(0)

    def get_latest_csi(self, node_id: int) -> np.ndarray | None:
        """Return the most recent CSI amplitude array for a node, or None."""
        hist = self._csi_by_node.get(node_id)
        return hist[-1] if hist else None

    def ingest_rssi_pair(self, node_a: int, node_b: int, rssi: float):
        """Track RSSI history for a node pair (for deviation computation)"""
        pair = (min(node_a, node_b), max(node_a, node_b))
        if pair not in self._rssi_history:
            self._rssi_history[pair] = []
        hist = self._rssi_history[pair]
        hist.append(rssi)
        if len(hist) > 200:
            hist.pop(0)

    def compute_pair_deviation(self, node_a: int, node_b: int, current_rssi: float,
                                baseline_rssi: float | None = None) -> float:
        """Compute normalized RSSI deviation for a node pair (0-1)"""
        pair = (min(node_a, node_b), max(node_a, node_b))
        hist = self._rssi_history.get(pair, [])

        if baseline_rssi is None and len(hist) > 50:
            baseline_rssi = float(np.mean(hist[:50]))

        if baseline_rssi is None:
            return 0.0

        dev = abs(current_rssi - baseline_rssi)
        return float(np.clip(dev / 20.0, 0, 1))  # 20dB range normalizer


# Global instance
rti_mapper = RTIMapper()
