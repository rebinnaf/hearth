---
title: Plan b — pouring task (requirements & steps)
status: superseded
owner: hearth-team
updated: 2026-07-22
parent: dataset-generation-plan.md
superseded_by: pouring-plan.md
---

# Plan 1 Part B — requirements and steps (pouring liquid between cups)

> **Summary.** A per-task plan under plan-1: pour liquid from one cup into another with real PhysX fluid. The original Part-B requirements + the fluid-feasibility/milestone work.

**State** (superseded): superseded — M1 (fluid) and M2 (scripted pour) solved here; execution then continued in the plan below.

**Next steps:** none — superseded by pouring.md.

Working doc / execution checklist for Part B, same convention as `plan1a-` and `../../dataset-generation/cup-registry-and-righting.md`. Full plan rationale in the approved plan; this tracks steps + the hard-won technical specifics.

**Milestones (plan-1 Part B):** (1) fluid pours believably between two fixed cups, no robot; (2) robot + scripted pour single config ≥60%; (3) randomized generation at scale + audits + card.

**TASK SPLIT (user decision 2026-07-22).** The sequence is three tasks, generated and scored SEPARATELY so a failure in one does not starve the others of training data:
| task | states | gate | status |
|---|---|---|---|
| 1 · REORIENT (grasp + rotate handle away) | — | handle azimuth within tolerance | **not built** |
| 2 · LIFT (grasp + lift to height) | HOME→PRE_GRASP→DESCEND→CLOSE→LIFT | cup raised ∧ still held | ✅ **7/8 = 87.5%** |
| 3 · POUR (transport + tilt + transfer) | TRANSPORT→TILT→HOLD→RETURN→REPLACE→RELEASE→RETREAT | transfer ≥60% ∧ spill ≤15% | ❌ **1/8 = 12.5%** |

Per-stage labels (`lift_success`, `pour_success`) are written into every episode's params and **sampled at the stage transition** — scoring at episode end always reads failure, because RETREAT reopens the gripper and REPLACE puts the cup back.

**Chaining decision:** verify with a CONTINUOUS sim (one run, segmented recording, zero handoff risk) before adding snapshot/restore branching — restoring particle state mid-simulation is untested, and a subtly wrong restore would silently corrupt every downstream episode.

## Feasibility findings (2026-07-21 spike — start here)

PhysX PBD fluids **work** in our Isaac 5.1 install. Reference files (read first):
- `omni.physx/scripts/particleUtils.py` — high-level API. `add_physx_particle_system`, `add_pbd_particle_material` + `AddPBDMaterialWater`/`AddPBDMaterialViscous`, `create_particles_grid`, `add_physx_particleset_points`, render helpers `add_physx_particle_isosurface`/`_smoothing`/`_anisotropy`.
- `omni.physx.demos/scenes/ParticleSamplerDemo.py` + `ParticleDemoBaseDemo.py` — working container-catches-fluid reference (`setup_physics_scene`, `create_particle_box_collider`).

Established: particles simulate as coherent fluid; Replicator render works; ~1000 particles cheap on A10.

**THE wall + the fix (M1):** particle state visibility hinges on the **`omni.physx.fabric` extension**. `ParticleDemoBase.__init__(enable_fabric=False)` disables it so particle positions live in USD (readable by renderer + numpy). With fabric ON (isaaclab default) USD reads show frozen initial positions. Spike results:
- isaacsim.core.api SimulationContext + carb `/physics/updateParticlesToUsd`: particles fell but never collided with static/kinematic colliders (collision not registering — separate from tunneling; verified at 1 m/s from 2 cm).
- isaaclab.sim SimulationContext: particles frozen at init (fabric on → USD not updated).
- **M1 job:** disable `omni.physx.fabric`, replicate the demo's `setup_physics_scene`, get fall+collide+pool in a box basin with USD-readable positions, THEN registry cup.

