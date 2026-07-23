"""Fixture tests for the pour outcome classifier (plan-1 Part B, step 6).

~/.venvs/hearth-lerobot/bin/python tests/test_pour_outcome.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hearth.data.outcome import PourOutcomeCfg, classify_pour_episode

T = 300
N = 1000
CARRY_Z = 0.25


def quat_tilt(deg):
    """wxyz for a rotation of `deg` about y (the pour axis)."""
    h = np.radians(deg) / 2
    return np.array([np.cos(h), 0.0, np.sin(h), 0.0])


def ramp(start, end, n=T):
    return np.linspace(start, end, n)


def make(in_target_end, spill_end, tilt_end=110.0, z_end=CARRY_Z, peak_target=None):
    """Monotone-ish ramps standing in for a real episode's series."""
    peak = in_target_end if peak_target is None else peak_target
    in_target = np.concatenate([np.zeros(T // 3), ramp(0, peak, T - T // 3)])
    if peak != in_target_end:  # liquid arrived then left again
        in_target[-T // 6 :] = ramp(peak, in_target_end, T // 6)
    spilled = np.concatenate([np.zeros(T // 3), ramp(0, spill_end, T - T // 3)])
    source_pos = np.zeros((T, 3))
    source_pos[:, 2] = np.concatenate([np.full(T // 2, CARRY_Z), ramp(CARRY_Z, z_end, T - T // 2)])
    source_quat = np.stack([quat_tilt(d) for d in ramp(0, tilt_end)])
    return in_target, spilled, source_pos, source_quat


def check(name, expect, **kw):
    latch = kw.pop("success_latch", False)
    timed_out = kw.pop("timed_out", False)
    in_target, spilled, pos, quat = make(**kw)
    got, ev = classify_pour_episode(
        in_target,
        spilled,
        N,
        pos,
        quat,
        success_latch=latch,
        timed_out=timed_out,
        cfg=PourOutcomeCfg(),
    )
    ok = got == expect
    print(
        f"{'PASS' if ok else 'FAIL'}  {name:22s} expect={expect:15s} got={got:15s} "
        f"transfer={ev['transfer_frac']:.2f} spill={ev['spill_frac']:.2f} tilt={ev['end_tilt_deg']}"
    )
    return ok


def test_pour_outcomes():
    results = [
        # clean pour: most of the liquid lands in the target, nothing on the table
        check("clean pour", "poured", in_target_end=900, spill_end=0),
        # the cup_0000 case from the M1 sweep
        check("sweep cup_0000", "poured", in_target_end=973, spill_end=0),
        # cup_0042 geometry: only just over half arrives -> honest 'underfilled'
        check("sweep cup_0042", "underfilled", in_target_end=546, spill_end=0),
        # barely anything moved
        check("barely poured", "underfilled", in_target_end=200, spill_end=0),
        # liquid arrived but a big share also went on the table
        check("messy pour", "spilled", in_target_end=700, spill_end=200),
        # The band between a clean pour and a clear failure. 7% spill is the
        # MEDIAN of what session-7's reel actually measured on episodes that the
        # old metric scored as spotless successes (it reported 0.0% on every one
        # of them), so this fixture guards the case the taxonomy was blind to.
        check("minor spill", "spilled_minor", in_target_end=900, spill_end=70),
        # just inside the clean band -> still a full success
        check("clean enough", "poured", in_target_end=900, spill_end=15),
        # poured straight past the target
        check("missed target", "missed_target", in_target_end=50, spill_end=800),
        # robot lost the cup: ends low and lying over
        check(
            "dropped source",
            "dropped_source",
            in_target_end=100,
            spill_end=600,
            tilt_end=100.0,
            z_end=0.02,
        ),
        # nothing happened at all
        check(
            "stalled", "stall_timeout", in_target_end=0, spill_end=0, tilt_end=0.0, timed_out=True
        ),
        # success latch wins even when transfer sits under the bar
        check("latch overrides", "poured", in_target_end=500, spill_end=0, success_latch=True),
        # arrived then sloshed back out of the target
        check("transient fill", "underfilled", in_target_end=300, spill_end=0, peak_target=800),
    ]
    print(f"\n{sum(results)}/{len(results)} fixtures pass")
    assert all(results), f"{sum(results)}/{len(results)} pour fixtures pass"


if __name__ == "__main__":
    test_pour_outcomes()
