"""Hearth manipulation tasks.

Importing this package registers the gym-based tasks (lift, right) and exposes
`TASKS`, the uniform registry. See `base.py` and `README.md` for the per-task
module contract.
"""

from . import (
    lift_cup,  # noqa: F401  (import registers the gym env)
    right_cup,  # noqa: F401
)
from .base import TaskSpec

TASKS: dict[str, TaskSpec] = {
    "lift_cup": TaskSpec(
        id="lift_cup",
        title="Lift cup",
        package="hearth.tasks.lift_cup",
        runner="hearth.tasks.lift_cup.run",
        gym_id="Hearth-Lift-Cup-v0",
        summary="grasp a cup and lift it clear of the table",
    ),
    "right_cup": TaskSpec(
        id="right_cup",
        title="Right cup",
        package="hearth.tasks.right_cup",
        runner="hearth.tasks.right_cup.run",
        gym_id="Hearth-Right-Cup-v0",
        summary="grasp a toppled cup and stand it upright",
    ),
    "pour_cup": TaskSpec(
        id="pour_cup",
        title="Pour cup",
        package="hearth.tasks.pour_cup",
        runner="hearth.tasks.pour_cup.run",
        gym_id=None,  # custom fluid+robot scene, not a gym ManagerBasedEnv
        summary="grasp a filled cup and pour it into a second cup",
    ),
}