Offsets (meters): `particle_contact_offset ≈ 0.006`, `fluid_rest_offset = 0.99*0.6*contact`, grid spacing `2*fluid_rest`. Water/viscous fns scale by metersPerUnit internally. Carb writeback settings: `/physics/updateToUsd`, `/physics/updateParticlesToUsd`.

## Steps

- [x] **0. This doc.**
- [x] **1. Fluid sandbox (M1 GATE) — PASSED 2026-07-21 (session 3).** Fluid falls, collides, pools in a registry cup, and **pours source→target: 90.5% of particles transferred, 0 spilled** (water variant 89.5%, so the viscous default holds). Clip: `media/m1-pour-clip.mp4`. Stepping/fabric/units recipe unchanged from session 2 (see NOTES). Tuning that got it there:
  - (a) **finer particles**: `contact_offset` 0.008→0.003 (27→1,864 particles). This alone leaks — fine particles tunnel thin walls — so it needs (a2) `--substeps 4` and (a3) `--collider_contact`, which decouples the CONTAINER's collision margin from particle size. Fine fluid, fat walls.
  - (b) **isosurface + smoothing + anisotropy** — render-only (physics is bit-identical with/without). APIs apply to the particle system prim itself; anisotropy `min=1.0` per the demo avoids surface gaps.
  - (c) **registry cup container** works; push particle-scale contact/rest offsets onto its 13 `Collisions/piece_*` hulls. `--fill_radius_frac 0.85` avoids the convex bulge → `spilled=0` at spawn.
  - (d) **pour** via explicit rim tracking (`translate = rim_target − R_y(θ)·(0,0,H)`), NOT `XformCommonAPI.SetPivot` (its pivot is local pre-scale space — see NOTES).
  - (e) **camera**: auto-framed from scene extent + elevated (`--cam_elev`). Cups are opaque; a low side view never shows liquid. Fluid must also be COLOURED via a material bound to the particle system (same prim as the PBD material) or it renders white-in-white and invisible.
