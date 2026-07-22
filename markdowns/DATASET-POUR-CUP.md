# `hearth-pour-cup-v0` — dataset card (VERIFICATION SCALE, NOT A PRODUCTION SET)

**Read this section before using the data.** This is a first verification set
produced in one overnight session. It is small, its pour task mostly fails, and
it carries caveats that do not apply to the shipped lift/righting datasets.

## What it is

A Franka Panda grasps a liquid-filled cup from a table and pours it into a
second cup. Liquid is a real PhysX PBD particle fluid — not a proxy — simulated
in the same scene as the robot with two-way coupling.

| | |
|---|---|
| Task id | `pour_cup` |
| Robot | Franka Panda, IK-Abs control (`DifferentialIKController`, dls) |
| Cameras | `front` (fixed table view), `wrist` (mounted on `panda_hand`), 256x256 RGB |
| Rate | 20 fps (control runs at 60 Hz; every 3rd step recorded) |
| State / action | 16-d (9 joint pos + 3 EE pos + 4 EE quat) / 8-d (EE pose + gripper) |
| Per-step extras | `ctrl_state`, `in_target`, `spilled` (particle counts) |
| Cups | procedural registry, `cup_scale` 0.65, sampled from a 40-cup pool |
| **Shipped size** | **19 episodes / 7,296 frames / 14 MB** (65 generated, 46 dropped by the audit) |
| Location | `/lambda/nfs/hearth/datasets/hearth-pour-cup-v0` (NFS) |
| Final audit | **19/19 OK, 0 warn, 0 reject** — every shipped episode passes C1-C6 |
| Demo clips | `media/pour/pour-front.mp4`, `pour-wrist.mp4` (cup_0025, 86.3% transfer, real recorded frames) |
| Randomization | source/target cup identity, `fill_frac` (0.25-0.70 of cavity), seed |

## Two tasks, labelled separately

Each episode carries **per-stage** labels, because a single end-to-end label
tells you nothing about which stage failed:

* `lift_success` — cup raised >=8 cm AND still held. Sampled **at the LIFT->TRANSPORT
  transition**, not at episode end (RETREAT reopens the gripper and REPLACE puts
  the cup back, so end-of-episode readings always look like failure).
* `pour_success` — >=60% of particles in the target cup AND <=15% spilled,
  measured **post-retreat**.

**Success rates (40-cup random pool):**

| stage | rate (65 generated episodes) |
|---|---|
| lift | **78%** (51/65) |
| pour | **6%** (4/65) |

An 8-cup diagnostic gate measured 87.5% / 12.5%, but those cups were
hand-picked during debugging. **The pool-sampled numbers above are the honest
ones** — the gate overestimated lift by ~26 points because the pool contains
cups (e.g. very short ones) that the current grasp cannot handle at all.

## Known limitations — please read

1. **The pour task mostly fails (6%).** Effective tilt saturates around
   105-112 deg against a ~110 deg transfer cliff measured in the fixed-cup sweep.
   Ruled out as fixes: slower tilt rate, longer hold, larger commanded tilt,
   higher fill. The failure is cup-geometry dependent and unexplained. Treat this
   as a *lift* dataset with pour attempts attached, not a pour dataset.
2. **Solver settings are part of the task definition.** The pour does NOT
   converge under timestep refinement: spill was 0% at `substeps=4`, 18% at
   `substeps=16` in the same scene. `substeps=4`, `solver_position_iterations=16`,
   `particle_contact_offset=3 mm` are pinned; changing them changes the labels.
   Spill-derived labels are the most solver-sensitive thing here.
3. **⚠️ THIS DATASET WAS GENERATED WITH A PHYSICS BUG — REGENERATE BEFORE USE.**
   Kit's `simulation_app.update()` was stepping physics in addition to our manual
   `simulate()` calls, so every rendered frame injected an extra uncontrolled
   physics step. Episodes recorded here therefore have corrupted trajectories and
   labels that describe them. Fixed 2026-07-22 by
   `carb.settings.set("/app/player/playSimulations", False)`; afterwards the same
   seed+cup gives 96.9% at BOTH ~0 and 192 rendered frames (previously 96.9% vs
   ~52%). **The earlier claim in this card that "rendering cadence perturbs
   outcomes" was wrong — it was our bug, not a solver property.**
4. **The `wrist` camera has low variation** (~85% near-identical consecutive
   frames). The scene is a bare bright table with no HDRI, textured floor or
   distractors — unlike the lift/righting sets — so the wrist view is mostly
   uniform background. The `front` camera is fine (~42%).
5. **No reorient task.** Handled cups need a "turn the handle away" stage that
   does not exist yet. Handle-aware grasp yaw IS implemented (the handle is
   always at the cup's local +x), which is why handled cups now lift at all.
6. **Verification scale.** 19 shipped episodes, not thousands.
7. **70.8% of generated episodes were dropped by the audit**, dominated by
   `alignment_gripper: fingers moved before/at close cmd — actions lag observations`.
   **Most likely a SUBSAMPLING ARTIFACT, not a real misalignment:** we record every
   3rd control step (20 fps), so the fingers visibly move between samples while the
   sampled action still reads "open". The alignment check was written for dense
   50 fps recording. **Unverified** — before the next run, either record every step
   (`--record_every 1`) and re-audit, or teach `audit_intermediates` about the
   subsampling factor. Until then, treat the 70.8% as unexplained rather than benign.
   The 19 shipped episodes pass the check outright.

## Generation

`hearth/scripts/run_pour_batch.py` -> `run_pour.py --record` -> npz intermediates
-> `merge_intermediates.py` -> `convert_parallel.py` (LeRobot v3) -> `audit_dataset.py`.

**Do not raise the worker count.** The A10 is GPU-bound on rendering; 4-5
concurrent Kit processes starve the Replicator annotators and produce **black,
frozen episodes** (a 4-worker run audited at 41.7% rejection). 2 workers is the
tested-safe setting. Multi-process does not scale here anyway: 4 workers gave
17 eps/hr, 5 gave 11.

## Architecture note

This task does **not** use a ManagerBased env. An initialised `SimulationContext`
freezes the PBD particle solver (nine configurations tested; consistent with
IsaacLab issue #2004, which states fluid is unsupported through the Isaac Lab
API). The scene is built and stepped directly via `omni.physx`, with
`omni.physics.tensors` supplying DOF state and Jacobians, and Isaac Lab's
`DifferentialIKController` reused as pure math. Consequence: **no event manager**,
so randomization is applied in the runner rather than through event terms.
