"""Observed-outcome classifier for grasp episodes (plan-1A taxonomy).

Classifies what actually HAPPENED in an episode — orthogonal to the injected
failure cause (`failure_mode`) and independent of the torch SuccessTracker
latch, so the audit can cross-check the two (`label_mismatch`).

Pure numpy over per-step arrays; runs at recording time (run_grasp.py, where
privileged cup pose is available) and against intermediates npz. The success
LABEL shipped in params stays the frozen latch definition — this classifier
adds an `outcome` column next to it.

Taxonomy (priority order): success, success_then_drop, drop_during_lift
(evidence: released vs slip), knock_over, miss, stall_timeout, unknown.
"""

from dataclasses import dataclass

import numpy as np

from hearth.data.audit_common import OUTCOMES  # noqa: F401  (re-export for callers)

FINGERS = slice(7, 9)
ACT_GRIP = 7


@dataclass
class OutcomeCfg:
    # mirrors SuccessCfg where the concepts overlap
    min_lift: float = 0.08
    min_finger_gap: float = 0.008  # below = pinched air
    open_gap_margin: float = 0.002  # within this of the initial open gap = not holding
    # outcome-specific
    lift_confirm: float = 0.05  # cup rose at least this = a lift happened
    drop_final: float = 0.02  # final height below this = back on the table
    displace_m: float = 0.05  # xy drift without lift = knocked around
    tilt_deg: float = 60.0  # end tilt from upright beyond this = knocked over
    baseline_steps: int = 5  # settled-pose reference window at episode start


def _tilt_deg(quat_wxyz: np.ndarray) -> float:
    """Angle (deg) between the cup's up axis and world z for one wxyz quat."""
    _, x, y, _ = (float(v) for v in quat_wxyz)
    up_z = 1.0 - 2.0 * (x * x + y * y)  # z-component of R(q) @ [0,0,1]
    return float(np.degrees(np.arccos(np.clip(up_z, -1.0, 1.0))))


def classify_episode(
    state: np.ndarray,  # (T, 16)
    action: np.ndarray,  # (T, 8)
    cup_pos: np.ndarray,  # (T, 3) world/env-local, consistent frame
    cup_quat: np.ndarray,  # (T, 4) wxyz
    success_latch: bool,
    timed_out: bool = False,
    cfg: OutcomeCfg | None = None,
) -> tuple[str, dict]:
    cfg = cfg or OutcomeCfg()
    b = cfg.baseline_steps
    height = cup_pos[:, 2] - float(cup_pos[:b, 2].mean())
    max_height, final_height = float(height.max()), float(height[-1])
    displaced = float(np.linalg.norm(cup_pos[-1, :2] - cup_pos[:b, :2].mean(axis=0)))
    tilt_end = _tilt_deg(cup_quat[-1])

    gap = state[:, FINGERS].sum(axis=1)
    closed_cmd = action[:, ACT_GRIP] < 0
    open_ref = float(gap[:b].mean())
    released = bool(np.any(closed_cmd[:-1] & ~closed_cmd[1:]))
    pinched = bool(np.any(closed_cmd & (gap < cfg.min_finger_gap)))
    held_at_end = (
        final_height > cfg.lift_confirm
        and bool(closed_cmd[-1])
        and cfg.min_finger_gap < float(gap[-1]) < open_ref - cfg.open_gap_margin
    )

    evidence = {
        "max_height_m": round(max_height, 4),
        "final_height_m": round(final_height, 4),
        "displaced_m": round(displaced, 4),
        "tilt_end_deg": round(tilt_end, 1),
        "released": released,
        "pinched": pinched,
        "held_at_end": held_at_end,
    }

    if success_latch:
        return ("success" if held_at_end else "success_then_drop"), evidence
    if max_height >= cfg.lift_confirm:
        if final_height <= cfg.drop_final:
            evidence["drop_cause"] = "released" if released else "slip"
            return "drop_during_lift", evidence
        return "unknown", evidence  # lifted, still up, but latch never fired (e.g. hold cut short)
    if tilt_end > cfg.tilt_deg or displaced > cfg.displace_m:
        return "knock_over", evidence
    if pinched:
        return "miss", evidence
    if timed_out:
        return "stall_timeout", evidence
    return "unknown", evidence
