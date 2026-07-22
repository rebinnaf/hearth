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


# --- righting taxonomy (plan-A2, task "right the tipped cup") ---

RIGHTING_OUTCOMES = (
    "righted",
    "placed_but_toppled",  # was upright after release, ends tilted
    "slip_during_rotation",  # cup fell out of the grip in ROTATE/LOWER/SQUARE
    "rolled_away",  # cup rolled/displaced without ever being lifted
    "miss",  # fingers closed on air, cup barely moved
    "stall_timeout",
    "unknown",
)

# righting controller states (mirrors righting_controller.py; kept as ints so
# this module stays importable without the tasks package)
_R_CLOSE, _R_LIFT, _R_ROTATE, _R_SQUARE, _R_RELEASE = 3, 4, 5, 7, 8


@dataclass
class RightingOutcomeCfg:
    upright_deg: float = 10.0  # matches RightingSuccessCfg.max_tilt_deg
    toppled_deg: float = 45.0  # beyond this at the end = fell over
    lift_confirm: float = 0.04  # cup rose at least this during the maneuver
    roll_dist_m: float = 0.08  # xy displacement without lift = rolled away
    pinch_gap_m: float = 0.008
    baseline_steps: int = 5


def _tilt_series_deg(cup_quat: np.ndarray) -> np.ndarray:
    up_z = 1.0 - 2.0 * (cup_quat[:, 1] ** 2 + cup_quat[:, 2] ** 2)
    return np.degrees(np.arccos(np.clip(up_z, -1.0, 1.0)))


def classify_righting_episode(
    state: np.ndarray,  # (T, 16)
    action: np.ndarray,  # (T, 8)
    cup_pos: np.ndarray,  # (T, 3)
    cup_quat: np.ndarray,  # (T, 4) wxyz
    controller_state: np.ndarray,  # (T,) righting state machine ints
    success_latch: bool,
    timed_out: bool = False,
    cfg: RightingOutcomeCfg | None = None,
) -> tuple[str, dict]:
    """Observed outcome for a righting episode. The cup starts SIDE-LYING
    (tilt ~90 deg); 'height' baselines against the side-lying rest pose."""
    cfg = cfg or RightingOutcomeCfg()
    b = cfg.baseline_steps
    tilt = _tilt_series_deg(cup_quat)
    height = cup_pos[:, 2] - float(cup_pos[:b, 2].mean())
    displaced = float(np.linalg.norm(cup_pos[-1, :2] - cup_pos[:b, :2].mean(axis=0)))
    gap = state[:, FINGERS].sum(axis=1)
    closed_cmd = action[:, ACT_GRIP] < 0
    pinched = bool(np.any(closed_cmd & (gap < cfg.pinch_gap_m)))
    lifted = bool(height.max() >= cfg.lift_confirm)
    # was the cup upright at any point after the gripper reopened (post-release)?
    post_release = controller_state >= _R_RELEASE
    upright_after_release = bool(np.any(post_release & (tilt < cfg.upright_deg)))
    # did the cup fall while still meant to be in-hand (ROTATE..SQUARE)?
    in_hand = (controller_state >= _R_ROTATE) & (controller_state <= _R_SQUARE)
    dropped_in_hand = bool(
        lifted and np.any(in_hand) and (height[in_hand].min() < cfg.lift_confirm / 2)
    )

    evidence = {
        "end_tilt_deg": round(float(tilt[-1]), 1),
        "min_tilt_deg": round(float(tilt.min()), 1),
        "max_height_m": round(float(height.max()), 4),
        "displaced_m": round(displaced, 4),
        "pinched": pinched,
        "upright_after_release": upright_after_release,
        "dropped_in_hand": dropped_in_hand,
    }

    if success_latch or (tilt[-1] < cfg.upright_deg and upright_after_release):
        return "righted", evidence
    if upright_after_release and tilt[-1] >= cfg.toppled_deg:
        return "placed_but_toppled", evidence
    if dropped_in_hand:
        return "slip_during_rotation", evidence
    if not lifted and displaced >= cfg.roll_dist_m:
        return "rolled_away", evidence
    if not lifted and pinched:
        return "miss", evidence
    if timed_out:
        return "stall_timeout", evidence
    return "unknown", evidence


