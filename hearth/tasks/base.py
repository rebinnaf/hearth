"""The unified task contract.

Every task under `hearth/tasks/<task>/` follows the same module layout so they
can be reasoned about and driven the same way:

    env.py | scene.py    the Isaac scene / ManagerBased env cfg for the task
    controller.py        the state-machine controller (HOME → … → RETREAT)
    success.py           the runtime (torch) success tracker
    run.py               the CLI runner  →  python -m hearth.tasks.<task>.run
    events.py / randomization.py / fluid.py / stages.py   task-specific extras

`TASKS` (in this package's ``__init__``) is the registry keyed by task id — the
single place to enumerate or dispatch tasks.

Note the deliberate split: the **runtime** success tracker (torch, GPU-side)
lives in each task's ``success.py``; the **offline** outcome classifier (numpy,
GPU-free, used by audits + the test suite) lives in ``hearth.data.outcome``.
Keeping the offline path out of the Isaac-importing task packages is what lets
audits and CI run on a machine without a GPU.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskSpec:
    """Uniform metadata for one manipulation task (pure data — no Isaac imports)."""

    id: str  # ubiquitous-language id, e.g. "lift_cup"
    title: str  # human-readable name
    package: str  # import path, e.g. "hearth.tasks.lift_cup"
    runner: str  # runnable module, e.g. "hearth.tasks.lift_cup.run"
    gym_id: str | None  # registered gym env id, or None for a custom-scene task
    summary: str  # one line: what the task does

    @property
    def run_module(self) -> str:
        """`python -m <this>` runs the task."""
        return self.runner

    @property
    def run_path(self) -> str:
        """Filesystem path to the runner (for subprocess / docs)."""
        return self.runner.replace(".", "/") + ".py"
