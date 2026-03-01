"""FastAPI application entry point"""
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from backend.config import SESSIONS_DIR, ESP32_TCP_PORT, DEBUG
from backend.api import video, camera, esp32, model, session, ws
from backend.fusion.state_manager import state_manager
from backend.phase2.tcp_server import ESP32TCPServer

logging.basicConfig(
    level=logging.DEBUG if DEBUG else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# Global TCP server instance
esp32_tcp_server: ESP32TCPServer | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle"""
    global esp32_tcp_server

    # Start ESP32 TCP server
    esp32_tcp_server = ESP32TCPServer(port=ESP32_TCP_PORT)
    asyncio.create_task(esp32_tcp_server.start())
    logger.info(f"ESP32 TCP server listening on port {ESP32_TCP_PORT}")

    yield

    # Shutdown
    if esp32_tcp_server:
        await esp32_tcp_server.stop()
    logger.info("Server shutdown complete")


app = FastAPI(
    title="Disaster Response Spatial Awareness System",
    description="Two-phase disaster response: video→3D reconstruction + ESP32 WiFi CSI sensing",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routers
app.include_router(video.router, prefix="/api/video", tags=["video"])
app.include_router(camera.router, prefix="/api/camera", tags=["camera"])
app.include_router(esp32.router, prefix="/api/esp32", tags=["esp32"])
app.include_router(model.router, prefix="/api/model", tags=["model"])
app.include_router(session.router, prefix="/api/sessions", tags=["sessions"])
app.include_router(ws.router, tags=["websocket"])

# Serve session data files (PLY, JSON)
app.mount("/data", StaticFiles(directory=str(SESSIONS_DIR.parent)), name="data")

# Serve frontend static build if it exists
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "mode": state_manager.mode,
        "esp32_nodes": len(state_manager.nodes),
        "has_baseline": state_manager.has_baseline,
    }
