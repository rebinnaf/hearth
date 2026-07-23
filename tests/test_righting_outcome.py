"""Fixture tests for the righting outcome classifier.

~/.venvs/hearth-lerobot/bin/python tests/test_righting_outcome.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hearth.data.outcome import RightingOutcomeCfg, classify_righting_episode

T = 300
OPEN, HOLD = 0.08, 0.03


def quat_tilt(deg):
    """wxyz for a rotation of `deg` about x (cup tilt from upright)."""
    h = np.radians(deg) / 2
    return np.array([np.cos(h), np.sin(h), 0.0, 0.0])


def make(tilt_deg, height, gap, grip, ctrl, xy=None):
    state = np.zeros((T, 16), dtype=np.float32)
    state[:, 7] = np.asarray(gap) / 2
    state[:, 8] = np.asarray(gap) / 2
    action = np.zeros((T, 8), dtype=np.float32)
    action[:, 7] = grip
    cup_pos = np.zeros((T, 3), dtype=np.float32)
    cup_pos[:, 2] = 0.03 + np.asarray(height)
    if xy is not None:
        cup_pos[:, :2] = xy
    cup_quat = np.stack([quat_tilt(d) for d in tilt_deg]).astype(np.float32)
    return state, action, cup_pos, cup_quat, np.asarray(ctrl, dtype=np.int64)


def seg(*pairs):
    """[(value, n), ...] -> concatenated array of length T (last pair padded)."""
    out = []
    for v, n in pairs:
        out += [v] * n
    return np.array(out[:T] + [out[-1]] * max(0, T - len(out)), dtype=np.float64)


def check(name, expected, got, ev):
    assert got == expected, f"{name}: expected {expected}, got {got} ({ev})"
    print(f"  ok  {name:22s} -> {got}")


def test_righting_outcomes():
    cfg = RightingOutcomeCfg()
    ctrl_full = seg(
        (0, 10), (1, 40), (2, 30), (3, 25), (4, 30), (5, 50), (6, 35), (7, 15), (8, 20), (9, 75)
    )
    grip_full = np.where((ctrl_full >= 3) & (ctrl_full <= 7), -1.0, 1.0)
    gap_held = np.where((ctrl_full >= 3) & (ctrl_full <= 7), HOLD, OPEN)

    # clean righting: tilt 90 -> 0 through ROTATE/SQUARE, upright after release
    tilt = seg((90, 105), (60, 30), (20, 50), (10, 15), (5, 15), (0, 85))
    h = seg((0, 130), (0.08, 80), (0.01, 90))
    s, a, p, q, c = make(tilt, h, gap_held, grip_full, ctrl_full)
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=True, cfg=cfg)
    check("righted (latch)", "righted", o, ev)
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=False, cfg=cfg)
    check("righted (no latch)", "righted", o, ev)

    # placed upright, then topples during RETREAT
    tilt2 = seg((90, 105), (45, 60), (5, 80), (60, 55))
    s, a, p, q, c = make(tilt2, h, gap_held, grip_full, ctrl_full)
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=False, cfg=cfg)
    check("placed_but_toppled", "placed_but_toppled", o, ev)

    # slips out mid-rotation: height collapses while controller in ROTATE
    h_slip = seg((0, 130), (0.08, 50), (0.0, 120))
    tilt3 = seg((90, 180), (55, 120))
    s, a, p, q, c = make(tilt3, h_slip, gap_held, grip_full, ctrl_full)
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=False, cfg=cfg)
    check("slip_during_rotation", "slip_during_rotation", o, ev)

    # rolls away during approach: never lifted, xy runs off
    xy = np.zeros((T, 2))
    xy[60:, 1] = np.linspace(0, 0.15, T - 60)
    s, a, p, q, c = make(
        seg((90, T)),
        seg((0, T)),
        np.full(T, OPEN),
        np.full(T, 1.0),
        seg((0, 10), (1, 40), (2, 250)),
        xy=xy,
    )
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=False, timed_out=True, cfg=cfg)
    check("rolled_away", "rolled_away", o, ev)

    # miss: fingers pinch air, cup never moves
    gap_pinch = np.where(ctrl_full >= 3, 0.001, OPEN)
    s, a, p, q, c = make(seg((90, T)), seg((0, T)), gap_pinch, grip_full, ctrl_full)
    o, ev = classify_righting_episode(s, a, p, q, c, success_latch=False, cfg=cfg)
    check("miss", "miss", o, ev)

    print("RIGHTING_OUTCOME_TESTS_OK")


if __name__ == "__main__":
    test_righting_outcomes()
