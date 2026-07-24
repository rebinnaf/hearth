---
title: SO-101 robot support
status: draft
owner: hearth-team
updated: 2026-07-24
parent: 
superseded_by: 
---

# SO-101 Robot: a second supported arm and its first native dataset

> **Summary.** Add the **SO-101** low-cost arm as a second, first-class robot
> alongside the Franka Panda, and ship one **SO-101-native LeRobot dataset**
> end-to-end through the existing pipeline (generation → audits → dataset card).
> The Franka pipeline keeps working unchanged; the difference is a robot
> abstraction layer so a task can target either arm. "Done" = a shipped,
> audited SO-101 dataset with a card — not just the arm standing up in sim.

**Why SO-101.** It is the embodiment most of the LeRobot ecosystem actually
runs. A dataset recorded on the SO-101 (rather than the Franka) is directly
comparable to community data and is the embodiment a downstream policy user is
most likely to have on their desk. It also stresses the pipeline in useful ways:
the SO-101 is a very different arm from the Franka, so making a task run on it is
the forcing function that turns Franka-specific code into robot-agnostic code.

**North star: sim-to-real.** The endgame is deploying the learned policy on a
**physical SO-101**. That sets a hard constraint on the data: the real arm is
driven by **joint-position commands to its 6 STS3215 servos**, and the LeRobot
SO-101 convention records `state`/`action` as those 6 joint positions (no on-robot
IK — SO-ARM100 ships none; control is joint-space leader-follower). So the SO-101
dataset **records joint-space (6-DOF), not EE poses** (a deliberate departure from
the Franka layout), and the scripted expert must produce smooth, servo-achievable
joint trajectories. This decision is set in M3 (`so101-lift-controller-plan.md`,
D3) and realized in M5's recorder; every milestone should respect it.

## The reality of the SO-101 (design around these, don't discover them late)

The SO-101 is **not a small Franka**. Three constraints shape every milestone:

1. **~5 DOF for pose, + gripper.** The arm has 5 revolute joints plus a gripper
   (shoulder pan/lift, elbow flex, wrist flex, wrist roll). Five joints cannot
   hit an arbitrary 6-DOF end-effector pose — orientation is constrained. Every
   scripted controller we have (`lift`, `right`, `pour`) was written against the
   Franka's 7-DOF full-pose IK and **will not transfer as-is**. Wrist-heavy
   motions (pour tilt, righting rotation) are the ones most at risk.
2. **Small gripper opening.** The cup gauntlet's grasp-site check (G4) is written
   against the Franka's ~8 cm jaw. The SO-101 jaw is much smaller — the real
   opening must be **measured from the asset**, and the registry re-filtered to
   an SO-101-graspable subset. Many current registry cups will not fit.
3. **Low payload.** The SO-101 is a hobby-class arm; payload at reach is a few
   hundred grams. The registry spans 0.02–0.8 kg (plastic → ceramic/glass). The
   heavy end is likely un-liftable. Establish the payload envelope empirically
   and filter to a **graspable-and-liftable** subset before generating.

These are not blockers — they are the scope. The first native task should be the
**easiest** one (lift-cup) on the **most forgiving** cup subset, and expand from
there. Pouring/righting on SO-101 are explicitly downstream of a working lift.

## Requirements

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 | **Arm in sim** — URDF→USD import, `ArticulationCfg` + tuned actuators | Spawns; stands stable ≥5 s under gravity; joint limits/EE frame correct; a joint-space pose command tracks to target | ✅ (bring-up) |
| 2 | **Robot abstraction** — shared `hearth/scene/` composables + per-robot task subdirs + a data-only `RobotFacts` | Franka runs every existing task/test unchanged (no regression); SO-101 `lift` selectable via `--robot so101` | ✅ (bring-up; no-regression proven) |
| 3 | **SO-101 controller** — scripted expert for lift-cup on SO-101 kinematics | Single canonical config, single canonical cup, ≥60% lift success | ⬜ ([plan](so101-lift-controller-plan.md)) |
| 4 | **Graspable cup subset** — re-run gauntlet with SO-101 jaw + payload envelope | A named subset of the registry passes SO-101 grasp/lift gauntlet; count reported | ⬜ |
| 5 | **Ship dataset** — randomized generation at scale + audits + card | `hearth-lift-cup-so101` shipped: LeRobot-v3, two-stage audits pass, dataset card with coverage + SO-101 caveats | ⬜ |

**Out of scope for this epic (write down so nobody builds them early):**
- Pouring and righting *on* SO-101 (they need M1–M3 first; new epic or later subtasks).
- Real-hardware SO-101 teleop / sim-to-real transfer (this epic is sim-only).
- Bimanual / leader-follower setups.

## Steps (the arc; each milestone gets its own `-plan.md` as it's picked up)

- [x] **1. Bring-up** — `so101-bringup-plan.md` (M1 + M2). **Done** — arm imported
      & spawns stably; codebase robot-agnostic (composables + `RobotFacts`), Franka
      no-regression proven byte-identical. Branch `so101-bringup`.
- [ ] **2. Lift controller** — `so101-lift-controller-plan.md` (M3). A scripted lift
      expert against SO-101 kinematics (position-IK on the 3 proximal joints +
      joint-space wrist orientation the 5-DOF arm can't express via IK). Verified by
      the M3 success bar.
- [ ] **3. Cup subset gauntlet** — extend `hearth/assets_gen/gauntlet.py` G4 to a
      configurable jaw width; add a lift/payload dynamic check; tag the SO-101
      subset in the registry. Verified by M4.
- [ ] **4. Generate + audit + card** — run the standard batched pipeline on the
      subset, both audit stages, write the dataset card. Verified by M5.

**Scripted-vs-RL comparison (spans M3→M5).** Rather than only hand-script the
expert, we produce the SO-101 lift dataset **two ways — scripted and RL — and
compare** (`so101-scripted-vs-rl-plan.md`). This is the concrete one-task pilot of
the `alphago-sim` thesis (can a learned policy replace scripted controllers for
data generation?). Track A (scripted) reuses M3→M5; Track B (RL) trains a
joint-space PPO policy on the env's already-present lift rewards; Track C compares
success, trajectory quality, generalization, and cost-to-build.

**Sequencing / instance note.** M1 (URDF→USD import) is **instance work** — the
Isaac Lab URDF importer needs Kit; it can't run on the Mac. M2 (the abstraction
refactor) is Mac-side and unit-testable, and can proceed in parallel once the
SO-101 `ArticulationCfg` exists. Follow the two-env discipline in
`../../reference/environment.md`; SO-101 asset import happens in the `hearth` env.

<!-- When a milestone starts, create its <name>-report.md from templates/report.md. -->
