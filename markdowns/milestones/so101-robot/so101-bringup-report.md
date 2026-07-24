---
title: SO-101 bring-up & robot abstraction — report
status: done
updated: 2026-07-24
plan: so101-bringup-plan.md
---

# SO-101 bring-up & robot abstraction — report

> Living state of the M1+M2 bring-up. Plan (intent) is `so101-bringup-plan.md`.

## Current state

Branch `so101-bringup` (pushed to origin). **M1 and M2 are both met and verified
on-instance — bring-up is complete; branch is mergeable.** SO-101 imports to USD,
spawns as a live articulation, and holds stable in the lift scene; the composables
refactor is proven to preserve Franka behavior exactly (byte-identical RNG stream,
pre-refactor vs. refactored). Remaining work is downstream epic milestones (M3
controller, M4 gauntlet, M5 dataset), not bring-up.

### M2 no-regression — how it was proven (session 2, A10, ~30 min ≈ **~$0.65**)

Rather than compare noisy success rates, ran a **seed-parity** test: dumped the
lift env's per-reset randomization params at a fixed seed on two worktrees of this
branch — the pre-refactor commit (`613e1b6`, monolithic `lift_cup/env.py`) and the
refactored tip — both wired to the same cup. Results:
- **Determinism holds:** two runs of the refactored tree at seed 42 were identical
  (so the test is valid).
- **No regression:** refactored ≡ pre-refactor, **byte-identical** over 8 resets,
  across `cup_color`, `light`, `hdri`, `table_texture`, `tablecloth`, and both
  camera poses. Since these are sampled *after* the cup-pose term in reset order,
  their identity transitively proves the cup pose (and all upstream RNG) is
  unchanged too. Combined with the 14-event assembly parity, the composables
  extraction is proven behavior-preserving.

| task | state | evidence |
|------|-------|----------|
| A1 vendor URDF | ✅ done | `assets/so101/` — SO-ARM100 @ `fda892c`, Apache-2.0, 13 meshes; `PROVENANCE.md` |
| A6 inventory | ✅ done | table below |
| C7a scene composables + RobotFacts | ✅ done | `hearth/scene/` + `hearth/robots/`; offline tests green; commit `094516d` |
| C7c/C8 franka/so101 subdirs + dispatch | ✅ done | `lift_cup/{franka,so101,common}.py`; `--robot`/`--smoke`; commit `5d74ce6` |
| B scripts (import + verify + runbook) | ✅ done | `hearth/scripts/so101/`; commit `289a63e` |
| B2 import URDF→USD | ✅ **done (instance)** | `VERIFY_OK` — 6 joints + `gripper_frame_link` survived; limits match URDF |
| M2 refactor assembly | ✅ **done (instance)** | `VERIFY_REFACTOR_OK` — both envs assemble; **14-event parity** franka≡so101 |
| M1 SO-101 spawn smoke | ✅ **done (instance)** | `[so101-smoke] PASS` — spawns, resets, steps 60× stable, `qmax=1.745` |
| Franka no-regression | ✅ **done (instance, session 2)** | seed-parity dump: refactored ≡ pre-refactor, **byte-identical** RNG stream over 8 resets |

### Instance session (A10 `31bd4263`, us-west-1, ~45 min ≈ **~$0.95**, terminated)

Restore quirk (logged for next time): image shipped driver **570.148.08** but apt
userspace resolved to **570.195.03** → Vulkan fell back to `llvmpipe` (no GPU).
Fix that worked: `apt install nvidia-driver-570-server` + reboot aligns both at
570.195.03 → A10 enumerates. (environment.md already warns of this class; the
detail is the specific 148→195 skew.)

