"""Central configuration loaded from .env"""
import os
import torch
from pathlib import Path
from enum import Enum
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / os.getenv("DATA_DIR", "data")
MODELS_DIR = BASE_DIR / os.getenv("MODELS_DIR", "data/models")
SESSIONS_DIR = BASE_DIR / os.getenv("SESSIONS_DIR", "data/sessions")

# Ensure directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

# Server
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
ESP32_TCP_PORT = int(os.getenv("ESP32_TCP_PORT", "9000"))

# GPU detection
_use_gpu_env = os.getenv("USE_GPU", "auto").lower()
if _use_gpu_env == "auto":
    USE_GPU = torch.cuda.is_available()
elif _use_gpu_env == "true":
    USE_GPU = True
else:
    USE_GPU = False

DEVICE = "cuda" if USE_GPU else "cpu"


# ── Reconstruction model enums ────────────────────────────────────────────────

class Reconstruction3DModel(str, Enum):
    """Available 3D reconstruction models (ranked by quality)"""
    NERFSTUDIO_SPLATFACTO = "nerfstudio_splatfacto"   # Best overall: photorealistic + geometry
    GAUSSIAN_SPLATTING = "gaussian_splatting"           # State-of-art visual quality
    POINTCLOUD = "pointcloud"                           # Fast: COLMAP + Depth Anything → PLY


class Reconstruction2DModel(str, Enum):
    """Available 2D floor plan reconstruction models (ranked by quality)"""
    NERFSTUDIO_PROJECTION = "nerfstudio_projection"    # Best: 3D → project → perfect 2D
    NEURAL_FLOORPLAN = "neural_floorplan"              # Neural wall/door/room detection
    OPEN3D_RANSAC = "open3d_ransac"                    # Engineering standard: depth → RANSAC


class BuildMode(str, Enum):
    """What to build"""
    ONLY_3D = "3d_only"
    ONLY_2D = "2d_only"
    BOTH = "both"


# Default models (can be overridden per request)
DEFAULT_3D_MODEL = Reconstruction3DModel(
    os.getenv("DEFAULT_3D_MODEL", "nerfstudio_splatfacto")
)
DEFAULT_2D_MODEL = Reconstruction2DModel(
    os.getenv("DEFAULT_2D_MODEL", "nerfstudio_projection")
)
DEFAULT_BUILD_MODE = BuildMode(
    os.getenv("DEFAULT_BUILD_MODE", "both")
)


# Model paths
DEPTH_ANYTHING_MODEL = os.getenv(
    "DEPTH_ANYTHING_MODEL",
    str(MODELS_DIR / "depth_anything_v2_small")
)
DEPTH_ANYTHING_MODEL_LARGE = os.getenv(
    "DEPTH_ANYTHING_MODEL_LARGE",
    str(MODELS_DIR / "depth_anything_v2_large")
)
SAM_CHECKPOINT = os.getenv(
    "SAM_CHECKPOINT",
    str(MODELS_DIR / "sam_vit_b.pth")
)
SAM_TYPE = "vit_b"

COLMAP_BIN = os.getenv(
    "COLMAP_BIN",
    r"C:\DLW 2\colmap-x64-windows-nocuda\bin\colmap.exe"
)
# Fallback: check if colmap is in PATH
import shutil
if not Path(COLMAP_BIN).exists():
    found = shutil.which("colmap")
    if found:
        COLMAP_BIN = found

# Feature flags
USE_SAM = os.getenv("USE_SAM", "true").lower() == "true"
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# Nerfstudio / Splatfacto settings
NERFSTUDIO_MAX_STEPS = int(os.getenv("NERFSTUDIO_MAX_STEPS", "7000"))
NERFSTUDIO_EXPORT_POINTS = int(os.getenv("NERFSTUDIO_EXPORT_POINTS", "1000000"))

# Gaussian Splatting settings
GAUSSIAN_SPLATTING_ITERATIONS = int(os.getenv("GS_ITERATIONS", "7000"))
GAUSSIAN_SPLATTING_SH_DEGREE = int(os.getenv("GS_SH_DEGREE", "3"))

# Neural floorplan settings
NEURAL_FLOORPLAN_CONFIDENCE = float(os.getenv("NEURAL_FLOORPLAN_CONFIDENCE", "0.5"))

# Phase 2 settings
CSI_BASELINE_SECONDS = 30
CSI_UPDATE_INTERVAL_S = 2.0        # How often to emit scene updates
RTI_GRID_RESOLUTION_M = 0.25       # Meters per RTI grid cell
HUMAN_DETECTION_WINDOW = 200       # CSI frames for LSTM input
OBSTRUCTION_CONFIRMATION_COUNT = 3  # Times zone must appear before confirmed

# Frame extraction settings
FRAME_TARGET_FPS = 2.0
FRAME_BLUR_THRESHOLD = 50.0
FRAME_MOTION_THRESHOLD = 1.0

print(f"[Config] Device: {DEVICE}, GPU: {USE_GPU}, COLMAP: {COLMAP_BIN}")
print(f"[Config] Default 3D: {DEFAULT_3D_MODEL.value}, 2D: {DEFAULT_2D_MODEL.value}, Mode: {DEFAULT_BUILD_MODE.value}")
