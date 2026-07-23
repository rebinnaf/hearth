---
title: Week 3 — report
status: done
updated: 2026-07-15
plan: week-3-plan.md
---

# Week 3 — Data Pipeline: LeRobot-native episode recording

**Exit state: ✅ complete (2 days early).** One command records fully-labeled
grasp episodes; a 100-episode dataset round-trips through LeRobot's own loader
and visualizer, with per-episode randomization params as filterable columns.

## What was built

```
run_grasp.py --record <dir>          # stage 1: sim → npz intermediates (hearth env)
hearth/data/recorder.py              #   EpisodeRecorder: RAM buffers → npz + manifest
hearth/data/convert_to_lerobot.py    # stage 2: npz → LeRobotDataset v3 (lerobot env)
hearth/data/check_alignment.py       # obs/action alignment witnesses (run per release)
hearth/scripts/lerobot_spike.py      # day-1 API spike (kept as living documentation)
```

## Architecture: two-stage, by necessity then by preference

One-stage (lerobot inside the sim env) is **impossible**: `isaaclab` pins
`numpy<2` + `gymnasium==1.2.1`; lerobot ≥0.4 (v3 format) needs numpy≥2 and
every lerobot version conflicts on gymnasium. Proven by a live install that
pip silently resolved to obsolete lerobot 0.3.3 while breaking isaaclab —
rolled back to an exact freeze snapshot (environment.md has the full story).

The forced split turned out to be the right design anyway:
- **zero recording tax**: 1,302 eps/hr with recording ≈ the 1,300 eps/hr
  no-recording baseline (RAM buffering + uncompressed npz to local disk);
- sim throughput is decoupled from video-encode cost (week 4 interleaves them);
- the sim env stays pristine (torch 2.7/cu128 untouched).

## Schema (frozen — see DATASET.md for the card)

2× RGB 256² video (SVT-AV1) · state (16,) · action (8,) · fps 50 ·
success + full randomization PARAMS in `params.parquet` keyed by
`episode_index` (lerobot's `save_episode()` accepts no custom columns —
verified on 0.4.4 — so the sidecar is the design, not a workaround).
Depth: captured on demand (`--record_depth`, +104 MB/ep float16), not shipped.

## Obs/action alignment (the bug class that kills IL datasets)

Contract: frame *t* = (obs_t, action_t) where action_t was computed FROM
obs_t. Two independent witnesses in `check_alignment.py`:
1. **Gripper causality** — close command at step t, finger gap first responds
   at t+1 (traced and asserted);
2. **HOME echo** — during HOME the action echoes the same-step EE pose
   exactly (measured error 0.0), while the arm's ~1 cm/step HOME drift means
   a ±1-step shift would read ~1.2e-2 m. Off-by-one ruled out quantitatively.

The witnesses caught two real bugs during development: the pre-loop dummy
action commanded gripper-close for one step (0.0 reads as "close" on a binary
term), and each episode's first applied action came from the previous
episode's stale HOLD state (done-handling ran after action compute; loop
reordered).

## Numbers (A10 24 GB, 8 envs, 2 cams)

| Metric | Value |
|---|---|
| Recording throughput (recording ON) | **1,302 eps/hr** (baseline without: ~1,300) |
| Intermediate size | 157 MB/ep (+104 with depth) |
| Final dataset size | 2.9 MB/ep (54:1 vs raw intermediates) |
| Conversion throughput | 55–60 eps/hr single process → **301 eps/hr** with 8 parallel shards + `aggregate_datasets` |
| Random-access decode (batch 32, 4 workers, shuffled) | **529 frames/s** on the 100-ep set |
| 100-ep run success rate | 100/100 (9 recovered DESCEND stalls) |
| Generation cost | ≈ $3 per 1,000 episodes (A10 @ $0.75/hr) |
| Week-3 cloud spend | ≈ $10 incl. overnight experiments (final: NOTES spend log) |

## Round-trip verification

- Full `DataLoader` pass over every frame: shapes/dtypes/ranges correct
  (images CHW float32 [0,1]).
- Pixel-QA in LeRobot's own visualizer (rerun .rrd, episodes incl. a natural
  failure) — user-verified: both cams, randomization visible, no gizmos,
  state/action curves in sync with video.
- `params.parquet` joins on `episode_index`; every randomization axis is a
  typed column.

## Known issues / limitations

- Cup is espresso-sized (scale-capped for the 8 cm gripper); top-down body
  pinch. Realism note + planned rim-grasp upgrade in DATASET.md.
- ~1 cm/step EE drift during the 0.2 s HOME phase (moving-target hold +
  3.6 mm ee-frame/IK offset mismatch). Consistent obs↔action; documented.
- lerobot loader requires `dataset.finalize()` before in-process readback
  (buffered metadata) — spike documents it.
- Conversion was the throughput bottleneck at scale (~55 eps/hr/process; NOT
  the codec — NVENC/streaming/async-writer all measured, NOTES.md). Solved by
  episode-range sharding + lerobot's official `aggregate_datasets`
  (`hearth/data/convert_parallel.py`, 301 eps/hr at 8 workers, scales with
  cores).

## Week-4 entry points

`week-4-plan.md` (committed): deliberate-failure injection
(implemented in grasp_controller as of this tag — `--fail_frac`), batched
generate→convert→delete orchestration, codec/throughput experiments, RunPod
decision, then the 5–10k run.
