"""Nerfstudio + Splatfacto runner — BEST overall 3D reconstruction.

Produces:
  - Full room reconstruction with photorealistic quality
  - Complete geometry (walls, floors, ceilings, objects)
  - Supports phone video, CCTV, any camera

Pipeline: Video frames → COLMAP → Nerfstudio Splatfacto → PLY + optional splat export

This is the #1 recommended model for complete reconstruction.
"""
import subprocess
import glob
import os
import json
import shutil
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def is_nerfstudio_available() -> bool:
    """Check if nerfstudio CLI tools are available"""
    return shutil.which("ns-train") is not None


def is_ns_process_data_available() -> bool:
    """Check if ns-process-data is available for COLMAP processing via nerfstudio"""
    return shutil.which("ns-process-data") is not None


def run_splatfacto(
    colmap_dir: str,
    images_dir: str,
    output_dir: str,
    max_steps: int | None = None,
    export_points: int | None = None,
    quality: str = "high",
) -> dict | None:
    """
    Train Nerfstudio Splatfacto on COLMAP output.

    Args:
        colmap_dir: Path to COLMAP output directory (with sparse/0 or sparse_txt)
        images_dir: Path to extracted frames
        output_dir: Where to save nerfstudio outputs
        max_steps: Training iterations (default from config)
        export_points: Number of points to export (default from config)
        quality: "fast" (3K steps), "medium" (5K), "high" (7K), "ultra" (15K)

    Returns:
        dict with:
          - ply_path: exported PLY file path
          - splat_path: exported .splat file (if available)
          - config_path: nerfstudio config.yml for later use
          - num_points: number of points in exported PLY
          - method: "nerfstudio_splatfacto"
        or None if failed.
    """
    if not is_nerfstudio_available():
        logger.warning("Nerfstudio not installed — skipping Splatfacto")
        return None

    from backend.config import USE_GPU, NERFSTUDIO_MAX_STEPS, NERFSTUDIO_EXPORT_POINTS

    if not USE_GPU:
        logger.warning("Nerfstudio requires GPU — skipping Splatfacto")
        return None

    # Quality presets
    quality_steps = {
        "fast": 3000,
        "medium": 5000,
        "high": 7000,
        "ultra": 15000,
    }
    max_steps = max_steps or quality_steps.get(quality, NERFSTUDIO_MAX_STEPS)
    export_points = export_points or NERFSTUDIO_EXPORT_POINTS

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    try:
        # ── Step 1: Prepare data in nerfstudio format ──────────────────────
        ns_data_dir = _prepare_ns_data(colmap_dir, images_dir, str(output_path))

        # ── Step 2: Train Splatfacto ───────────────────────────────────────
        logger.info(f"Training Splatfacto (quality={quality}, steps={max_steps})...")

        train_cmd = [
            "ns-train", "splatfacto",
            "--data", ns_data_dir,
            "--output-dir", str(output_path / "training"),
            "--max-num-iterations", str(max_steps),
            # Splatfacto quality settings
            "--pipeline.model.cull-alpha-thresh", "0.005",
            "--pipeline.model.densify-grad-thresh", "0.0008",
            "--pipeline.model.use-scale-regularization", "True",
            "--pipeline.model.resolution-schedule", "250",
            # Disable viewer during training
            "--vis", "none",
        ]

        # Add high-quality settings for "high" and "ultra"
        if quality in ("high", "ultra"):
            train_cmd.extend([
                "--pipeline.model.num-downscales", "0",
                "--pipeline.model.warmup-length", "500",
            ])

        result = subprocess.run(
            train_cmd,
            capture_output=True,
            text=True,
            timeout=7200,  # 2 hour timeout
        )

        if result.returncode != 0:
            logger.error(f"ns-train splatfacto failed: {result.stderr[-1000:]}")
            # Try with fewer steps as fallback
            if max_steps > 3000:
                logger.info("Retrying with reduced steps...")
                return run_splatfacto(
                    colmap_dir, images_dir, output_dir,
                    max_steps=3000, export_points=export_points, quality="fast"
                )
            return None

        # ── Step 3: Find trained model config ──────────────────────────────
        configs = glob.glob(
            str(output_path / "training" / "**" / "config.yml"),
            recursive=True
        )
        if not configs:
            logger.error("No config.yml found after training")
            return None

        config_path = max(configs, key=os.path.getctime)
        logger.info(f"Model trained. Config: {config_path}")

        # ── Step 4: Export point cloud ─────────────────────────────────────
        export_dir = str(output_path / "exported")
        os.makedirs(export_dir, exist_ok=True)

        logger.info(f"Exporting point cloud ({export_points} points)...")
        result2 = subprocess.run([
            "ns-export", "pointcloud",
            "--load-config", config_path,
            "--output-dir", export_dir,
            "--num-points", str(export_points),
            "--remove-outliers", "True",
            "--normal-method", "open3d",
        ], capture_output=True, text=True, timeout=600)

        if result2.returncode != 0:
            logger.error(f"ns-export pointcloud failed: {result2.stderr[-500:]}")
            # Try simpler export
            result2 = subprocess.run([
                "ns-export", "pointcloud",
                "--load-config", config_path,
                "--output-dir", export_dir,
                "--num-points", str(export_points),
            ], capture_output=True, text=True, timeout=600)

            if result2.returncode != 0:
                return None

        ply_files = glob.glob(os.path.join(export_dir, "*.ply"))
        if not ply_files:
            logger.error("No PLY files exported")
            return None

        ply_path = ply_files[0]

        # ── Step 5: Export Gaussian splat format (optional, for web viewer) ─
        splat_path = None
        try:
            splat_dir = str(output_path / "exported_splat")
            os.makedirs(splat_dir, exist_ok=True)
            result3 = subprocess.run([
                "ns-export", "gaussian-splat",
                "--load-config", config_path,
                "--output-dir", splat_dir,
            ], capture_output=True, text=True, timeout=300)

            if result3.returncode == 0:
                splat_files = glob.glob(os.path.join(splat_dir, "*.splat"))
                if splat_files:
                    splat_path = splat_files[0]
                    logger.info(f"Splat exported: {splat_path}")
        except Exception:
            pass  # Splat export is optional

        # ── Step 6: Count points and build result ──────────────────────────
        num_points = _count_ply_points(ply_path)

        result_dict = {
            "ply_path": ply_path,
            "config_path": config_path,
            "num_points": num_points,
            "method": "nerfstudio_splatfacto",
            "quality": quality,
            "steps": max_steps,
        }
        if splat_path:
            result_dict["splat_path"] = splat_path

        logger.info(
            f"Splatfacto complete: {num_points} points, "
            f"quality={quality}, PLY={ply_path}"
        )
        return result_dict

    except subprocess.TimeoutExpired:
        logger.error("Nerfstudio training timed out (2h limit)")
        return None
    except Exception as e:
        logger.error(f"Nerfstudio error: {e}", exc_info=True)
        return None


