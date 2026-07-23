---
title: hearth-right-cup-5k
status: shipped
updated: 2026-07-19
---

# hearth-right-cup-5k — dataset card

**Task:** `right the tipped cup` — a cup lies on its side (random tip direction ±π, random roll, random position ±10×±20 cm); the Franka grasps it perpendicular to the lying axis, lifts ~10 cm, rotates the wrist in two phases (78° up high + squaring the last 12° at table height), lowers until base contact, releases, retreats. Scripted expert with privileged state; observations strictly non-privileged (pixels + proprioception). Success: upright within 10°, base on the table, stable ≥60 consecutive steps, gripper retreated ≥10 cm.

| | |
|---|---|
| Episodes | **4,892** (4,991 recorded, 2.0 % dropped by audit/conversion — accounting below) |
| Frames | 2,907,757 @ 50 fps (12 s episodes) |
| Format | LeRobotDataset v3 (chunked parquet + AV1 MP4), `params.parquet` sidecar keyed by `episode_index` |
| Observations | 2× RGB 256×256 (`cam_front`, `cam_side`) · `observation.state` (16): 7 joints + 2 fingers + EE pose |
| Actions | (8): absolute EE pose + gripper (IK-Abs) |
| Success rate | 57.6 % — failures kept and labeled, never filtered |
| Backdrops | 8 distinct kitchen/interior HDRIs (one per batch; batch recorded per episode) |
| Cup assets | 59 distinct procedural cups from the 300-cup registry (see limitations) + full per-cup parameter vectors in episode metadata |
| Location | `/lambda/nfs/hearth/datasets/hearth-right-cup-5k` (NFS); 100-episode browsable sample in the viewer (`right-cup-5k`) |

## Observed-outcome taxonomy (every episode classified, 99.8 % coverage)

| outcome | n | share |
|---|---|---|
| righted | 3,347 | 68.4 % |
| miss (pinched air) | 478 | 9.8 % |
| slip_during_rotation | 459 | 9.4 % |
| rolled_away (the task's characteristic failure) | 431 | 8.8 % |
| placed_but_toppled | 141 | 2.9 % |
| stall_timeout | 25 | 0.5 % |
| unknown | 11 | 0.2 % |

Outcomes are classified at recording time from privileged per-step cup pose + the controller state machine (phase attribution), independently of the success latch; `outcome_evidence` (end tilt, max height, displacement, drop phase) ships per episode. A dense per-step tilt-from-vertical signal is recoverable from the recorded cup quaternion extras at intermediates level.

## Handled vs handleless (customers will ask)

- **Handleless cups: 80 % success** (n=2,087) — they roll (rolled_away dominates their failures), but the perpendicular grasp is clean.
- **Handled cups: 41 % success** (n=2,805) — the handle snags the top-down perpendicular grasp; slips and misses dominate. A handle-aware grasp-site policy is the obvious next controller improvement.

## Quality / audit trail

- **Stage-1 (intermediates) audit per batch**: tensor sanity, teleports, raw-frame black/frozen, obs/action alignment witnesses, righting-taxonomy label cross-check. Per-batch rejection 0.5–1.4 %.
- **Conversion**: audit verdicts enforced (`--audit` auto); rejected episodes dropped with per-batch accounting; 4,991 → 4,892 (2.0 % total).
- **Stage-2 (shipped) audit**: 4,892/4,892 ok — 0 warns, 0 rejects (C1 tensors, C2 teleports, C3 index integrity, C6 params sidecar; C5 label heuristics are grasp-specific and correctly skipped — label verification for righting happens at stage 1 with the righting taxonomy).
- **Full ffmpeg packet scan** across all video chunks (count vs frame totals).

## Known limitations

- **Cup variety is a per-run axis, not per-episode**: MultiUsd asset choice binds at scene creation, so 8 envs × 8 batches → 59 distinct cups (not the full 300-cup registry). Fix path: more, smaller batches, or per-reset asset swapping.
- `hdri` and cup identity vary per batch/env; all other randomization axes (spawn pose, tip direction, roll, lighting, textures, tablecloth, camera jitter) sample per episode and are recorded.
- Salvaged batch 6 has 616 episodes (recorder reaped at a shutdown hang after episode 616; all recorded episodes intact and audited).

## Generation economics

8 batches (fresh process per batch → HDRI + cup-set variety), interleaved 26-worker conversion with intermediate deletion (12 s episodes ≈ 1.2 TB of intermediates would otherwise accumulate). Recording ~560 eps/hr; conversion ~330 eps/hr (the bottleneck for 12 s episodes). Wall ~22 h on one A10 including two recovered incidents (a Kit shutdown-hang zombie and a killed conversion — both now guarded in the driver); ≈ $29 all-in, ≈ $5.9 / 1,000 episodes.
