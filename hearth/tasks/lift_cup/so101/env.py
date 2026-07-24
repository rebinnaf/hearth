"""Hearth-Lift-Cup-SO101-v0: the SO-101 arm in the lift-cup scene.

Bring-up milestone M2 target. This env is **spawnable** and reuses the shared
scene (`hearth.scene.apply_shared_scene`); it does NOT yet lift — the SO-101 has 5
pose DOF, so it uses a **position-only** differential-IK action (orientation is not
commandable), and its scripted lift controller is epic M3. The M2 gate is a
spawn-only smoke (`so101/smoke.py` / `run.py --robot so101 --smoke`), no success bar.

Robot facts: `hearth.robots.SO101`. Asset + kinematics: `assets/so101/PROVENANCE.md`.
Actuator gains, home pose, and base placement below are FIRST-CUT values authored
from the URDF + STS3215 servo spec; they are tuned on the instance (bring-up B3/B5)
and the numbers that stick get written back here.
"""

import isaaclab.sim as sim_utils
from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets.articulation import ArticulationCfg
from isaaclab.controllers.differential_ik_cfg import DifferentialIKControllerCfg
from isaaclab.envs.mdp.actions.actions_cfg import DifferentialInverseKinematicsActionCfg
from isaaclab.sensors import FrameTransformerCfg
from isaaclab.sensors.frame_transformer.frame_transformer_cfg import OffsetCfg
from isaaclab.utils import configclass

from pathlib import Path

from isaaclab_tasks.manager_based.manipulation.lift import mdp
from isaaclab_tasks.manager_based.manipulation.lift.lift_env_cfg import LiftEnvCfg

from hearth.robots import SO101
from hearth.scene import apply_shared_scene
from hearth.tasks.lift_cup.common import CUP, RAND

from isaaclab.markers.config import FRAME_MARKER_CFG  # isort: skip

# repo root (this file: <root>/hearth/tasks/lift_cup/so101/env.py)
_REPO_ROOT = Path(__file__).resolve().parents[4]
_SO101_USD = str(_REPO_ROOT / "assets" / "so101" / "so101.usd")

# The 5 pose DOF (excludes `gripper`). See assets/so101/PROVENANCE.md.
_ARM_JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]

# --- SO-101 articulation (FIRST-CUT — tuned on instance, B3) -----------------
# init_state pose: a mild reach-forward/down home; effort from STS3215 forcerange
# (±3.35 N·m); stiffness/damping are provisional PD gains (the servo's MuJoCo
# kp≈17.8 does not map 1:1 to Isaac implicit-actuator stiffness — tune under
# gravity so a held pose is stable and a step settles without oscillation).
SO101_CFG = ArticulationCfg(
    spawn=sim_utils.UsdFileCfg(
        usd_path=_SO101_USD,
        activate_contact_sensors=False,
        rigid_props=sim_utils.RigidBodyPropertiesCfg(
            disable_gravity=False,
            max_depenetration_velocity=5.0,
        ),
        articulation_props=sim_utils.ArticulationRootPropertiesCfg(
            enabled_self_collisions=True,
            solver_position_iteration_count=16,
            solver_velocity_iteration_count=1,
        ),
    ),
    init_state=ArticulationCfg.InitialStateCfg(
        # D1 (M3): edge-mounted, raised clamp — like a real SO-101 bolted to the
        # near table edge, reaching forward(+x)/down onto the cup. Tabletop is z=0,
        # x in [0.1, 0.9]; base clamps at the near edge, raised ~5 cm. FIRST GUESS —
        # the reach probe (M3 step 1) refines this and the cup pose together.
        pos=(0.12, 0.0, 0.05),
        joint_pos={
            "shoulder_pan": 0.0,
            "shoulder_lift": -0.5,
            "elbow_flex": 0.5,
            "wrist_flex": 0.0,
            "wrist_roll": 0.0,
            "gripper": 1.0,  # start open
        },
        joint_vel={".*": 0.0},
    ),
    actuators={
        "arm": ImplicitActuatorCfg(
            joint_names_expr=_ARM_JOINTS,
            effort_limit_sim=3.35,  # STS3215 forcerange
            velocity_limit_sim=10.0,
            stiffness=30.0,  # FIRST-CUT — tune on instance
            damping=1.5,  # FIRST-CUT — tune on instance
        ),
        "gripper": ImplicitActuatorCfg(
            joint_names_expr=["gripper"],
            effort_limit_sim=3.35,
            velocity_limit_sim=10.0,
            stiffness=10.0,  # FIRST-CUT
            damping=0.5,  # FIRST-CUT
        ),
    },
)


@configclass
class HearthLiftCupSO101EnvCfg(LiftEnvCfg):
    """SO-101 + cup lift scene (position-only IK; spawn-ready, not yet grasping)."""

    def __post_init__(self):
        super().__post_init__()

        self.episode_length_s = 8.0
        self.commands.object_pose.debug_vis = False
        self.scene.env_spacing = 4.0

        # --- SO-101 robot-code (articulation + actions + command body) ---
        self.scene.robot = SO101_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot")

        # 5 DOF cannot hit an arbitrary EE orientation -> POSITION-only IK (3-dim
        # command). This is the core kinematic difference from the Franka env.
        self.actions.arm_action = DifferentialInverseKinematicsActionCfg(
            asset_name="robot",
            joint_names=_ARM_JOINTS,
            body_name=SO101.ee_body,  # gripper_frame_link
            controller=DifferentialIKControllerCfg(
                command_type="position", use_relative_mode=False, ik_method="dls"
            ),
            body_offset=DifferentialInverseKinematicsActionCfg.OffsetCfg(pos=[0.0, 0.0, 0.0]),
        )
        # single revolute jaw (not a symmetric parallel gripper): open/close = joint
        # targets. Range from URDF ~[-0.175, 1.745]; refine after import.
        self.actions.gripper_action = mdp.BinaryJointPositionActionCfg(
            asset_name="robot",
            joint_names=["gripper"],
            open_command_expr={"gripper": 1.5},
            close_command_expr={"gripper": -0.1},
        )
        self.commands.object_pose.body_name = SO101.ee_body

        # --- shared, robot-agnostic scene (cup, randomization, dressing, cameras) ---
        apply_shared_scene(self, cup=CUP, rand=RAND, robot_facts=SO101)

        # --- SO-101 robot-code: end-effector frame ---
        marker_cfg = FRAME_MARKER_CFG.copy()
        marker_cfg.markers["frame"].scale = (0.1, 0.1, 0.1)
        marker_cfg.prim_path = "/Visuals/FrameTransformer"
        self.scene.ee_frame = FrameTransformerCfg(
            prim_path="{ENV_REGEX_NS}/Robot/" + SO101.base_link,
            debug_vis=False,
            visualizer_cfg=marker_cfg,
            target_frames=[
                FrameTransformerCfg.FrameCfg(
                    prim_path="{ENV_REGEX_NS}/Robot/" + SO101.ee_body,
                    name="end_effector",
                    offset=OffsetCfg(pos=[0.0, 0.0, 0.0]),
                ),
            ],
        )


@configclass
class HearthLiftCupSO101EnvCfg_PLAY(HearthLiftCupSO101EnvCfg):
    """Small-scene variant for interactive runs and livestream checks."""

    def __post_init__(self):
        super().__post_init__()
        self.scene.num_envs = 4
        self.scene.env_spacing = 2.5
        self.observations.policy.enable_corruption = False
