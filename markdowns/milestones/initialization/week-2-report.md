---
title: Week 2 — report
status: done
updated: 2026-07-15
plan: week-2-plan.md
---

# Week 2 Report — Domain Randomization

**Dates:** 2026-07-11 (Days 1–5 compressed into two sessions; a week ahead of plan)
**Cloud spend:** ~$5 this week (~$18 project total)

## What works

One command generates visually diverse, fully-parameterized grasp episodes:

```bash
python hearth/scripts/run_grasp.py --headless --enable_cameras --num_envs 8 --episodes 20
# → per-episode: SUCCESS/FAIL + a PARAMS {...} JSON line with every randomization value
python hearth/scripts/make_grid.py --headless --out media/week2-grid.png   # the 3×3 proof
```

**Video:** `videos/week2/week2-six-grasps-randomized.mp4` — 6 consecutive successful grasps (48 s, 720p), each episode with a different cup color/size/position, table texture, and lighting.

![week2 grid](media/week2-grid.png)

## Randomization axes (all via the event manager, all ranges in `RandomizationCfg`)

| Axis | Range | Mode | Recorded |
|---|---|---|---|
| Cup position | ±10 × ±25 cm | reset | ✅ (settled pose) |
| Cup yaw | full circle | reset | ✅ |
| Cup scale | 0.55–0.72 (body ≤ ~6.6 cm for the 8 cm gripper) | prestartup | ✅ (USD readback) |
| Cup mass | 0.2–0.5 kg | startup | ✅ (PhysX readback) |
| Friction (cup + fingers) | static 0.7–1.3, dynamic ≤ static | startup | ✅ (PhysX readback) |
| Cup color | RGB ≥ 0.15 floor | reset | ✅ |
| Table texture | 8 CC0 materials (wood/marble/tile/fabric) | reset | ✅ (filename) |
| Key light | 5–80k intensity, 3000–7500 K, ±35 cm, per env | reset | ✅ |
| Camera pose | ±3 cm / ±3° around 2 mounts | reset | ✅ (full pose) |

**Grasp success under full randomization: 19/20 (95%).** No controller changes since week 1 — robustness came from range calibration, per the "narrow the range, don't tune the controller" rule.

## Cameras

Two `TiledCamera`s (front-diagonal + side), RGB + depth, 256×256, headless, multi-env.
Throughput at 8 envs (incl. ~25 s startup): 0 cams 39 s / 1 cam 47 s / 2 cams 53 s per 10 episodes
→ **≈1,300 episodes/hour steady-state with 2 cameras** → 10k episodes ≲ 8 hrs ≈ **$6 GPU cost**.

## The three bugs the camera frames caught (the week's real story)

1. **Debug gizmos in training images** — the library task ships goal-pose axis markers (`debug_vis=True`); they rendered into every frame. Off now.
2. **Recorded ≠ rendered color** — tinting the YCB mug's red albedo meant every "randomized" color rendered dark red while the log claimed purple. Replaced with per-env solid materials whose rendered color *is* the recorded value. (General lesson: never trust a sampler's log; verify pixels.)
3. **The mug itself** — the YCB `025_mug` is a 3D scan: Y-up (it lay on its side for a week of sim time, unnoticed at livestream distance) and, once uprighted, its scan-domed bottom made it settle into a deterministic 35° handle-lean (28/30 settles at alignment 0.817). Collider-quality tuning didn't help. **Swapped to the authored `SM_Mug_A2`: 10/10 upright, alignment 1.000**, and DESCEND stalls dropped 7→1 per 20 episodes as a side effect.

None of these affected success metrics — a policy trained on the data would have inherited all three silently. Pixel-level QA before scaling is now a standing convention.

## Known issues / debt

- Ground plane's default grid pattern is visible around the table — looks sim-y in wide shots. Cosmetic; candidate week-3 polish (backdrop or neutral ground material).
- Two texture repeats possible within one grid (8-texture pool); fine at dataset scale.
- Light randomization is per-env key light over a fixed dim dome; no shadow-softness/area-light variation yet.
- `PhysxConvexDecompositionCollisionAPI` settings (64 hulls, shrink wrap) kept on the new asset — unverified whether they matter for the authored mesh.

## Week-3 entry points

- The PARAMS JSON line is exactly the per-episode metadata record for the LeRobot export — the recording layer is done, week 3 wires it to disk alongside camera streams.
- Camera data access pattern is proven (`scene["cam_front"].data.output["rgb"]` / `"distance_to_image_plane"`); the episode recorder loops over it per step.
- Follow LeRobot's video-encoding conventions exactly (ABC-paper lesson in the master plan): chunked MP4s per camera, `features` dict schema, documented decode throughput.
- Success labeler (`hearth/utils/success.py`) unchanged since week 1 — becomes the episode label field.
