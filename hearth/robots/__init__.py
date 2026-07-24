"""Robot facts — data only.

One small frozen dataclass per supported arm, carrying the robot-scoped facts
that code *outside* a task env needs: the gauntlet's grasp filter (jaw width), the
LeRobot converter (robot_type), and the runners/scene composables (joint + body
name patterns). Deliberately **data only** — no methods, no Isaac imports, no
articulation/action builders. Robot *code* (articulation cfg, action terms, EE
frame, controller) lives per-robot under `hearth/tasks/<task>/<robot>/`, where it
can be fully custom; this module is just the shared descriptor those consumers read.

Why it exists (vs. inlining per task): jaw width / payload / joint names are the
same for a robot whether it lifts, rights, or pours — one source of truth beats
duplicating them across tasks. See
`markdowns/milestones/so101-robot/so101-bringup-plan.md`.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RobotFacts:
    """Robot-scoped facts shared across tasks (no Isaac imports, no methods)."""

    robot_type: str  # LeRobot dataset `robot_type` (dataset card)
    arm_joints: str  # regex matching the pose DOF (find_joints / action joint_names)
    gripper_joints: str  # regex matching the gripper joint(s)
    gripper_bodies: str  # regex matching the gripper contact bodies (finger friction)
    ee_body: str  # end-effector body name (frame target)
    base_link: str  # root link name (frame source)
    jaw_width_m: float  # max gripper opening — grasp gauntlet G4 filter
    payload_kg: float | None = None  # rated payload at reach (epic M4); None if TBD


# Franka Emika Panda — the incumbent 7-DOF arm. Numbers pulled verbatim from the
# literals the refactor replaced (gauntlet FRANKA_OPENING_M, lift_cup/env.py action
# terms, convert_to_lerobot robot_type) so behaviour is unchanged.
FRANKA = RobotFacts(
    robot_type="franka",
    arm_joints="panda_joint.*",
    gripper_joints="panda_finger.*",
    gripper_bodies="panda_.*finger",
    ee_body="panda_hand",
    base_link="panda_link0",
    jaw_width_m=0.080,  # was gauntlet.FRANKA_OPENING_M
    payload_kg=3.0,  # datasheet (unused until epic M4)
)

# SO-101 (TheRobotStudio SO-ARM100, new-calib). 5 revolute pose DOF + 1 revolute
# gripper; EE frame = the fixed `gripper_frame_link`. See assets/so101/PROVENANCE.md.
# NOTE: jaw_width_m is a PLACEHOLDER — it must be MEASURED from the imported USD
# (bring-up B step 4) before the SO-101 grasp gauntlet (epic M4) is trustworthy.
# Nothing in M1/M2 depends on its exact value (SO-101 gauntlet is out of scope here).
SO101 = RobotFacts(
    robot_type="so101",
    arm_joints="shoulder_.*|elbow_flex|wrist_.*",  # 5 pose DOF (excludes `gripper`)
    gripper_joints="gripper",
    gripper_bodies="moving_jaw.*",
    ee_body="gripper_frame_link",
    base_link="base_link",
    jaw_width_m=0.030,  # PLACEHOLDER — measure from USD (B step 4); see note above
    payload_kg=None,  # establish empirically (epic M4)
)

ROBOTS: dict[str, RobotFacts] = {"franka": FRANKA, "so101": SO101}
