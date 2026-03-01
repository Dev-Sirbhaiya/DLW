"""Generate 2D floor plan JSON from 3D point cloud by projecting onto floor plane"""
import numpy as np
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def generate_floorplan(
    pcd,                           # open3d PointCloud
    floor_normal: np.ndarray,
    floor_d: float,
    semantics_results: list[dict],
    output_path: str,
    resolution_m: float = 0.05,    # Meters per grid cell
) -> dict:
    """
    Project 3D point cloud onto the floor plane and generate a 2D occupancy grid.

    Returns metadata dict with grid info.
    Saves floorplan.json with:
    - grid: 2D array (0=free, 1=wall/occupied, 2=passable zone)
    - resolution_m, origin_x_m, origin_y_m
    - passable_zones: list of {label, x_m, y_m, w_m, h_m}
    - room_bounds: {x_min, x_max, y_min, y_max} in meters
    """
    points = np.asarray(pcd.points)
    colors = np.asarray(pcd.colors) if pcd.has_colors() else None

    if len(points) == 0:
        logger.warning("Empty point cloud — generating default floor plan")
        _save_default_floorplan(output_path)
        return {}

    # Project all points onto the floor plane's 2D coordinate system
    # Build floor plane basis vectors
    z_up = floor_normal / np.linalg.norm(floor_normal)
    arbitrary = np.array([1.0, 0.0, 0.0])
    if abs(np.dot(arbitrary, z_up)) > 0.9:
        arbitrary = np.array([0.0, 0.0, 1.0])
    x_axis = np.cross(z_up, arbitrary)
    x_axis /= np.linalg.norm(x_axis)
    y_axis = np.cross(z_up, x_axis)
    y_axis /= np.linalg.norm(y_axis)

    # Project points onto floor plane
    proj_x = np.dot(points, x_axis)
    proj_y = np.dot(points, y_axis)
    proj_z = np.dot(points, z_up)  # Height above floor

    # Only include points above floor (floor at ~0) and below ceiling (~3m)
    floor_level = -floor_d
    height_above = proj_z - floor_level
    wall_mask = (height_above > 0.1) & (height_above < 2.8)

    proj_x_walls = proj_x[wall_mask]
    proj_y_walls = proj_y[wall_mask]

    if len(proj_x_walls) == 0:
        logger.warning("No wall points found after height filtering")
        proj_x_walls = proj_x
        proj_y_walls = proj_y

    # Compute bounds with small margin
    margin = 0.3  # meters
    x_min = proj_x_walls.min() - margin
    x_max = proj_x_walls.max() + margin
    y_min = proj_y_walls.min() - margin
    y_max = proj_y_walls.max() + margin

    grid_w = max(10, int((x_max - x_min) / resolution_m))
    grid_h = max(10, int((y_max - y_min) / resolution_m))

    # Cap grid size to avoid memory issues
    MAX_GRID = 400
    if grid_w > MAX_GRID or grid_h > MAX_GRID:
        scale = MAX_GRID / max(grid_w, grid_h)
        resolution_m = resolution_m / scale
        grid_w = min(MAX_GRID, int((x_max - x_min) / resolution_m))
        grid_h = min(MAX_GRID, int((y_max - y_min) / resolution_m))

    # Build occupancy grid from wall points
    grid = np.zeros((grid_h, grid_w), dtype=np.uint8)

    gx = np.clip(((proj_x_walls - x_min) / resolution_m).astype(int), 0, grid_w - 1)
    gy = np.clip(((proj_y_walls - y_min) / resolution_m).astype(int), 0, grid_h - 1)
    grid[gy, gx] = 1

    # Dilate slightly to close gaps
    from scipy.ndimage import binary_dilation
    grid_bool = binary_dilation(grid.astype(bool), iterations=1)
    grid = grid_bool.astype(np.uint8)

    # Mark passable zones from semantic results (value=2)
    passable_zones = _extract_passable_zones(semantics_results, x_min, y_min, x_max, y_max)
    for zone in passable_zones:
        zx0 = max(0, int((zone["x_m"] - x_min) / resolution_m))
        zy0 = max(0, int((zone["y_m"] - y_min) / resolution_m))
        zx1 = min(grid_w, int((zone["x_m"] + zone["w_m"] - x_min) / resolution_m))
        zy1 = min(grid_h, int((zone["y_m"] + zone["h_m"] - y_min) / resolution_m))
        grid[zy0:zy1, zx0:zx1] = 2

    floorplan_data = {
        "grid": grid.tolist(),
        "resolution_m": resolution_m,
        "origin_x_m": float(x_min),
        "origin_y_m": float(y_min),
        "grid_w": grid_w,
        "grid_h": grid_h,
        "room_bounds": {
            "x_min": float(x_min), "x_max": float(x_max),
            "y_min": float(y_min), "y_max": float(y_max),
        },
        "passable_zones": passable_zones,
    }

    with open(output_path, "w") as f:
        json.dump(floorplan_data, f)

    logger.info(f"Floor plan saved: {grid_w}×{grid_h} grid at {resolution_m:.3f}m/cell")
    return floorplan_data


def _extract_passable_zones(semantics_results: list[dict], x_min, y_min, x_max, y_max) -> list[dict]:
    """Extract passable zones from semantic results as room-coordinate rectangles"""
    zones = []
    room_w = x_max - x_min
    room_h = y_max - y_min

    for frame_result in semantics_results:
        img_w = img_h = None
        for det in frame_result.get("detections", []):
            if not det.get("is_passable"):
                continue
            x1, y1, x2, y2 = det["bbox"]
            # Normalize to image
            # Without knowing image size, estimate from bbox values
            if img_w is None:
                img_w = max(x2, 1280)
                img_h = max(y2, 720)

            # Map image coordinates to room coordinates (approximate)
            rx = x_min + (x1 / img_w) * room_w
            ry = y_min + (y1 / img_h) * room_h
            rw = ((x2 - x1) / img_w) * room_w
            rh = ((y2 - y1) / img_h) * room_h

            zones.append({
                "label": det.get("semantic_label", "door"),
                "x_m": round(float(rx), 2),
                "y_m": round(float(ry), 2),
                "w_m": round(float(rw), 2),
                "h_m": round(float(rh), 2),
            })

    # Deduplicate similar zones
    unique = []
    for z in zones:
        if not any(
            abs(z["x_m"] - u["x_m"]) < 0.5 and abs(z["y_m"] - u["y_m"]) < 0.5
            for u in unique
        ):
            unique.append(z)

    return unique


def _save_default_floorplan(output_path: str):
    """Save a minimal default floor plan when no point cloud is available"""
    default = {
        "grid": [[0] * 20 for _ in range(20)],
        "resolution_m": 0.25,
        "origin_x_m": 0.0, "origin_y_m": 0.0,
        "grid_w": 20, "grid_h": 20,
        "room_bounds": {"x_min": 0, "x_max": 5, "y_min": 0, "y_max": 5},
        "passable_zones": [],
    }
    with open(output_path, "w") as f:
        json.dump(default, f)
