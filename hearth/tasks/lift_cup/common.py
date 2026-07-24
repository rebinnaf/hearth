"""Task-shared, robot-agnostic config for lift-cup.

The cup asset + the randomization ranges are the same whichever arm does the
lifting, so they live here and are imported by both `franka/env.py` and
`so101/env.py` (rather than one robot importing the other). Robot-specific wiring
stays in each `<robot>/env.py`.
"""

from pathlib import Path

from isaaclab.utils import configclass

from hearth.tasks.lift_cup.randomization import RandomizationCfg

# repo root (this file: <root>/hearth/tasks/lift_cup/common.py)
_REPO_ROOT = Path(__file__).resolve().parents[3]


@configclass
class CupCfg:
    """Cup asset tunables (Day 3-4 knobs live here, not inline)."""

    # our wrapper asset: YCB mug reference + physics layered on top
    # (built by hearth/scripts/build_cup_asset.py — bundled YCB USDs are visual-only)
    usd_path: str = str(_REPO_ROOT / "assets" / "cup" / "cup.usd")
    # spawn pose: on the table, inside the arm's comfortable IK zone
    # low spawn = short drop: a taller drop tips the (top-light, handle-off-center)
    # mug on ~25% of landings
    pos: tuple[float, float, float] = (0.5, 0.0, 0.036)
    rot: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)
    # SM_Mug_A2 body is ~9.2 cm wide at scale 1; 0.65 gives ~6 cm (gripper opens 8 cm)
    scale: tuple[float, float, float] = (0.65, 0.65, 0.65)
    mass_kg: float = 0.3


CUP = CupCfg()
RAND = RandomizationCfg()
