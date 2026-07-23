"""Build a fake recorder output dir for testing audit_intermediates.

One good episode plus one episode per planted defect class. The good episode
is a physically plausible mini-recording: HOME echo phase (action mirrors the
drifting EE pose), then a target jump to PRE_GRASP, close at t=60 with the
fingers responding two steps later, cup lifted and held, moving camera
frames, cup-pose extras. Defect episodes are the same template with exactly
one thing broken.

    ~/.venvs/hearth-lerobot/bin/python tests/make_fixture_intermediates.py --out <dir>
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root

T, H, W = 200, 32, 32
CAM = "cam_front"
OPEN, HOLD_GAP = 0.08, 0.03
T_JUMP, T_CLOSE = 20, 60  # HOME ends; gripper close commanded


def good_episode(rng):
    state = np.zeros((T, 16), dtype=np.float32)
    action = np.zeros((T, 8), dtype=np.float32)
    state[:, 12] = 1.0  # ee quat w
    action[:, 3] = 1.0  # action quat w

    # EE drifts ~1 cm/step during HOME, then moves toward the grasp target
    ee = np.zeros((T, 3), dtype=np.float32)
    ee[:, 0] = 0.4 + 0.01 * np.arange(T)
    ee[T_JUMP:, 0] = ee[T_JUMP, 0]
    ee[:, 2] = 0.3
    ee[T_JUMP:, 2] = np.linspace(0.3, 0.1, T - T_JUMP)  # continuous descent from HOME height
    state[:, 9:12] = ee

    # HOME phase: action target echoes the SAME step's EE pose exactly;
    # afterwards it holds the (jumped) grasp target
    action[:, 0:3] = ee
    action[T_JUMP:, 0:3] = ee[T_JUMP] + np.array([0.05, 0.0, -0.2], dtype=np.float32)

    # gripper: open until T_CLOSE, fingers respond 2 steps after the command
    action[:, 7] = 1.0
    action[T_CLOSE:, 7] = -1.0
    gap = np.full(T, OPEN, dtype=np.float32)
    resp = T_CLOSE + 2
    gap[resp : resp + 10] = np.linspace(OPEN, HOLD_GAP, 10)
    gap[resp + 10 :] = HOLD_GAP
    state[:, 7] = gap / 2
    state[:, 8] = gap / 2

    # slow joint motion (well under teleport thresholds)
    state[:, 0:7] = 0.02 * np.arange(T)[:, None] * np.linspace(0.5, 1.0, 7)[None, :]

    # cup: settled, then lifted to 12 cm and held
    cup_pos = np.zeros((T, 3), dtype=np.float32)
    cup_pos[:, :2] = 0.5
    cup_pos[80:120, 2] = np.linspace(0.0, 0.12, 40)
    cup_pos[120:, 2] = 0.12
    cup_quat = np.tile(np.array([1.0, 0, 0, 0], dtype=np.float32), (T, 1))

    # moving frames: mid-gray with a per-step changing stripe
    rgb = np.full((T, H, W, 3), 90, dtype=np.uint8)
    rgb[:, :, :, 0] += (np.arange(T, dtype=np.uint8) % 60)[:, None, None]
    rgb += rng.integers(0, 3, size=rgb.shape, dtype=np.uint8)

    return dict(
        state=state, action=action, cup_pos=cup_pos, cup_quat=cup_quat, **{f"rgb_{CAM}": rgb}
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    args = parser.parse_args()
    out = Path(args.out)
    (out / "episodes").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)

    defects = [
        ("good", None),
        ("nan", None),
        ("teleport", None),
        ("frozen_cam", None),
        ("black_cam", None),
        ("mislabel", None),
        ("shifted_actions", None),
        ("early_fingers", None),
    ]

    lines = []
    for i, (kind, _) in enumerate(defects):
        arrs = good_episode(rng)
        success, stale = True, 0.0
        if kind == "nan":
            arrs["state"][100, 4] = np.nan
        elif kind == "teleport":
            arrs["state"][150, 9] += 0.5
        elif kind == "frozen_cam":
            arrs[f"rgb_{CAM}"][:] = arrs[f"rgb_{CAM}"][0]
            stale = 1.0
        elif kind == "black_cam":
            arrs[f"rgb_{CAM}"][:] = 0
        elif kind == "mislabel":
            # labeled success but the cup never left the table (fingers normal —
            # the mismatch must come from the privileged cup pose alone)
            arrs["cup_pos"][:, 2] = 0.0
        elif kind == "shifted_actions":
            # actions lag observations by one step — HOME echo must catch it
            arrs["action"][1:] = arrs["action"][:-1].copy()
        elif kind == "early_fingers":
            # fingers start closing 3 steps BEFORE the command — gripper witness
            g = arrs["state"][:, 7] + arrs["state"][:, 8]
            g[T_CLOSE - 3 :] = np.concatenate(
                [np.linspace(OPEN, HOLD_GAP, 10), np.full(T - T_CLOSE - 7, HOLD_GAP)]
            )
            arrs["state"][:, 7] = g / 2
            arrs["state"][:, 8] = g / 2

        fname = f"episodes/episode_{i:06d}.npz"
        np.savez(out / fname, **arrs)
        lines.append(
            json.dumps(
                {
                    "episode_index": i,
                    "file": fname,
                    "length": T,
                    "success": success,
                    "task": "pick up the cup (fixture)",
                    "stale_frame_frac": {CAM: stale},
                    "params": {"fixture_kind": kind, "failure_mode": "none"},
                }
            )
        )

    (out / "episodes.jsonl").write_text("\n".join(lines) + "\n")
    (out / "meta.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "fps": 50,
                "task": "pick up the cup (fixture)",
                "cameras": [CAM],
                "image_hw": [H, W],
                "state_dim": 16,
                "action_dim": 8,
                "record_depth": False,
            }
        )
    )
    print(f"FIXTURE_OK: {len(defects)} episodes -> {out}")
    print(
        "expected: ep0 ok · ep1 nan_state · ep2 teleport_ee · ep3 video_frozen+stale_frames"
        " · ep4 video_black(+frozen) · ep5 label_mismatch · ep6 alignment_home_echo"
        " · ep7 alignment_gripper"
    )


if __name__ == "__main__":
    main()
