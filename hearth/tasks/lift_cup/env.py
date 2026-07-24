"""Hearth-Lift-Cup-v0: a Franka arm lifts a cup off a table.

Adapted from isaaclab_tasks manager_based/manipulation/lift (v2.3.2). We inherit
`LiftEnvCfg` and reuse its `mdp` module rather than copying it — library code is
never modified. Action space is IK-Abs (8-dim: EE position + quaternion + gripper),
matching the lift_cube_sm.py state machine we model the Day-4 controller on.

The robot-agnostic scene (cup, randomization, dressing, cameras) is assembled by
`hearth.scene.apply_shared_scene`; only the Franka-specific bits (articulation,
action terms, command body, EE frame) live here. The SO-101 variant lives in
`../so101/`; both reuse the same shared scene. See
`markdowns/milestones/so101-robot/so101-bringup-plan.md`.
"""

from pathlib import Path

from isaaclab.controllers.differential_ik_cfg import DifferentialIKControllerCfg
from isaaclab.envs.mdp.actions.actions_cfg import DifferentialInverseKinematicsActionCfg
from isaaclab.sensors import FrameTransformerCfg
from isaaclab.sensors.frame_transformer.frame_transformer_cfg import OffsetCfg
from isaaclab.utils import configclass

# repo root (this file: <root>/hearth/tasks/lift_cup/env.py)
_REPO_ROOT = Path(__file__).resolve().parents[3]

from isaaclab_tasks.manager_based.manipulation.lift import mdp
from isaaclab_tasks.manager_based.manipulation.lift.lift_env_cfg import LiftEnvCfg

from hearth.robots import FRANKA
from hearth.scene import apply_shared_scene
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


CUP = CupCfg()
RAND = RandomizationCfg()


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

        # --- Franka robot-code (articulation + actions + command body) ---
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

        # --- shared, robot-agnostic scene (cup, randomization, dressing, cameras) ---
        apply_shared_scene(self, cup=CUP, rand=RAND, robot_facts=FRANKA)

        # --- Franka robot-code: end-effector frame (observations + Day-4 SM) ---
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
