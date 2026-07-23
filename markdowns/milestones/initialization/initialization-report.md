---
title: Initialization — the 6-week sprint — report
status: done
updated: 2026-07-15
plan: initialization-plan.md
---

# Initialization — the 6-week sprint — report

## Current state

Done. The sprint executed weeks 1–6 and built the whole pipeline: custom cup scene → domain randomization → LeRobot-v3 data → 5k-scale generation → episode viewer. Tags v0.1–v0.4 shipped.

## Next steps

None — sprint complete. Active work is the [dataset-generation](../dataset-generation/dataset-generation-plan.md) epic; [training](../training/training-plan.md) and [infrastructure](../infrastructure/infrastructure-plan.md) are the other two.

## Findings / learnings (foundational — any new task inherits these)

- **Two-stage data pipeline by necessity:** `isaaclab` pins numpy<2 + gymnasium==1.2.1, irreconcilable with lerobot 0.4.4 (v3) → a separate `lerobot` conda env. The sim env writes intermediates; the `lerobot` env converts.
- **Obs/action alignment must be *proven*, not assumed** — gripper-causality + HOME-echo witnesses caught two real bugs (dummy-action gripper close; stale-HOLD first action).
- **`params.parquet` sidecar** keyed by `episode_index` carries the per-episode randomization record (LeRobot `save_episode()` has no custom columns).
- **Ship RGB-only** (depth is +104 MB/ep). Training sets 256² (policy-standard); 512² for showcase only. Codec = libsvtav1 (NVENC was 5 dB worse and encoding was never the bottleneck).
- **Cup asset:** the YCB scan has a domed bottom → a deterministic ~35° handle-lean; the authored `SM_Mug_A2` sits upright. Cup scale capped at 0.82 (gripper-width collision).