# --- pour task (plan-1 Part B, step 6) ------------------------------------
#
# Taxonomy: poured / underfilled / spilled / missed_target / dropped_source.
# Thresholds are calibrated against the M1 sweep (NOTES 2026-07-21 session 3),
# which measured transfer fractions of 0.55-0.98 across four registry cups with
# zero spill in every fixed-cup run. A high fixed bar ("must transfer 80%")
# would therefore label much of the cup registry a failure for reasons of cup
# geometry rather than robot behaviour, so `poured` sits at 0.60.

POUR_OUTCOMES = (
    "poured",
    "underfilled",
    "spilled_minor",
    "spilled",
    "missed_target",
    "dropped_source",
    "stall_timeout",
    "unknown",
)


@dataclass
class PourOutcomeCfg:
    poured_frac: float = 0.60      # >= this share of particles in the target
    underfill_frac: float = 0.15   # below this, essentially nothing arrived
    # Spill bands. `spilled` stays the clear-failure marker at 15%; `clean_spill`
    # is the new success ceiling. Both are DELTAS over the pre-pour baseline —
    # settling alone ejects up to ~3.6% of the liquid before the robot moves, so
    # a raw-level threshold measures cup geometry, not behaviour.
    #   <= 2%    clean pour (success)
    #   2 - 15%  spilled_minor (poured, but made a mess)
    #   >= 15%   spilled (clear failure)
    # Set from session-7 reel data: delta spill over 8 successful pours ran
    # 0.00 / 0.00 / 0.00 / 0.79 / 6.25 / 7.00 / 8.60 / 11.54 %.
    clean_spill_frac: float = 0.02
    spill_frac: float = 0.15       # >= this share loose on the table
    drop_z_m: float = 0.05         # source fell this far below its carry height
    drop_tilt_deg: float = 75.0    # source lying over at the end = dropped
    baseline_steps: int = 5


def classify_pour_episode(
    in_target: np.ndarray,       # (T,) particles inside the target cavity
    spilled: np.ndarray,         # (T,) particles loose on the table
    n_particles: int,
    source_pos: np.ndarray,      # (T, 3) source cup root
    source_quat: np.ndarray,     # (T, 4) wxyz
    success_latch: bool,
    timed_out: bool = False,
    cfg: PourOutcomeCfg | None = None,
) -> tuple[str, dict]:
    """Observed outcome for a pour episode.

    Deliberately driven by particle counts and the source-cup pose rather than
    the controller's state machine, so it can also be run over intermediates
    without replaying the controller.
    """
    cfg = cfg or PourOutcomeCfg()
    b = cfg.baseline_steps
    n = max(1, int(n_particles))

    transfer = float(in_target[-1]) / n
    spill = float(spilled[-1]) / n
    peak_transfer = float(np.max(in_target)) / n
    tilt = _tilt_series_deg(source_quat)
    carry_z = float(source_pos[:b, 2].mean())
    fell = float(source_pos[-1, 2]) < carry_z - cfg.drop_z_m

    evidence = {
        "transfer_frac": round(transfer, 4),
        "spill_frac": round(spill, 4),
        "peak_transfer_frac": round(peak_transfer, 4),
        "end_tilt_deg": round(float(tilt[-1]), 1),
        "max_tilt_deg": round(float(tilt.max()), 1),
        "source_dz_m": round(float(source_pos[-1, 2]) - carry_z, 4),
        "n_particles": n,
    }

    # source cup ended low AND lying over: the robot lost it
    if fell and float(tilt[-1]) >= cfg.drop_tilt_deg:
        return "dropped_source", evidence
    # liquid left the source but did not arrive in the target
    if transfer < cfg.underfill_frac and spill >= cfg.spill_frac:
        return "missed_target", evidence
    if spill >= cfg.spill_frac:
        return "spilled", evidence
    if success_latch or transfer >= cfg.poured_frac:
        # The liquid arrived. Whether that counts as a clean pour now depends on
        # how much went on the table on the way — a distinction the old code
        # could not make, because spill was measured with a test that read 0.0%
        # on every episode ever generated.
        return ("poured" if spill < cfg.clean_spill_frac else "spilled_minor"), evidence
    if transfer >= cfg.underfill_frac:
        return "underfilled", evidence
    if timed_out:
        return "stall_timeout", evidence
    return "unknown", evidence
