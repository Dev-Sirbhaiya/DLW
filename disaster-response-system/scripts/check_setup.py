"""
Verify all dependencies are installed and configured correctly.
Run: py -3 scripts/check_setup.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
MODELS_DIR = ROOT / "data" / "models"

results = []

def check(name, fn):
    try:
        ok, msg = fn()
        results.append((name, ok, msg))
        status = "✓" if ok else "✗"
        print(f"  {status} {name}: {msg}")
    except Exception as e:
        results.append((name, False, str(e)))
        print(f"  ✗ {name}: ERROR — {e}")

def check_python():
    v = sys.version_info
    ok = v.major == 3 and v.minor >= 10
    return ok, f"Python {v.major}.{v.minor}.{v.micro}"

def check_fastapi():
    import fastapi
    return True, f"v{fastapi.__version__}"

def check_uvicorn():
    import uvicorn
    return True, f"v{uvicorn.__version__}"

def check_opencv():
    import cv2
    return True, f"v{cv2.__version__}"

def check_numpy():
    import numpy as np
    return True, f"v{np.__version__}"

def check_scipy():
    import scipy
    return True, f"v{scipy.__version__}"

def check_open3d():
    import open3d as o3d
    return True, f"v{o3d.__version__}"

def check_torch():
    import torch
    cuda = f"CUDA {torch.version.cuda}" if torch.cuda.is_available() else "CPU only"
    return True, f"v{torch.__version__} ({cuda})"

def check_transformers():
    import transformers
    return True, f"v{transformers.__version__}"

def check_ultralytics():
    import ultralytics
    return True, f"v{ultralytics.__version__}"

def check_segment_anything():
    import segment_anything
    return True, "installed"

def check_colmap():
    import shutil
    from backend.config import COLMAP_BIN
    if shutil.which("colmap"):
        return True, "found in PATH"
    if Path(COLMAP_BIN).exists():
        return True, f"found at {COLMAP_BIN}"
    return False, "not found — run scripts/download_models.py"

def check_depth_model():
    small = MODELS_DIR / "depth_anything_v2_small"
    large = MODELS_DIR / "depth_anything_v2_large"
    if large.exists():
        return True, "Large model (GPU)"
    if small.exists():
        return True, "Small model (CPU)"
    return False, "not found — run scripts/download_models.py"

def check_sam_model():
    sam = MODELS_DIR / "sam_vit_b.pth"
    if sam.exists():
        size_mb = sam.stat().st_size / 1024 / 1024
        return True, f"sam_vit_b.pth ({size_mb:.0f}MB)"
    return False, "not found — run scripts/download_models.py"

def check_yolo_model():
    yolo = MODELS_DIR / "yolov8n.pt"
    if yolo.exists():
        return True, f"yolov8n.pt ({yolo.stat().st_size//1024}KB)"
    try:
        from ultralytics import YOLO
        return True, "will auto-download on first run"
    except ImportError:
        return False, "ultralytics not installed"

def check_port_9000():
    import socket
    try:
        s = socket.socket()
        s.bind(("0.0.0.0", 9000))
        s.close()
        return True, "port 9000 available"
    except OSError:
        return True, "port 9000 in use (may be the server already running)"


print("=" * 55)
print("  Disaster Response System — Setup Check")
print("=" * 55)

print("\nCore:")
check("Python 3.10+", check_python)
check("FastAPI", check_fastapi)
check("Uvicorn", check_uvicorn)
check("OpenCV", check_opencv)
check("NumPy", check_numpy)
check("SciPy", check_scipy)
check("Open3D", check_open3d)

print("\nML Models:")
check("PyTorch", check_torch)
check("Transformers (HuggingFace)", check_transformers)
check("Ultralytics YOLOv8", check_ultralytics)
check("Segment Anything (SAM)", check_segment_anything)

print("\nModel Files:")
check("COLMAP", check_colmap)
check("Depth Anything V2", check_depth_model)
check("SAM ViT-B weights", check_sam_model)
check("YOLOv8n weights", check_yolo_model)

print("\nNetwork:")
check("Port 9000 (ESP32 TCP)", check_port_9000)

passed = sum(1 for _, ok, _ in results if ok)
total = len(results)
print(f"\n{'=' * 55}")
print(f"  {passed}/{total} checks passed")

if passed == total:
    print("  ✅ Ready to run! Execute: py -3 run.py")
else:
    failed = [name for name, ok, _ in results if not ok]
    print(f"  ⚠  Fix issues above before running.")
    print(f"     Failed: {', '.join(failed)}")
