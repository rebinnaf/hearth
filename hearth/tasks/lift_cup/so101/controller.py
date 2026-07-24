"""SO-101 lift controller — STUB (epic M3).

The Franka `GraspController` (franka/controller.py) commands absolute EE *poses*
via 8-dim IK-Abs actions. The SO-101 has 5 pose DOF and a position-only IK action
(3-dim + gripper), so its scripted lift expert is a genuine reimplementation, not
a port — that is milestone M3 of the `so101-robot` epic, explicitly downstream of
this bring-up.

Bring-up M2 only proves the env spawns and wires end-to-end (see `so101/smoke.py`),
so nothing here is exercised yet. This module exists to mark the seam and keep the
per-robot package structure symmetric with `franka/`. Do not fill it in as part of
M2 — it needs the imported-and-tuned articulation from M1 first.
"""

from __future__ import annotations


class SO101LiftController:
    """Placeholder for the M3 scripted lift expert. See module docstring."""

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "SO-101 lift controller is epic M3 (so101-robot). Bring-up M2 ships a "
            "spawn-only smoke; there is no scripted SO-101 grasp yet."
        )
