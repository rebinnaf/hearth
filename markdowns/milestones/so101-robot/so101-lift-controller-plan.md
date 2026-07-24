---
title: SO-101 lift controller (epic M3)
status: draft
owner: hearth-team
updated: 2026-07-24
parent: so101-robot-plan.md
superseded_by: 
---

# SO-101 Lift Controller (epic Milestone 3)

> **Summary.** Give the SO-101 a scripted lift expert — the arm can spawn and hold
> in the lift scene (bring-up M1+M2 done) but cannot yet grasp. The Franka
> `GraspController` commands absolute EE **poses** (position + orientation) via
> 8-dim IK-Abs actions; the SO-101 has 5 pose DOF and **cannot command an arbitrary
> orientation**, so this is a reimplementation, not a port. "Done" = a single
> canonical config on a single canonical cup lifts at **≥60%** (epic M3 gate), with
> Franka completely unaffected (additive `so101/controller.py`).

## Why this is the hard milestone

The bring-up already proved the SO-101 spawns, and the M2 verification showed its
action space is **position-only** differential IK (`command_type="position"`, 3-dim
+ gripper). Position-only IK reaches a target *point* but leaves the gripper's
**orientation** to whatever posture the solver + arm geometry happen to produce —
which is not, in general, a graspable orientation at the cup. A top-down grasp
needs the jaw pointing down; the Franka commands that via its quaternion, and the
SO-101 has no such command. Solving the grasp orientation is the substance of M3.

