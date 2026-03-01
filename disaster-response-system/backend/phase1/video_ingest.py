"""Video frame extraction with blur and motion filtering"""
import cv2
import numpy as np
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_frames(
    video_path: str,
    session_dir: str,
    target_fps: float = 2.0,
    blur_threshold: float = 50.0,
    motion_threshold: float = 1.0,
    max_frames: int = 300,
) -> list[str]:
    """
    Extract quality frames from video at target_fps.
    Filters blurry frames and frames with too little motion (duplicates).

    Returns list of saved frame paths.
    """
    frames_dir = Path(session_dir) / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")

    source_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_interval = max(1, int(source_fps / target_fps))

    logger.info(f"Video: {source_fps:.1f}fps, {total_frames} frames, extracting every {frame_interval} frames")

    kept_frames = []
    frame_idx = 0
    prev_gray = None

    while cap.isOpened() and len(kept_frames) < max_frames:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % frame_interval == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Blur check — Laplacian variance
            blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()
            if blur_score < blur_threshold:
                frame_idx += 1
                continue

            # Motion check — only if we have a previous frame
            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray, gray, None,
                    pyr_scale=0.5, levels=3, winsize=15,
                    iterations=3, poly_n=5, poly_sigma=1.2,
                    flags=0
                )
                motion = float(np.mean(np.abs(flow)))
                if motion < motion_threshold:
                    frame_idx += 1
                    continue

            # Resize to max 1080p to avoid memory issues
            h, w = frame.shape[:2]
            if max(h, w) > 1920:
                scale = 1920 / max(h, w)
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
                gray = cv2.resize(gray, (int(w * scale), int(h * scale)))

            output_path = str(frames_dir / f"frame_{frame_idx:06d}.jpg")
            cv2.imwrite(output_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            kept_frames.append(output_path)
            prev_gray = gray
            logger.debug(f"Kept frame {frame_idx}: blur={blur_score:.1f}")

        frame_idx += 1

    cap.release()
    logger.info(f"Extracted {len(kept_frames)} frames from {total_frames} total")
    return kept_frames


def capture_webcam_frames(
    session_dir: str,
    camera_index: int = 0,
    duration_seconds: float = 30.0,
    target_fps: float = 2.0,
) -> list[str]:
    """
    Capture frames from webcam for specified duration.
    User should walk around the room during capture.
    """
    frames_dir = Path(session_dir) / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(camera_index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    if not cap.isOpened():
        raise ValueError(f"Cannot open camera {camera_index}")

    import time
    start_time = time.time()
    frame_interval = 1.0 / target_fps
    next_capture = start_time
    kept_frames = []
    prev_gray = None

    logger.info(f"Capturing webcam for {duration_seconds}s...")

    while time.time() - start_time < duration_seconds:
        ret, frame = cap.read()
        if not ret:
            break

        now = time.time()
        if now >= next_capture:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            blur_score = cv2.Laplacian(gray, cv2.CV_64F).var()

            if blur_score >= 30.0:
                frame_path = str(frames_dir / f"frame_{len(kept_frames):06d}.jpg")
                cv2.imwrite(frame_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                kept_frames.append(frame_path)
                prev_gray = gray

            next_capture += frame_interval

    cap.release()
    logger.info(f"Captured {len(kept_frames)} frames from webcam")
    return kept_frames


def estimate_default_intrinsics(image_path: str) -> dict:
    """Estimate reasonable default camera intrinsics from image dimensions"""
    import cv2
    img = cv2.imread(image_path)
    h, w = img.shape[:2]
    # Assume ~70-degree horizontal FOV (typical for smartphones/webcams)
    import math
    fov_h = math.radians(70)
    fx = (w / 2) / math.tan(fov_h / 2)
    return {"fx": fx, "fy": fx, "cx": w / 2, "cy": h / 2, "w": w, "h": h}
