# Contributing to `hearth`

Read this before your first change. It captures the conventions the codebase
already follows so the team stays consistent.

## Repo map

| Path | What it is |
|------|-----------|
| `hearth/tasks/` | One self-contained package per task (unified `env`/`scene` · `controller` · `success` · `run` layout + `TASKS` registry). See `hearth/tasks/README.md`. |
| `hearth/scripts/` | Cross-task tooling grouped by domain. See `hearth/scripts/README.md`. |
| `hearth/` (other) | `assets_gen/` (cup registry), `data/` (recorder, converter, audits, offline outcome classifier). |
| `markdowns/` | All docs. Start at `markdowns/status.md`; map in `markdowns/README.md`. |
| `viewer/` | The dataset viewer (Vite + React + Chakra UI). |
| `tests/` | Pytest suite (GPU-free — runs on the Mac). |
| `assets/`, `datasets/`, `media/`, `videos/` | Generated / synced artifacts (git-ignored). |
| `vendor/IsaacLab` | Read-only shallow clone for source reading (git-ignored). |

## Two environments (the split is deliberate)

- **`hearth`** — the Isaac Sim 5.1 + Isaac Lab v2.3.2 conda env on the cloud GPU
  box. All sim runs here. Never modify library code; register tasks via
  `gym.register`.
- **`lerobot`** — a separate conda env (numpy 2 / lerobot 0.4.4) that cannot
  coexist with `isaaclab`'s pins. Data conversion happens here.
- **Mac** — no GPU: coding, docs, git, viewer, and the GPU-free tools
  (`pandas`/`pyarrow`/`ffmpeg`, e.g. `build_viewer_data.py`).

Stand up a GPU box on **any provider** (not just Lambda) with
`setup/bootstrap.sh` — see [`setup/README.md`](setup/README.md). The
Lambda-specific ops and per-image driver quirks stay in
`markdowns/reference/environment.md`.

## Coding conventions

- **Every sim script accepts `--headless` and `--num_envs`.**
- **Tunables live in config dataclasses, not inline constants.**
- **Randomization goes through Isaac Lab's event manager, never hand-rolled.**
- Match the surrounding file's style (naming, comment density, idiom).

## Python quality gate

```bash
pip install -e ".[dev]"     # ruff, pre-commit, pytest
pre-commit install          # optional: run the checks on every commit
make lint                   # ruff check .
make format                 # ruff format .
make test                   # pytest tests/
```

Ruff (lint + format) is configured in `pyproject.toml`. Sim-only modules import
Isaac and won't *run* on the Mac, but Ruff is static so `make lint` works
anywhere. The test suite is GPU-free and is the CI signal.

## Viewer

```bash
cd viewer
pnpm install
pnpm dev        # local dev server
pnpm lint       # eslint
pnpm build      # production build (CI checks this)
```

The viewer reads pre-built data from `viewer/public/data/<dataset>/`, produced by
`hearth/scripts/datasets/build_viewer_data.py`. Don't change that data contract
without updating both sides.

## Docs workflow

- **Every task is a plan.** New task → `<name>-plan.md` from `markdowns/templates/plan.md`
  in the right epic folder (new epic → new top-level folder). When work starts, add
  `<name>-report.md` from `markdowns/templates/report.md` — the report is the living state.
- New dataset → card from `markdowns/templates/dataset-card.md` → `markdowns/milestones/dataset-generation/dataset-<name>.md`.
- End of a work session → update the active report(s) and `markdowns/status.md`.
  See `markdowns/README.md` for the full convention.

## Git

- **The maintainer commits personally** — prepare changes, but don't commit or
  push unless asked.
- Branch off `main` for non-trivial work.
- Note cloud instance time + spend in the active task's report at session end,
  and **terminate the GPU instance whenever you step away** (~$1.29/h idle).
