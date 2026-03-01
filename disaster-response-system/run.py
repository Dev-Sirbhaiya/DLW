#!/usr/bin/env python3
"""
Disaster Response Spatial Awareness System — Single Entry Point

Usage:
    py -3 run.py              # Start server (opens browser automatically)
    py -3 run.py --no-browser # Start server only
    py -3 run.py --port 8080  # Custom port
"""
import argparse
import subprocess
import sys
import os
import time
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).parent


def check_node_modules():
    """Check if frontend deps are installed, install if not"""
    node_modules = ROOT / "frontend" / "node_modules"
    if not node_modules.exists():
        print("Installing frontend dependencies (npm install)...")
        result = subprocess.run(
            ["npm", "install"],
            cwd=str(ROOT / "frontend"),
            shell=True,
        )
        if result.returncode != 0:
            print("⚠  npm install failed — frontend may not work")
        else:
            print("✓ Frontend dependencies installed")


def build_frontend():
    """Build frontend for production serving from FastAPI"""
    dist = ROOT / "frontend" / "dist"
    if dist.exists():
        return  # Already built

    print("Building frontend (npm run build)...")
    result = subprocess.run(
        ["npm", "run", "build"],
        cwd=str(ROOT / "frontend"),
        shell=True,
    )
    if result.returncode != 0:
        print("⚠  Frontend build failed — serving via Vite dev server instead")


def start_vite_dev(port: int = 5173):
    """Start Vite dev server in background thread"""
    def run():
        subprocess.run(
            ["npm", "run", "dev"],
            cwd=str(ROOT / "frontend"),
            shell=True,
        )
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return port


def open_browser(url: str, delay: float = 2.0):
    def _open():
        time.sleep(delay)
        print(f"\n🌐 Opening browser: {url}")
        webbrowser.open(url)
    t = threading.Thread(target=_open, daemon=True)
    t.start()


def main():
    parser = argparse.ArgumentParser(
        description="Disaster Response Spatial Awareness System"
    )
    parser.add_argument("--port", type=int, default=8000, help="Backend port (default: 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser")
    parser.add_argument("--dev", action="store_true", help="Use Vite dev server (hot reload)")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    args = parser.parse_args()

    print("=" * 55)
    print("  🚨 Disaster Response Spatial Awareness System")
    print("=" * 55)
    print(f"  Backend: http://localhost:{args.port}")
    print(f"  ESP32 TCP server: port 9000")
    print()

    # Ensure frontend deps installed
    check_node_modules()

    if args.dev:
        # Development mode: Vite dev server with HMR
        frontend_port = start_vite_dev()
        url = f"http://localhost:{frontend_port}"
        print(f"  Frontend: {url} (Vite dev server)")
    else:
        # Production mode: build frontend, serve from FastAPI
        build_frontend()
        url = f"http://localhost:{args.port}"

    if not args.no_browser:
        open_browser(url, delay=3.0)

    print(f"\n  Starting backend server...")
    print(f"  Press Ctrl+C to stop\n")

    # Set environment variable for config
    os.environ["PORT"] = str(args.port)
    os.environ["HOST"] = args.host

    # Start FastAPI with uvicorn
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=args.host,
        port=args.port,
        reload=args.dev,
        log_level="info",
        workers=1,  # Must be 1 for shared state_manager singleton
    )


if __name__ == "__main__":
    # Add project root to Python path
    sys.path.insert(0, str(ROOT))
    main()