- [x] **2. Fluid module** `hearth/tasks/pour_cup/fluid.py` — `FluidCfg`, `configure_physics_scene`, `add_fluid_system`, `prepare_container`, `cavity_of`, `fill_container`, `spawn_particles`, `particles_in_bounds`. Written 2026-07-21; **not yet exercised from the env** (the sandbox is still the proven path).
- [~] **3. Pour scene (M2) — BUILT AND RUNNING, needs tilt tuning.** `hearth/tasks/pour_cup/pour_scene.py` + `hearth/scripts/run_pour.py`. Franka + 2 registry cups + fluid in ONE PhysX scene, low-level stepping, `omni.physics.tensors` for state/Jacobians, Isaac Lab `DifferentialIKController` for IK. **The full maneuver works end-to-end with 0 timeouts**: grasp → lift → transport → tilt → hold → return → replace → release → retreat, verified by cup-pose logging (gripper gap 0.080→0.054→0.080, cup tilt 0°→96°→0°, cup returns to the table).
  - **Current gap: transfer 17% (93/552), need ≥60%.** Achieved tilt saturates at ~105-112° against the M1 sweep's **110° cliff**, and the TCP misses its commanded pose by ~11 cm at HOLD, so the cup pours from ~20 cm up instead of 3 cm above the rim. Next: slower `tilt_rate_dps` (more IK steps to converge), more IK iterations per control step, and/or a grasp configuration with more wrist range.
  - **Bugs found and fixed while building** (each was silently wrong): unscaled cups are **ungraspable** — the Franka gripper opens 8 cm, registry cups are up to 8.2 cm across, so the gripper shoved them across the table (`cup_scale = 0.65`, matching the lift task's 0.55–0.72 range and the week-2 "gripper-width collision" note); **held-cup feedback loop** — LIFT/TRANSPORT/TILT targets computed from the LIVE cup pose chase the cup being carried (froze the pose at CLOSE, `home_src`); `in_target` measured against a FIXED origin reads 0 the moment the dynamic target cup is nudged (now uses its live pose); the tensor API needs its **index tensor on CPU** while data tensors are on GPU; `get_link_transforms` returns **XYZW** but Isaac Lab wants WXYZ; the scene had **no dome light**.
  - **Still open:** `create_simulation_view("torch")` returns **CPU** tensors — works, but check the GPU path before M3 for throughput. Multi-env cloning unverified. Randomization hook is pluggable, pending the convention decision.
- [ ] **(superseded) 3. Pour env** `hearth/tasks/pour_cup/{__init__,pour_cup_env_cfg}.py` — source+target from registry (MultiUsd), particle system in `__post_init__`, register `Hearth-Pour-Cup-v0`, handle fabric-off in sim setup.
- [x] **4. Pour controller** `hearth/tasks/pour_cup/pour_controller.py` — full 12-state machine (HOME→PRE_GRASP→DESCEND→CLOSE→LIFT→TRANSPORT→TILT→HOLD→RETURN→REPLACE→RELEASE→RETREAT), mirroring the righting controller's dispatch/transition/freeze-at-CLOSE structure. TILT carries M1's rim-tracking into the robot frame: `ee = rim(frac) + R(θ)·(0,0,(grasp_frac−1)·H)`. Dry-run verified: all 12 states, 0 timeouts, peak tilt 120°, **tilt 0° at REPLACE**. Two bugs caught in that dry run and fixed: (i) RETURN advanced on position alone, setting the cup down still tilted ~84° (would pour the remainder on the table); (ii) REPLACE/RELEASE targeted the LIVE grasp point, so the set-down target chased the cup being carried and it never landed — now uses the pose frozen at CLOSE. **Still untested against real IK/physics** (needs step 3).
  - Sweep-derived defaults: `tilt_deg=120` (the 90→110° cliff: 1.8%→68% on cup_0042), `tilt_rate_dps=120` (rate is near-neutral, 1–3 points — a good randomization axis precisely because it does not dominate).
- [x] **5. Success + dense label** `hearth/utils/pour_success.py` — `PourSuccessCfg`/`PourSuccessTracker`, latched over particle counts, mirrors the righting tracker. Requires the source cup back near-upright so "pour then drop the cup" cannot latch. Smoke-tested (latch / spill-blocks / tipped-source-blocks / reset / hold-not-met all correct). **Thresholds calibrated from the M1 sweep, not guessed: `min_transfer = 0.60`** because measured transfer is 0.55-0.98 across cups.
- [x] **6. Pour outcome taxonomy** — `classify_pour_episode` + `PourOutcomeCfg` + `POUR_OUTCOMES` in `hearth/data/outcome.py` (poured/underfilled/spilled/missed_target/dropped_source/stall_timeout/unknown). Driven by particle counts + source pose (not controller state) so it also runs over intermediates. **10/10 fixtures pass** (`tests/test_pour_outcome.py`). Keep `poured_frac` in step with `PourSuccessCfg.min_transfer` — the audit cross-checks them. Still TODO: task-gate it in `audit_intermediates`.
- [ ] **7. Runner** `hearth/scripts/run_pour.py` from `run_right.py` — extras (particle counts, cup ids), pour params, outcome-at-flush.
- [ ] **8. Generation (M3).** `run_batched_generation.py --script hearth/scripts/run_pour.py`. Measure per-episode cost in M2 first → pick dataset size (likely 2–3k given 5–20× fluid cost), short episodes, modest particles. `--audit require` → aggregate → stage-2 audit → viewer + `dataset-pour-cup.md` → terminate.

## Gates / risks

- **M1** believable pour + USD-readable counts (make-or-break). · **M2** ≥60% single-config + measured per-episode $/wall-time. · **M3** randomized audited dataset + card.
- Top risk: fabric-off vs isaaclab rendering integration (the pour env may need a custom AppLauncher/SimulationCfg). Then: fluid cost (5–20×), GPU particle-contact buffer with two containers + robot, live particle counts needing USD positions.
- Default liquid: viscous + colored (reads better at low particle counts); water variant optional.
