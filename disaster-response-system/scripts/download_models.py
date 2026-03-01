"""
Download all pretrained models required by the system.
Run: py -3 scripts/download_models.py
"""
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

# Project root
ROOT = Path(__file__).parent.parent
MODELS_DIR = ROOT / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def progress_bar(downloaded, total):
    if total > 0:
        pct = int(downloaded / total * 50)
        bar = "█" * pct + "░" * (50 - pct)
        mb = downloaded / 1024 / 1024
        total_mb = total / 1024 / 1024
        print(f"\r  [{bar}] {mb:.1f}/{total_mb:.1f} MB", end="", flush=True)


def download_file(url: str, dest: Path, description: str):
    if dest.exists():
        print(f"  ✓ Already exists: {dest.name}")
        return True
    print(f"  Downloading {description}...")
    print(f"  URL: {url}")

    def hook(blocks_so_far, block_size, total_size):
        progress_bar(blocks_so_far * block_size, total_size)

    try:
        tmp = dest.with_suffix(".tmp")
        urllib.request.urlretrieve(url, str(tmp), reporthook=hook)
        tmp.rename(dest)
        print(f"\n  ✓ Saved: {dest.name}")
        return True
    except Exception as e:
        print(f"\n  ✗ Failed: {e}")
        if tmp.exists():
            tmp.unlink()
        return False


def download_sam():
    """Download SAM ViT-B weights (~360MB)"""
    sam_path = MODELS_DIR / "sam_vit_b.pth"
    url = "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth"
    return download_file(url, sam_path, "SAM ViT-B (360MB)")


def download_depth_anything():
    """Download Depth Anything V2 from HuggingFace"""
    try:
        from huggingface_hub import snapshot_download

        # Small model (CPU-friendly, ~100MB)
        small_dir = MODELS_DIR / "depth_anything_v2_small"
        if not small_dir.exists():
            print("  Downloading Depth Anything V2 Small (~100MB)...")
            snapshot_download(
                repo_id="depth-anything/Depth-Anything-V2-Small-hf",
                local_dir=str(small_dir),
                ignore_patterns=["*.msgpack", "*.h5"],
            )
            print("  ✓ Depth Anything V2 Small downloaded")
        else:
            print("  ✓ Depth Anything V2 Small already exists")

        # Large model (GPU, ~1.3GB) — ask user
        large_dir = MODELS_DIR / "depth_anything_v2_large"
        if not large_dir.exists():
            resp = input("  Download Depth Anything V2 Large (~1.3GB, GPU)? [y/N]: ").strip().lower()
            if resp == "y":
                print("  Downloading Depth Anything V2 Large (~1.3GB)...")
                snapshot_download(
                    repo_id="depth-anything/Depth-Anything-V2-Large-hf",
                    local_dir=str(large_dir),
                    ignore_patterns=["*.msgpack", "*.h5"],
                )
                print("  ✓ Depth Anything V2 Large downloaded")
        else:
            print("  ✓ Depth Anything V2 Large already exists")

        return True
    except ImportError:
        print("  ✗ huggingface_hub not installed. Run: pip install huggingface-hub")
        return False
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def download_yolov8():
    """YOLOv8n is downloaded automatically by ultralytics — just trigger it"""
    try:
        yolo_path = MODELS_DIR / "yolov8n.pt"
        if yolo_path.exists():
            print("  ✓ YOLOv8n already exists")
            return True

        print("  Downloading YOLOv8n (~6MB)...")
        from ultralytics import YOLO
        model = YOLO("yolov8n.pt")
        import shutil
        # Find where ultralytics saved it
        candidates = [
            Path("yolov8n.pt"),
            Path.home() / ".ultralytics" / "assets" / "yolov8n.pt",
        ]
        for c in candidates:
            if c.exists():
                shutil.copy(str(c), str(yolo_path))
                print(f"  ✓ YOLOv8n saved to {yolo_path}")
                return True
        print("  ✓ YOLOv8n auto-downloaded by ultralytics")
        return True
    except ImportError:
        print("  ✗ ultralytics not installed. Run: pip install ultralytics")
        return False
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def download_colmap_windows():
    """Download COLMAP binary for Windows"""
    colmap_dir = ROOT / "data" / "colmap"
    colmap_exe = colmap_dir / "colmap.exe"

    if colmap_exe.exists():
        print("  ✓ COLMAP already exists")
        return True

    # Check if in PATH
    import shutil
    if shutil.which("colmap"):
        print("  ✓ COLMAP found in PATH")
        return True

    colmap_dir.mkdir(parents=True, exist_ok=True)
    print("  Downloading COLMAP for Windows...")

    # COLMAP 3.10 Windows binary
    url = "https://github.com/colmap/colmap/releases/download/3.10/COLMAP-3.10-windows-cuda.zip"
    zip_path = colmap_dir / "colmap.zip"

    if not download_file(url, zip_path, "COLMAP 3.10 Windows (~80MB)"):
        # Try CPU-only version
        url_cpu = "https://github.com/colmap/colmap/releases/download/3.10/COLMAP-3.10-windows-no-cuda.zip"
        if not download_file(url_cpu, zip_path, "COLMAP 3.10 Windows (CPU)"):
            return False

    print("  Extracting COLMAP...")
    with zipfile.ZipFile(str(zip_path), "r") as zf:
        zf.extractall(str(colmap_dir))
    zip_path.unlink()

    # Find colmap.exe in extracted structure
    found = list(colmap_dir.rglob("colmap.exe"))
    if found:
        if found[0] != colmap_exe:
            import shutil
            shutil.copy(str(found[0]), str(colmap_exe))
        print(f"  ✓ COLMAP installed: {colmap_exe}")
        return True

    print("  ✗ colmap.exe not found in archive")
    return False


