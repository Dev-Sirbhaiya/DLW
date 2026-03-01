"""Map ESP32 room-space coordinates → PLY 3D model coordinate frame"""
import numpy as np
import logging

logger = logging.getLogger(__name__)


class CoordinateAligner:
    """
    Aligns ESP32 2D room coordinates (meters) with the 3D PLY coordinate frame.

    The user places ESP32 nodes on the 2D floor plan, giving (x_m, y_m) in meters.
    Phase 1 RANSAC gives us the floor plane equation: a*X + b*Y + c*Z + d = 0.

    We build an orthonormal frame on the floor plane:
      - origin: centroid of PLY point cloud projected to floor
      - x_axis: horizontal direction in floor plane
      - y_axis: another horizontal direction in floor plane
      - z_axis: floor normal (pointing up)

    Then: ply_3d = origin + x_m * x_axis + y_m * y_axis
    """

    def __init__(self):
        self.origin = np.array([0.0, 0.0, 0.0])
        self.x_axis = np.array([1.0, 0.0, 0.0])
        self.y_axis = np.array([0.0, 0.0, 1.0])
        self.z_axis = np.array([0.0, 1.0, 0.0])
        self.scale = 1.0   # meters → PLY units (usually 1.0 for metric PLYs)
        self.configured = False

    def configure_from_metadata(self, metadata: dict):
        """Configure alignment from Phase 1 metadata"""
        floor_normal = np.array(metadata.get("floor_normal", [0, 1, 0]))
        floor_d = float(metadata.get("floor_d", 0))
        pcd_centroid = np.array(metadata.get("pcd_centroid", [0, 0, 0]))

        # Project centroid to floor plane to get origin
        dist = np.dot(floor_normal, pcd_centroid) + floor_d
        self.origin = pcd_centroid - dist * floor_normal

        # Build floor plane orthonormal basis
        self.z_axis = floor_normal / np.linalg.norm(floor_normal)

        # Pick an arbitrary vector not parallel to floor_normal
        arbitrary = np.array([1.0, 0.0, 0.0])
        if abs(np.dot(arbitrary, self.z_axis)) > 0.9:
            arbitrary = np.array([0.0, 1.0, 0.0])

        self.x_axis = np.cross(self.z_axis, arbitrary)
        self.x_axis /= np.linalg.norm(self.x_axis)
        self.y_axis = np.cross(self.z_axis, self.x_axis)
        self.y_axis /= np.linalg.norm(self.y_axis)

        self.scale = float(metadata.get("scale_m_per_unit", 1.0))
        self.configured = True
        logger.info(f"Coordinate aligner configured. Origin: {self.origin}")

    def room_to_ply(self, x_m: float, y_m: float, z_m: float = 0.0) -> np.ndarray:
        """Convert room meters → PLY 3D coordinates"""
        if not self.configured:
            # Identity mapping fallback
            return np.array([x_m, z_m, y_m])
        return (
            self.origin
            + (x_m * self.scale) * self.x_axis
            + (y_m * self.scale) * self.y_axis
            + (z_m * self.scale) * self.z_axis
        )

    def ply_to_room(self, ply_point: np.ndarray) -> tuple[float, float]:
        """Convert PLY 3D coordinates → room (x_m, y_m)"""
        if not self.configured:
            return float(ply_point[0]), float(ply_point[2])
        delta = ply_point - self.origin
        x_m = float(np.dot(delta, self.x_axis)) / self.scale
        y_m = float(np.dot(delta, self.y_axis)) / self.scale
        return x_m, y_m


# Global instance
coordinate_aligner = CoordinateAligner()
