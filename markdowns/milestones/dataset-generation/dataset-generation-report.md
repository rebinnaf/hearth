---
title: Dataset generation — report
status: in-progress
updated: 2026-07-23
plan: dataset-generation-plan.md
---

# Dataset generation — report

## Current state

Active. Quality/audits done, righting 5k shipped, pouring shipped v03. Ongoing: pour robustness + geometry randomization.

## Next steps

Continue the pour work — see [pouring-report.md](pouring-report.md).

## Findings / learnings (cross-task, for generation at scale)

- **2 workers is the tested-safe setting** — 4–5 concurrent Kit processes starve the renderer → black/frozen episodes. Generation is GPU-bound on rendering and does **not** parallelize (4 workers 17/hr, 5 → 11/hr).
- **Fresh process per batch** so startup-sampled axes (HDRI, per-env cup variants) actually vary across a run.
- **A gate must sample the population it claims to describe** — a hand-picked debug gate overestimated the lift rate by ~26 points.
- **Two-stage audit:** intermediates (numpy, on recorder output where privileged signals exist) + shipped-dataset (lerobot-free, on the final LeRobot v3). The offline outcome classifier is numpy-only in `hearth/data/outcome.py` so audits and CI run GPU-free.
- **Cost/throughput:** lift ≈ **$1.40 / 1k episodes**, ~1,300 eps/hr recording (zero recording tax); fluid ≈ **5×** the lift cost (~14.5 s/ep — isosurface is the 3×; particle count is nearly free).
