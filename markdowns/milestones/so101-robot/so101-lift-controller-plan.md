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

## The two design decisions to make first (up front, before coding the controller)

### D1 — Reach: reposition the cup (and/or the base)
Bring-up left the SO-101 base at the origin with the cup at Franka's `x=0.5`, almost
certainly outside the SO-101's ~0.35 m reach. Fix before anything else. Recommended:
**move the cup into the reachable zone** (a SO-101-specific spawn pose, e.g. `x≈0.2`)
via a robot-specific override in `so101/env.py` after `apply_shared_scene`, rather
than moving the base (keeps the base/table/pedestal geometry the shared scene
already dresses). Validate the exact reachable pose with the M1 kinematics probe
(step 1). Open: does the cup also need to move in `y`/height for a comfortable
grasp azimuth?

### D2 — Orientation: how the gripper is aimed at the cup
The epic's own hint — "differential IK where reachable; joint-space fallback for the
orientation the 5-DOF arm can't express." Recommended decomposition to validate:
- **position-IK on the 3 proximal joints** (`shoulder_pan`, `shoulder_lift`,
  `elbow_flex`) to place the *wrist* at the reach point (3 joints → 3-D point, no
  redundancy), **plus**
- **joint-space control of `wrist_flex` + `wrist_roll`** to set the gripper
  orientation (e.g. jaw-down for a top-down grasp), **plus** the gripper joint.

That means the current `so101/env.py` action (position-IK on *all 5* arm joints)
gets **re-split** into an IK term on the 3 proximal joints + a `JointPositionAction`
on the 2 wrist joints. This is the concrete M2→M3 change to the action space, and
the biggest technical risk — validate the split reaches + orients before building
the full state machine. (Fallback if the split is unreliable: a fully joint-space
keyframed trajectory tuned for the single canonical cup — cruder but the M3 gate is
deliberately single-config so it's acceptable.)

## Steps

Each is instance-bound (needs Kit) unless noted; interleave Mac-side edits with
instance probes so the GPU never idles (see bring-up report for the two-env drill).

- [ ] **1. Reach probe + cup placement (D1).** On instance: spawn SO-101, sweep
      candidate cup poses, command the EE to each via position-IK, record reach
      error. Pick a canonical reachable cup pose; set it as the SO-101 override in
      `so101/env.py`. *Verified by:* EE reaches the grasp point < tolerance.
- [ ] **2. Action re-split + orientation probe (D2).** Re-split the SO-101 action
      into IK(3 proximal) + jointpos(wrist_flex, wrist_roll) + gripper. Probe: place
      the wrist at the cup and drive the wrist joints to a jaw-down pose; confirm
      the jaw brackets the cup. *Verified by:* gripper closes on the cup and holds
      under a test lift. (If unreliable → fallback keyframe trajectory.)
- [ ] **3. `SO101LiftController`.** Replace the stub. Same state machine as Franka
      (HOME→PRE_GRASP→DESCEND→CLOSE→LIFT→HOLD) and the same public interface, but
      `compute()` returns `[ee_pos(3), wrist_flex, wrist_roll, gripper]` (no quat).
      Freeze the lift target at CLOSE→LIFT (same trick as Franka). Grip force / close
      target from step 2. *Verified by:* single-env episode lifts the cup end-to-end.
- [ ] **4. Wire `run.py`.** For `--robot so101`, drive the real controller through
      the existing episode loop instead of forcing `--smoke`; reuse `SuccessTracker`
      + recorder. Keep `--smoke` available for spawn checks. Franka path untouched.
      *Verified by:* `run.py --robot so101 --num_envs 8 --episodes 20` runs + logs a
      success rate.
- [ ] **5. Tune to the gate.** Iterate grasp geometry / gains / grip force on the
      canonical cup + config to **≥60%** (M3 gate). Capture a clip + the rate.

**Out of scope (write down so nobody builds them early):**
- Randomized generation at scale, audits, dataset card → that's epic **M5**.
- The graspable cup *subset* / jaw + payload gauntlet → epic **M4** (also where the
  real `RobotFacts.SO101.jaw_width_m` replaces the 0.03 m placeholder).
- Pouring / righting on SO-101; trajectory-diversity + failure-injection knobs
  (port the Franka `GraspCfg` versions only once the base lift clears 60%).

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
