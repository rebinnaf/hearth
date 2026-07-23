# hearth docs

The story of this project and where each piece stands. **Start with
[`status.md`](status.md).**

## The milestones (epics)

All work lives under [`milestones/`](milestones/) — one folder per **epic**
(a milestone in the project). hearth began with the **initialization** epic (the
6-week sprint that built the pipeline) and then split into several more:

```
milestones/
  initialization/      the 6-week sprint that built the pipeline   (done)
  dataset-generation/  quality + the task catalog                  (ACTIVE)
  so101-robot/         second arm (SO-101) + first SO-101 dataset  (draft)
  training/            train & verify a policy                     (deferred)
  infrastructure/      run generation at scale                     (draft)
  alphago-sim/         AlphaGo-style search as a data generator     (draft)
```

## The plan / report convention

Inside an epic, every unit of work — the epic itself **or** a subtask — is a base
name with up to two files:

| file | holds | when it exists |
|------|-------|----------------|
| `<name>-plan.md` | **Summary · Requirements · Steps** — the intent | always |
| `<name>-report.md` | **Current state · Next steps · Findings** — the state | **only once work has started** |

A `-plan.md` with no matching `-report.md` = **not started yet**. Add the report
when work begins; it becomes the living record. Subtasks live **flat** in the epic
folder with the same pairing.

```
milestones/initialization/
  initialization-plan.md   initialization-report.md      (the epic)
  week-1-plan.md           week-1-report.md              (subtasks, flat) … week-5

milestones/dataset-generation/
  dataset-generation-plan.md   dataset-generation-report.md
  quality-and-audits-plan.md   quality-and-audits-report.md
  cup-registry-and-righting-plan.md   …-report.md
  pouring-plan.md          pouring-report.md
  pouring-milestones.md  pouring-worklist.md      (superseded plans, status: superseded)
  dataset-lift-cup.md  dataset-right-cup.md  dataset-pour-cup.md   (dataset cards)

milestones/training/        training-plan.md         (no report → not started)
milestones/infrastructure/  infrastructure-plan.md   (no report → not started)
```

**Dataset cards** (`dataset-<name>.md`) are the deliverable docs for each shipped
dataset — what it is, its limits, how it was made. Read one before using a dataset.

## The rest of markdowns/

| Path | What it is |
|------|-----------|
| [`status.md`](status.md) | Project-wide dashboard: per-epic/task status + the single next action; points at the active report. |
| [`reference/`](reference/) | [`environment.md`](reference/environment.md), [`simulator-comparison.md`](reference/simulator-comparison.md), [`roadmap.md`](reference/roadmap.md), [`writeup.md`](reference/writeup.md). |
| [`templates/`](templates/) | [`plan.md`](templates/plan.md), [`report.md`](templates/report.md), [`dataset-card.md`](templates/dataset-card.md). |

## Conventions

- **New epic** → a folder under `milestones/` + `<epic>-plan.md`.
- **New subtask** → `<name>-plan.md` in the epic folder (`parent:` = the epic's plan).
- **Begin work** → add `<name>-report.md` (from [`templates/report.md`](templates/report.md)); keep its state live.
- **Naming** is lowercase kebab-case; `README.md` is the only exception.
- **Supersede** a plan → set `status: superseded` + `superseded_by:` (it stays in the epic).
- **End of a session** → update the report(s), then [`status.md`](status.md).

The `hearth-docs` agent maintains all of this.