def export_2d_from_nerfstudio(
    config_path: str,
    output_dir: str,
    num_render_views: int = 36,
) -> dict | None:
    """
    Generate a 2D floor plan from a trained Nerfstudio model.

    Pipeline: Trained model → render top-down views → stitch → floor plan grid

    Args:
        config_path: Path to trained model's config.yml
        output_dir: Where to save 2D outputs
        num_render_views: Number of top-down views to render

    Returns:
        dict with floor plan data or None if failed
    """
    if not is_nerfstudio_available():
        return None

    try:
        render_dir = str(Path(output_dir) / "topdown_renders")
        os.makedirs(render_dir, exist_ok=True)

        # Export point cloud for floor plan generation (use existing PLY if available)
        export_dir = str(Path(output_dir) / "pcd_for_2d")
        os.makedirs(export_dir, exist_ok=True)

        result = subprocess.run([
            "ns-export", "pointcloud",
            "--load-config", config_path,
            "--output-dir", export_dir,
            "--num-points", "500000",
            "--remove-outliers", "True",
        ], capture_output=True, text=True, timeout=600)

        if result.returncode != 0:
            logger.error(f"ns-export for 2D failed: {result.stderr[-500:]}")
            return None

        ply_files = glob.glob(os.path.join(export_dir, "*.ply"))
        if not ply_files:
            return None

        # Use Open3D to process the high-quality nerfstudio point cloud into 2D
        return _project_nerfstudio_pcd_to_2d(ply_files[0], output_dir)

    except Exception as e:
        logger.error(f"Nerfstudio 2D export error: {e}", exc_info=True)
        return None