def create_csi_lstm_placeholder():
    """Create placeholder LSTM weights — will use threshold fallback if absent"""
    model_path = MODELS_DIR / "csi_human_detector.pth"
    if model_path.exists():
        print("  ✓ CSI LSTM model already exists")
        return

    print("  Creating CSI human detection model (random weights — threshold fallback active)...")
    print("  Note: For better accuracy, train on CSI-Bench dataset (see README.md)")
    try:
        import torch
        import torch.nn as nn

        class CSIHumanLSTM(nn.Module):
            def __init__(self):
                super().__init__()
                self.lstm = nn.LSTM(64, 64, 2, batch_first=True, dropout=0.3)
                self.fc = nn.Linear(64, 4)
            def forward(self, x):
                out, _ = self.lstm(x)
                return self.fc(out[:, -1, :])

        model = CSIHumanLSTM()
        torch.save(model.state_dict(), str(model_path))
        print(f"  ✓ LSTM model saved (random weights): {model_path}")
        print("  ⚠  Using threshold-based detection until trained on real data")
    except Exception as e:
        print(f"  ✗ Could not create LSTM model: {e} — threshold fallback will be used")


def main():
    print("=" * 60)
    print("  Disaster Response System — Model Downloader")
    print("=" * 60)
    print()

    results = {}

    print("1. SAM (Segment Anything Model)")
    results["sam"] = download_sam()

    print("\n2. Depth Anything V2")
    results["depth"] = download_depth_anything()

    print("\n3. YOLOv8n (auto via ultralytics)")
    results["yolo"] = download_yolov8()

    print("\n4. COLMAP (Windows binary)")
    if sys.platform == "win32":
        results["colmap"] = download_colmap_windows()
    else:
        print("  → Linux/Mac: install COLMAP via package manager:")
        print("    sudo apt install colmap  # Ubuntu")
        print("    brew install colmap       # macOS")
        results["colmap"] = True

    print("\n5. CSI Human Detection LSTM")
    create_csi_lstm_placeholder()
    results["csi_lstm"] = True

    print()
    print("=" * 60)
    print("  Download Summary")
    print("=" * 60)
    for name, ok in results.items():
        status = "✓" if ok else "✗"
        print(f"  {status} {name}")

    all_ok = all(results.values())
    if all_ok:
        print("\n✅ All models ready! Run: py -3 run.py")
    else:
        print("\n⚠  Some downloads failed. Check errors above.")
        print("   The system will start but affected features may be limited.")


if __name__ == "__main__":
    main()
