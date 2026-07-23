"""Obs/action alignment check on recorded intermediates (week-3 plan §Day 2).

The contract: frame t = (obs_t, action_t) where action_t was computed FROM
obs_t and applied at the next sim step. Misalignment by one step is invisible
in playback and fatal for training — so verify it on a causal witness:

  The gripper-close command (action[:, 7] flips to -1) at step t0 can only
  affect the finger-joint observation from step t0+1 onward. If fingers start
  moving at t0 or earlier, actions lead observations (shifted); if the command
  is aligned, obs_t0's fingers are still open and the close begins strictly
  after.

Also prints a trace around the transition for eyeballing, and the same check
for the first arm motion (HOME -> PRE_GRASP position-target jump).

Usage (any env with numpy):
    python hearth/data/check_alignment.py --src <intermediate_dir> [--episode 0]
"""

import argparse
import json
from pathlib import Path

import numpy as np

FINGERS = slice(7, 9)  # state[7:9] = finger joints
EE_POS = slice(9, 12)  # state[9:12] = EE position
ACT_POS = slice(0, 3)  # action[0:3] = EE position target
ACT_GRIP = 7  # action[7] = gripper (+1 open, -1 close)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", type=str, required=True)
    parser.add_argument("--episode", type=int, default=0)
    args = parser.parse_args()

    src = Path(args.src)
    episodes = [json.loads(line) for line in (src / "episodes.jsonl").read_text().splitlines()]
    ep = episodes[args.episode]
    data = np.load(src / ep["file"])
    state, action = data["state"], data["action"]
    T = len(action)
    print(f"episode {ep['episode_index']}: {T} frames, success={ep['success']}")

    # --- witness 1: gripper close ---
    close_steps = np.flatnonzero(action[:, ACT_GRIP] < 0)
    assert len(close_steps), "no close command in this episode?"
    t0 = int(close_steps[0])
    gap = state[:, FINGERS].sum(axis=1)
    # fingers count as "moving" once the gap has dropped visibly below the open value
    open_gap = gap[t0]
    moving = np.flatnonzero(gap < open_gap - 1e-4)
    moving_after_cmd = moving[moving > t0]
    first_move = int(moving_after_cmd[0]) if len(moving_after_cmd) else None

    print(f"\ngripper close commanded at t={t0}; finger gap first drops at t={first_move}")
    print("t     cmd_grip  finger_gap")
    for t in range(max(0, t0 - 2), min(T, (first_move or t0) + 3)):
        mark = " <- close cmd" if t == t0 else (" <- fingers respond" if t == first_move else "")
        print(f"{t:4d}  {action[t, ACT_GRIP]:+.0f}       {gap[t]:.5f}{mark}")

    # stillness window just before the command (episode-start finger settling is legitimate)
    pre = gap[max(0, t0 - 10) : t0 + 1]
    assert np.abs(pre - open_gap).max() < 1e-4, (
        "fingers moved BEFORE/AT the close command — actions lag observations (shifted!)"
    )
    assert first_move is not None and first_move - t0 <= 5, (
        f"fingers respond {first_move and first_move - t0} steps after command — too slow, check wiring"
    )

    # --- witness 2: HOME echo ---
    # During HOME the controller sets the action target to the EE position read
    # from the SAME sim state, so action_t == ee_pos_t to float precision. The
    # arm drifts ~1 cm/step in HOME (moving-target hold + sensor/IK offset
    # mismatch — documented in NOTES.md week 3), which makes this a sharp shift
    # detector: misalignment by ±1 step shows up as ~1 cm of mismatch.
    tgt_jump = np.linalg.norm(np.diff(action[:, ACT_POS], axis=0), axis=1)
    t1 = int(np.flatnonzero(tgt_jump > 0.02)[0]) + 1  # first step whose target left HOME
    home = slice(1, t1 - 1)  # skip t=0 (episode-boundary step) and the jump step
    err0 = np.linalg.norm(action[home, ACT_POS] - state[home, EE_POS], axis=1).mean()
    errp = np.linalg.norm(
        action[home, ACT_POS] - state[1 + home.start : home.stop + 1, EE_POS], axis=1
    ).mean()
    errm = np.linalg.norm(
        action[home, ACT_POS] - state[home.start - 1 : home.stop - 1, EE_POS], axis=1
    ).mean()
    print(
        f"\nHOME echo (t=1..{t1 - 2}): |act_t-ee_t|={err0:.2e}  vs shifted +1: {errp:.2e}, -1: {errm:.2e}"
    )
    assert err0 < 1e-3, f"action does not echo same-step EE pose in HOME ({err0:.2e}) — shifted?"
    assert err0 * 5 < min(errp, errm), (
        "same-step match not clearly better than ±1-step — ambiguous alignment"
    )

    print("\nALIGNMENT_OK")


if __name__ == "__main__":
    main()
