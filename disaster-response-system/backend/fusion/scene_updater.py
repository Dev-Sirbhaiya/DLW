"""Apply ESP32 detections to scene state, mapped into 3D model coordinate frame"""
import asyncio
import json
import time
import logging
import numpy as np
from pathlib import Path
from backend.fusion.state_manager import state_manager, ObstructionZone, HumanMarker
from backend.fusion.coordinate_aligner import coordinate_aligner

logger = logging.getLogger(__name__)


# ─── Semantic colour map ──────────────────────────────────────────────────────
# Colour assigned to changed PLY points based on what the zone contained at baseline
_COLOUR_BLOCKED_PASSAGE = np.array([1.0, 0.50, 0.0])   # Orange  — door/window now blocked
_COLOUR_OBSTRUCTION     = np.array([1.0, 0.15, 0.15])  # Red     — open floor now blocked
_COLOUR_STRUCTURAL      = np.array([1.0, 0.90, 0.0])   # Yellow  — wall/structural change


def _load_semantics(session_dir: str) -> list[dict]:
    """Load semantics.json produced by Phase 1 SAM+YOLO segmentation."""
    path = Path(session_dir) / "semantics.json"
    if path.exists():
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _zone_semantic_colour(zone: ObstructionZone, semantics: list[dict]) -> np.ndarray:
    """
    Determine point colour for this zone based on its Phase 1 semantic labels.
    A zone that was a passable area (door/window) → orange.
    A zone that was a wall → yellow.
    Everything else → red.
    """
    for frame_result in semantics:
        for det in frame_result.get("detections", []):
            if det.get("is_passable"):
                bx1, by1, bx2, by2 = det.get("bbox", [0, 0, 0, 0])
                # Very rough spatial check — bbox coords are in image pixels,
                # but we use them as a presence heuristic for now.
                if bx1 is not None:
                    return _COLOUR_BLOCKED_PASSAGE
            label = det.get("label", "").lower()
            if "wall" in label or "door" in label or "window" in label:
                return _COLOUR_STRUCTURAL
    return _COLOUR_OBSTRUCTION


def _invalidate_ply_sync(source_ply: str, zones: list, output_ply: str, semantics: list[dict]):
    """
    Vectorized: for each confirmed zone, recolour all 3D points in that floor column.
    Semantic-aware: passages → orange, walls → yellow, open floor → red.

    Preserves baseline.ply untouched — writes to current.ply (output_ply).
    """
    import open3d as o3d

    pcd = o3d.io.read_point_cloud(source_ply)
    points = np.asarray(pcd.points)           # Nx3

    if pcd.has_colors():
        colors = np.asarray(pcd.colors).copy()
    else:
        colors = np.ones((len(points), 3), dtype=np.float64) * 0.75

    # Project all points into room (x_m, y_m) using coordinate_aligner
    if coordinate_aligner.configured:
        deltas = points - coordinate_aligner.origin   # Nx3
        room_x = (deltas @ coordinate_aligner.x_axis) / coordinate_aligner.scale
        room_y = (deltas @ coordinate_aligner.y_axis) / coordinate_aligner.scale
    else:
        room_x = points[:, 0]
        room_y = points[:, 2]

    total_marked = 0
    for zone in zones:
        in_zone = (
            (room_x >= zone.x_m) & (room_x <= zone.x_m + zone.width_m) &
            (room_y >= zone.y_m) & (room_y <= zone.y_m + zone.height_m)
        )
        n = int(in_zone.sum())
        if n > 0:
            colour = _zone_semantic_colour(zone, semantics)
            colors[in_zone] = colour
            total_marked += n
            logger.info(
                f"Zone {zone.zone_id}: marked {n} points "
                f"RGB={tuple(colour.tolist())} ({_colour_label(colour)})"
            )

    pcd.colors = o3d.utility.Vector3dVector(colors)
    o3d.io.write_point_cloud(output_ply, pcd)
    logger.info(f"current.ply saved ({total_marked} points changed): {output_ply}")


def _colour_label(c: np.ndarray) -> str:
    if c[1] > 0.4:
        return "orange (passage blocked)" if c[1] < 0.7 else "yellow (structural)"
    return "red (obstruction)"


