"""Visualize a hearth LeRobot-v3 episode in rerun — WITHOUT lerobot.

lerobot (and its torch) can't install on Intel Macs, but rerun-sdk can — and
the v3 layout is just parquet + MP4, readable with pandas + ffmpeg. This logs
one episode the same way lerobot-dataset-viz does: camera streams + every
state/action channel on a shared timeline, plus our params record as text.

    ~/.venvs/hearth-lerobot/bin/python hearth/scripts/datasets/rerun_local.py \
        --dataset datasets/hearth-lift-cup-demo-v2 --episode 7
"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
import rerun as rr

STATE_NAMES = (
    [f"joint_pos/{i}" for i in range(1, 8)]
    + ["finger/left", "finger/right"]
    + ["ee/pos_x", "ee/pos_y", "ee/pos_z", "ee/quat_w", "ee/quat_x", "ee/quat_y", "ee/quat_z"]
)
ACTION_NAMES = [
    "ee_target/x",
    "ee_target/y",
    "ee_target/z",
    "ee_target/quat_w",
    "ee_target/quat_x",
    "ee_target/quat_y",
    "ee_target/quat_z",
    "gripper",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=str, required=True)
    parser.add_argument("--episode", type=int, default=0)
    parser.add_argument(
        "--save", type=str, default=None, help="write .rrd here instead of spawning the viewer"
    )
    args = parser.parse_args()

    ds = Path(args.dataset)
    info = json.loads((ds / "meta" / "info.json").read_text())
    fps = info["fps"]
    meta = pd.concat(
        [pd.read_parquet(f) for f in sorted((ds / "meta" / "episodes").rglob("*.parquet"))],
        ignore_index=True,
    )
    row = meta[meta.episode_index == args.episode].iloc[0]
    cams = [
        k.removeprefix("observation.images.")
        for k in info["features"]
        if k.startswith("observation.images.")
    ]

    data = pd.read_parquet(
        ds
        / "data"
        / f"chunk-{int(row['data/chunk_index']):03d}"
        / f"file-{int(row['data/file_index']):03d}.parquet"
    )
    frames = data[data.episode_index == args.episode].sort_values("frame_index")

    rr.init(f"hearth/{ds.name}/ep{args.episode}", spawn=args.save is None)
    if args.save:
        rr.save(args.save)

    # per-episode params as a pinned text panel
    params_file = ds / "params.parquet"
    if params_file.exists():
        p = pd.read_parquet(params_file)
        prow = p[p.episode_index == args.episode]
        if len(prow):
            d = json.loads(prow.iloc[0]["params_json"])
            d["success"] = bool(prow.iloc[0]["success"])
            rr.log(
                "params",
                rr.TextDocument(json.dumps(d, indent=2), media_type="text/markdown"),
                static=True,
            )

    # camera frames: extract each episode segment to jpegs via ffmpeg, log per step
    with tempfile.TemporaryDirectory() as td:
        cam_frames: dict[str, list[Path]] = {}
        for cam in cams:
            src = (
                ds
                / "videos"
                / f"observation.images.{cam}"
                / f"chunk-{int(row[f'videos/observation.images.{cam}/chunk_index']):03d}"
                / f"file-{int(row[f'videos/observation.images.{cam}/file_index']):03d}.mp4"
            )
            t0 = float(row[f"videos/observation.images.{cam}/from_timestamp"])
            t1 = float(row[f"videos/observation.images.{cam}/to_timestamp"])
            out = Path(td) / cam
            out.mkdir()
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    str(t0),
                    "-to",
                    str(t1),
                    "-i",
                    str(src),
                    "-q:v",
                    "3",
                    str(out / "%05d.jpg"),
                ],
                check=True,
            )
            cam_frames[cam] = sorted(out.glob("*.jpg"))

        trail: list[list[float]] = []
        for k, (_, fr) in enumerate(frames.iterrows()):
            rr.set_time("time", duration=k / fps)
            for name, v in zip(STATE_NAMES, fr["observation.state"]):
                rr.log(f"state/{name}", rr.Scalars(float(v)))
            for name, v in zip(ACTION_NAMES, fr["action"]):
                rr.log(f"action/{name}", rr.Scalars(float(v)))
            for cam in cams:
                if k < len(cam_frames[cam]):
                    rr.log(f"cameras/{cam}", rr.EncodedImage(path=cam_frames[cam][k]))

            # 3D gripper trajectory: growing trail + current position marker,
            # colored by commanded gripper state (green=open, red=closed)
            ee = [float(v) for v in fr["observation.state"][9:12]]
            closed = float(fr["action"][7]) < 0
            trail.append(ee)
            rr.log(
                "world/gripper_trail",
                rr.LineStrips3D([trail], colors=[[57, 135, 229]], radii=0.002),
            )
            rr.log(
                "world/gripper",
                rr.Points3D(
                    [ee], colors=[[230, 103, 103] if closed else [25, 158, 112]], radii=0.012
                ),
            )
        # table top for spatial reference (z=0 plane patch)
        rr.log(
            "world/table",
            rr.Boxes3D(
                centers=[[0.5, 0.0, -0.02]], half_sizes=[[0.4, 0.8, 0.02]], colors=[[70, 60, 50]]
            ),
            static=True,
        )

    print(
        f"RERUN_OK: episode {args.episode}, {len(frames)} steps, cams {cams}"
        + (f" -> {args.save}" if args.save else " (viewer spawned)")
    )


if __name__ == "__main__":
    main()
