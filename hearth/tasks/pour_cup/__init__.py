"""Pour-cup task: grasp a filled cup and pour it into a second cup.

A custom low-level fluid + robot scene (`scene.py`) driven by `controller.py` —
**not** a gym `ManagerBasedEnv`. PhysX PBD fluid and the articulation can't share
Isaac Lab's managed env stack (see STATUS history), so this task keeps its own
scene and stepping. Run it with `python -m hearth.tasks.pour_cup.run`.

Modules follow the shared task layout: `scene.py`, `controller.py`, `success.py`,
`run.py`, plus `fluid.py` and `stages.py` (pour-specific).
"""
