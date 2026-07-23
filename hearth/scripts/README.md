# `hearth/scripts/` — entry points by domain

Scripts are grouped by **what part of the project they belong to** (domain-driven),
following the pipeline's ubiquitous language, not by technical layer. A newcomer
looking for "how are cups made" goes to `cups/`.

> **Running a task is not here.** Each task owns its runner inside its package —
> `python -m hearth.tasks.<task>.run` (see [`hearth/tasks/README.md`](../tasks/README.md)).
> `hearth/scripts/` holds only **cross-task / non-task** tooling.

Run by path (`python hearth/scripts/<domain>/<name>.py`) or as a module
(`python -m hearth.scripts.<domain>.<name>`). Scripts that touch Isaac need the
`hearth` conda env on the GPU box; *(Mac)* ones are GPU-free.

```
cups/       the manipuland registry — procedural cups
scenes/     the environment — kitchens, materials, eval assets
datasets/   produce & consume LeRobot datasets (cross-task)
media/      showcase artifacts (reels, grids, videos)
research/   feasibility probes, spikes & scene inspection (not the pipeline)
```

## `cups/` — the manipuland registry
| script | purpose |
|--------|---------|
| `gen_cups.py` | generate the procedural cup registry *(Mac / `hearth-assets` venv)* |
| `build_cup_asset.py` | wrap a mesh into a physics-ready cup USD |
| `fix_cup_physics.py` | Kit-side re-authoring of cup collision/physics |
| `gauntlet_sim.py` | validate the registry in sim (fills `sim` in registry.json) |
| `preview_cups.py` | render a registry preview *(Mac)* |
| `inspect_cup_usd.py` | dump a cup USD's schema |

## `scenes/` — the environment
| script | purpose |
|--------|---------|
| `fetch_hdris.py` | download kitchen HDRIs |
| `fetch_pbr_materials.py` | download PBR floor/table material sets |
| `fetch_objaverse_mugs.py` | download the CC-BY eval-split mugs |

## `datasets/` — produce & consume LeRobot datasets
| script | purpose |
|--------|---------|
| `run_batched_generation.py` | generic batched generation (`--script` selects the task runner) |
| `merge_intermediates.py` | merge per-episode recorder output |
| `build_viewer_data.py` | build viewer clips + JSON *(Mac / `hearth-lerobot` venv)* |
| `rerun_local.py` | inspect episodes in the rerun viewer *(Mac)* |

## `media/` — showcase artifacts
`record_video.py`, `make_grid.py`, `clip_from_episode.py`, `save_camera_samples.py`
— generic, task-agnostic. (Pour-specific media — `make_pour_reel.py`,
`scene_contact_sheet.py` — lives in `hearth/tasks/pour_cup/`, since only pour owns it.)

## `research/` — probes, spikes & inspection
`fluid_sandbox.py`, `robot_fluid_probe.py`, `physx_api_probe.py`, `kin_probe.py`,
`lerobot_spike.py` — feasibility spikes, kept for reference.
`view_scene.py` — hold-still scene viewer (debug any task's scene).
