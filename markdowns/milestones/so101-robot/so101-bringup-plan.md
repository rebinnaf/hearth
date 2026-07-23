---
title: SO-101 bring-up & robot abstraction
status: draft
owner: hearth-team
updated: 2026-07-23
parent: so101-robot-plan.md
superseded_by: 
---

# SO-101 Bring-up & Robot Abstraction (Milestones 1–2)

> **Summary.** The first unit of the SO-101 epic: get the SO-101 arm into Isaac
> Lab as a controllable articulation (M1), then refactor the task/scene/gauntlet
> code so a robot is a config choice rather than a hard-coded Franka (M2). The
> exit condition is: SO-101 spawns and tracks a joint-space pose command, **and**
> the Franka pipeline still passes every existing task and test unchanged.

## Requirements

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 | Arm in sim | SO-101 spawns headless; stands stable ≥5 s under gravity (no drift/explosion); joint names + limits match the URDF; EE frame authored; a commanded joint-space pose tracks to within tolerance | ⬜ |
| 2 | Robot abstraction | Franka runs `lift`, `right`, `pour` + all `tests/` unchanged (no regression); switching to SO-101 is one config value; robot-specific numbers (EE frame, gripper action, jaw width) come from `RobotCfg`, not literals | ⬜ |

**Constraints**
- No regression to Franka: this is the hard gate on M2. Every Franka path must be
  byte-for-behaviour identical after the refactor.
- Follow repo conventions: tunables in config dataclasses, `--headless` /
  `--num_envs` on any new script, randomization via the event manager.

## Steps

### M1 — Arm in sim (instance work; needs Kit)

- [ ] **1. Get the URDF.** Source the SO-101 URDF (LeRobot / SO-ARM100 upstream)
      with its meshes; vendor it under `assets/so101/` with a provenance note
      (source repo + commit + license), mirroring how the Objaverse eval mugs
      recorded licenses.
- [ ] **2. Import URDF→USD.** Use Isaac Lab's URDF importer to produce
      `assets/so101/so101.usd`. Verify: correct joint count/names, joint limits
      carried over, meshes present, Z-up / meters, collision geometry sane.
      Checked by round-tripping the USD and asserting schema/joint metadata
      (same spirit as the cup G7 round-trip check).
- [ ] **3. `ArticulationCfg` + actuators.** Author an `ArticulationCfg` (init
      joint pose, `ImplicitActuatorCfg` PD gains per joint group, effort/velocity
      limits from the servo spec). Tune gains until a held pose is stable and a
      step command settles without oscillation.
- [ ] **4. EE frame + gripper action.** Define the end-effector frame (offset
      transform on the wrist link) and a gripper action term (the SO-101 gripper
      is a single revolute joint, not a symmetric parallel jaw — model open/close
      as joint targets). Measure and record the **actual jaw opening** — M4 of the
      epic and the gauntlet G4 rewrite depend on this number.
- [ ] **5. Stand + track smoke test.** A minimal headless script: spawn SO-101 on
      the tabletop, hold home for 5 s (assert ≤ drift/tilt thresholds), then
      command a reachable joint-space pose and assert it tracks. This is the M1
      gate. Save a few camera frames + a short clip for the record.

### M2 — Robot abstraction (Mac; unit-testable, parallelizable once M1's cfg exists)

- [ ] **6. Inventory the Franka coupling.** Enumerate every Franka-specific
      reference (`grep -rin franka hearth`): scene articulation, EE/body names,
      gripper joint names + action, the ~8 cm jaw width in
      `assets_gen/gauntlet.py` G4, controller IK assumptions, camera mounts,
      `convert_to_lerobot` action/state layout. This list is the refactor scope.
- [ ] **7. Introduce `RobotCfg`.** A dataclass (in a new `hearth/robots/` module)
      carrying: articulation cfg factory, EE frame/body name, gripper action
      builder + jaw width, home pose, and the controller's kinematic capability
      flags (e.g. `full_pose_ik: bool`). Provide `FRANKA` and `SO101` instances.
- [ ] **8. Thread it through.** Have scenes/tasks/gauntlet read robot facts from
      the active `RobotCfg` instead of literals. Default stays Franka so existing
      runners are unchanged unless `--robot so101` is passed.
- [ ] **9. No-regression gate.** Run the existing test suite + a smoke of `lift`
      / `right` / `pour` on Franka; all must pass identically. Then a spawn-only
      smoke of each on SO-101 (no success bar yet — that's epic M3) to confirm the
      switch wires end-to-end.

## Findings / open questions (fill in the report once work starts)

- Which SO-101 URDF is canonical and best-maintained for Isaac import? (candidates:
  the LeRobot repo, TheRobotStudio SO-ARM100). Record the choice + why.
- Does the Isaac Lab URDF importer need mesh pre-processing (convex decomposition
  for the collision meshes), or are the URDF collision shapes usable directly?
- Exact jaw opening and payload numbers — feed straight into epic M4.

<!-- Create so101-bringup-report.md from templates/report.md when this starts. -->
