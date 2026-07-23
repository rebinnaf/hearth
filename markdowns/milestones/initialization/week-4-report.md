---
title: Week 4 — report
status: done
updated: 2026-07-15
plan: week-4-plan.md
---

# Week 4 — Scale: 5,000 episodes with deliberate failures

**Exit state: ✅ complete (3 days early).** One overnight command sequence
produced a verified 5,000-episode LeRobot dataset with a 35% labeled-failure
mix, at a measured **$1.40 per 1,000 episodes**. The 5–10k target is satisfied
at 5k by decision (2026-07-15): the pipeline's economics are proven; the
larger number adds headline, not capability.

## What was built

- **Deliberate failure injection** (`grasp_controller.py`, `--fail_frac`):
  three modes sampled per episode — `offset_grasp` (2–5 cm lateral miss),
  `early_release` (gripper opens 0.3–1.0 s into the lift), `shallow_descend`
  (stops 2–4 cm high). Every injected parameter lands in the episode's PARAMS
  → filterable columns in `params.parquet`. Success labels stay honest.
- **Parallel conversion** (`hearth/data/convert_parallel.py`): N converter
  shards over contiguous episode ranges + lerobot's official
  `aggregate_datasets` merge; corrupt-episode skip; wave mode (`--start/--end`)
  converts while recording continues.
- **Camera-resolution knob** (`CamCfg` / `--cam_res`) after the 5k QA: training
  sets stay 256² (policy-standard); a 100-ep 512² showcase set for
  human-facing surfaces is planned for the next instance session.

## The dataset (`datasets/hearth-lift-cup-5k`, NFS)

| | |
|---|---|
| Episodes / frames | 5,000 / 1,999,992 (50 fps, ~8 s each) |
| Size | 15 GB (~3 MB/episode) |
| Failure mix | **35.1% labeled failures** (injection 40.1%: offset 84.6% fail, early-release 80.0%, shallow 93.1%; natural 1.0%) |
| Caveat | 138 early-release eps (2.8%) drop the cup *after* satisfying the success criterion — labeled per the frozen definition, `failure_mode` still recorded; release window tightened to ≤1.0 s for future runs |

## Verification (three independent ways)

Per-episode decode probe 5,000/5,000 · exhaustive ffmpeg packet scan of all
101 video chunks (zero errors) · repeated shuffled DataLoader passes at
**1,390 frames/s** (batch 64, 8 workers). One initial, non-reproducible
torchcodec reader error prompted the full scan — the files were proven clean;
lesson recorded: verify files before trusting a reader traceback.

## Economics (the writeup numbers; full phase table in NOTES.md)

| Phase | Rate |
|---|---|
| Recording (8 envs, A10, 2×256² cams) | 1,302 eps/hr solo · 1,100 contended |
| Conversion (parallel shards) | 384–539 eps/hr per wave, ~1,000 combined |
| 5k end-to-end (record ‖ convert waves) | **~7.5 h wall-clock** |
| Cost | **≈ $1.40 / 1,000 episodes** (interleaved) · session total ~$10.40 |
| Consumer decode | 1,390 frames/s shuffled |

Single-converter throughput (~60 eps/hr) is the known optimization target —
it's per-episode stats + arrow mapping, *not* video encoding (NVENC/streaming
experiments disproved the codec theory; NOTES.md 2026-07-14).

## Known issues / open items

- Failure mix landed at 35% vs the 20–30% target (pilot under-sampled the
  per-mode fail rates); `fail_frac 0.3` is the calibrated setting now.
- 512² showcase set (100 eps) pending next instance session.
- RunPod A6000 ($0.49/hr) still untried — card retry pending; trial it in
  daylight before the next bulk run.
- 10k top-up: optional, documented, needs batched intermediate deletion
  (1.57 TB > local disk) — or simply delete prior intermediates first.

## Week-5 entry points

The viewer reads `params.parquet` (column set now frozen: success,
failure_mode + failure params, all randomization axes, source_episode_index)
plus per-episode video. Dev data: the 100-ep set already on the Mac; the 5k
set's params.parquet can be synced without its videos for filter-scale
testing.
