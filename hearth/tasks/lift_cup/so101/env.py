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
# D2 (M3): the 3 proximal joints place the EE via IK (3 joints -> 3-D point);
# the 2 wrist joints set the grasp orientation via joint targets (the 5-DOF arm
# can't command orientation through IK). See so101-lift-controller-plan.md.
_PROXIMAL = ["shoulder_pan", "shoulder_lift", "elbow_flex"]
_WRIST = ["wrist_flex", "wrist_roll"]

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
        # D1 (M3): edge-mounted clamp at ~table height — like a real SO-101 bolted
        # to the near table edge, reaching forward(+x)/down onto the cup. Tabletop is
        # z=0, x in [0.1, 0.9]. NOTE: the base height sets the arm's LOW-reach limit
        # ~1:1 — the 0.05 raise put the EE floor at z~0.07 (above a 3.6 cm cup), so
        # the clamp sits at table level so the gripper can reach the cup body.
        pos=(0.12, 0.0, 0.0),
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
            stiffness=60.0,  # firmer grip to hold the cup (was 10)
            damping=1.0,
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

        # D2 (revised): position-only IK on ALL 5 arm joints. The re-split (IK on 3
        # proximal + fixed wrist) let us AIM the gripper but floored the low reach at
        # z~0.07 (a locked wrist can't help the arm reach down) — it couldn't get to a
        # 3.6 cm cup. 5-joint IK reaches the cup precisely (<1 cm, reach probe) and the
        # natural orientation there is ~75-85 deg down — enough to grasp a symmetric
        # cup. Orientation is uncontrolled but position generalizes; data stays
        # joint-space (D3). See so101-lift-controller-report.md.
        self.actions.arm_action = DifferentialInverseKinematicsActionCfg(
            asset_name="robot",
            joint_names=_ARM_JOINTS,
            body_name="gripper_link",  # the JAW base (gripper_frame_link is a TCP 10cm out — bad grasp ref)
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
            close_command_expr={"gripper": -0.17},  # full close (URDF lower ~-0.175)
        )
        self.commands.object_pose.body_name = "gripper_link"

        # --- shared, robot-agnostic scene (cup, randomization, dressing, cameras) ---
        apply_shared_scene(self, cup=CUP, rand=RAND, robot_facts=SO101)

        # D1 (M3): the SO-101 reaches a closer zone than the Franka (reach probe:
        # env-local x 0.22-0.47 from the (0.12,0,0.05) edge-mount). Move the cup into
        # it and pin it — M3 is single canonical config; M5 re-adds randomization.
        _cup_z = CUP.pos[2]
        self.scene.object.init_state.pos = (0.28, 0.0, _cup_z)
        self.events.reset_object_position.params["pose_range"] = {
            "x": (0.0, 0.0),
            "y": (0.0, 0.0),
            "z": (0.0, 0.0),
            "yaw": (0.0, 0.0),
        }
        # canonical config = fixed cup: drop the prestartup scale randomization too
        if hasattr(self.events, "cup_scale"):
            del self.events.cup_scale
        # the SO-101 gripper is small (~3 cm jaw) vs the Franka's 8 cm — the shared
        # cup is too wide to grasp. Shrink it to fit (M4 does this properly via a
        # graspable subset; for M3's single canonical config, just scale it down).
        self.scene.object.spawn.scale = (0.35, 0.35, 0.35)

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
                    prim_path="{ENV_REGEX_NS}/Robot/gripper_link",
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
