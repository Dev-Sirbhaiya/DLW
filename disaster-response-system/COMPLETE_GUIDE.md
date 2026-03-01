# Disaster Response Spatial Awareness System — Complete Build Guide

Everything you need to build, flash, and run this system from scratch.

---

## Table of Contents

1. [What This System Does](#1-what-this-system-does)
2. [Hardware You Need](#2-hardware-you-need)
3. [How More ESP32 Nodes Help](#3-how-more-esp32-nodes-help)
4. [Software Setup (PC)](#4-software-setup-pc)
5. [Flash Each ESP32](#5-flash-each-esp32)
6. [Run the System](#6-run-the-system)
7. [Using the UI](#7-using-the-ui)
8. [File-by-File Reference](#8-file-by-file-reference)
9. [Troubleshooting](#9-troubleshooting)

---

## 1. What This System Does

**Phase 1 — Normal mode (video → 3D)**
- You upload a video of a room (phone, CCTV, webcam — any angle)
- The system extracts frames, estimates depth per frame (Depth Anything V2 AI model), runs structure-from-motion (COLMAP), and builds a 3D point cloud + 2D floor plan
- Result: interactive 3D model of the room you can rotate/zoom, plus a top-down 2D floor plan

**Phase 2 — Crisis mode (ESP32 WiFi sensing → live updates)**
- ESP32 nodes are placed around the room and send WiFi Channel State Information (CSI) to the PC
- The backend detects changes in WiFi signal strength between nodes (Radio Tomographic Imaging)
- If something blocks the signal (collapsed wall, debris, a person) it appears on the 3D model and 2D floor plan as a red zone or person icon — in near-real-time

**Fallback — ESP32 only (no video)**
- If no video is available, the system still works using WiFi sensing alone
- Shows a 2D grid map with obstruction and human zones (meter-level accuracy, no 3D)

---

## 2. Hardware You Need

| Item | Minimum | Better |
|------|---------|--------|
| PC | 8GB RAM, any CPU | 16GB RAM, NVIDIA GPU (RTX 3080+) |
| Camera | Laptop webcam | Phone camera, CCTV |
| ESP32 boards | 2× ESP32-S3 DevKit | 4–5× ESP32-S3 DevKit (dual-antenna) |
| WiFi | 2.4GHz router | 5GHz, same network as PC |
| USB cables | 1 per ESP32 for flashing | — |

**Recommended ESP32 board:** `ESP32-S3-DevKitC-1` (has dual antenna connectors, supports CSI)
**Works but less accurate:** `ESP32-C3`, `ESP32-S3-WROOM`
**Does NOT work:** ESP32 classic (no CSI support)

---

## 3. How More ESP32 Nodes Help

More nodes = more node-pairs = better spatial resolution.

Each pair of nodes creates one "line of sight" measurement. The system combines all pairs to locate obstructions (RTI algorithm):

| Nodes | Pairs | Coverage |
|-------|-------|----------|
| 2 | 1 | Basic — can detect something is blocking, rough location |
| 3 | 3 | Good — triangle gives X/Y location within ~1m |
| 4 | 6 | Very good — smaller zones, less ambiguity |
| 5 | 10 | Excellent — sub-meter zone resolution |

**The system already supports unlimited nodes** — no code changes needed. You just flash each board with a different Node ID (0, 1, 2, 3, 4, ...) and place them around the room.

**Optimal placement:**
```
Room (top view):

    Node 0 ──────────── Node 1
      |   \            /   |
      |     \        /     |
      |       \    /       |
      |         \/         |
    Node 2 ── Node 3
```
- Place nodes on opposite walls, at ~1–1.5m height (waist/chest level)
- Aim for even spacing around the perimeter
- Clear line of sight between each pair (no furniture blocking the nodes themselves)
- 3–5 meters between each pair is ideal

---

## 4. Software Setup (PC)

Do these steps once before your first run.

### 4.1 Install Python

Download **Python 3.11** from https://python.org
During install: **tick "Add Python to PATH"**

> **Important:** Use Python 3.11 specifically — not 3.12 or 3.13.
> The `open3d` package (required for 3D point clouds) does not yet support Python 3.13.
> If you have multiple Python versions installed, always use `py -3.11` (not `py -3` or `python`).

Verify:
```
py -3.11 --version
```
Should print `Python 3.11.x`

### 4.2 Install Node.js

Download Node.js 18+ from https://nodejs.org
Verify:
```
node --version
npm --version
```

### 4.3 Clone / extract the project

Project should be at: `c:/DLW 2/disaster-response-system/`

### 4.4 Install Python dependencies

Open a terminal (Command Prompt or PowerShell) and run:

```
cd "c:/DLW 2/disaster-response-system"
py -3.11 -m pip install -r requirements.txt
```

> **Always use `py -3.11 -m pip` — not just `pip`.**
> Plain `pip` may use Python 3.13 which is incompatible with open3d.

Then install ML libraries. Choose ONE option:

**Option A — You have an NVIDIA GPU (recommended):**
```
py -3.11 -m pip install -r requirements-ml.txt
```

**Option B — CPU only (no GPU):**
Open `requirements-ml.txt` in Notepad, delete the line:
```
--index-url https://download.pytorch.org/whl/cu121
```
Then run:
```
py -3.11 -m pip install torch torchvision
py -3.11 -m pip install transformers huggingface-hub ultralytics pycocotools
py -3.11 -m pip install git+https://github.com/facebookresearch/segment-anything.git
```

### 4.5 Create environment file

```
copy .env.example .env
```
The default values in `.env` work fine for a local demo — no edits needed.

### 4.6 Download pretrained AI models

```
py -3.11 scripts/download_models.py
```

This downloads:
- **Depth Anything V2 Small** (~100MB) — depth estimation, CPU-friendly
- **Depth Anything V2 Large** (~1.3GB) — higher quality, needs GPU (it will ask you)
- **SAM ViT-B** (~360MB) — semantic segmentation (doors/windows)
- **YOLOv8n** (~6MB) — object detection
- **COLMAP** (~80MB) — Structure-from-Motion binary for Windows

Takes 5–15 minutes depending on internet speed. Progress bars shown for each download.

### 4.7 Verify setup

```
py -3.11 scripts/check_setup.py
```

You should see checkmarks for everything. Common failures:
- `PyTorch — CUDA not available`: Normal if no GPU, system uses CPU
- `COLMAP not found`: Re-run `download_models.py`, or install COLMAP from https://colmap.github.io
- Any `not installed`: Re-run the pip install commands from step 4.4

### 4.8 Install ESP-IDF (only if you want to flash ESP32)

Download the Windows installer from:
https://dl.espressif.com/dl/esp-idf/

Install version **v5.x** (v5.1 or v5.2 recommended)

After install, open **"ESP-IDF v5.x CMD"** from your Start menu — use this terminal for all ESP32 commands.

---

## 5. Flash Each ESP32

You need to do this for every ESP32 board separately. Each gets a different Node ID.

### 5.1 Open ESP-IDF terminal

Start → search → **"ESP-IDF v5.x CMD"** → open it

Navigate to the firmware folder:
```
cd "c:/DLW 2/disaster-response-system/firmware/csi_collector"
```

### 5.2 Find your PC's IP address

You need to tell each ESP32 where to connect. Run:
```
ipconfig
```
Look for "IPv4 Address" under your WiFi adapter. It will look like `192.168.1.105`. Write this down.

### 5.3 Configure one ESP32

Plug one ESP32 into USB. Then:
```
idf.py menuconfig
```

A text menu opens. Navigate using arrow keys and Enter.

Go to: **"CSI Collector Configuration"**

Set these values:

| Setting | Value |
|---------|-------|
| **Node ID** | `0` for first board, `1` for second, `2` for third, etc. |
| **Backend server IP** | Your PC's IP from step 5.2 (e.g. `192.168.1.105`) |
| **Server port** | `9000` (leave as is) |
| **WiFi SSID** | Your WiFi network name |
| **WiFi Password** | Your WiFi password |

Press `S` to save, then `Q` to quit.

**Critical:** Every board gets the SAME WiFi, SAME server IP, SAME port. Only the Node ID changes.

### 5.4 Flash the board

Find which COM port the ESP32 is on:
- Open **Device Manager** → "Ports (COM & LPT)"
- Plug/unplug the ESP32 to see which port appears (e.g. `COM3`, `COM7`)

Then flash:
```
idf.py -p COM3 flash monitor
```
Replace `COM3` with your port.

You'll see the code compile (~2 minutes first time), upload, then the ESP32 monitor starts. You should see:
```
Got IP: 192.168.1.xxx
CSI collection started. Node ID: 0
```

If you see `Connected to 192.168.1.105:9000` — the board has connected to your backend server (if it's already running).

Press `Ctrl+]` to exit the monitor without unplugging.

### 5.5 Flash remaining boards

Repeat steps 5.3–5.4 for each additional board:
- Second board: Node ID = `1`
- Third board: Node ID = `2`
- Fourth board: Node ID = `3`
- And so on (up to Node ID 5 in current firmware, but you can change this in Kconfig.projbuild if you need more)

All other settings (WiFi, server IP) stay the same across boards.

### 5.6 What the ESP32 firmware does (for understanding)

The firmware does three things:
1. **Connects to WiFi** as a station (STA mode)
2. **Collects CSI** — every time it receives a WiFi beacon frame, the WiFi chip records how the signal changed across 52–114 subcarriers (frequency channels). This captures subtle information about what's between nodes.
3. **Sends data to PC** — streams binary packets over TCP to port 9000 at ~50 packets/second

The binary packet format (for reference):
```
[1 byte: Node ID]
[8 bytes: Timestamp (milliseconds)]
[1 byte: RSSI + 128]
[2 bytes: Number of subcarriers]
[N × 2 bytes: CSI data — real and imaginary parts per subcarrier]
```
Each packet is ~150–250 bytes. At 50 packets/second per node, 4 nodes = 200 packets/second total — well within WiFi bandwidth.

---

## 6. Run the System

### 6.1 Place the ESP32 nodes

Before starting, physically place the nodes in the room:
- On walls or shelves at ~1–1.5m height
- Spread them around the perimeter
- Clear line of sight between as many pairs as possible
- Keep them powered (USB power bank or wall adapter works fine)

### 6.2 Start the backend server

In a regular terminal (not ESP-IDF):
```
cd "c:/DLW 2/disaster-response-system"
py -3.11 run.py
```

The browser opens automatically at **http://localhost:8000**

What happens in the background:
- FastAPI backend starts on port 8000
- TCP server starts on port 9000 (waits for ESP32 connections)
- Frontend is built and served

### 6.3 Verify ESP32 nodes connect

In the web UI, look at the **ESP32 Panel** in the sidebar (left side). Within a few seconds of starting, each powered ESP32 on the same WiFi will appear as a connected node with a green dot.

If nodes don't appear:
- Check they're on the same WiFi as your PC
- Check the server IP in the firmware matches your PC's current IP
- The IP can change if you reconnect to WiFi — if so, reflash the boards with the new IP

---

## 7. Using the UI

### First time — build the 3D model

1. Record a 30-second video walking around the room (phone camera works great)
2. In the sidebar, click the upload area and select your video file (or record from webcam)
3. Click **"▶ Build 3D Reconstruction"** for just the 3D point cloud
   — OR —
   Click **"▶ Build 3D + 2D Floor Plan"** for both views
4. Watch the progress in the sidebar:
   - Extracting frames
   - Running COLMAP (Structure-from-Motion)
   - Estimating depth per frame
   - Detecting doors/windows
   - Building point cloud
   - Generating floor plan
5. The 3D viewer populates automatically when done

With GPU: takes ~1–2 minutes
CPU only: takes ~5–10 minutes

### Set ESP32 node positions

After building the 3D model:
1. In the ESP32 Panel, each node card has `X (m)` and `Y (m)` position fields
2. Measure the real-world position of each node (in meters from the room corner)
3. Enter those coordinates — this tells the system where in the 3D model each node is
4. Click **"Set Position"** on each node

### Calibrate

1. **Clear the room** of all people and moving objects
2. Click **"Calibrate All Nodes"** in the ESP32 Panel
3. Wait 30 seconds while the system records the baseline WiFi signal
4. You'll see "Calibration complete" for each node

After calibration, any change from baseline (a person walking, debris falling) triggers detection.

### Live crisis detection

Once calibrated:
- **Red zones** = obstructions detected (collapsed material, blocked passages)
- **Orange person icons** = human presence detected
- Zones appear on BOTH the 3D viewer and 2D floor plan simultaneously
- Use the **Timeline slider** at the bottom to review what was detected in the past

### View controls

**3D viewer:**
- Drag = rotate
- Scroll = zoom
- Right-drag = pan
- Top toolbar buttons: ISO, Top, Front, Back, Left, Right — snap camera to those views

**2D floor plan:**
- Toggle the **"3D / 2D"** button in the sidebar
- Scroll to zoom, drag to pan

---

## 8. File-by-File Reference

### What code does what

```
disaster-response-system/
│
├── run.py                          ← START HERE. Runs the whole system.
├── .env                            ← Configuration (copy from .env.example)
├── requirements.txt                ← Python packages (core)
├── requirements-ml.txt             ← Python packages (AI/ML)
│
├── scripts/
│   ├── download_models.py          ← Downloads all AI models (run once)
│   └── check_setup.py              ← Verifies everything is installed
│
├── backend/
│   ├── main.py                     ← FastAPI app entry point
│   ├── config.py                   ← All config values (reads .env)
│   │
│   ├── phase1/                     ← VIDEO → 3D PIPELINE
│   │   ├── pipeline.py             ← Orchestrates all Phase 1 steps
│   │   ├── video_ingest.py         ← Extracts frames from video (OpenCV)
│   │   ├── colmap_runner.py        ← Runs COLMAP Structure-from-Motion
│   │   ├── semantic_seg.py         ← YOLOv8 + SAM: detects doors/windows
│   │   ├── point_cloud_builder.py  ← Fuses depth → 3D PLY point cloud
│   │   └── floorplan_generator.py  ← Projects 3D → 2D floor plan JSON
│   │
│   ├── phase2/                     ← ESP32 → DETECTION PIPELINE
│   │   ├── tcp_server.py           ← Receives ESP32 data on port 9000
│   │   ├── csi_parser.py           ← Parses + cleans CSI signal data
│   │   ├── baseline_manager.py     ← Stores calibration baseline
│   │   ├── human_detector.py       ← LSTM + threshold: detects humans
│   │   ├── rti_mapper.py           ← RTI: locates obstructions from RSSI
│   │   └── csi_pipeline.py         ← Orchestrates Phase 2, emits updates
│   │
│   ├── fusion/
│   │   ├── state_manager.py        ← Central state: modes, nodes, overlays
│   │   ├── coordinate_aligner.py   ← Maps ESP32 room coords → 3D model
│   │   └── scene_updater.py        ← Applies ESP32 detections to 3D scene
│   │
│   ├── fallback/
│   │   └── csi_only_mapper.py      ← ESP32-only mode (no video)
│   │
│   ├── models_loader/
│   │   ├── depth_model.py          ← Depth Anything V2 singleton
│   │   ├── yolo_model.py           ← YOLOv8 singleton
│   │   └── sam_model.py            ← SAM singleton
│   │
│   └── api/
│       ├── video.py                ← REST: upload video, trigger build
│       ├── esp32.py                ← REST: node list, calibrate, positions
│       ├── ws.py                   ← WebSocket: push updates to browser
│       ├── model.py                ← REST: serve PLY + floorplan files
│       └── session.py              ← REST: session history
│
├── firmware/
│   └── csi_collector/
│       ├── Kconfig.projbuild       ← Configuration menu (Node ID, IP, WiFi)
│       ├── sdkconfig.defaults      ← ESP32 build settings (CSI enabled)
│       └── main/
│           ├── app_main.c          ← Main: init WiFi + start tasks
│           ├── csi_collect.c       ← CSI callback: captures signal data
│           ├── csi_collect.h
│           ├── tcp_sender.c        ← Sends CSI packets over TCP to PC
│           └── tcp_sender.h
│
├── frontend/
│   └── src/
│       ├── App.tsx                 ← Root layout
│       ├── store/
│       │   ├── sceneStore.ts       ← All UI state (Zustand)
│       │   └── wsStore.ts          ← WebSocket connection state
│       ├── services/
│       │   ├── api.ts              ← REST API calls
│       │   └── wsClient.ts         ← WebSocket singleton
│       └── components/
│           ├── layout/
│           │   ├── Dashboard.tsx   ← Main shell (sidebar + viewer)
│           │   ├── Sidebar.tsx     ← Left panel with controls
│           │   └── StatusBar.tsx   ← Top bar: mode + node badges
│           ├── viewer/
│           │   ├── ThreeViewer.tsx ← 3D viewer (Three.js)
│           │   ├── PointCloudLayer.tsx  ← Renders PLY point cloud
│           │   ├── ObstructionLayer.tsx ← Red zone boxes
│           │   ├── HumanMarkerLayer.tsx ← Person icons
│           │   └── FloorPlanView.tsx    ← 2D Canvas floor plan
│           └── controls/
│               ├── VideoUpload.tsx      ← Upload + build buttons
│               ├── Esp32Panel.tsx       ← Node cards + calibrate
│               └── TimelineSlider.tsx   ← Historical playback
│
└── data/                           ← Runtime data (auto-created)
    ├── models/                     ← Downloaded AI weights
    └── sessions/                   ← Per-upload session files
        └── {session_id}/
            ├── frames/             ← Extracted video frames
            ├── colmap/             ← COLMAP workspace
            ├── baseline.ply        ← 3D point cloud
            ├── floorplan.json      ← 2D floor plan data
            └── metadata.json       ← Session info
```

### Key configuration values (.env)

| Variable | Default | What it does |
|----------|---------|-------------|
| `PORT` | `8000` | Web UI port |
| `ESP32_TCP_PORT` | `9000` | Port ESP32 connects to |
| `USE_GPU` | `auto` | `auto` detects GPU, `true` forces GPU, `false` forces CPU |
| `USE_SAM` | `true` | Use SAM for precise door/window masks. Set `false` to skip (faster) |
| `USE_NERF` | `false` | Optional Gaussian Splatting (needs Nerfstudio + GPU) |
| `DEPTH_ANYTHING_MODEL` | `data/models/depth_anything_v2_small` | Path to small depth model |
| `DEPTH_ANYTHING_MODEL_LARGE` | `data/models/depth_anything_v2_large` | Path to large depth model |
| `SAM_CHECKPOINT` | `data/models/sam_vit_b.pth` | SAM weights path |
| `COLMAP_BIN` | `data/colmap/colmap.exe` | COLMAP binary path |

---

## 9. Troubleshooting

### "npm install failed"
```
cd "c:/DLW 2/disaster-response-system/frontend"
npm install
```

### ESP32 won't connect to server
1. Run `ipconfig` on PC — get current WiFi IP
2. Compare to what's in the firmware — if different, re-flash with new IP
3. Confirm both PC and ESP32 are on the SAME WiFi network (not a guest network)
4. Check Windows Firewall: allow Python on port 9000

### "COLMAP not found"
Run `py -3 scripts/download_models.py` — it downloads the COLMAP Windows binary automatically.
Or install COLMAP manually and add it to PATH.

### "No frames extracted from video"
The video might be too short or too blurry. Use at least 15 seconds. Walk slowly.
The blur filter threshold is in `.env` as `FRAME_BLUR_THRESHOLD=50` — lower it to `20` to accept more frames.

### 3D model is very sparse / low quality
- More frames = better model. Record a longer video, move to different positions
- With GPU: enable large model in `download_models.py`
- Without COLMAP: the model uses depth estimation only (less accurate scale)

### Human/obstruction detection very noisy
- Recalibrate: clear the room fully, then click "Calibrate All Nodes" again
- Check node placement: they should have clear line of sight between them
- More nodes = less noise

### Frontend shows blank / white screen
```
cd "c:/DLW 2/disaster-response-system/frontend"
npm run build
```
Then restart `py -3 run.py`

### Python import errors on startup
```
pip install -r requirements.txt
pip install -r requirements-ml.txt
```
If ML install fails, see step 4.4 Option B (CPU-only install).

---

## Quick Reference Card

```
FIRST TIME SETUP (always use py -3.11, NOT pip or py -3):
  py -3.11 -m pip install -r requirements.txt
  py -3.11 -m pip install -r requirements-ml.txt
  copy .env.example .env
  py -3.11 scripts/download_models.py
  py -3.11 scripts/check_setup.py       ← verify all OK

FOR EACH ESP32 (in ESP-IDF CMD terminal):
  cd "c:/DLW 2/disaster-response-system/firmware/csi_collector"
  idf.py menuconfig                      ← set Node ID, server IP, WiFi
  idf.py -p COM3 flash monitor           ← replace COM3 with your port

EVERY TIME YOU RUN:
  py -3.11 run.py                        ← opens browser automatically

IN THE UI:
  1. Upload video → Build 3D + 2D
  2. Set node positions in ESP32 Panel
  3. Clear room → Calibrate All Nodes
  4. Walk into room → see detections live
```