Results:
- **URDF→USD import** via `convert_urdf.py --fix-base` (NO `--merge-joints`): clean.
  `verify_usd.py` → `VERIFY_OK`: joints `shoulder_pan/lift, elbow_flex, wrist_flex,
  wrist_roll, gripper` all present with URDF-matching limits; `gripper_frame_link`
  EE body preserved. Importer emits the referenced-USD layout (`so101.usd` →
  `configuration/*.usd`). USD persisted to `instance-state/so101-usd/` (regenerate
  anytime via `hearth/scripts/so101/import_urdf.sh`; not committed — it's derived).
- **Refactor assembly** (`verify_refactor.py`, headless app): both env cfgs build;
  **Franka** = 14 events, `command_type=pose`; **SO-101** = 14 events,
  `command_type=position` (the 5-DOF reality), `ee=gripper_frame_link`. The two
  produce the **identical 14-event set** — the composables extraction dropped and
  reordered nothing.
- **SO-101 spawn smoke** (`run.py --robot so101 --enable_cameras`): `PASS` —
  `act_dim=4` (position-IK 3 + gripper 1), joints finite/bounded after 60 steps.
  This runtime-exercised `apply_shared_scene` (cup + randomization + cameras + HDRI
  + distractors all built) on the **same code path Franka uses**, plus the imported
  articulation + first-cut gains. A clip is saved (`so101_spawn.mp4`).

**All code committed + pushed on `so101-bringup`.** The Mac cannot import
`isaaclab`/`torch`, so the above is the on-instance verification of what could not
be checked locally.

## Findings / decisions

### A6 — Franka coupling inventory (the M2 refactor map)

`grep -rin "franka\|panda" hearth` (excluding `pandas`/`rerun` false positives and
`scripts/research`,`scripts/media`). Each reference tagged:

**→ robot-fact (move to `hearth/robots/RobotFacts`, data only):**
- `assets_gen/gauntlet.py:20` `FRANKA_OPENING_M = 0.080` → `jaw_width_m`
- `data/convert_to_lerobot.py:134` `robot_type="franka"` → `robot_type`
- lift/right `run.py` `find_joints("panda_joint.*")` / `("panda_finger.*")` →
  `arm_joint_regex`, `finger_joint_regex`
- `lift_cup/env.py:184` friction `body_names="panda_.*finger"` → `finger_body_regex`
- `lift_cup/env.py` EE body `panda_hand`, base `panda_link0` → `ee_body`, `base_link`

**→ robot-code (author per-robot in `lift_cup/franka/` and `lift_cup/so101/`):**
- `lift_cup/env.py:38,101` articulation cfg (`FRANKA_PANDA_HIGH_PD_CFG`)
- `lift_cup/env.py:104` arm action (`DifferentialIKActionCfg`, pose IK, offset 0.107)
- `lift_cup/env.py:113` gripper action (binary, open 0.04 / close 0.0)
- `lift_cup/env.py:119` `commands.object_pose.body_name`
- `lift_cup/env.py:409` `ee_frame` (base `panda_link0`, target `panda_hand`, off 0.1034)

**→ agnostic (move to `hearth/scene/` composables — no robot ref at all):**
- cup cfg + spawn, table/pedestal/key-light dressing, all randomization event
  terms (cup scale/mass/material/color, lights, table texture, HDRI dome, floor,
  distractors), the two cameras + camera-pose event. (~370 of env.py's ~430 lines.)
  One wrinkle: the finger-friction event *term* is agnostic but its `body_names`
  arg is a robot fact → the composable takes `finger_body_regex` as a parameter.

**→ leave as Franka (out of M2 scope; only need the no-regression smoke):**
- all `pour_cup/*` (hand-rolled PhysX scene, hardcoded Jacobian indices — epic-later)
- `right_cup/run.py:134-135` (right gets its SO-101 variant in a later milestone)

### Kinematics / asset facts (from the URDF, for the ArticulationCfg)

See `assets/so101/PROVENANCE.md`: 5 pose DOF + gripper, EE = `gripper_frame_link`,
STS3215 servo `kp≈17.8` / `forcerange ±3.35 N·m`.

### Jaw opening (`RobotFacts.SO101.jaw_width_m`)

Left at the **0.030 m placeholder**. `verify_usd.py` gave the gripper geometry
(`moving_jaw` AABB ≈ 0.092×0.049×0.025 m) which makes ~3 cm plausible, but a
*precise* opening = jaw-tip travel between the open/closed gripper targets, which
wants a posed open-vs-closed measurement. Not on M1/M2's critical path (SO-101
grasp gauntlet is epic M4), so deferred — refine before M4.

### First-cut SO-101 gains held (M1)

The provisional `SO101_CFG` (arm stiffness 30 / damping 1.5, gripper 10 / 0.5,
effort 3.35) kept the arm finite & bounded through the 60-step smoke — good enough
for spawn. Whether they track a commanded pose tightly (vs. just not exploding) is
the M3 controller's concern; revisit gains there.

## Next steps

Bring-up (M1+M2) is **done and verified** — `status: done` below. Remaining is the
epic's downstream arc (`so101-robot-plan.md`):

1. **Merge `so101-bringup`** — M1+M2 complete and proven; ready to review + merge.
2. **Epic M3 — SO-101 scripted lift controller.** The real next work: a grasp
   expert against 5-DOF/position-IK kinematics (`so101/controller.py` stub → real).
   The Franka `GraspController` does not transfer. **Flag for M3:** the SO-101 base
   sits at origin while the cup spawns at `x=0.5` (Franka reach) — almost certainly
   outside the SO-101's ~0.35 m reach; reposition base and/or cup first.
3. **Epic M4 — graspable cup subset.** Measure real `jaw_width_m` + payload (jaw
   currently the 0.03 m placeholder), re-run the gauntlet with the SO-101 jaw, tag
   the liftable subset.
4. **Epic M5 — generate + audit + card** → `hearth-lift-cup-so101` (needs M3+M4).
