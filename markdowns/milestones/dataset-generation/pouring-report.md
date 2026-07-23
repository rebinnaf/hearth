---
title: Pouring task — report
status: in-progress
updated: 2026-07-23
plan: pouring-plan.md
---

# Pouring task — report

## Current state

Active — all four phases built; hearth-pour-cup-v03 shipped (24 eps, audit-clean; see [dataset-pour-cup.md](dataset-pour-cup.md)). Open: handled-cup pool rate + geometry randomization. Earlier milestone plans (superseded): [pouring-milestones.md](pouring-milestones.md), [pouring-worklist.md](pouring-worklist.md).

## Next steps

Target the nearest clear-zone edge (caps the reorient twist ~135°) + robust-tilt work. See [../status.md](../../status.md).

## Findings / learnings

Durable knowledge for anyone continuing the pour task or starting a fluid/manipulation initiative:

- **Side grasp is the unlock.** Top-down tilts about `panda_joint6` (~41° headroom → the 105–112° saturation against the ~110° pour cliff); side-grasping perpendicular to the pour makes the tilt a **roll about `panda_joint7`** (~±166°). `side_pitch_deg=40`, `side_grasp_frac=0.50` (mid-body), front-hemisphere approach mandatory (the other ±90° candidate points into the robot base).
- **Tilt angle is a CLIFF, not a gradient** (~110°); default `tilt_deg=120`. Tilt **rate** barely affects transfer (so it's a good randomization axis) — but on the real arm the rate governs whether DLS-IK tracks the pose (25°/s→75%, 70→45%); overshooting the angle backfires (IK can't track it).
- **We never command joints** — `DifferentialIKController` (DLS) distributes a commanded EE pose; which joint moves is the solver's output.
- **PhysX PBD fluid recipe:** fine particles (`contact_offset` 0.008→0.003) **+** `substeps=4` **+** a container collision margin decoupled from particle size (fine fluid, fat walls — else it tunnels thin walls); isosurface for the look (render-only, ~3× cost); a **coloured** fluid material (white-in-white is invisible); rim-tracking math for the tilt, **not** `XformCommonAPI.SetPivot`.
- **The pour does NOT converge under timestep refinement** → `(substeps, solver_iterations, contact_offset)` are part of the **task definition**: pin them and state them on the card. `poured`/`underfilled` labels are robust across the matrix; `spilled`/`missed_target` are the most solver-sensitive labels we ship.
- **Robot + fluid in one scene:** custom low-level stepping (no Isaac Lab `Articulation`); `omni.physics.tensors` gives DOF states **and Jacobians**. **Ordering rule: step physics a few times BEFORE creating the tensor views**, or `create_articulation_view` silently returns None. The **double-stepping bug**: `simulation_app.update()` steps physics on top of manual `simulate()` → set `/app/player/playSimulations` False for bit-identical runs at any render cadence.
- **Geometry-randomization fragility (still open):** randomizing cup pose/scale/yaw/angle flips the DLS-IK branch mid-tilt → joint6 saturates → misses. The controller only pours reliably at its tuned geometry, so the dataset uses `--fixed_geometry`. The real unlock is robust tilt/redundancy control (keep the tilt a joint7 roll across geometries) — it would also re-enable geometry randomization.
- **Spill is a DELTA, not a level** (settling ejects a fixed ~2–3% even when the cup never moves); bands ≤2% `poured` / 2–15% `spilled_minor` / ≥15% `spilled`, set from measured deltas. Difficulty is dominated by **per-cup geometry + fill level**, not the motion.
- **Bug classes to remember:** CLI defaults silently override dataclass defaults; `ComputeWorldBound` reports the *untransformed* extent for `Cube` prims (don't trust it); a green `STAGE_RESULT` says nothing about the rendered image (distractor props fouled the arm links / corrupted the render while physics still logged 98% transfer → props are now visual-only).
