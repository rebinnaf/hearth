# SO-101 arm asset — provenance

Vendored for the `so101-robot` epic (M1 bring-up). Instance-side URDF→USD import
consumes `so101.urdf`; see `markdowns/milestones/so101-robot/so101-bringup-plan.md`.

## Source

- **Upstream:** [TheRobotStudio/SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100)
- **Commit:** `fda892cba81032c46c40976a48c9ceadbf40a9ca`
- **Path in upstream:** `Simulation/SO101/`
- **License:** Apache-2.0 (repo root `LICENSE`)
- **Vendored:** 2026-07-24

## Files

| vendored path | upstream | note |
|---------------|----------|------|
| `so101.urdf` | `Simulation/SO101/so101_new_calib.urdf` | the **new-calib** variant (current); `_old_calib` not vendored |
| `assets/*.stl` (13) | `Simulation/SO101/assets/*.stl` | visual + collision meshes, referenced as `assets/<name>.stl` |
| `joints_properties.xml` | `Simulation/SO101/joints_properties.xml` | STS3215 servo defaults (kp, forcerange, damping) — actuator tuning ref |
| `UPSTREAM_README.md` | `Simulation/SO101/README.md` | upstream notes |

Mesh `filename=` refs in the URDF are relative (`assets/<name>.stl`), so the URDF +
`assets/` subdir must stay co-located.

## Kinematics (from the URDF — feeds the `ArticulationCfg`)

5 revolute pose DOF + 1 revolute gripper. Chain:
`base_link → shoulder_pan → shoulder_lift → elbow_flex → wrist_flex → wrist_roll → gripper_link`,
then a **fixed** `gripper_frame_joint → gripper_frame_link` (the natural EE frame).
The `gripper` joint drives `moving_jaw_so101_v1_link` (single moving jaw — not a
symmetric parallel gripper).

| joint | parent → child | lower | upper | effort | vel |
|-------|----------------|-------|-------|--------|-----|
| shoulder_pan  | base_link → shoulder_link      | -1.920 | 1.920 | 10 | 10 |
| shoulder_lift | shoulder_link → upper_arm_link | -1.745 | 1.745 | 10 | 10 |
| elbow_flex    | upper_arm_link → lower_arm_link| -1.690 | 1.690 | 10 | 10 |
| wrist_flex    | lower_arm_link → wrist_link    | -1.658 | 1.658 | 10 | 10 |
| wrist_roll    | wrist_link → gripper_link      | -2.744 | 2.841 | 10 | 10 |
| gripper       | gripper_link → moving_jaw      | -0.175 | 1.745 | 10 | 10 |

URDF effort/velocity are placeholder `10`; the real STS3215 servo is
`forcerange ±3.35 N·m`, `kp≈17.8` (`joints_properties.xml`). Use the servo numbers
for `ImplicitActuatorCfg`, not the URDF placeholders.

**EE body:** `gripper_frame_link`. **Jaw opening:** must be *measured from the USD*
after import (M1 B step 4) — feeds `RobotFacts.SO101.jaw_width_m` and gauntlet G4.