async def invalidate_confirmed_zones(confirmed_zones: list):
    """
    Called by state_manager when zones are first confirmed (appeared 3× in a row).
    Modifies current.ply to reflect real 3D geometry changes — not just overlays.
    Broadcasts ply_updated so the frontend reloads the actual changed point cloud.
    """
    if not state_manager.baseline_ply_path or not confirmed_zones:
        return

    source_ply = state_manager.current_ply_path or state_manager.baseline_ply_path
    output_ply = state_manager.baseline_ply_path.replace("baseline.ply", "current.ply")

    # Load semantic context for colour decisions
    session_dir = str(Path(state_manager.baseline_ply_path).parent)
    semantics = _load_semantics(session_dir)

    try:
        await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: _invalidate_ply_sync(source_ply, confirmed_zones, output_ply, semantics)
        )
        state_manager.current_ply_path = output_ply

        session_id = state_manager.session_id
        await state_manager.broadcast({
            "type": "ply_updated",
            "ply_url": f"/data/sessions/{session_id}/current.ply",
            "changed_zones": [z.zone_id for z in confirmed_zones],
        })
    except Exception as e:
        logger.error(f"PLY invalidation failed: {e}", exc_info=True)


async def apply_rti_update(
    obstruction_grid: np.ndarray,
    grid_resolution_m: float,
    grid_origin_x: float,
    grid_origin_y: float,
    passable_mask: np.ndarray | None = None,
):
    """
    Convert RTI shadow grid → ObstructionZones and push to state_manager.

    Args:
        obstruction_grid: 2D numpy array of float shadow values (0-1)
        grid_resolution_m: meters per grid cell
        grid_origin_x, grid_origin_y: room coords of grid[0,0]
        passable_mask: 2D bool array — True where doors/windows are (skip obstruction)
    """
    from skimage.measure import label, regionprops

    # Threshold to binary
    binary = obstruction_grid > 0.5
    if passable_mask is not None:
        binary = binary & ~passable_mask

    # Label connected regions
    labeled = label(binary)
    zones = []
    for region in regionprops(labeled):
        if region.area < 4:  # Skip tiny noise regions
            continue
        minr, minc, maxr, maxc = region.bbox
        x_m = grid_origin_x + minc * grid_resolution_m
        y_m = grid_origin_y + minr * grid_resolution_m
        w_m = (maxc - minc) * grid_resolution_m
        h_m = (maxr - minr) * grid_resolution_m
        confidence = float(np.mean(obstruction_grid[minr:maxr, minc:maxc]))

        zone_id = f"obs_{minr}_{minc}"  # Stable ID based on grid position
        zones.append(ObstructionZone(
            zone_id=zone_id,
            x_m=x_m,
            y_m=y_m,
            width_m=w_m,
            height_m=h_m,
            confidence=confidence,
            timestamp=time.time(),
        ))

    return zones


async def apply_human_detections(
    human_detections: list[dict],
):
    """
    Convert human detection results → HumanMarkers.

    Args:
        human_detections: list of {node_id, probability, activity, bearing_deg (optional)}
    """
    markers = []
    node_positions = state_manager.get_node_positions()

    for det in human_detections:
        node_id = det["node_id"]
        if node_id not in node_positions:
            continue

        nx, ny = node_positions[node_id]
        prob = float(det.get("probability", 0))
        activity = det.get("activity", "none")

        if prob < 0.4:
            continue

        # Place marker near node; if bearing available, offset
        bearing_deg = det.get("bearing_deg")
        if bearing_deg is not None:
            import math
            rad = math.radians(bearing_deg)
            offset = 0.8  # meters from node
            x_m = nx + offset * math.cos(rad)
            y_m = ny + offset * math.sin(rad)
        else:
            x_m, y_m = nx, ny

        marker = HumanMarker(
            marker_id=f"human_{node_id}_{int(time.time()*100) % 10000}",
            node_id=node_id,
            x_m=x_m,
            y_m=y_m,
            probability=prob,
            activity=activity,
            timestamp=time.time(),
        )
        markers.append(marker)

    return markers


async def publish_scene_update(
    obstruction_grid: np.ndarray,
    grid_resolution_m: float,
    grid_origin_x: float,
    grid_origin_y: float,
    human_detections: list[dict],
    passable_mask: np.ndarray | None = None,
):
    """Full pipeline: RTI + humans → state_manager.update_scene"""
    zones = await apply_rti_update(
        obstruction_grid, grid_resolution_m,
        grid_origin_x, grid_origin_y, passable_mask
    )
    markers = await apply_human_detections(human_detections)
    await state_manager.update_scene(zones, markers)
    logger.debug(f"Scene updated: {len(zones)} obstruction zones, {len(markers)} humans")
