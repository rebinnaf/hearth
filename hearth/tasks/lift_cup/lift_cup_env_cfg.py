"""Hearth-Lift-Cup-v0: a Franka arm lifts a cup off a table.

Adapted from isaaclab_tasks manager_based/manipulation/lift (v2.3.2). We inherit
`LiftEnvCfg` and reuse its `mdp` module rather than copying it — library code is
never modified. Action space is IK-Abs (8-dim: EE position + quaternion + gripper),
matching the lift_cube_sm.py state machine we model the Day-4 controller on.
"""

import glob

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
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
    pos: tuple[float, float, float] = (0.5, 0.0, 0.055)
    rot: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
    # YCB mug body is ~8 cm wide = Franka's full gripper opening; 0.8 gives ~6.5 cm
    scale: tuple[float, float, float] = (0.8, 0.8, 0.8)
    mass_kg: float = 0.3


CUP = CupCfg()
RAND = RandomizationCfg()


@configclass
class HearthLiftCupEnvCfg(LiftEnvCfg):
    """Franka + cup lift environment (IK-Abs actions)."""

    def __post_init__(self):
        super().__post_init__()

        # full grasp sequence + 60-step hold doesn't fit the default 5 s
        self.episode_length_s = 8.0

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
        self.scene.table = RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/Table",
            init_state=RigidObjectCfg.InitialStateCfg(pos=[0.5, 0.0, -0.05]),
            spawn=sim_utils.CuboidCfg(
                size=(0.8, 1.6, 0.1),
                rigid_props=RigidBodyPropertiesCfg(kinematic_enabled=True),
                collision_props=sim_utils.CollisionPropertiesCfg(),
                visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.55, 0.4, 0.25)),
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
            func=mdp.randomize_visual_color,
            mode="reset",
            params={
                "asset_cfg": SceneEntityCfg("object"),
                "mesh_name": "_25_mug",  # from assets/cup/cup.usd prim tree
                "colors": {"r": RAND.cup_color_r, "g": RAND.cup_color_g, "b": RAND.cup_color_b},
                "event_name": "cup_color",
            },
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
        # table texture: only wired where textures exist (populated on the instance)
        _textures = sorted(glob.glob(f"{RAND.texture_dir}/*.jpg"))
        if _textures:
            self.events.table_texture = EventTerm(
                func=mdp.randomize_visual_texture_material,
                mode="reset",
                params={
                    "asset_cfg": SceneEntityCfg("table"),
                    "texture_paths": _textures,
                    "event_name": "table_texture",
                },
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
