---
title: Cup registry & righting task — report
status: done
updated: 2026-07-19
plan: cup-registry-and-righting-plan.md
---

# Cup registry & righting task — report

## Current state

Done — 300-cup procedural registry + hearth-right-cup-5k shipped (see [dataset-right-cup.md](dataset-right-cup.md)).

## Next steps

None — shipped.

## Findings / learnings

- **Headline behavioral finding:** handled cups grasp far worse than handleless (righting **41% vs 80%**) — the handle snags the perpendicular grasp. This drives the handle-aware grasp and the pour reorient stage.
- **Force-limited grip:** limit the **force**, not the finger position (`grip_force 40` N via `set_dof_max_forces`) — commanding fully-shut at the 200 N default wedges tapered cups out.
- **Handle-aware grasp yaw:** the handle is always at the cup's **local +x** (`meshgen.py`), so its world direction is just the cup yaw; close the fingers on the handle-free ±y axis.
- **Registry:** 300 cups (93% gen pass, 300/300 sim-gauntlet), 58% handled, 6–14 cm, 38–500 g. `MultiUsd` binds assets per env **at startup** (a per-run axis → use more, smaller batches for variety).
- **Registry params describe an authored profile, not the collision width at an arbitrary height** — measure the contact gap at CLOSE, don't predict it from base→top radius (predicting it ignored `bulge_frac`, over-squeezed, and broke a working cup 72%→0%).
