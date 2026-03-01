# Disaster Response Spatial Awareness System

A two-phase system combining video 3D reconstruction with ESP32 WiFi CSI sensing for search and rescue, evacuation routing, and remote situational awareness.

## Quick Start (Hackathon Demo)

### Prerequisites
- Python **3.11** exactly (`py -3.11`) — open3d does not support Python 3.13
- Node.js 18+
- NVIDIA GPU (recommended for Depth Anything V2 Large) or CPU (slower)
- 2× ESP32-S3 DevKit

### 1. Install Python dependencies
```bash
cd "c:/DLW 2/disaster-response-system"
py -3.11 -m pip install -r requirements.txt
py -3.11 -m pip install -r requirements-ml.txt
```

> Use `py -3.11 -m pip` — not plain `pip` (plain pip may use Python 3.13 which breaks open3d).
> For CPU-only (no GPU): remove the `--index-url` line from requirements-ml.txt first, then: `py -3.11 -m pip install torch torchvision`

### 2. Download pretrained models
```bash
py -3.11 scripts/download_models.py
```
Downloads: SAM (~360MB), Depth Anything V2 (~100MB-1.3GB), YOLOv8n (~6MB), COLMAP (~80MB)

### 3. Check setup
```bash
py -3.11 scripts/check_setup.py
```

### 4. Copy environment file
```bash
copy .env.example .env
# Edit .env if needed (default values work for local demo)
```

### 5. Flash ESP32 nodes (see firmware/README.md)
```bash
cd firmware/csi_collector
# Set your WiFi, server IP, and node ID in menuconfig
idf.py menuconfig
idf.py -p COM3 flash monitor
```

### 6. Start the system
```bash
py -3.11 run.py
```
Opens browser automatically at http://localhost:8000

## System Overview

### Phase 1 — Video to 3D Reconstruction
1. Upload video (CCTV, phone, webcam) or capture from webcam
2. Click **Build 3D Reconstruction** → 3D point cloud appears in viewer
3. Click **Build 3D + 2D Floor Plan** → also generates floor plan

**Pipeline**: OpenCV frame extraction → COLMAP SfM → Depth Anything V2 → YOLOv8+SAM semantic segmentation → Open3D point cloud → floor plan

### Phase 2 — ESP32 Crisis Mode
1. Connect ESP32 nodes to WiFi (same as backend PC)
2. Flash firmware with correct server IP and node IDs
3. Nodes appear in the ESP32 Panel automatically
4. Set node positions on the floor plan
5. Click **Calibrate All Nodes** → keep room clear for 30 seconds
6. Crisis detection begins — obstructions and humans shown on 3D/2D views

**Pipeline**: TCP CSI receive → CSIKit parse → Hampel filter → RTI obstruction grid → LSTM/threshold human detection → WebSocket → Three.js/Canvas 2D

### Fallback Mode (ESP32-only)
If no video is available, the system operates in fallback mode:
- 2D spatial map generated from WiFi signal attenuation
- Obstruction zones shown as red cells
- Human presence shown as orange markers
- Accuracy: meter-level only (no 3D reconstruction)

## UI Controls

| Control | Action |
|---------|--------|
| Mouse drag | Rotate 3D view |
| Mouse wheel | Zoom in/out |
| Right-click drag | Pan |
| **3D / 2D** button | Toggle view mode |
| **Build 3D** | Start 3D reconstruction from uploaded video |
| **Build 3D+2D** | Build both 3D model and 2D floor plan |
| **Calibrate** | Start baseline calibration for ESP32 node |
| Timeline slider | Review historical snapshots |

## Architecture

```
Video Input → Phase 1 Pipeline → baseline.ply + floorplan.json
                                         ↓
ESP32 Nodes → TCP:9000 → Phase 2 Pipeline → RTI Grid + Human Detection
                                         ↓
                                  Fusion Layer
                                         ↓
                             WebSocket → React Frontend
                                    ↓         ↓
                            Three.js 3D   Canvas 2D
```

## Directory Structure

```
disaster-response-system/
├── run.py                    # Start everything
├── requirements.txt          # Core Python deps
├── requirements-ml.txt       # ML deps (torch, transformers, etc.)
├── backend/                  # FastAPI server
│   ├── phase1/               # Video → 3D pipeline
│   ├── phase2/               # ESP32 CSI pipeline
│   ├── fusion/               # Fusion + state management
│   ├── fallback/             # ESP32-only mode
│   ├── models_loader/        # Model singletons
│   └── api/                  # REST + WebSocket routes
├── firmware/                 # ESP32 C firmware
│   └── csi_collector/        # CSI collector (based on esp-csi)
├── frontend/                 # React + Three.js UI
│   └── src/
│       ├── components/       # UI components
│       ├── store/            # Zustand state
│       └── services/         # WebSocket + API clients
├── scripts/                  # Setup utilities
└── data/                     # Runtime data (gitignored)
    ├── models/               # Pretrained weights
    └── sessions/             # Per-session 3D models
```

## Hardware Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| GPU | None (CPU) | NVIDIA RTX 3080+ |
| RAM | 8GB | 16GB+ |
| Storage | 5GB | 20GB+ |
| ESP32 | 2× ESP32-S3 | 3× ESP32-S3 dual-antenna |
| Camera | Laptop webcam | CCTV / phone |
| Network | 2.4GHz WiFi | 5GHz WiFi |

## Model Credits
- [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2) (Apache-2.0)
- [COLMAP](https://github.com/colmap/colmap) (BSD-3-Clause)
- [Segment Anything Model](https://github.com/facebookresearch/segment-anything) (Apache-2.0)
- [YOLOv8](https://github.com/ultralytics/ultralytics) (AGPL-3.0)
- [espressif/esp-csi](https://github.com/espressif/esp-csi) (Apache-2.0)
- [@react-three/fiber](https://github.com/pmndrs/react-three-fiber) (MIT)
