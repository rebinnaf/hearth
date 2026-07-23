"""Prepare a LeRobot v3 dataset for the hearth web viewer (week 5).

Extracts per-episode MP4 clips (h264 — universal browser playback; source
chunks are AV1 which Safari on most-Intel Macs can't decode) + a mid-episode
thumbnail, and writes an episodes.json manifest combining episode metadata
with the params.parquet sidecar.

Runs anywhere with pandas + pyarrow + ffmpeg — deliberately NO lerobot import
(works on the Intel Mac where lerobot can't install).

    ~/.venvs/hearth-lerobot/bin/python hearth/scripts/datasets/build_viewer_data.py \
        --dataset datasets/hearth-lift-cup-100ep --out viewer/public/data/lift-cup-100ep
"""

import argparse
import json
import subprocess
from pathlib import Path

import pandas as pd


def clip(src: Path, start: float, end: float, dst: Path):
    if dst.exists():  # clips are content-stable per (episode, cam) — reruns only refresh JSON
        return
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            str(start),
            "-to",
            str(end),
            "-i",
            str(src),
            "-c:v",
            "libx264",
            "-crf",
            "21",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(dst),
        ],
        check=True,
    )


def thumb(src: Path, at: float, dst: Path):
    if dst.exists():
        return
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            str(at),
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-q:v",
            "4",
            str(dst),
        ],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=str, required=True)
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--limit", type=int, default=None, help="only first N episodes (dev)")
    args = parser.parse_args()

    ds, out = Path(args.dataset), Path(args.out)
    (out / "clips").mkdir(parents=True, exist_ok=True)
    (out / "thumbs").mkdir(exist_ok=True)

    meta = pd.concat(
        [pd.read_parquet(f) for f in sorted((ds / "meta" / "episodes").rglob("*.parquet"))],
        ignore_index=True,
    )
    # params sidecar is a hearth extra — external LeRobot datasets don't have one
    params_file = ds / "params.parquet"
    params = (
        pd.read_parquet(params_file)
        if params_file.exists()
        else pd.DataFrame(columns=["episode_index"])
    )
    # audit report (plan-1A step 1) — written by hearth.data.audit_dataset
    audit_file = ds / "audit_report.json"
    audit = json.loads(audit_file.read_text()) if audit_file.exists() else None
    audit_by_ep = {e["episode_index"]: e for e in audit["episodes"]} if audit else {}
    info = json.loads((ds / "meta" / "info.json").read_text())
    cams = [
        k.removeprefix("observation.images.")
        for k in info["features"]
        if k.startswith("observation.images.")
    ]

    episodes = []
    n = len(meta) if args.limit is None else min(args.limit, len(meta))
    for i in range(n):
        row = meta.iloc[i]
        ep = int(row["episode_index"])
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
            clip(src, t0, t1, out / "clips" / f"ep{ep:05d}_{cam}.mp4")
            if cam == cams[0]:
                thumb(src, t0 + 0.6 * (t1 - t0), out / "thumbs" / f"ep{ep:05d}.jpg")

        p = params[params.episode_index == ep]
        rec = {
            "episode_index": ep,
            "length_s": round(float(row["length"]) / info["fps"], 2),
            "cams": cams,
        }
        if len(p):
            d = json.loads(p.iloc[0]["params_json"]) if "params_json" in p.columns else {}
            rec.update(
                {
                    "success": bool(p.iloc[0]["success"]),
                    "failure_mode": d.get(
                        "failure_mode", str(p.iloc[0].get("failure_mode", "none"))
                    ),
                    "params": d,
                }
            )
            if "outcome" in p.columns and pd.notna(p.iloc[0]["outcome"]):
                rec["outcome"] = str(p.iloc[0]["outcome"])
        if ep in audit_by_ep:
            a = audit_by_ep[ep]
            rec["audit"] = {"verdict": a["verdict"], "flags": [f["flag"] for f in a["flags"]]}
        episodes.append(rec)
        if ep % 20 == 0:
            print(f"episode {ep} done", flush=True)

    manifest = {
        "name": ds.name,
        "fps": info["fps"],
        "total_episodes": info["total_episodes"],
        "total_frames": info["total_frames"],
        "cams": cams,
        "episodes": episodes,
    }
    (out / "episodes.json").write_text(json.dumps(manifest))

    # keep the landing page's dataset index in sync (public/data/index.json)
    index_file = out.parent / "index.json"
    index = json.loads(index_file.read_text()) if index_file.exists() else {"datasets": []}
    labeled = [e for e in episodes if "success" in e]
    entry = {
        "id": out.name,
        "source_dir": ds.name,
        "episodes": len(episodes),
        "frames": manifest["total_frames"],
        "fps": info["fps"],
        "cams": cams,
        "labeled": bool(labeled),
        "failures": sum(1 for e in labeled if not e["success"]),
        "has_params": (ds / "params.parquet").exists(),
        "hdris": int(params["hdri"].nunique()) if "hdri" in params.columns else None,
        "audit": (
            {
                "generated": audit["generated"],
                "rejection_rate": audit["summary"]["rejection_rate"],
                "warn": audit["summary"]["warn"],
                "label_flags": audit["summary"]["label_flags"],
                "checks_run": audit["checks_run"],
            }
            if audit
            else None
        ),
    }
    index["datasets"] = [d for d in index["datasets"] if d["id"] != entry["id"]] + [entry]
    index_file.write_text(json.dumps(index, indent=1))
    print(f"VIEWER_DATA_OK: {n} episodes -> {out} (index updated)", flush=True)


if __name__ == "__main__":
    main()
