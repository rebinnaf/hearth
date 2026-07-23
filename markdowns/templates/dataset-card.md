---
title: <dataset-id>
status: shipped          # shipped | superseded
updated: <YYYY-MM-DD>
---

# `<dataset-id>` — dataset card

**Read this first.** One paragraph: what the set is, what it supersedes, and the
single most important caveat before anyone trains on it.

## What it is

Prose description of the task and how the data was produced.

| | |
|---|---|
| Task id | `<task_id>` |
| Robot | Franka Panda, IK-Abs control (`DifferentialIKController`, dls) |
| Cameras | `front`, `wrist`, 256×256 RGB |
| Rate | 30 fps (control 60 Hz; every 2nd step recorded) |
| State / action | 16-d / 8-d |
| Cups | procedural registry (handled + handleless) |
| **Shipped size** | **<N episodes / M frames / X MB>** |

## Limitations

1. Numbered, honest list — what a training user must know.

## How it was generated

Command(s), pinned solver config (the parts that are part of the task
definition), randomized axes vs fixed axes.

## Audit

Which audit ran (`audit_dataset.py`), the result (N/N clean), and where the
report lives (`<dataset>/audit_report.json`).
