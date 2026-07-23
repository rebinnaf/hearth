---
title: Quality & audits (Part A) — report
status: done
updated: 2026-07-18
plan: quality-and-audits-plan.md
---

# Quality & audits (Part A) — report

## Current state

Done — two-stage audits, the outcome classifier, and viewer surfacing built and validated on the local sets.

## Next steps

None — shipped (the 10k regen is deferred until training needs it).

## Findings / learnings

- The observed-**outcome** taxonomy is orthogonal to the injected `failure_mode`; it's classified once in numpy (`hearth/data/outcome.py`), independent of the torch success tracker, so the audit can cross-check them (`label_mismatch`).
- The **~2.8% early-release** caveat is the honest number on the 5k lift set; `--label_policy {keep,relabel,reject}` controls how strict conversion is about it.
