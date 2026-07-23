---
title: hearth-lift-cup
status: shipped
updated: 2026-07-15
---

# hearth-lift-cup — datasets

Two sets, same schema (documented below for the 100-ep demo; identical for 5k):

| Set | Episodes / frames | Size | Failures | Notes |
|---|---|---|---|---|
| `hearth-lift-cup-100ep` | 100 / 39,992 | 290 MB | 0 (natural only) | week-3 demo set |
| `hearth-lift-cup-5k` | 5,000 / 1,999,992 | 15 GB | **35.1% labeled** (40.1% injected: offset/early-release/shallow, params per episode) | week-4 production set |

5k-set caveats: 138 `early_release` episodes (2.8%) drop the cup *after* satisfying
the 60-step success criterion — labeled `success=true` per the frozen definition,
with `failure_mode=early_release` still recorded for filtering. Verified by
exhaustive packet scan (zero errors, 101 chunk files) + repeated shuffled
DataLoader passes (1,390 frames/s, batch 64, 8 workers); one non-reproducible
torchcodec reader error was observed once under 8-worker concurrency — if you
hit `Could not push packet to decoder`, retry or drop to 4 workers.

# hearth-lift-cup — 100-episode demo dataset

Photorealistic synthetic manipulation episodes: a Franka Panda arm grasps and
lifts a domain-randomized cup from a tabletop. Generated with Isaac Sim 5.1
(RTX rendering) + Isaac Lab 2.3.2 by a scripted expert with privileged state
access; **the dataset itself is non-privileged** — cup pose appears nowhere in
the observations, only in the per-episode metadata.

- **Format:** LeRobotDataset **v3** (written via the `lerobot` 0.4.4 creation
  API — chunked parquet + per-camera chunked MP4, SVT-AV1)
- **Episodes:** 100 — success 100/100 in this set (failures are kept and
  labeled when they occur; the upcoming 5k set injects 20–30% deliberate
  failures with the failure params recorded per episode)
- **Frames:** 39,992 @ 50 fps control rate (~8 s per episode)
- **Size:** 290 MB (~2.9 MB/episode)
- **Task string:** `"pick up the cup and lift it"`

## Schema

| Key | Content | Shape / dtype |
|---|---|---|
| `observation.images.cam_front` | RGB, front-right view | 256×256×3, video |
| `observation.images.cam_side` | RGB, side view | 256×256×3, video |
| `observation.state` | joint pos (7) + finger joints (2) + EE pos (3) + EE quat wxyz (4) | (16,) float32 |
| `action` | IK-Abs command: EE pos (3) + EE quat wxyz (4) + gripper open/close (1) | (8,) float32 |

The loader returns images as CHW float32 in [0, 1].

**Alignment guarantee:** frame *t* pairs `obs_t` with the action *computed
from* `obs_t` (applied at the next control step). Verified per-release by
`hearth/data/check_alignment.py` on two independent witnesses (gripper-close
causality; same-step action↔EE echo during the hold phase, where a ±1-step
shift would show a ~1 cm mismatch and the measured error is 0.0).

## Per-episode metadata: `params.parquet`

One row per episode, keyed by `episode_index` — the full randomization record
of the world that episode was generated in, plus the success label. Every
param is a typed column (filter/group directly); `params_json` carries the
full nested dict.

```python
import pandas as pd
from lerobot.datasets.lerobot_dataset import LeRobotDataset

ds = LeRobotDataset(repo_id="hearth/lift-cup", root="path/to/dataset")
params = pd.read_parquet("path/to/dataset/params.parquet")
failures = params[~params.success]                 # failure analysis
heavy = params[params.cup_mass_kg > 0.4]           # filter by physics
frame = ds[0]                                      # standard LeRobot access
```

## Randomization axes (sampled per episode, all recorded)

| Axis | Range | Mode |
|---|---|---|
| Cup spawn x, y | ±0.10 m × ±0.25 m | reset |
| Cup yaw | full circle | reset |
| Cup scale | 0.55 – 0.72 (body ≈ 5.1–6.6 cm) | per-env |
| Cup mass | 0.2 – 0.5 kg | startup |
| Static / dynamic friction (cup + fingers) | 0.7–1.3 / 0.5–1.1 | startup |
| Restitution | 0.0 – 0.05 | startup |
| Cup color (RGB) | 0.15 – 1.0 per channel | reset |
| Table texture | 8 materials (wood/marble/fabric) | reset |
| Key light intensity / color temp / position | 5k–80k / 3000–7500 K / ±0.35 m | reset |
| Camera pose (both cams) | ±3 cm, ±3° | reset |

## Success label

`success = cup rises ≥ 8 cm above its settled rest height AND the gripper
holds it (commanded closed, fingers not pinched empty) for 60 consecutive
steps` — computed by `hearth/utils/success.py` during generation. Failed
episodes are **kept and labeled**, not filtered.

## Generation pipeline & economics

Two-stage: the sim process records per-episode npz intermediates (no lerobot
dependency in the sim env), a converter process writes the LeRobotDataset.

- Generation throughput (8 envs, A10 24 GB, recording on): **1,302 eps/hr**
  (recording adds ~0% over the no-record baseline)
- Conversion throughput: **301 eps/hr** (8 parallel converter shards +
  lerobot `aggregate_datasets`; single process: ~55)
- Random-access decode throughput (DataLoader, batch 32, 4 workers, shuffled):
  **529 frames/s**
- Generation cost: ~**$0.30** for this set ≈ **$3 per 1,000 episodes**
  (A10 @ $0.75/hr; conversion dominates and parallelizes with next-batch
  generation at scale)

## Known limitations (deliberate for this demo)

- **Cup is espresso-sized** (5–7 cm body): scaled so the Franka's 8 cm
  parallel gripper can body-pinch it top-down. Full-size mugs need a rim or
  handle grasp — planned (would also widen the scale axis).
- **RGB only.** Depth (256², both cams) is captured by the pipeline but not
  shipped: MP4 is 8-bit/lossy, wrong for metric depth; float16 depth adds
  ~104 MB/episode. Available on request as a premium stream.
- **Hold-phase drift:** during the initial ~0.2 s HOME phase the arm glides
  ~1 cm/step (hold-current-pose is a moving target); obs↔action stay
  consistent. Episodes include these settle frames.
- Single object class, single scene, scripted expert (no perception in the
  loop — by design for synthetic data generation).

## Sample episode params

```json
{"cup_color_rgb": [0.468, 0.165, 0.404],
 "light": {"intensity": 78030.2, "color_temp_k": 6826.0, "pos": [0.12, 0.646, 0.904]},
 "table_texture": "Fabric077.jpg",
 "cam_front_pose": {"pos": [1.156, -0.334, 0.574], "quat_wxyz": [0.222, -0.279, 0.064, 0.932]},
 "cam_side_pose": {"pos": [0.538, 0.853, 0.431], "quat_wxyz": [-0.677, -0.146, -0.148, 0.707]},
 "cup_mass_kg": 0.4861, "cup_friction_static": 0.889, "cup_friction_dynamic": 0.518,
 "cup_scale": 0.6227, "cup_pos_xy": [0.5806, -0.1567], "cup_yaw_rad": -1.1432}
```