## Requirements

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 | **Cup reachable** | canonical cup spawns inside the SO-101 workspace; a reach probe drives the EE to the grasp point within tolerance | ⬜ |
| 2 | **Graspable orientation** | the gripper can be presented to the cup in an orientation that closes on it (not just reach the point) | ⬜ |
| 3 | **Scripted lift** | `SO101LiftController` (state machine, same interface as Franka's) drives HOME→…→HOLD and lifts the cup | ⬜ |
| 4 | **≥60% success** | single canonical config + single canonical cup, `run.py --robot so101` (no `--smoke`), ≥60% lift success over ≥20 episodes | ⬜ |

**Constraints**
- **No Franka regression.** `so101/controller.py` and any `so101/env.py` action
  changes are additive; the Franka path stays byte-identical (already proven).
- Reuse what's robot-agnostic: `success.py` (SuccessTracker), the `run.py` episode
  loop, the recorder. The controller must implement the **same interface** the loop
  already calls: `reset_idx`, `compute(ee_pos, cup_pos)`, `state`, `timeouts`,
  `timeouts_by_state`, `failure_params`, `strategy_params`.
- Repo conventions: tunables in a `GraspCfg`-style dataclass; `--headless` /
  `--num_envs`.

## Sim-to-real is the north star (drives every decision below)

The endgame is running the learned policy on a **physical SO-101**. That reframes
"good" away from "easiest in sim" toward "produces data a policy can deploy on the
real arm." Two facts anchor everything:
- The real SO-101 is driven by **joint-position commands to its 6 STS3215 servos**;
  the whole LeRobot SO-101 ecosystem records `state`/`action` as those 6 joint
  positions and policies output joint targets straight to the servos (no on-robot
  IK). SO-ARM100 ships **no IK solver** — control is joint-space (leader-follower).
- So the scripted expert may *compute* however it likes, but the **dataset must
  record joint-space** to transfer, and the recorded motion must be smooth and
  servo-achievable.

## The three design decisions (settled — 2026-07-24)

### D1 — Reach: **edge-mounted, raised base** (option 3)
Mount the arm the way a real SO-101 is clamped: at the near table edge, base raised
slightly above the tabletop, reaching **forward and down** onto the cup. Not just
realistic-looking — it keeps the arm-relative-to-table geometry and camera
viewpoints close to the physical rig, which is what visual sim-to-real needs. This
means `so101/env.py` sets the base `init_state.pos` to an edge/raised pose (and, if
needed, adjusts the pedestal it sits on); the cup then spawns in the forward-down
reachable zone. Match the real clamp height/offset once the physical rig exists.
(Rejected: moving only the cup while the base floats at origin — less realistic;
moving the base mid-table — visually wrong + wider sim-to-real gap.)

### D2 — Orientation/control: **differential IK on 3 proximal + joint-space wrist** (option 1)
- **Differential IK on the 3 proximal joints** (`shoulder_pan`, `shoulder_lift`,
  `elbow_flex`) places the *wrist* at the reach point (3 joints → 3-D point), **plus**
- **joint-space control of `wrist_flex` + `wrist_roll`** to aim the gripper
  (forward-down/jaw-down), **plus** the gripper joint.

Chosen for **data quality**: it yields clean, explicit, servo-realistic joint
trajectories *and* generalizes across cup poses (the IK adapts), so M5 gets diverse,
deployable data. Rejected alternatives and why: **5-DOF pose-IK least-squares** —
jerky/unrealistic joints when orientation is unreachable; **single keyframe
trajectory** — no cup-pose generalization, so a trained policy is useless on a real
desk (this kills the MVP-first shortcut — we build for M5 from the start);
**analytic IK** — cleaner still, but SO-ARM100 ships no solver and hand-rolling it
isn't worth it up front (revisit only if differential-IK trajectories prove jerky).
This re-splits the current `so101/env.py` action (position-IK on *all 5* joints)
into an IK term on the 3 proximal joints + a `JointPositionAction` on the 2 wrist
joints — the concrete M2→M3 action change, and the biggest technical risk (validate
in the probe before building the full state machine).

### D3 — Data space: **record joint-space (6-DOF), not EE poses**
The SO-101 dataset records `observation.state` and `action` as the **6 joint
positions/targets** (LeRobot SO-101 convention) — a deliberate departure from the
Franka data's EE-IK actions, and the single most important thing for real transfer.
Lands mainly in M5's recorder/`convert_to_lerobot` path, but decided now because it
constrains M3: the controller's output and what the recorder logs must both be the
6 joint targets. (Franka data is unaffected — this is the SO-101 layout only.)

## Steps

Each is instance-bound (needs Kit) unless noted; interleave Mac-side edits with
instance probes so the GPU never idles (see bring-up report for the two-env drill).

- [ ] **1. Edge-mount + reach/orientation probe (D1+D2).** Set the SO-101 base to an
      edge/raised clamp pose in `so101/env.py`. On instance: sweep candidate cup
      poses in the forward-down zone, command the EE to each, record reach error
      **and the natural wrist orientation** at each. Pick the canonical reachable cup
      pose; confirm the forward-down grasp orientation is holdable within the wrist
      range. *Verified by:* EE reaches the grasp point < tolerance with a graspable
      wrist pose.
- [ ] **2. Action re-split (D2).** Re-split the SO-101 action into differential
      IK(3 proximal) + `JointPositionAction`(wrist_flex, wrist_roll) + gripper.
      Confirm the two terms compose on disjoint joint sets. Probe: place the wrist at
      the cup, drive the wrist joints jaw-down, confirm the jaw brackets the cup.
      *Verified by:* gripper closes on the cup and holds under a test lift.
- [ ] **3. `SO101LiftController`.** Replace the stub. Same state machine as Franka
      (HOME→PRE_GRASP→DESCEND→CLOSE→LIFT→HOLD) and the same public interface, but
      `compute()` returns `[ee_pos(3), wrist_flex, wrist_roll, gripper]` (no quat).
      Freeze the lift target at CLOSE→LIFT (same trick as Franka). Grip force / close
      target from step 2. *Verified by:* single-env episode lifts the cup end-to-end.
- [ ] **4. Wire `run.py` + joint-space logging (D3).** For `--robot so101`, drive the
      real controller through the existing episode loop instead of forcing `--smoke`;
      reuse `SuccessTracker`. **Record `state`/`action` as the 6 joint positions/
      targets** (SO-101 layout — the D3 real-transfer decision), not EE poses; keep
      `--smoke` for spawn checks. Franka path + data layout untouched. *Verified by:*
      `run.py --robot so101 --num_envs 8 --episodes 20` runs, logs a rate, and the
      recorded actions are 6-D joint targets.
- [ ] **5. Tune to the gate.** Iterate grasp geometry / gains / grip force on the
      canonical cup + config to **≥60%** (M3 gate). Sanity-check the recorded joint
      trajectories are smooth/servo-plausible (they are the real-transfer product).
      Capture a clip + the rate.

**Out of scope (write down so nobody builds them early):**
- Randomized generation at scale + audits + dataset **card** → epic **M5**. (The D3
  joint-space `state`/`action` layout is *decided* here but fully realized in M5's
  recorder / `convert_to_lerobot`; M3 only needs enough logging to sanity-check.)
- The graspable cup *subset* / jaw + payload gauntlet → epic **M4** (also where the
  real `RobotFacts.SO101.jaw_width_m` replaces the 0.03 m placeholder).
- Pouring / righting on SO-101; trajectory-diversity + failure-injection knobs
  (port the Franka `GraspCfg` versions only once the base lift clears 60%).
- Actual hardware deployment / sim-to-real transfer run — a later epic; M3 just
  makes the *data* real-transferable (D1–D3), it does not run on hardware.

## Findings / open questions (fill in the report once work starts)

- Does IK-on-3-proximal + jointpos-on-2-wrist compose cleanly as two Isaac Lab
  action terms on disjoint joint sets, or do they fight over the articulation? (The
  action manager should allow disjoint joint groups — confirm early.)
- What grip force / closed-jaw target actually holds the canonical cup without
  crushing/slipping? (feeds `SO101_CFG` gripper gains + the controller close target.)
- Is a top-down grasp even the right primitive for the SO-101's wrist range, or is a
  slight pitch (like the Franka side-grasp) more natural? (wrist_flex range
  ±1.658 rad — check what pitch it can hold at the reach point.)
- Reach envelope: how much of a cup-pose spread can the ≥60% config tolerate? (sets
  how much randomization M5 can later ask for.)

<!-- Create so101-lift-controller-report.md from templates/report.md when this starts. -->
