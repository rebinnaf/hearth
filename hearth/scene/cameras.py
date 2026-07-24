"""Shared scene composable: the tiled camera rig + camera-pose randomization.

Extracted verbatim from `lift_cup/env.py` (the `_look_at_quat` helper, `CamCfg`,
and the L353-394 camera block). Robot-agnostic. Reads HEARTH_CAMERAS /
HEARTH_CAM_RES exactly as before so run-time overrides keep working.
"""

from __future__ import annotations

import os

import isaaclab.sim as sim_utils
import torch
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.sensors import TiledCameraCfg
from isaaclab.utils import configclass
from isaaclab.utils.math import quat_from_matrix

from hearth.scene import events as hearth_events


@configclass
class CamCfg:
    """Camera tunables. 256 = policy-training standard (ACT/diffusion-policy
    input sizes); bump to 512 for human-facing showcase sets — expect a
    significant eps/hr hit (3-4x the pixels) and ~4x intermediate size.
    Override per run without code edits: HEARTH_CAM_RES=512 (or
    `run_grasp.py --cam_res 512`)."""

    width: int = 256
    height: int = 256


CAM = CamCfg()


def _look_at_quat(eye, target, up=(0.0, 0.0, 1.0)):
    """Quaternion (wxyz) for a camera at `eye` looking at `target` ("world" convention: +X forward)."""
    eye_t, tgt_t, up_t = (torch.tensor(v, dtype=torch.float64) for v in (eye, target, up))
    f = tgt_t - eye_t
    f = f / f.norm()
    left = torch.cross(up_t, f, dim=-1)
    left = left / left.norm()
    u = torch.cross(f, left, dim=-1)
    return tuple(quat_from_matrix(torch.stack([f, left, u], dim=1)).tolist())


def add_cameras(env_cfg, rand, cam=CAM):
    """Front/side tiled cameras + per-episode camera-pose jitter (was env.py L353-394)."""
    # HEARTH_CAMERAS=0/1/2 (default 2) — mainly for throughput comparison runs
    _num_cams = int(os.environ.get("HEARTH_CAMERAS", "2"))
    _cam_res = int(os.environ.get("HEARTH_CAM_RES", "0"))
    _cam_kwargs = dict(
        data_types=["rgb", "distance_to_image_plane"],
        width=_cam_res or cam.width,
        height=_cam_res or cam.height,
        spawn=sim_utils.PinholeCameraCfg(
            focal_length=18.0, focus_distance=400.0, clipping_range=(0.1, 5.0)
        ),
    )
    if _num_cams >= 1:
        env_cfg.scene.cam_front = TiledCameraCfg(
            prim_path="{ENV_REGEX_NS}/CamFront",
            offset=TiledCameraCfg.OffsetCfg(
                pos=(1.15, -0.35, 0.55),
                rot=_look_at_quat((1.15, -0.35, 0.55), (0.45, 0.0, 0.05)),
                convention="world",
            ),
            **_cam_kwargs,
        )
    if _num_cams >= 2:
        env_cfg.scene.cam_side = TiledCameraCfg(
            prim_path="{ENV_REGEX_NS}/CamSide",
            offset=TiledCameraCfg.OffsetCfg(
                pos=(0.55, 0.85, 0.45),
                rot=_look_at_quat((0.55, 0.85, 0.45), (0.5, 0.0, 0.08)),
                convention="world",
            ),
            **_cam_kwargs,
        )
    if _num_cams >= 1:
        env_cfg.events.camera_pose = EventTerm(
            func=hearth_events.randomize_camera_pose,
            mode="reset",
            params={
                "sensor_names": ["cam_front", "cam_side"][:_num_cams],
                "pos_jitter_m": rand.cam_pos_jitter_m,
                "rot_jitter_deg": rand.cam_rot_jitter_deg,
            },
        )
    return _num_cams
