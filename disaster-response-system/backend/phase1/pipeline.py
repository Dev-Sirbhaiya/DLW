"""Phase 1 pipeline orchestrator — video → 3D reconstruction + 2D floor plan.

Supports multiple reconstruction models for both 3D and 2D:

3D Models (ranked):
  1. nerfstudio_splatfacto — Best overall: photorealistic + complete geometry
  2. gaussian_splatting    — State-of-art visual quality (3D Gaussian Splatting)
  3. pointcloud            — Fast: COLMAP + Depth Anything → PLY

2D Models (ranked):
  1. nerfstudio_projection — Best: Nerfstudio 3D → project → perfect 2D floor plan
  2. neural_floorplan      — Neural wall/door/room detection
  3. open3d_ransac         — Engineering standard: depth → RANSAC → occupancy grid

Build Modes:
  - 3d_only  — Only build 3D reconstruction
  - 2d_only  — Only build 2D floor plan
  - both     — Build both 3D and 2D
"""
import asyncio
import json
import logging
import uuid
from pathlib import Path
from typing import Callable, Awaitable

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, float, str], Awaitable[None]]


async def run_phase1_pipeline(
    video_path: str,
    session_id: str,
    session_dir: str,
    progress_cb: ProgressCallback,
    build_mode: str = "both",
    model_3d: str = "nerfstudio_splatfacto",
    model_2d: str = "nerfstudio_projection",
    quality: str = "high",
) -> dict:
    """
    Full Phase 1 pipeline: video → frames → depth → COLMAP → 3D/2D reconstruction.

    Args:
        video_path: Path to input video file
        session_id: Unique session identifier
        session_dir: Directory to store all session data
        progress_cb: Async callback(stage, pct, message)
        build_mode: "3d_only" | "2d_only" | "both"
        model_3d: "nerfstudio_splatfacto" | "gaussian_splatting" | "pointcloud"
        model_2d: "nerfstudio_projection" | "neural_floorplan" | "open3d_ransac"
        quality: "fast" | "medium" | "high" | "ultra"

    Returns:
        metadata dict with paths and info
    """
    import numpy as np
    from backend.config import (
        Reconstruction3DModel, Reconstruction2DModel, BuildMode,
    )

    # Validate enums
    try:
        build_mode_enum = BuildMode(build_mode)
    except ValueError:
        build_mode_enum = BuildMode.BOTH

    try:
        model_3d_enum = Reconstruction3DModel(model_3d)
    except ValueError:
        model_3d_enum = Reconstruction3DModel.NERFSTUDIO_SPLATFACTO

    try:
        model_2d_enum = Reconstruction2DModel(model_2d)
    except ValueError:
        model_2d_enum = Reconstruction2DModel.NERFSTUDIO_PROJECTION

    build_3d = build_mode_enum in (BuildMode.ONLY_3D, BuildMode.BOTH)
    build_2d = build_mode_enum in (BuildMode.ONLY_2D, BuildMode.BOTH)

    session_path = Path(session_dir)
    session_path.mkdir(parents=True, exist_ok=True)

    metadata = {
        "session_id": session_id,
        "video_path": video_path,
        "status": "processing",
        "build_mode": build_mode_enum.value,
        "model_3d": model_3d_enum.value,
        "model_2d": model_2d_enum.value,
        "quality": quality,
    }

    try:
        # ══════════════════════════════════════════════════════════════════
        # Step 1: Extract frames
        # ══════════════════════════════════════════════════════════════════
        await progress_cb("extracting_frames", 0.0, "Extracting video frames...")
        from backend.phase1.video_ingest import extract_frames
        from backend.config import FRAME_TARGET_FPS, FRAME_BLUR_THRESHOLD, FRAME_MOTION_THRESHOLD

        frames = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: extract_frames(
                video_path, session_dir,
                target_fps=FRAME_TARGET_FPS,
                blur_threshold=FRAME_BLUR_THRESHOLD,
                motion_threshold=FRAME_MOTION_THRESHOLD,
            )
        )
        await progress_cb("extracting_frames", 1.0, f"Extracted {len(frames)} frames")

        if not frames:
            raise ValueError("No frames extracted from video")

        images_dir = str(session_path / "frames")

        # ══════════════════════════════════════════════════════════════════
        # Step 2: COLMAP SfM (required for all quality 3D models)
        # ══════════════════════════════════════════════════════════════════
        await progress_cb("colmap_sfm", 0.0, "Running Structure-from-Motion (COLMAP)...")
        from backend.phase1.colmap_runner import ColmapRunner
        colmap = ColmapRunner()
        cameras = None
        colmap_points = None
        colmap_dir = str(session_path / "colmap")

        if colmap.is_available():
            cameras = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: colmap.run_full_pipeline(images_dir, colmap_dir)
            )
            if cameras:
                txt_dir = str(session_path / "colmap" / "sparse_txt")
                colmap_points = colmap.read_points3d(txt_dir)
                metadata["cameras"] = cameras
                logger.info(
                    f"COLMAP: {len(cameras)} cameras, "
                    f"{len(colmap_points) if colmap_points is not None else 0} points"
                )
        else:
            logger.warning("COLMAP unavailable — SfM skipped. Only pointcloud model will work.")

        await progress_cb(
            "colmap_sfm", 1.0,
            "SfM complete" if cameras else "SfM skipped (COLMAP not found)"
        )

        # ══════════════════════════════════════════════════════════════════
        # Step 3: Depth estimation (needed for pointcloud 3D and 2D models)
        # ══════════════════════════════════════════════════════════════════
        needs_depth = (
            (build_3d and model_3d_enum == Reconstruction3DModel.POINTCLOUD)
            or (build_2d and model_2d_enum in (
                Reconstruction2DModel.OPEN3D_RANSAC,
                Reconstruction2DModel.NEURAL_FLOORPLAN
            ))
        )

        depth_clouds = []
        depth_maps = []

        # Get intrinsics
        from backend.phase1.video_ingest import estimate_default_intrinsics
        if cameras:
            cam_id = list(cameras.keys())[0]
            intrinsics = cameras[cam_id]
        else:
            intrinsics = estimate_default_intrinsics(frames[0])
        metadata["intrinsics"] = intrinsics

        if needs_depth:
            await progress_cb("depth_estimation", 0.0, "Estimating depth per frame...")
            from backend.models_loader import depth_model

            frames_to_process = frames[::max(1, len(frames) // 50)][:50]

            for i, frame_path in enumerate(frames_to_process):
                try:
                    depth = await asyncio.get_event_loop().run_in_executor(
                        None, lambda fp=frame_path: depth_model.predict_depth(fp)
                    )
                    depth_maps.append(depth)

                    # Build point clouds for pointcloud model
                    if build_3d and model_3d_enum == Reconstruction3DModel.POINTCLOUD:
                        scale = 1.0
                        if colmap_points is not None and len(colmap_points) > 0:
                            from backend.phase1.point_cloud_builder import estimate_scale_from_colmap
                            raw_cloud = await asyncio.get_event_loop().run_in_executor(
                                None,
                                lambda fp=frame_path, d=depth: depth_model.unproject_to_pointcloud(
                                    fp, d, intrinsics, scale_factor=1.0
                                )
                            )
                            if len(depth_clouds) == 0 and raw_cloud is not None:
                                scale = estimate_scale_from_colmap(colmap_points, raw_cloud)

                        cloud = await asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda fp=frame_path, d=depth, s=scale: depth_model.unproject_to_pointcloud(
                                fp, d, intrinsics, scale_factor=s
                            )
                        )
                        if cloud is not None and len(cloud) > 0:
                            depth_clouds.append(cloud)

                except Exception as e:
                    logger.debug(f"Depth failed for {frame_path}: {e}")
                    depth_maps.append(None)

                await progress_cb(
                    "depth_estimation", (i + 1) / len(frames_to_process),
                    f"Depth: {i+1}/{len(frames_to_process)} frames"
                )

            await progress_cb("depth_estimation", 1.0, f"Depth complete: {len(depth_clouds)} clouds")
        else:
            await progress_cb("depth_estimation", 1.0, "Depth estimation skipped (not needed for selected model)")

        # ══════════════════════════════════════════════════════════════════
        # Step 4: Semantic segmentation
        # ══════════════════════════════════════════════════════════════════
        await progress_cb("semantic_segmentation", 0.0, "Detecting doors, windows, furniture...")
        from backend.phase1.semantic_seg import segment_frames

        semantics_results = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: segment_frames(frames, max_frames=20)
        )

        semantics_path = str(session_path / "semantics.json")
        with open(semantics_path, "w") as f:
            json.dump(semantics_results, f, indent=2)

        metadata["semantics_path"] = semantics_path
        total_passable = sum(
            1 for r in semantics_results
            for d in r.get("detections", [])
            if d.get("is_passable")
        )
        await progress_cb("semantic_segmentation", 1.0, f"Found {total_passable} passable zones")

        # ══════════════════════════════════════════════════════════════════
        # Step 5: 3D Reconstruction
        # ══════════════════════════════════════════════════════════════════
        nerfstudio_config_path = None
        pcd = None
        floor_normal = None
        floor_d = None

        if build_3d:
            if model_3d_enum == Reconstruction3DModel.NERFSTUDIO_SPLATFACTO:
                # ── Nerfstudio Splatfacto (BEST) ───────────────────────────
                await progress_cb("reconstruction_3d", 0.0,
                    f"Training Nerfstudio Splatfacto ({quality} quality)...")

                from backend.phase1.nerf_runner import run_splatfacto, is_nerfstudio_available

                if is_nerfstudio_available() and cameras:
                    nerf_result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: run_splatfacto(
                            colmap_dir,
                            images_dir,
                            str(session_path / "nerfstudio"),
                            quality=quality,
                        )
                    )
                    if nerf_result:
                        metadata["baseline_ply"] = nerf_result["ply_path"]
                        metadata["reconstruction_method"] = "nerfstudio_splatfacto"
                        metadata["num_points"] = nerf_result.get("num_points", 0)
                        nerfstudio_config_path = nerf_result.get("config_path")
                        if "splat_path" in nerf_result:
                            metadata["splat_path"] = nerf_result["splat_path"]

                        # Load PLY for floor detection (needed for 2D and phase2)
                        pcd, floor_normal, floor_d = await _load_ply_with_floor(
                            nerf_result["ply_path"]
                        )
                        await progress_cb("reconstruction_3d", 1.0,
                            f"Splatfacto complete: {nerf_result.get('num_points', 0)} points")
                    else:
                        logger.warning("Splatfacto failed — falling back to pointcloud")
                        model_3d_enum = Reconstruction3DModel.POINTCLOUD
                else:
                    logger.warning("Nerfstudio unavailable or no COLMAP — falling back to pointcloud")
                    model_3d_enum = Reconstruction3DModel.POINTCLOUD

            if model_3d_enum == Reconstruction3DModel.GAUSSIAN_SPLATTING:
                # ── 3D Gaussian Splatting ──────────────────────────────────
                await progress_cb("reconstruction_3d", 0.0,
                    "Training 3D Gaussian Splatting (state-of-art quality)...")

                from backend.phase1.gaussian_splat_runner import (
                    run_gaussian_splatting, is_available as gs_available
                )

                if gs_available() and cameras:
                    gs_result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: run_gaussian_splatting(
                            colmap_dir,
                            images_dir,
                            str(session_path / "gaussian_splatting"),
                        )
                    )
                    if gs_result:
                        metadata["baseline_ply"] = gs_result["ply_path"]
                        metadata["reconstruction_method"] = "gaussian_splatting"
                        metadata["num_gaussians"] = gs_result.get("num_gaussians", 0)
                        metadata["gs_method"] = gs_result.get("method", "unknown")

                        pcd, floor_normal, floor_d = await _load_ply_with_floor(
                            gs_result["ply_path"]
                        )
                        await progress_cb("reconstruction_3d", 1.0,
                            f"Gaussian Splatting: {gs_result.get('num_gaussians', 0)} splats")
                    else:
                        logger.warning("Gaussian Splatting failed — falling back to pointcloud")
                        model_3d_enum = Reconstruction3DModel.POINTCLOUD
                else:
                    logger.warning("Gaussian Splatting unavailable — falling back to pointcloud")
                    model_3d_enum = Reconstruction3DModel.POINTCLOUD

            if model_3d_enum == Reconstruction3DModel.POINTCLOUD:
                # ── Classic pointcloud (COLMAP + Depth) ────────────────────
                await progress_cb("reconstruction_3d", 0.0, "Building point cloud (COLMAP + Depth)...")

                # Ensure depth was computed
                if not depth_clouds and not colmap_points:
                    # Need to run depth estimation
                    from backend.models_loader import depth_model
                    frames_to_process = frames[::max(1, len(frames) // 50)][:50]
                    for i, frame_path in enumerate(frames_to_process):
                        try:
                            depth = await asyncio.get_event_loop().run_in_executor(
                                None, lambda fp=frame_path: depth_model.predict_depth(fp)
                            )
                            cloud = await asyncio.get_event_loop().run_in_executor(
                                None,
                                lambda fp=frame_path, d=depth: depth_model.unproject_to_pointcloud(
                                    fp, d, intrinsics, scale_factor=1.0
                                )
                            )
                            if cloud is not None and len(cloud) > 0:
                                depth_clouds.append(cloud)
                                depth_maps.append(depth)
                        except Exception as e:
                            logger.debug(f"Depth failed: {e}")

                from backend.phase1.point_cloud_builder import (
                    build_fused_pointcloud, compute_pcd_centroid
                )

                baseline_ply = str(session_path / "baseline.ply")
                pcd, floor_normal, floor_d = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: build_fused_pointcloud(
                        depth_clouds, colmap_points, baseline_ply
                    )
                )

                centroid = compute_pcd_centroid(pcd)
                metadata.update({
                    "baseline_ply": baseline_ply,
                    "reconstruction_method": "pointcloud",
                    "pcd_centroid": centroid.tolist(),
                    "pcd_points": len(pcd.points),
                    "scale_m_per_unit": 1.0,
                })
                await progress_cb("reconstruction_3d", 1.0,
                    f"Point cloud: {len(pcd.points)} points")

            # Add floor info to metadata
            if floor_normal is not None:
                metadata["floor_normal"] = floor_normal.tolist()
                metadata["floor_d"] = float(floor_d)
                if pcd is not None:
                    from backend.phase1.point_cloud_builder import compute_pcd_centroid
                    metadata["pcd_centroid"] = compute_pcd_centroid(pcd).tolist()
                    metadata["scale_m_per_unit"] = 1.0

        # ══════════════════════════════════════════════════════════════════
        # Step 6: 2D Floor Plan
        # ══════════════════════════════════════════════════════════════════
        if build_2d:
            if model_2d_enum == Reconstruction2DModel.NERFSTUDIO_PROJECTION:
                # ── Nerfstudio → project → 2D (BEST) ──────────────────────
                await progress_cb("reconstruction_2d", 0.0,
                    "Generating 2D floor plan from Nerfstudio model...")

                from backend.phase1.nerf_runner import (
                    export_2d_from_nerfstudio, is_nerfstudio_available
                )

                fp_result = None

                # Use existing nerfstudio config if available
                if nerfstudio_config_path and is_nerfstudio_available():
                    fp_result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: export_2d_from_nerfstudio(
                            nerfstudio_config_path,
                            str(session_path / "floorplan_ns"),
                        )
                    )
                elif "baseline_ply" in metadata:
                    # We have a PLY but no nerfstudio config — project PLY directly
                    from backend.phase1.nerf_runner import _project_nerfstudio_pcd_to_2d
                    fp_result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: _project_nerfstudio_pcd_to_2d(
                            metadata["baseline_ply"],
                            str(session_path / "floorplan_ns"),
                        )
                    )

                if fp_result:
                    floorplan_path = str(session_path / "floorplan.json")
                    with open(floorplan_path, "w") as f:
                        json.dump(fp_result, f)
                    metadata["floorplan_path"] = floorplan_path
                    metadata["floorplan_meta"] = {
                        "source": "nerfstudio_projection",
                        "grid_w": fp_result.get("grid_w"),
                        "grid_h": fp_result.get("grid_h"),
                    }
                    await progress_cb("reconstruction_2d", 1.0, "Nerfstudio 2D floor plan ready")
                else:
                    logger.warning("Nerfstudio 2D failed — falling back to neural_floorplan")
                    model_2d_enum = Reconstruction2DModel.NEURAL_FLOORPLAN

            if model_2d_enum == Reconstruction2DModel.NEURAL_FLOORPLAN:
                # ── Neural floorplan ───────────────────────────────────────
                await progress_cb("reconstruction_2d", 0.0,
                    "Running neural floor plan reconstruction...")

                from backend.phase1.neural_floorplan import generate_neural_floorplan

                # Ensure we have depth maps
                if not depth_maps:
                    from backend.models_loader import depth_model
                    sample_frames = frames[::max(1, len(frames) // 20)][:20]
                    for fp in sample_frames:
                        try:
                            d = await asyncio.get_event_loop().run_in_executor(
                                None, lambda f=fp: depth_model.predict_depth(f)
                            )
                            depth_maps.append(d)
                        except Exception:
                            depth_maps.append(None)
                    frames_for_fp = sample_frames
                else:
                    frames_for_fp = frames[::max(1, len(frames) // 50)][:len(depth_maps)]

                floorplan_path = str(session_path / "floorplan.json")
                fp_result = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: generate_neural_floorplan(
                        frames_for_fp,
                        depth_maps,
                        intrinsics,
                        semantics_results,
                        floorplan_path,
                    )
                )

                metadata["floorplan_path"] = floorplan_path
                metadata["floorplan_meta"] = {
                    "source": "neural_floorplan",
                    "grid_w": fp_result.get("grid_w"),
                    "grid_h": fp_result.get("grid_h"),
                    "rooms": len(fp_result.get("rooms", [])),
                }
                await progress_cb("reconstruction_2d", 1.0,
                    f"Neural floor plan ready: {len(fp_result.get('rooms', []))} rooms detected")

            if model_2d_enum == Reconstruction2DModel.OPEN3D_RANSAC:
                # ── Open3D + RANSAC (classic) ──────────────────────────────
                await progress_cb("reconstruction_2d", 0.0,
                    "Generating floor plan (Open3D + RANSAC)...")

                # Need a point cloud for this method
                if pcd is None and "baseline_ply" in metadata:
                    import open3d as o3d
                    pcd = o3d.io.read_point_cloud(metadata["baseline_ply"])
                    if floor_normal is None:
                        from backend.phase1.point_cloud_builder import _detect_floor_plane
                        floor_normal, floor_d = _detect_floor_plane(pcd)

                if pcd is not None and floor_normal is not None:
                    from backend.phase1.floorplan_generator import generate_floorplan

                    floorplan_path = str(session_path / "floorplan.json")
                    fp_meta = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: generate_floorplan(
                            pcd=pcd,
                            floor_normal=floor_normal,
                            floor_d=floor_d,
                            semantics_results=semantics_results,
                            output_path=floorplan_path,
                        )
                    )
                    metadata["floorplan_path"] = floorplan_path
                    metadata["floorplan_meta"] = fp_meta
                    await progress_cb("reconstruction_2d", 1.0, "RANSAC floor plan ready")
                else:
                    # No point cloud available — fall back to neural
                    logger.warning("No point cloud for RANSAC — using neural floorplan")
                    from backend.phase1.neural_floorplan import generate_neural_floorplan

                    if not depth_maps:
                        from backend.models_loader import depth_model
                        sample = frames[::max(1, len(frames) // 20)][:20]
                        for fp in sample:
                            try:
                                d = await asyncio.get_event_loop().run_in_executor(
                                    None, lambda f=fp: depth_model.predict_depth(f)
                                )
                                depth_maps.append(d)
                            except Exception:
                                depth_maps.append(None)
                        frames_for_fp = sample
                    else:
                        frames_for_fp = frames[::max(1, len(frames) // 50)][:len(depth_maps)]

                    floorplan_path = str(session_path / "floorplan.json")
                    fp_result = await asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: generate_neural_floorplan(
                            frames_for_fp, depth_maps,
                            intrinsics, semantics_results,
                            floorplan_path,
                        )
                    )
                    metadata["floorplan_path"] = floorplan_path
                    metadata["floorplan_meta"] = {"source": "neural_fallback"}
                    await progress_cb("reconstruction_2d", 1.0, "Floor plan ready (neural fallback)")

        # ══════════════════════════════════════════════════════════════════
        # Step 7: Save metadata and finalize
        # ══════════════════════════════════════════════════════════════════
        metadata["status"] = "complete"
        metadata_path = str(session_path / "metadata.json")
        with open(metadata_path, "w") as f:
            json.dump(metadata, f, indent=2)

        # Copy PLY to standard location if not already there
        if "baseline_ply" in metadata:
            standard_ply = str(session_path / "baseline.ply")
            if metadata["baseline_ply"] != standard_ply:
                import shutil
                shutil.copy2(metadata["baseline_ply"], standard_ply)
                metadata["baseline_ply"] = standard_ply

        # Update coordinate aligner with floor plane info
        from backend.fusion.coordinate_aligner import coordinate_aligner
        coordinate_aligner.configure_from_metadata(metadata)

        # Notify state manager
        from backend.fusion.state_manager import state_manager
        ply_path = metadata.get("baseline_ply")
        fp_path = metadata.get("floorplan_path")
        if ply_path:
            await state_manager.set_baseline(session_id, ply_path, fp_path, metadata)

        logger.info(
            f"Phase 1 complete for session {session_id}: "
            f"3D={model_3d_enum.value}, 2D={model_2d_enum.value}, "
            f"mode={build_mode_enum.value}"
        )
        return metadata

    except Exception as e:
        logger.error(f"Phase 1 pipeline failed: {e}", exc_info=True)
        metadata["status"] = "failed"
        metadata["error"] = str(e)
        await progress_cb("error", 0.0, f"Error: {e}")
        return metadata


async def _load_ply_with_floor(ply_path: str):
    """Load a PLY file and detect floor plane"""
    import numpy as np

    try:
        import open3d as o3d
        pcd = o3d.io.read_point_cloud(ply_path)

        if len(pcd.points) < 10:
            return pcd, np.array([0.0, 1.0, 0.0]), 0.0

        # Floor detection via RANSAC
        plane_model, _ = pcd.segment_plane(
            distance_threshold=0.03, ransac_n=3, num_iterations=3000
        )
        a, b, c, d = plane_model
        normal = np.array([a, b, c])
        normal = normal / np.linalg.norm(normal)
        if normal[1] < 0:
            normal = -normal
            d = -d

        return pcd, normal, float(d)

    except Exception as e:
        logger.warning(f"Failed to load PLY for floor detection: {e}")
        return None, np.array([0.0, 1.0, 0.0]), 0.0


def get_available_models() -> dict:
    """Return which models are currently available on this system"""
    from backend.phase1.nerf_runner import is_nerfstudio_available
    from backend.phase1.gaussian_splat_runner import is_available as gs_available
    from backend.phase1.colmap_runner import ColmapRunner
    from backend.config import USE_GPU

    colmap = ColmapRunner()

    available_3d = []
    available_2d = []

    # 3D models
    if is_nerfstudio_available() and USE_GPU:
        available_3d.append({
            "id": "nerfstudio_splatfacto",
            "name": "Nerfstudio + Splatfacto",
            "description": "Best overall: photorealistic quality + complete geometry",
            "requires_gpu": True,
            "requires_colmap": True,
            "rank": 1,
        })

    if gs_available() and USE_GPU:
        available_3d.append({
            "id": "gaussian_splatting",
            "name": "3D Gaussian Splatting",
            "description": "State-of-the-art visual quality, extremely realistic",
            "requires_gpu": True,
            "requires_colmap": True,
            "rank": 2,
        })

    # Pointcloud always available (depth model + optional COLMAP)
    available_3d.append({
        "id": "pointcloud",
        "name": "Point Cloud (COLMAP + Depth)",
        "description": "Fast reconstruction using depth estimation. Works on CPU.",
        "requires_gpu": False,
        "requires_colmap": False,
        "rank": 3,
    })

    # 2D models
    if is_nerfstudio_available() and USE_GPU:
        available_2d.append({
            "id": "nerfstudio_projection",
            "name": "Nerfstudio → 2D Projection",
            "description": "Best accuracy: full 3D reconstruction projected to perfect 2D floor plan",
            "requires_gpu": True,
            "requires_colmap": True,
            "rank": 1,
        })

    available_2d.append({
        "id": "neural_floorplan",
        "name": "Neural Floor Plan",
        "description": "Neural wall/door/room detection with Manhattan regularization",
        "requires_gpu": False,
        "requires_colmap": False,
        "rank": 2,
    })

    available_2d.append({
        "id": "open3d_ransac",
        "name": "Open3D + RANSAC",
        "description": "Engineering standard: depth → point cloud → RANSAC floor plane → grid",
        "requires_gpu": False,
        "requires_colmap": False,
        "rank": 3,
    })

    return {
        "models_3d": available_3d,
        "models_2d": available_2d,
        "has_gpu": USE_GPU,
        "has_colmap": colmap.is_available(),
        "has_nerfstudio": is_nerfstudio_available(),
        "has_gaussian_splatting": gs_available(),
    }
