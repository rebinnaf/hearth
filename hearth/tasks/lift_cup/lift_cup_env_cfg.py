"""Hearth-Lift-Cup-v0: a Franka arm lifts a cup off a table.

Adapted from isaaclab_tasks manager_based/manipulation/lift (v2.3.2). We inherit
`LiftEnvCfg` and reuse its `mdp` module rather than copying it — library code is
never modified. Action space is IK-Abs (8-dim: EE position + quaternion + gripper),
matching the lift_cube_sm.py state machine we model the Day-4 controller on.
"""

import glob
import math
import os

import torch

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
from isaaclab.sensors import TiledCameraCfg
from isaaclab.utils.math import quat_from_matrix
from isaaclab.controllers.differential_ik_cfg import DifferentialIKControllerCfg
from isaaclab.envs.mdp.actions.actions_cfg import DifferentialInverseKinematicsActionCfg
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.sensors import FrameTransformerCfg
from isaaclab.sensors.frame_transformer.frame_transformer_cfg import OffsetCfg
from isaaclab.sim.schemas.schemas_cfg import MassPropertiesCfg, RigidBodyPropertiesCfg
from isaaclab.sim.spawners.from_files.from_files_cfg import UsdFileCfg
from isaaclab.utils import configclass

from pathlib import Path

# repo root (this file: <root>/hearth/tasks/lift_cup/lift_cup_env_cfg.py)
_REPO_ROOT = Path(__file__).resolve().parents[3]

from isaaclab_tasks.manager_based.manipulation.lift import mdp
from isaaclab_tasks.manager_based.manipulation.lift.lift_env_cfg import LiftEnvCfg

from hearth.tasks.lift_cup import events as hearth_events
from hearth.tasks.lift_cup.randomization import RandomizationCfg

from isaaclab.markers.config import FRAME_MARKER_CFG  # isort: skip
from isaaclab_assets.robots.franka import FRANKA_PANDA_HIGH_PD_CFG  # isort: skip


@configclass
class CupCfg:
    """Cup asset tunables (Day 3-4 knobs live here, not inline)."""

    # our wrapper asset: YCB mug reference + physics layered on top
    # (built by hearth/scripts/build_cup_asset.py — bundled YCB USDs are visual-only)
    usd_path: str = str(_REPO_ROOT / "assets" / "cup" / "cup.usd")
    # spawn pose: on the table, inside the Franka's comfortable IK zone
    # low spawn = short drop: a taller drop tips the (top-light, handle-off-center)
    # mug on ~25% of landings
    pos: tuple[float, float, float] = (0.5, 0.0, 0.036)
    rot: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
    # SM_Mug_A2 body is ~9.2 cm wide at scale 1; 0.65 gives ~6 cm (gripper opens 8 cm)
    scale: tuple[float, float, float] = (0.65, 0.65, 0.65)
    mass_kg: float = 0.3


@configclass
class CamCfg:
    """Camera tunables. 256 = policy-training standard (ACT/diffusion-policy
    input sizes); bump to 512 for human-facing showcase sets — expect a
    significant eps/hr hit (3-4x the pixels) and ~4x intermediate size.
    Override per run without code edits: HEARTH_CAM_RES=512 (or
    `run_grasp.py --cam_res 512`)."""

    width: int = 256
    height: int = 256


CUP = CupCfg()
RAND = RandomizationCfg()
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


