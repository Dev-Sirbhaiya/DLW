"""COLMAP Structure-from-Motion pipeline wrapper"""
import subprocess
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class ColmapRunner:
    def __init__(self, colmap_bin: str | None = None):
        from backend.config import COLMAP_BIN
        self.colmap_bin = colmap_bin or COLMAP_BIN
        self._check_colmap()

    def _check_colmap(self):
        import shutil
        if not Path(self.colmap_bin).exists():
            found = shutil.which("colmap")
            if found:
                self.colmap_bin = found
                logger.info(f"Found COLMAP in PATH: {found}")
            else:
                logger.warning(f"COLMAP not found at {self.colmap_bin}. SfM will be skipped.")
                self.colmap_bin = None

    def is_available(self) -> bool:
        return self.colmap_bin is not None

    def run_full_pipeline(self, image_dir: str, output_dir: str) -> dict | None:
        """
        Run COLMAP SfM pipeline.
        Returns camera intrinsics dict or None if COLMAP unavailable.
        """
        if not self.is_available():
            logger.warning("COLMAP not available — skipping SfM")
            return None

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        db_path = str(output_path / "database.db")
        sparse_dir = str(output_path / "sparse")
        os.makedirs(sparse_dir, exist_ok=True)

        from backend.config import USE_GPU
        use_gpu_str = "1" if USE_GPU else "0"

        try:
            # 1. Feature extraction
            logger.info("COLMAP: Extracting features...")
            self._run([
                self.colmap_bin, "feature_extractor",
                "--database_path", db_path,
                "--image_path", image_dir,
                "--ImageReader.camera_model", "SIMPLE_RADIAL",
                "--ImageReader.single_camera", "1",
                "--SiftExtraction.use_gpu", use_gpu_str,
                "--SiftExtraction.max_image_size", "1600",
                "--SiftExtraction.max_num_features", "4096",
            ])

            # 2. Feature matching
            logger.info("COLMAP: Matching features...")
            self._run([
                self.colmap_bin, "exhaustive_matcher",
                "--database_path", db_path,
                "--SiftMatching.use_gpu", use_gpu_str,
            ])

            # 3. Sparse reconstruction
            logger.info("COLMAP: Sparse reconstruction...")
            self._run([
                self.colmap_bin, "mapper",
                "--database_path", db_path,
                "--image_path", image_dir,
                "--output_path", sparse_dir,
                "--Mapper.min_num_matches", "15",
            ])

            # 4. Convert to TXT format
            model_dir = str(Path(sparse_dir) / "0")
            txt_dir = str(output_path / "sparse_txt")
            os.makedirs(txt_dir, exist_ok=True)

            self._run([
                self.colmap_bin, "model_converter",
                "--input_path", model_dir,
                "--output_path", txt_dir,
                "--output_type", "TXT",
            ])

            cameras = self._parse_cameras(txt_dir)
            logger.info(f"COLMAP: Done. Found {len(cameras)} cameras")
            return cameras

        except subprocess.CalledProcessError as e:
            logger.error(f"COLMAP failed: {e}")
            return None

    def _run(self, cmd: list[str]):
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode != 0:
            logger.debug(f"COLMAP stderr: {result.stderr[-2000:]}")
            raise subprocess.CalledProcessError(result.returncode, cmd)

    def _parse_cameras(self, txt_dir: str) -> dict:
        """Parse cameras.txt → intrinsics dict keyed by camera_id"""
        cameras = {}
        cameras_txt = Path(txt_dir) / "cameras.txt"
        if not cameras_txt.exists():
            return cameras

        with open(cameras_txt) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                cam_id = int(parts[0])
                model = parts[1]
                w, h = int(parts[2]), int(parts[3])
                params = [float(x) for x in parts[4:]]

                if model in ("SIMPLE_RADIAL", "SIMPLE_PINHOLE"):
                    f_val = params[0]
                    cx, cy = params[1], params[2]
                    cameras[cam_id] = {
                        "fx": f_val, "fy": f_val,
                        "cx": cx, "cy": cy,
                        "w": w, "h": h
                    }
                elif model in ("PINHOLE", "RADIAL"):
                    cameras[cam_id] = {
                        "fx": params[0], "fy": params[1],
                        "cx": params[2], "cy": params[3],
                        "w": w, "h": h
                    }

        return cameras

    def read_points3d(self, txt_dir: str) -> "np.ndarray | None":
        """Read sparse 3D points as Nx3 array"""
        import numpy as np
        points_txt = Path(txt_dir) / "points3D.txt"
        if not points_txt.exists():
            return None

        points = []
        with open(points_txt) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                points.append([x, y, z])

        return np.array(points) if points else None
