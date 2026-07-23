---
title: Week 1 — report
status: done
updated: 2026-07-15
plan: week-1-plan.md
---

# Week 1 Report — Foundation: environment, custom task, scripted grasp

**Dates:** 2026-07-02 → 2026-07-11 (Days 0–5 of the 6-week plan; finished ~2 days early)
**Cloud spend:** ~$13 total (budget was ≤$20)

## What works end-to-end

One command runs scripted cup-grasp episodes with success labeling:

```bash
python hearth/scripts/run_grasp.py --headless --num_envs 8 --episodes 20        # randomized spawns
python hearth/scripts/run_grasp.py --headless --num_envs 1 --episodes 5 --fixed # fixed-position gate
python hearth/scripts/run_grasp.py --headless --num_envs 1 --episodes 4 --video out/  # + MP4s
```

- **Stack:** Isaac Sim 5.1.0 + Isaac Lab v2.3.2 (pinned) on a Lambda A10 24 GB; everything durable on persistent NFS; fresh-instance restore ≈ 5 min (environment.md).
- **Task:** `Hearth-Lift-Cup-v0` — Franka + table + YCB mug, IK-Abs action space (8-dim: EE pose + gripper). Our own gym registration; library code never modified.
- **Cup asset:** `assets/cup/cup.usd` (1.1 KB) — USD wrapper referencing NVIDIA's bundled YCB mug with our physics layered on top (RigidBodyAPI, 0.3 kg, convex-decomposition colliders). Built by `hearth/scripts/build_cup_asset.py`.
- **Controller:** `grasp_controller.py` state machine (HOME → PRE_GRASP → DESCEND → CLOSE → LIFT → HOLD), vectorized PyTorch, all tunables in `GraspCfg`.
- **Success labeling:** `hearth/utils/success.py` — cup rises ≥ 8 cm above its *rest* height AND a genuine 60-step hold (finger-gap check rejects grabbed-air). This function becomes the week-3 episode label.

## Results

| Gate | Criterion | Result |
|------|-----------|--------|
| Day 4: fixed cup position | 5 consecutive successes | **5/5**, zero state timeouts |
| Day 5: randomized spawns (±10 cm × ±25 cm) | ≥50% over 20 episodes (bonus ≥70%) | **20/20 (100%)** |

No controller tuning was needed beyond the defaults; per the plan's "don't over-tune" note we stopped here.

## Tuning notes / bugs worth remembering

1. **Cup vs gripper geometry:** the YCB mug body (~8 cm) equals the Franka's full gripper opening — the unscaled mug physically cannot be grasped. Cup scaled to 0.8 (~6.5 cm).
2. **Moving-target lift bug:** LIFT's target was computed live as "cup + lift_height"; once grasped, the cup rises with the hand and the target climbs away forever — the state only exited via timeout, and the arm kept climbing through HOLD. Fix: freeze the lift target at the moment the grasp closes.
3. **Inflated success baseline:** the baseline z was captured at reset, while the cup still hung at spawn height (2.7 cm above rest) — silently raising the success bar. Fix: capture the baseline when the controller leaves HOME (cup settled).
4. Bugs 2 and 3 **canceled each other** — the run looked 5/5 before either was found. The fixed-position gate plus per-state timeout accounting exposed them; a success-rate metric alone never would have. This becomes a data-quality argument in the writeup: our episodes are validated at the state-machine level, not just labeled pass/fail.

## Known issues / debt

- Episode length fixed at 8 s (~400 steps at 50 Hz); fine for data gen, revisit if episodes/hour needs pushing in week 4.
- Grasp is top-down at the cup's root; the mug handle is ignored (fine at scale 0.8 — the gripper clears it). Side grasps untested.
- `--video` renders the default viewport (single env); camera placement/resolution is week-2 work anyway.
- Lambda's Ubuntu 22.04 image now preinstalls the NVIDIA driver but not the graphics/encoder userspace — see environment.md for the one-line fix (GL/Vulkan + NVENC packages).

## Week-2 entry points

- Randomization already proven: cup spawn uses the event manager (`reset_object_position`); week 2 adds terms for scale/color/material, table texture, lights, friction/mass — all in `lift_cup_env_cfg.py`, plus 2–3 cameras.
- One config drives everything: extend `CupCfg`/env cfg dataclasses, never inline constants.
- Exit target: one command → visually diverse episodes + a 3×3 grid image.