@configclass
class HearthLiftCupEnvCfg(LiftEnvCfg):
    """Franka + cup lift environment (IK-Abs actions)."""

    def __post_init__(self):
        super().__post_init__()

        # full grasp sequence + 60-step hold doesn't fit the default 5 s
        self.episode_length_s = 8.0

        # camera hygiene: no debug gizmos in training images, no neighbor envs in frame
        self.commands.object_pose.debug_vis = False
        self.scene.env_spacing = 4.0

        # robot: stiffer PD gains so differential-IK tracking stays tight
        self.scene.robot = FRANKA_PANDA_HIGH_PD_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot")

        # actions: absolute EE pose via differential IK + binary gripper
        self.actions.arm_action = DifferentialInverseKinematicsActionCfg(
            asset_name="robot",
            joint_names=["panda_joint.*"],
            body_name="panda_hand",
            controller=DifferentialIKControllerCfg(
                command_type="pose", use_relative_mode=False, ik_method="dls"
            ),
            body_offset=DifferentialInverseKinematicsActionCfg.OffsetCfg(pos=[0.0, 0.0, 0.107]),
        )
        self.actions.gripper_action = mdp.BinaryJointPositionActionCfg(
            asset_name="robot",
            joint_names=["panda_finger.*"],
            open_command_expr={"panda_finger_.*": 0.04},
            close_command_expr={"panda_finger_.*": 0.0},
        )
        self.commands.object_pose.body_name = "panda_hand"

        # object: the cup
        self.scene.object = RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/Object",
            init_state=RigidObjectCfg.InitialStateCfg(pos=list(CUP.pos), rot=list(CUP.rot)),
            spawn=UsdFileCfg(
                usd_path=CUP.usd_path,
                scale=CUP.scale,
                mass_props=MassPropertiesCfg(mass=CUP.mass_kg),
                rigid_props=RigidBodyPropertiesCfg(
                    solver_position_iteration_count=16,
                    solver_velocity_iteration_count=1,
                    max_angular_velocity=1000.0,
                    max_linear_velocity=1000.0,
                    max_depenetration_velocity=5.0,
                    disable_gravity=False,
                ),
            ),
        )

        # the base cfg's reset event assumes a rigid body literally named "Object";
        # the cup's body name comes from its USD, so match the asset as a whole
        self.events.reset_object_position.params["asset_cfg"] = SceneEntityCfg("object")

        # --- week-2 randomization (all ranges from RandomizationCfg) ---
        # per-env cup scale requires each env's USD to be parsed individually
        self.scene.replicate_physics = False

        self.events.reset_object_position.params["pose_range"] = {
            "x": RAND.cup_x, "y": RAND.cup_y, "z": (0.0, 0.0), "yaw": RAND.cup_yaw
        }
        self.events.cup_scale = EventTerm(
            func=mdp.randomize_rigid_body_scale,
            mode="prestartup",
            params={"scale_range": RAND.cup_scale, "asset_cfg": SceneEntityCfg("object")},
        )
        self.events.cup_mass = EventTerm(
            func=mdp.randomize_rigid_body_mass,
            mode="startup",
            params={
                "asset_cfg": SceneEntityCfg("object"),
                "mass_distribution_params": RAND.cup_mass_kg,
                "operation": "abs",
            },
        )
        self.events.cup_physics_material = EventTerm(
            func=mdp.randomize_rigid_body_material,
            mode="startup",
            params={
                "asset_cfg": SceneEntityCfg("object"),
                "static_friction_range": RAND.static_friction,
                "dynamic_friction_range": RAND.dynamic_friction,
                "restitution_range": RAND.restitution,
                "num_buckets": RAND.friction_buckets,
                "make_consistent": True,
            },
        )
        self.events.finger_physics_material = EventTerm(
            func=mdp.randomize_rigid_body_material,
            mode="startup",
            params={
                "asset_cfg": SceneEntityCfg("robot", body_names="panda_.*finger"),
                "static_friction_range": RAND.static_friction,
                "dynamic_friction_range": RAND.dynamic_friction,
                "restitution_range": RAND.restitution,
                "num_buckets": RAND.friction_buckets,
                "make_consistent": True,
            },
        )

        # --- appearance randomization (week-2 day 2) ---
        # the stock SeattleLab table is instanceable (shared master prim — per-env
        # material changes can't stick), so use a plain slab we fully control.
        # kinematic RigidObject rather than AssetBase: the texture randomization term
        # requires an asset with a .cfg, and kinematic = still immovable
        # full-height block (kitchen-island look): with the realism floor a meter
        # below, a thin slab + the robot base visibly FLOAT (user QA 2026-07-15).
        # Top stays at z=0 (same tabletop the grasp was tuned on).
        self.scene.table = RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/Table",
            init_state=RigidObjectCfg.InitialStateCfg(pos=[0.5, 0.0, -0.5225]),
            spawn=sim_utils.CuboidCfg(
                size=(0.8, 1.6, 1.045),
                rigid_props=RigidBodyPropertiesCfg(kinematic_enabled=True),
                collision_props=sim_utils.CollisionPropertiesCfg(),
                visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.55, 0.4, 0.25)),
            ),
        )
        # cabinet pedestal under the robot base (visual grounding; static)
        self.scene.pedestal = AssetBaseCfg(
            prim_path="{ENV_REGEX_NS}/Pedestal",
            init_state=AssetBaseCfg.InitialStateCfg(pos=[0.0, 0.0, -0.5225]),
            spawn=sim_utils.CuboidCfg(
                size=(0.42, 0.42, 1.045),
                collision_props=sim_utils.CollisionPropertiesCfg(),
                visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.35, 0.35, 0.38)),
            ),
        )
        # per-env key light (the dome light is one global prim; see events.py)
        self.scene.key_light = AssetBaseCfg(
            prim_path="{ENV_REGEX_NS}/KeyLight",
            init_state=AssetBaseCfg.InitialStateCfg(pos=[0.3, 0.5, 1.0]),
            spawn=sim_utils.SphereLightCfg(intensity=30_000.0, radius=0.08),
        )
        self.scene.light.spawn.intensity = 1500.0  # dim the dome so the key light matters

        self.events.cup_color = EventTerm(
            func=hearth_events.randomize_cup_color,
            mode="reset",
            params={"r": RAND.cup_color_r, "g": RAND.cup_color_g, "b": RAND.cup_color_b},
        )
        self.events.key_light = EventTerm(
            func=hearth_events.randomize_key_light,
            mode="reset",
            params={
                "intensity_range": RAND.light_intensity,
                "color_temp_range_k": RAND.light_color_temp_k,
                "pos_jitter_m": RAND.light_pos_jitter_m,
            },
        )
        # table texture: PBR sets preferred (Color+NormalGL+Roughness discovered by
        # the term), week-2 flat JPGs as fallback; wired only where assets exist
        _textures = [
            t
            for t in sorted(glob.glob(f"{RAND.pbr_dir}/*/*_Color.jpg"))
            if not any(x in t for x in RAND.table_material_exclude)
        ] or sorted(glob.glob(f"{RAND.texture_dir}/*.jpg"))
        if _textures:
            self.events.table_texture = EventTerm(
                func=hearth_events.randomize_table_texture,
                mode="reset",
                params={
                    "texture_paths": _textures,
                    "tablecloth_prob": RAND.tablecloth_prob,
                    "fabric_prefixes": RAND.fabric_prefixes,
                },
            )

        # --- realism sprint: kitchen HDRI dome (per RUN — global prim) ---
        if glob.glob(f"{RAND.hdri_dir}/*.hdr") or glob.glob(f"{RAND.hdri_dir}/*.exr"):
            self.events.dome_hdri = EventTerm(
                func=hearth_events.set_dome_hdri,
                mode="startup",
                params={"hdri_dir": RAND.hdri_dir, "intensity": RAND.hdri_intensity},
            )
        # textured visual floor instead of the synthetic grid (startup, cosmetic)
        _floor_tex = sorted(glob.glob(f"{RAND.pbr_dir}/WoodFloor*/*_Color.jpg"))
        if _floor_tex:
            self.events.dress_floor = EventTerm(
                func=hearth_events.dress_floor,
                mode="startup",
                params={"texture_path": _floor_tex[0]},
            )

        # --- realism sprint: distractor props (per-env asset via random_choice,
        # per-episode pose via our recorded term) ---
        _props = sorted(glob.glob(f"{RAND.distractor_dir}/*.usd"))
        _distractors = []
        if _props:
            for k, band in enumerate(RAND.distractor_y_bands):
                name = f"distractor_{k}"
                _distractors.append(name)
                setattr(
                    self.scene,
                    name,
                    RigidObjectCfg(
                        prim_path="{ENV_REGEX_NS}/" + f"Distractor{k}",
                        init_state=RigidObjectCfg.InitialStateCfg(
                            # z=0.12: a 1.15-scale mug centered lower intersects the
                            # tabletop at spawn -> PhysX depenetration launch
                            pos=(0.5, (band[0] + band[1]) / 2, 0.12)
                        ),
                        spawn=sim_utils.MultiUsdFileCfg(
                            usd_path=_props,
                            random_choice=True,
                            rigid_props=RigidBodyPropertiesCfg(
                                solver_position_iteration_count=16,
                                solver_velocity_iteration_count=1,
                            ),
                        ),
                    ),
                )
            # library reset term per distractor (own custom pose-writer teleported
            # mugs onto cameras with MultiUsd assets — view-indexing subtlety;
            # NOTES 2026-07-15). pose_range is RELATIVE to each asset's init_state.
            for k, name in enumerate(_distractors):
                band = RAND.distractor_y_bands[k]
                half_band = (band[1] - band[0]) / 2
                setattr(
                    self.events,
                    f"{name}_pose",
                    EventTerm(
                        func=mdp.reset_root_state_uniform,
                        mode="reset",
                        params={
                            "pose_range": {
                                "x": RAND.distractor_x,
                                "y": (-half_band, half_band),
                                "z": (0.0, 0.0),
                                "yaw": (-math.pi, math.pi),
                            },
                            "velocity_range": {},
                            "asset_cfg": SceneEntityCfg(name),
                        },
                    ),
                )
            # NO scale randomization on MultiUsd distractors: randomize_rigid_body_scale
            # SETS absolute scale on a prim carrying the asset's internal unit
            # correction -> 100x mugs filling the cameras (NOTES 2026-07-15).
            # Size variety comes from the three prop variants themselves.
            # Prop COLOR binding also produced camera-filling artifacts on MultiUsd
            # assets — parked (HEARTH_PROP_COLOR=1 re-enables for future debugging).
            for k, name in enumerate(_distractors):
                if os.environ.get("HEARTH_PROP_COLOR"):  # experimental, see above
                    setattr(
                        self.events,
                        f"{name}_color",
                        EventTerm(
                            func=hearth_events.randomize_cup_color,
                            mode="reset",
                            params={
                                "r": RAND.cup_color_r,
                                "g": RAND.cup_color_g,
                                "b": RAND.cup_color_b,
                                "prim_name": f"Distractor{k}",
                                "record_key": f"{name}_color_rgb",
                            },
                        ),
                    )

        # --- cameras (week-2 day 3) ---
        # HEARTH_CAMERAS=0/1/2 (default 2) — mainly for throughput comparison runs
        _num_cams = int(os.environ.get("HEARTH_CAMERAS", "2"))
        _cam_res = int(os.environ.get("HEARTH_CAM_RES", "0"))
        _cam_kwargs = dict(
            data_types=["rgb", "distance_to_image_plane"],
            width=_cam_res or CAM.width,
            height=_cam_res or CAM.height,
            spawn=sim_utils.PinholeCameraCfg(
                focal_length=18.0, focus_distance=400.0, clipping_range=(0.1, 5.0)
            ),
        )
        if _num_cams >= 1:
            self.scene.cam_front = TiledCameraCfg(
                prim_path="{ENV_REGEX_NS}/CamFront",
                offset=TiledCameraCfg.OffsetCfg(
                    pos=(1.15, -0.35, 0.55),
                    rot=_look_at_quat((1.15, -0.35, 0.55), (0.45, 0.0, 0.05)),
                    convention="world",
                ),
                **_cam_kwargs,
            )
        if _num_cams >= 2:
            self.scene.cam_side = TiledCameraCfg(
                prim_path="{ENV_REGEX_NS}/CamSide",
                offset=TiledCameraCfg.OffsetCfg(
                    pos=(0.55, 0.85, 0.45),
                    rot=_look_at_quat((0.55, 0.85, 0.45), (0.5, 0.0, 0.08)),
                    convention="world",
                ),
                **_cam_kwargs,
            )
        if _num_cams >= 1:
            self.events.camera_pose = EventTerm(
                func=hearth_events.randomize_camera_pose,
                mode="reset",
                params={
                    "sensor_names": ["cam_front", "cam_side"][:_num_cams],
                    "pos_jitter_m": RAND.cam_pos_jitter_m,
                    "rot_jitter_deg": RAND.cam_rot_jitter_deg,
                },
            )

        # asset-gated features skip SILENTLY when dirs are empty — say what got wired
        print(
            f"[hearth] realism wiring: textures={len(_textures)} "
            f"hdri={'ON' if hasattr(self.events, 'dome_hdri') else 'off'} "
            f"floor={'ON' if hasattr(self.events, 'dress_floor') else 'off'} "
            f"distractors={len(_distractors) if _props else 0}",
            flush=True,
        )

        # end-effector frame (for observations + the Day-4 state machine)
        marker_cfg = FRAME_MARKER_CFG.copy()
        marker_cfg.markers["frame"].scale = (0.1, 0.1, 0.1)
        marker_cfg.prim_path = "/Visuals/FrameTransformer"
        self.scene.ee_frame = FrameTransformerCfg(
            prim_path="{ENV_REGEX_NS}/Robot/panda_link0",
            debug_vis=False,
            visualizer_cfg=marker_cfg,
            target_frames=[
                FrameTransformerCfg.FrameCfg(
                    prim_path="{ENV_REGEX_NS}/Robot/panda_hand",
                    name="end_effector",
                    offset=OffsetCfg(pos=[0.0, 0.0, 0.1034]),
                ),
            ],
        )


@configclass
class HearthLiftCupEnvCfg_PLAY(HearthLiftCupEnvCfg):
    """Small-scene variant for interactive runs and livestream checks."""

    def __post_init__(self):
        super().__post_init__()
        self.scene.num_envs = 4
        self.scene.env_spacing = 2.5
        self.observations.policy.enable_corruption = False
