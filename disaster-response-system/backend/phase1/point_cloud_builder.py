"""Fuse depth-unprojected point clouds into annotated PLY file"""
import numpy as np
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def build_fused_pointcloud(
    depth_clouds: list[np.ndarray],      # list of Nx6 arrays [x,y,z,r,g,b]
    colmap_points: np.ndarray | None,    # Mx3 sparse COLMAP points
    output_path: str,
    voxel_size: float = 0.02,           # meters for voxel downsampling
    nb_neighbors: int = 20,
    std_ratio: float = 2.0,
) -> tuple[any, np.ndarray, float]:     # Returns (pcd, floor_normal, floor_d)
    """
    Merge depth point clouds, downsample, remove outliers, detect floor plane.
    Returns (open3d.PointCloud, floor_normal np.ndarray, floor_d float)
    """
    import open3d as o3d

    if not depth_clouds and colmap_points is None:
        raise ValueError("No point cloud data to build from")

    # Merge all depth clouds
    if depth_clouds:
        all_points = np.concatenate(depth_clouds, axis=0)
    else:
        all_points = np.zeros((0, 6))

    # Add COLMAP sparse points (white color) if available
    if colmap_points is not None and len(colmap_points) > 0:
        colmap_rgb = np.ones((len(colmap_points), 3)) * 0.8
        colmap_data = np.concatenate([colmap_points, colmap_rgb], axis=1)
        all_points = np.concatenate([all_points, colmap_data], axis=0)

    logger.info(f"Total raw points: {len(all_points)}")

    pcd = _build_o3d_pcd(all_points)

    # Voxel downsampling
    logger.info(f"Voxel downsampling at {voxel_size}m...")
    pcd = pcd.voxel_down_sample(voxel_size=voxel_size)
    logger.info(f"After downsampling: {len(pcd.points)} points")

    # Statistical outlier removal
    pcd, _ = pcd.remove_statistical_outlier(
        nb_neighbors=nb_neighbors, std_ratio=std_ratio
    )
    logger.info(f"After outlier removal: {len(pcd.points)} points")

    # Floor plane detection
    floor_normal, floor_d = _detect_floor_plane(pcd)

    # Save PLY
    import open3d as o3d
    o3d.io.write_point_cloud(output_path, pcd)
    logger.info(f"Saved PLY: {output_path} ({len(pcd.points)} points)")

    return pcd, floor_normal, floor_d


def _build_o3d_pcd(points_rgb: np.ndarray):
    import open3d as o3d
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(points_rgb[:, :3])
    if points_rgb.shape[1] >= 6:
        colors = np.clip(points_rgb[:, 3:6], 0, 1)
        pcd.colors = o3d.utility.Vector3dVector(colors)
    return pcd


def _detect_floor_plane(pcd) -> tuple[np.ndarray, float]:
    """RANSAC plane detection — assumes largest horizontal plane is floor"""
    try:
        plane_model, inliers = pcd.segment_plane(
            distance_threshold=0.03,
            ransac_n=3,
            num_iterations=2000,
        )
        a, b, c, d = plane_model
        normal = np.array([a, b, c])
        # Normalize
        normal = normal / np.linalg.norm(normal)
        # Ensure normal points upward
        if normal[1] < 0:
            normal = -normal
            d = -d
        logger.info(f"Floor plane: normal={normal}, d={d:.3f}")
        return normal, float(d)
    except Exception as e:
        logger.warning(f"Floor plane detection failed: {e}. Using default.")
        return np.array([0.0, 1.0, 0.0]), 0.0


def compute_pcd_centroid(pcd) -> np.ndarray:
    """Compute centroid of point cloud"""
    points = np.asarray(pcd.points)
    if len(points) == 0:
        return np.zeros(3)
    return points.mean(axis=0)


def estimate_scale_from_colmap(
    colmap_points: np.ndarray,
    depth_cloud: np.ndarray,
) -> float:
    """
    Estimate scale factor (depth_units → meters) by comparing COLMAP sparse
    point distances vs depth point distances. Returns scale_factor such that
    depth_cloud * scale_factor ≈ real-world meters.
    """
    if colmap_points is None or len(colmap_points) < 2 or len(depth_cloud) < 2:
        return 1.0

    # Sample random pairs and compare median pairwise distances
    np.random.seed(42)
    n = min(100, len(colmap_points), len(depth_cloud))
    idx_c = np.random.choice(len(colmap_points), (n, 2), replace=False)
    idx_d = np.random.choice(len(depth_cloud), (n, 2), replace=False)

    dists_c = np.linalg.norm(
        colmap_points[idx_c[:, 0]] - colmap_points[idx_c[:, 1]], axis=1
    )
    dists_d = np.linalg.norm(
        depth_cloud[idx_d[:, 0], :3] - depth_cloud[idx_d[:, 1], :3], axis=1
    )

    median_c = np.median(dists_c[dists_c > 0.01])
    median_d = np.median(dists_d[dists_d > 0.01])

    if median_d < 1e-6:
        return 1.0

    scale = median_c / median_d
    logger.info(f"Estimated scale: {scale:.4f} (COLMAP dist: {median_c:.3f}, depth dist: {median_d:.3f})")
    return float(scale)
