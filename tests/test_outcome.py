"""Fixture tests for the outcome classifier (plain asserts, no pytest needed).

~/.venvs/hearth-lerobot/bin/python tests/test_outcome.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)  # repo root (hearth not pip-installed on the Mac)

from hearth.data.outcome import OutcomeCfg, classify_episode

T = 200
OPEN, HOLD_GAP, PINCH = 0.08, 0.03, 0.001
UPRIGHT = np.array([1.0, 0.0, 0.0, 0.0])
TIPPED_90 = np.array([np.cos(np.pi / 4), np.sin(np.pi / 4), 0.0, 0.0])  # 90 deg about x


def make_ep(gap, grip_cmd, height, xy=None, quat_end=UPRIGHT):
    state = np.zeros((T, 16), dtype=np.float32)
    state[:, 7] = np.asarray(gap) / 2
    state[:, 8] = np.asarray(gap) / 2
    action = np.zeros((T, 8), dtype=np.float32)
    action[:, 7] = grip_cmd
    cup_pos = np.zeros((T, 3), dtype=np.float32)
    cup_pos[:, 2] = height
    if xy is not None:
        cup_pos[:, :2] = xy
    cup_quat = np.tile(UPRIGHT, (T, 1)).astype(np.float32)
    cup_quat[-1] = quat_end
    return state, action, cup_pos, cup_quat


def ramp(t_start, t_end, v_from, v_to):
    """Value trace: v_from until t_start, linear to v_to by t_end, then hold."""
    v = np.full(T, float(v_from))
    v[t_end:] = v_to
    v[t_start:t_end] = np.linspace(v_from, v_to, t_end - t_start)
    return v


def close_at(t):
    cmd = np.full(T, 1.0)
    cmd[t:] = -1.0
    return cmd


def check(name, expected, got, evidence):
    assert got == expected, f"{name}: expected {expected}, got {got} ({evidence})"
    print(f"  ok  {name:22s} -> {got}")


def test_lift_outcomes():
    cfg = OutcomeCfg()

    # clean success: close at t=60, lift to 12 cm, hold to the end
    s, a, p, q = make_ep(ramp(60, 70, OPEN, HOLD_GAP), close_at(60), ramp(80, 120, 0, 0.12))
    o, ev = classify_episode(s, a, p, q, success_latch=True, cfg=cfg)
    check("success", "success", o, ev)

    # latch fired, then gripper reopened and cup fell back to the table
    gap = ramp(60, 70, OPEN, HOLD_GAP)
    gap[180:] = OPEN
    cmd = close_at(60)
    cmd[180:] = 1.0
    h = ramp(80, 120, 0, 0.12)
    h[180:] = 0.005
    s, a, p, q = make_ep(gap, cmd, h)
    o, ev = classify_episode(s, a, p, q, success_latch=True, cfg=cfg)
    check("success_then_drop", "success_then_drop", o, ev)

    # no latch: lifted to 9 cm, cup slipped out (cmd stays closed, fingers pinch shut)
    gap = ramp(60, 70, OPEN, HOLD_GAP)
    gap[140:] = PINCH
    h = ramp(80, 110, 0, 0.09)
    h[130:] = 0.0
    s, a, p, q = make_ep(gap, close_at(60), h)
    o, ev = classify_episode(s, a, p, q, success_latch=False, cfg=cfg)
    check("drop (slip)", "drop_during_lift", o, ev)
    assert ev["drop_cause"] == "slip", ev

    # no latch: lifted, gripper commanded open mid-lift (injected early release)
    gap = ramp(60, 70, OPEN, HOLD_GAP)
    gap[140:] = OPEN
    cmd = close_at(60)
    cmd[135:] = 1.0
    s, a, p, q = make_ep(gap, cmd, h)
    o, ev = classify_episode(s, a, p, q, success_latch=False, cfg=cfg)
    check("drop (released)", "drop_during_lift", o, ev)
    assert ev["drop_cause"] == "released", ev

    # miss: cup never moves, fingers close on air
    s, a, p, q = make_ep(ramp(60, 70, OPEN, PINCH), close_at(60), np.zeros(T))
    o, ev = classify_episode(s, a, p, q, success_latch=False, cfg=cfg)
    check("miss", "miss", o, ev)

    # knock_over: no lift, cup ends 90 deg tipped
    s, a, p, q = make_ep(np.full(T, OPEN), np.full(T, 1.0), np.zeros(T), quat_end=TIPPED_90)
    o, ev = classify_episode(s, a, p, q, success_latch=False, cfg=cfg)
    check("knock_over (tilt)", "knock_over", o, ev)

    # knock_over: no lift, cup shoved 8 cm sideways, still upright
    xy = np.zeros((T, 2))
    xy[100:, 0] = 0.08
    s, a, p, q = make_ep(np.full(T, OPEN), np.full(T, 1.0), np.zeros(T), xy=xy)
    o, ev = classify_episode(s, a, p, q, success_latch=False, cfg=cfg)
    check("knock_over (shove)", "knock_over", o, ev)

    # stall: nothing ever happens, state machine timed out
    s, a, p, q = make_ep(np.full(T, OPEN), np.full(T, 1.0), np.zeros(T))
    o, ev = classify_episode(s, a, p, q, success_latch=False, timed_out=True, cfg=cfg)
    check("stall_timeout", "stall_timeout", o, ev)

    # wide-cup regression (the 100ep false-positive class): gap ends only
    # 3 mm below open — must still count as held
    s, a, p, q = make_ep(ramp(60, 70, OPEN, 0.0775), close_at(60), ramp(80, 120, 0, 0.12))
    o, ev = classify_episode(s, a, p, q, success_latch=True, cfg=cfg)
    check("success (wide cup)", "success", o, ev)

    print("OUTCOME_TESTS_OK")


if __name__ == "__main__":
    test_lift_outcomes()
