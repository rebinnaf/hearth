# Plan 1 Part B — requirements and steps (pouring liquid between cups)

Working doc / execution checklist for Part B, same convention as `plan1a-` and `plan-a2-requirements-and-steps.md`. Full plan rationale in the approved plan; this tracks steps + the hard-won technical specifics.

**Milestones (plan-1 Part B):** (1) fluid pours believably between two fixed cups, no robot; (2) robot + scripted pour single config ≥60%; (3) randomized generation at scale + audits + card.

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
- [~] **1. Fluid sandbox (M1 GATE) — fundamental blocker SOLVED 2026-07-21.** Fluid falls, collides, pools stably in a box basin, renders, positions USD-readable. **The fix** (see NOTES): step via the low-level `omni.physx.get_physx_simulation_interface()` (`attach_stage`+`simulate`+`fetch_results`), NOT isaacsim.core `SimulationContext` (which didn't wire particle↔collider collision); `omni.physx.fabric` disabled; TGS solver + GPU dynamics; `physicsUtils.add_ground_plane`; cm units. **Remaining M1 (tuning, not blockers):** (a) reduce `contact_offset` for finer/liquid-looking fluid (0.8cm is chunky in a 5cm cup); (b) `add_physx_particle_isosurface`/smoothing for a fluid surface; (c) open **registry cup** container so fluid is visible + pools in cavity; (d) tilt source→target pour. Exit: rendered clip of believable pour source→target.
- [ ] **2. Fluid module** `hearth/tasks/pour_cup/fluid.py` — `FluidCfg`, `add_fluid_system`, `fill_container`, `particles_in_bounds`.
- [ ] **3. Pour env** `hearth/tasks/pour_cup/{__init__,pour_cup_env_cfg}.py` — source+target from registry (MultiUsd), particle system in `__post_init__`, register `Hearth-Pour-Cup-v0`, handle fabric-off in sim setup.
- [ ] **4. Pour controller** `pour_controller.py` — HOME→grasp source→LIFT→TRANSPORT→TILT(angle-rate/hold/height)→RETURN→REPLACE→RETREAT.
- [ ] **5. Success + dense label** `hearth/utils/pour_success.py` — ≥X% in target ∧ ≤Y% on table (latched); per-step in-target count via recorder extras.
- [ ] **6. Pour outcome taxonomy** — `classify_pour_episode` in `outcome.py` (poured/underfilled/spilled/missed_target/dropped_source), task-gated in `audit_intermediates`, fixtures.
- [ ] **7. Runner** `hearth/scripts/run_pour.py` from `run_right.py` — extras (particle counts, cup ids), pour params, outcome-at-flush.
- [ ] **8. Generation (M3).** `run_batched_generation.py --script hearth/scripts/run_pour.py`. Measure per-episode cost in M2 first → pick dataset size (likely 2–3k given 5–20× fluid cost), short episodes, modest particles. `--audit require` → aggregate → stage-2 audit → viewer + `DATASET-POUR-CUP.md` → terminate.

## Gates / risks

- **M1** believable pour + USD-readable counts (make-or-break). · **M2** ≥60% single-config + measured per-episode $/wall-time. · **M3** randomized audited dataset + card.
- Top risk: fabric-off vs isaaclab rendering integration (the pour env may need a custom AppLauncher/SimulationCfg). Then: fluid cost (5–20×), GPU particle-contact buffer with two containers + robot, live particle counts needing USD positions.
- Default liquid: viscous + colored (reads better at low particle counts); water variant optional.
