# `hearth/tasks/` — manipulation tasks

Each task is a **self-contained package** that owns everything specific to it —
its scene, controller, success metric, and CLI runner. All tasks follow the same
module layout so a newcomer learns one shape and knows them all.

## The unified layout

| module | role | lift_cup | right_cup | pour_cup |
|--------|------|:--------:|:---------:|:--------:|
| `env.py` / `scene.py` | Isaac scene / env cfg | `env.py` | `env.py` | `scene.py` |
| `controller.py` | state-machine controller | ✅ | ✅ | ✅ |
| `success.py` | runtime (torch) success tracker | ✅ | ✅ | ✅ |
| `run.py` | CLI runner — `python -m hearth.tasks.<task>.run` | ✅ | ✅ | ✅ |
| extras | task-specific | `events.py`, `randomization.py` | — | `fluid.py`, `stages.py`, `run_batch.py`, `make_pour_reel.py`, `scene_contact_sheet.py` |

`lift_cup` and `right_cup` are gym `ManagerBasedRLEnv` tasks (registered on
import). `pour_cup` is a **custom fluid+robot scene** (no gym env) because PhysX
fluid can't share Isaac Lab's managed env — hence `scene.py` instead of `env.py`.
That's the one deliberate deviation; everything else lines up.

## The registry

`hearth.tasks.TASKS` maps each task id to a `TaskSpec` (`base.py`) — the single
place to enumerate or dispatch tasks (id, title, gym id, runner module, summary):

```python
from hearth.tasks import TASKS
TASKS["pour_cup"].runner    # "hearth.tasks.pour_cup.run"
TASKS["lift_cup"].gym_id    # "Hearth-Lift-Cup-v0"
```

## Runtime vs offline success (why success is split)

- **`<task>/success.py`** — the *runtime* tracker (torch), evaluated live during a
  sim rollout on the GPU box.
- **`hearth/data/outcome.py`** — the *offline* outcome classifier (numpy),
  computed from recorded episodes during audit/conversion.

They are separate on purpose: the offline path (and the test suite) must import
**without** Isaac/torch so audits and CI run on a GPU-free machine. Keep a task's
two success notions consistent, but don't merge the files.

## Running a task

```bash
python -m hearth.tasks.lift_cup.run  --headless --num_envs 8 --episodes 20
python -m hearth.tasks.pour_cup.run  --headless --episodes 1 --smoke
python -m hearth.tasks.pour_cup.run_batch --episodes 200 --workers 4
```

Generic, cross-task drivers stay in `hearth/scripts/` (e.g.
`datasets/run_batched_generation.py`, `research/view_scene.py`).
