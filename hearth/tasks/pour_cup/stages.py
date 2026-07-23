"""Task-stage split for the pour sequence (plan-1 Part B).

The sequence is three tasks that are generated and evaluated SEPARATELY, so a
failure in one does not starve the others of training data:

  1. REORIENT  grasp + rotate the cup so its handle faces away from the target
  2. LIFT      grasp + lift to a target height
  3. POUR      transport over the target, tilt, transfer, replace

One end-to-end number tells you nothing about which stage broke — the first M2
gate scored 1/8 while at least 4/8 grasps actually worked, because a single
"transfer >= 60%" label absorbed both grasp failures and pour shortfalls.

Stage boundaries live in the recorded `controller_state`, so an episode can be
segmented after the fact without re-simulating.
"""

from dataclasses import dataclass

from hearth.tasks.pour_cup.pour_controller import (
    CLOSE,
    HOLD,
    DESCEND,
    HOME,
    LIFT,
    PRE_GRASP,
    RELEASE,
    REPLACE,
    RETREAT,
    RETURN,
    RO_BASE,
    RO_DONE,
    TILT,
    TRANSPORT,
)

STAGE_REORIENT = 1
STAGE_LIFT = 2
STAGE_POUR = 3
STAGE_NAMES = {STAGE_REORIENT: "reorient", STAGE_LIFT: "lift", STAGE_POUR: "pour"}

# which stage each controller state belongs to
STAGE_OF_STATE = {
    HOME: STAGE_LIFT, PRE_GRASP: STAGE_LIFT, DESCEND: STAGE_LIFT,
    CLOSE: STAGE_LIFT, LIFT: STAGE_LIFT,
    TRANSPORT: STAGE_POUR, TILT: STAGE_POUR, HOLD: STAGE_POUR,
    RETURN: STAGE_POUR, REPLACE: STAGE_POUR, RELEASE: STAGE_POUR,
    RETREAT: STAGE_POUR,
}
# reorient sub-machine states (RO_BASE..RO_DONE) all belong to stage 1
STAGE_OF_STATE.update({s: STAGE_REORIENT for s in range(RO_BASE, RO_DONE + 1)})


@dataclass
class StageSuccessCfg:
    # --- stage 2: lift ---
    lift_height_m: float = 0.08      # cup base above its start height
    min_grip_gap_m: float = 0.002    # fingers not closed on air
    # --- stage 3: pour ---
    min_transfer: float = 0.60       # keep in step with PourSuccessCfg
    # DELTA spill over the pre-pour baseline, not the raw level — see
    # PourSuccessCfg.max_spill for the data this 0.02 was set from. Expect the
    # measured pour rate to DROP: on the session-7 reel, 4 of 8 "successful"
    # pours carried 6-12% spill and are no longer clean successes. That is the
    # point — the mess was previously invisible.
    max_spill: float = 0.02
    # --- stage 1: reorient ---
    max_handle_err_deg: float = 30.0  # handle within this of "away from target"


def lift_succeeded(cup_z: float, cup_z0: float, grip_gap: float,
                   cfg: StageSuccessCfg | None = None) -> tuple[bool, dict]:
    """Stage 2: cup actually raised AND still held (not squeezed out or dropped)."""
    cfg = cfg or StageSuccessCfg()
    dz = cup_z - cup_z0
    held = grip_gap > cfg.min_grip_gap_m
    ok = bool(dz >= cfg.lift_height_m and held)
    return ok, {"lift_dz_m": round(dz, 4), "grip_gap_m": round(grip_gap, 4), "held": held}


def pour_succeeded(in_target: int, spilled: int, n_particles: int,
                   cfg: StageSuccessCfg | None = None) -> tuple[bool, dict]:
    """Stage 3: judged POST-RETREAT only.

    While the source cup hovers over the target its still-full contents sit
    inside the target's measurement cylinder and read as "in target" — a false
    positive that vanishes once the arm withdraws. Never score the peak.
    """
    cfg = cfg or StageSuccessCfg()
    n = max(1, n_particles)
    tf, sf = in_target / n, spilled / n
    ok = bool(tf >= cfg.min_transfer and sf <= cfg.max_spill)
    return ok, {"transfer_frac": round(tf, 4), "spill_frac": round(sf, 4)}


def reorient_succeeded(handle_yaw_deg: float, target_yaw_deg: float,
                       cfg: StageSuccessCfg | None = None) -> tuple[bool, dict]:
    """Stage 1: handle ends up pointing away from the target cup."""
    cfg = cfg or StageSuccessCfg()
    err = abs((handle_yaw_deg - target_yaw_deg + 180.0) % 360.0 - 180.0)
    return bool(err <= cfg.max_handle_err_deg), {"handle_err_deg": round(err, 1)}