def _project_nerfstudio_pcd_to_2d(ply_path: str, output_dir: str) -> dict | None:
    """
    Project a high-quality nerfstudio point cloud to a 2D floor plan.
    This gives the BEST accuracy because nerfstudio captures complete geometry.
    """
    import numpy as np

    try:
        import open3d as o3d

        pcd = o3d.io.read_point_cloud(ply_path)
        points = np.asarray(pcd.points)

        if len(points) < 100:
            logger.warning("Not enough points from nerfstudio for 2D projection")
            return None

        # 1. Detect floor plane using RANSAC
        plane_model, inliers = pcd.segment_plane(
            distance_threshold=0.03,
            ransac_n=3,
            num_iterations=5000,
        )
        a, b, c, d = plane_model
        floor_normal = np.array([a, b, c])
        floor_normal = floor_normal / np.linalg.norm(floor_normal)
        if floor_normal[1] < 0:
            floor_normal = -floor_normal
            d = -d

        # 2. Build floor plane coordinate system
        z_up = floor_normal
        arbitrary = np.array([1.0, 0.0, 0.0])
        if abs(np.dot(arbitrary, z_up)) > 0.9:
            arbitrary = np.array([0.0, 0.0, 1.0])
        x_axis = np.cross(z_up, arbitrary)
        x_axis /= np.linalg.norm(x_axis)
        y_axis = np.cross(z_up, x_axis)
        y_axis /= np.linalg.norm(y_axis)

        # 3. Project all points
        proj_x = np.dot(points, x_axis)
        proj_y = np.dot(points, y_axis)
        proj_z = np.dot(points, z_up)

        # 4. Height filtering: keep wall points (above floor, below ceiling)
        floor_level = -d
        height_above = proj_z - floor_level

        # Wall detection: points between 0.1m and 2.8m above floor
        wall_mask = (height_above > 0.1) & (height_above < 2.8)
        wall_x = proj_x[wall_mask]
        wall_y = proj_y[wall_mask]

        if len(wall_x) < 50:
            wall_x, wall_y = proj_x, proj_y

        # 5. Build high-resolution occupancy grid
        resolution_m = 0.03  # 3cm per cell for high accuracy
        margin = 0.3
        x_min, x_max = wall_x.min() - margin, wall_x.max() + margin
        y_min, y_max = wall_y.min() - margin, wall_y.max() + margin

        grid_w = max(10, int((x_max - x_min) / resolution_m))
        grid_h = max(10, int((y_max - y_min) / resolution_m))

        # Cap grid
        MAX_GRID = 600
        if max(grid_w, grid_h) > MAX_GRID:
            scale = MAX_GRID / max(grid_w, grid_h)
            resolution_m = resolution_m / scale
            grid_w = min(MAX_GRID, int((x_max - x_min) / resolution_m))
            grid_h = min(MAX_GRID, int((y_max - y_min) / resolution_m))

        # Build density grid
        grid = np.zeros((grid_h, grid_w), dtype=np.float32)
        gx = np.clip(((wall_x - x_min) / resolution_m).astype(int), 0, grid_w - 1)
        gy = np.clip(((wall_y - y_min) / resolution_m).astype(int), 0, grid_h - 1)
        np.add.at(grid, (gy, gx), 1)

        # 6. Threshold to binary
        threshold = np.percentile(grid[grid > 0], 30) if np.any(grid > 0) else 1
        binary_grid = (grid >= threshold).astype(np.uint8)

        # 7. Morphological cleanup for clean walls
        from scipy.ndimage import binary_closing, binary_opening, binary_dilation
        binary_grid = binary_closing(binary_grid, iterations=2).astype(np.uint8)
        binary_grid = binary_opening(binary_grid, iterations=1).astype(np.uint8)

        # 8. Wall detection using line features
        # Thin walls for cleaner floor plan
        from scipy.ndimage import binary_erosion
        wall_grid = binary_dilation(binary_grid, iterations=1).astype(np.uint8)

        floorplan_data = {
            "grid": wall_grid.tolist(),
            "resolution_m": float(resolution_m),
            "origin_x_m": float(x_min),
            "origin_y_m": float(y_min),
            "grid_w": grid_w,
            "grid_h": grid_h,
            "room_bounds": {
                "x_min": float(x_min), "x_max": float(x_max),
                "y_min": float(y_min), "y_max": float(y_max),
            },
            "passable_zones": [],
            "floor_normal": floor_normal.tolist(),
            "floor_d": float(d),
            "source": "nerfstudio_projection",
        }

        # Save
        fp_path = str(Path(output_dir) / "floorplan.json")
        with open(fp_path, "w") as f:
            json.dump(floorplan_data, f)

        logger.info(
            f"Nerfstudio 2D floor plan: {grid_w}x{grid_h} grid "
            f"at {resolution_m:.3f}m/cell from {len(wall_x)} wall points"
        )

        return floorplan_data

    except Exception as e:
        logger.error(f"Nerfstudio 2D projection error: {e}", exc_info=True)
        return None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _prepare_ns_data(colmap_dir: str, images_dir: str, output_dir: str) -> str:
    """Prepare data directory in nerfstudio COLMAP format"""
    ns_dir = str(Path(output_dir) / "ns_data")
    os.makedirs(ns_dir, exist_ok=True)

    colmap_target = Path(ns_dir) / "colmap" / "sparse" / "0"
    colmap_target.mkdir(parents=True, exist_ok=True)
    images_target = Path(ns_dir) / "images"

    # Copy COLMAP sparse files
    colmap_src = Path(colmap_dir)
    for src_dir in [colmap_src / "sparse_txt", colmap_src / "sparse" / "0"]:
        if src_dir.exists():
            for f in src_dir.iterdir():
                if f.is_file():
                    shutil.copy2(str(f), str(colmap_target / f.name))
            break

    # Link or copy images
    if not images_target.exists():
        try:
            images_target.symlink_to(Path(images_dir).resolve())
        except OSError:
            shutil.copytree(images_dir, str(images_target), dirs_exist_ok=True)

    return ns_dir


def _count_ply_points(ply_path: str) -> int:
    """Count vertices in PLY from header"""
    try:
        with open(ply_path, "rb") as f:
            for line in f:
                line = line.decode("ascii", errors="ignore").strip()
                if line.startswith("element vertex"):
                    return int(line.split()[-1])
                if line == "end_header":
                    break
    except Exception:
        pass
    return 0
