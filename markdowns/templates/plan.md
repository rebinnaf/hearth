---
title: <name>
status: draft            # draft | active | done | deferred | superseded
owner: <name>
updated: <YYYY-MM-DD>
parent: # path to the parent epic's -plan.md, or blank if top-level epic
superseded_by: # set when this plan is retired
---

# <name>

> **Summary (for humans).** 2–4 plain-language sentences a teammate can read on
> its own: what this delivers and why. (Where it *stands* goes in the report, not
> here.)

## Requirements

What must be true for this to be "done" — scope, constraints, and the **gates**
(explicit pass/fail criteria). Use the table for gated milestones:

| # | milestone | gate (pass/fail) | status |
|---|-----------|------------------|--------|
| 1 |           |                  | ⬜ / 🟡 / ✅ |

## Steps

The ordered execution checklist; each item says how it's verified.

- [ ] **1. <step>** — what to do; how it's checked.
- [ ] **2. <step>**

<!-- When work starts, create <name>-report.md from templates/report.md for the
     living state + next steps + findings. Plan = intent; report = state. -->
