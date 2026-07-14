"""Stage 2 of the data pipeline: intermediate episodes -> LeRobotDataset v3.

Runs in the `lerobot` conda env (NOT the sim env — see environment.md):

    conda activate lerobot
    python hearth/data/convert_to_lerobot.py --src /path/to/intermediate --out /path/to/dataset

Reads the layout written by hearth/data/recorder.py and writes:
  - a LeRobotDataset v3 (via the lerobot creation API — never hand-rolled)
  - <out>/params.parquet sidecar: one row per episode, keyed by episode_index,
    with success + every randomization param as a column (+ params_json for
    full fidelity). save_episode() accepts no custom columns (checked 0.4.4),
    hence the sidecar.

Spike-proven gotcha: dataset.finalize() is mandatory before the dataset is
readable in-process (episode metadata is buffered; parquet writers stay open).
"""

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from lerobot.datasets.lerobot_dataset import LeRobotDataset

STATE_NAMES = (
    [f"joint_pos_{i}" for i in range(1, 8)]
    + ["finger_joint_1", "finger_joint_2"]
    + ["ee_pos_x", "ee_pos_y", "ee_pos_z", "ee_quat_w", "ee_quat_x", "ee_quat_y", "ee_quat_z"]
)
ACTION_NAMES = ["ee_pos_x", "ee_pos_y", "ee_pos_z", "ee_quat_w", "ee_quat_x", "ee_quat_y", "ee_quat_z", "gripper"]


def main():
    parser = argparse.ArgumentParser(description="Convert recorder intermediates to LeRobotDataset v3.")
    parser.add_argument("--src", type=str, required=True, help="intermediate dir (recorder output)")
    parser.add_argument("--out", type=str, required=True, help="dataset output dir")
    parser.add_argument("--repo_id", type=str, default="hearth/lift-cup")
    parser.add_argument("--overwrite", action="store_true", help="delete an existing --out first")
    parser.add_argument(
        "--vcodec", type=str, default="libsvtav1",
        help="video codec (h264_nvenc is faster but visibly softer at 256² — NOTES.md week 3)",
    )
    parser.add_argument("--start", type=int, default=0, help="first episode index (for parallel sharding)")
    parser.add_argument("--end", type=int, default=None, help="one past the last episode index")
    args = parser.parse_args()

    src, out = Path(args.src), Path(args.out)
    meta = json.loads((src / "meta.json").read_text())
    episodes = [json.loads(line) for line in (src / "episodes.jsonl").read_text().splitlines()]
    episodes = episodes[args.start : args.end]
    if not episodes:
        raise SystemExit(f"no episodes in {src} (range {args.start}:{args.end})")

    if out.exists():
        if not args.overwrite:
            raise SystemExit(f"{out} exists — pass --overwrite to replace it")
        shutil.rmtree(out)

    h, w = meta["image_hw"]
    features = {
        "observation.state": {
            "dtype": "float32",
            "shape": (meta["state_dim"],),
            "names": STATE_NAMES[: meta["state_dim"]],
        },
        "action": {
            "dtype": "float32",
            "shape": (meta["action_dim"],),
            "names": ACTION_NAMES[: meta["action_dim"]],
        },
    }
    for cam in meta["cameras"]:
        features[f"observation.images.{cam}"] = {
            "dtype": "video",
            "shape": (h, w, 3),
            "names": ["height", "width", "channel"],
        }
    # depth (if recorded) stays in the intermediates only: MP4 is 8-bit/lossy —
    # wrong for metric depth. Shipping decision + measurements: NOTES.md week 3.

    dataset = LeRobotDataset.create(
        repo_id=args.repo_id,
        fps=meta["fps"],
        root=out,
        features=features,
        robot_type="franka",
        vcodec=args.vcodec,
    )

    params_rows = []
    skipped = []
    for ep in episodes:
        try:
            data = np.load(src / ep["file"])
            length = ep["length"]
            for t in range(length):
                frame = {
                    "observation.state": data["state"][t],
                    "action": data["action"][t],
                    "task": ep["task"],
                }
                for cam in meta["cameras"]:
                    frame[f"observation.images.{cam}"] = data[f"rgb_{cam}"][t]
                dataset.add_frame(frame)
            dataset.save_episode()
        except Exception as e:  # one bad episode must not poison a bulk run
            print(f"SKIPPED episode {ep['episode_index']}: {type(e).__name__}: {e}", flush=True)
            skipped.append(ep["episode_index"])
            dataset.clear_episode_buffer()
            continue
        # promote every randomization param to its own column (week-5 filtering);
        # params_json keeps full fidelity
        promoted = pd.json_normalize(ep["params"]).iloc[0].to_dict() if ep["params"] else {}
        params_rows.append(
            {
                # index within THIS dataset (skips shift it) — the join key for the loader.
                # source_episode_index preserves the recording-run identity.
                "episode_index": len(params_rows),
                "source_episode_index": ep["episode_index"],
                "success": ep["success"],
                "length": length,
                **promoted,
                "params_json": json.dumps(ep["params"]),
            }
        )
        print(f"converted episode {ep['episode_index']} ({length} frames)", flush=True)
    if skipped:
        (out / "skipped_episodes.json").write_text(json.dumps(skipped))

    dataset.finalize()
    pd.DataFrame(params_rows).to_parquet(out / "params.parquet", index=False)

    # verification pass, exactly as a consumer would load it
    loaded = LeRobotDataset(repo_id=args.repo_id, root=out)
    sample = loaded[0]
    img_key = f"observation.images.{meta['cameras'][0]}"
    print(
        f"CONVERT_OK: episodes={loaded.num_episodes} frames={loaded.num_frames} "
        f"img={tuple(sample[img_key].shape)} state={tuple(sample['observation.state'].shape)} "
        f"action={tuple(sample['action'].shape)}",
        flush=True,
    )
    params = pd.read_parquet(out / "params.parquet")
    assert len(params) == loaded.num_episodes
    print(f"PARAMS_OK: {len(params)} rows, columns={list(params.columns)}", flush=True)


if __name__ == "__main__":
    main()
