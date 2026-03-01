"""
Fallback mode: ESP32-only spatial mapping without video baseline.
Generates a 2D spatial map from WiFi CSI/RTI data alone.
Lower accuracy than Phase 1+2 combined.
"""
import numpy as np
import logging
import json
import time

logger = logging.getLogger(__name__)


def generate_fallback_spatial_map(
    rti_grid: np.ndarray,
    grid_resolution_m: float,
    grid_w: int,
    grid_h: int,
    node_positions: dict[int, tuple[float, float]],
    human_markers: list[dict],
) -> dict:
    """
    Convert RTI shadow grid → JSON spatial map for fallback display.

    Returns dict with:
    - grid: 2D array (0=open, 0.5=suspected obstruction, 1=confirmed obstruction)
    - human_positions: list of {node_id, x_m, y_m, activity, probability}
    - node_positions: dict of {node_id: [x_m, y_m]}
    - room_bounds: estimated from node positions
    - accuracy_warning: always present in fallback mode
    """
    # Estimate room bounds from node positions (with 1m margin)
    if node_positions:
        xs = [p[0] for p in node_positions.values()]
        ys = [p[1] for p in node_positions.values()]
        room_x_min = min(xs) - 1.0
        room_x_max = max(xs) + 1.0
        room_y_min = min(ys) - 1.0
        room_y_max = max(ys) + 1.0
    else:
        room_x_min, room_x_max = 0, 5.0
        room_y_min, room_y_max = 0, 5.0

    # Quantize grid to 3 levels: 0=open, 1=obstruction suspect, 2=human
    display_grid = np.zeros_like(rti_grid, dtype=np.uint8)
    display_grid[rti_grid > 0.3] = 1   # Suspected obstruction
    display_grid[rti_grid > 0.6] = 2   # Likely obstruction

    # Mark human positions on grid
    for human in human_markers:
        x_m = human.get("x_m", 0)
        y_m = human.get("y_m", 0)
        gx = int((x_m - room_x_min) / grid_resolution_m)
        gy = int((y_m - room_y_min) / grid_resolution_m)
        if 0 <= gx < grid_w and 0 <= gy < grid_h:
            display_grid[gy, gx] = 3  # Human detected

    return {
        "mode": "fallback_esp32_only",
        "accuracy_warning": (
            "FALLBACK MODE: No video baseline available. "
            "Spatial accuracy is meter-level only. "
            "3D reconstruction not available in this mode."
        ),
        "grid": display_grid.tolist(),
        "grid_w": grid_w,
        "grid_h": grid_h,
        "resolution_m": grid_resolution_m,
        "room_bounds": {
            "x_min": room_x_min, "x_max": room_x_max,
            "y_min": room_y_min, "y_max": room_y_max,
        },
        "node_positions": {
            str(nid): {"x_m": p[0], "y_m": p[1]}
            for nid, p in node_positions.items()
        },
        "human_markers": human_markers,
        "timestamp": time.time(),
        "legend": {
            "0": "open space",
            "1": "suspected obstruction",
            "2": "likely obstruction",
            "3": "human detected",
        }
    }


def create_default_grid(
    room_width_m: float = 5.0,
    room_height_m: float = 5.0,
    resolution_m: float = 0.25,
) -> tuple[np.ndarray, int, int]:
    """Create empty RTI grid for fallback mode"""
    grid_w = max(4, int(room_width_m / resolution_m))
    grid_h = max(4, int(room_height_m / resolution_m))
    return np.zeros((grid_h, grid_w), dtype=np.float32), grid_w, grid_h
