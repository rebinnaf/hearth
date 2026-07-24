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
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from lerobot.datasets.lerobot_dataset import LeRobotDataset

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2])
)  # repo root (hearth not installed in the lerobot env)

from hearth.data.audit_common import AuditCfg, load_verdicts, make_report, write_report
from hearth.robots import FRANKA

STATE_NAMES = (
    [f"joint_pos_{i}" for i in range(1, 8)]
    + ["finger_joint_1", "finger_joint_2"]
    + ["ee_pos_x", "ee_pos_y", "ee_pos_z", "ee_quat_w", "ee_quat_x", "ee_quat_y", "ee_quat_z"]
)
ACTION_NAMES = [
    "ee_pos_x",
    "ee_pos_y",
    "ee_pos_z",
    "ee_quat_w",
    "ee_quat_x",
    "ee_quat_y",
    "ee_quat_z",
    "gripper",
]


def main():
    parser = argparse.ArgumentParser(
        description="Convert recorder intermediates to LeRobotDataset v3."
    )
    parser.add_argument("--src", type=str, required=True, help="intermediate dir (recorder output)")
    parser.add_argument("--out", type=str, required=True, help="dataset output dir")
    parser.add_argument("--repo_id", type=str, default="hearth/lift-cup")
    parser.add_argument("--overwrite", action="store_true", help="delete an existing --out first")
    parser.add_argument(
        "--vcodec",
        type=str,
        default="libsvtav1",
        help="video codec (h264_nvenc is faster but visibly softer at 256² — NOTES.md week 3)",
    )
    parser.add_argument(
        "--start", type=int, default=0, help="first episode index (for parallel sharding)"
    )
    parser.add_argument("--end", type=int, default=None, help="one past the last episode index")
    parser.add_argument(
        "--audit",
        type=str,
        default="auto",
        choices=("auto", "require", "off"),
        help="consume stage-1 verdicts (<src>/audit.jsonl): auto = use if present, "
        "require = abort when missing, off = ignore",
    )
    parser.add_argument(
        "--label_policy",
        type=str,
        default="keep",
        choices=("keep", "relabel", "reject"),
        help="what to do with label_mismatch episodes: keep (ship, flags visible in the "
        "report), relabel success from the classified outcome, or reject them",
    )
    args = parser.parse_args()

    src, out = Path(args.src), Path(args.out)
    meta = json.loads((src / "meta.json").read_text())
    episodes = [json.loads(line) for line in (src / "episodes.jsonl").read_text().splitlines()]
    episodes = episodes[args.start : args.end]
    if not episodes:
        raise SystemExit(f"no episodes in {src} (range {args.start}:{args.end})")

    verdicts = {} if args.audit == "off" else load_verdicts(src)
    if args.audit == "require" and not verdicts:
        raise SystemExit(
            f"--audit require but no audit.jsonl in {src} — "
            f"run `python -m hearth.data.audit_intermediates --src {src}` first"
        )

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
        robot_type=FRANKA.robot_type,
        vcodec=args.vcodec,
    )

    params_rows = []
    skipped = []
    audit_rejected, label_rejected, relabeled = [], [], []
    shipped_records = []  # stage-1 audit records of shipped episodes, reindexed
    for ep in episodes:
        rec = verdicts.get(ep["episode_index"])
        if rec is not None and rec["verdict"] == "reject":
            names = ",".join(f["flag"] for f in rec["flags"])
            print(f"AUDIT-REJECTED episode {ep['episode_index']}: {names}", flush=True)
            audit_rejected.append(ep["episode_index"])
            continue
        mismatch = rec is not None and any(f["flag"] == "label_mismatch" for f in rec["flags"])
        if mismatch and args.label_policy == "reject":
            print(f"LABEL-REJECTED episode {ep['episode_index']}", flush=True)
            label_rejected.append(ep["episode_index"])
            continue
        success = ep["success"]
        if mismatch and args.label_policy == "relabel" and rec.get("outcome") is not None:
            new_success = rec["outcome"] == "success"
            if new_success != success:
                print(
                    f"RELABELED episode {ep['episode_index']}: success {success} -> {new_success} "
                    f"(outcome={rec['outcome']})",
                    flush=True,
                )
                relabeled.append(ep["episode_index"])
                success = new_success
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
        if rec is not None and rec.get("outcome") is not None and "outcome" not in promoted:
            promoted["outcome"] = rec[
                "outcome"
            ]  # older recordings: outcome known only to the audit
        params_rows.append(
            {
                # index within THIS dataset (skips shift it) — the join key for the loader.
                # source_episode_index preserves the recording-run identity.
                "episode_index": len(params_rows),
                "source_episode_index": ep["episode_index"],
                "success": success,
                "length": length,
                **promoted,
                "params_json": json.dumps(ep["params"]),
            }
        )
        if rec is not None:
            shipped_records.append(
                {
                    **rec,
                    "episode_index": len(params_rows) - 1,
                    "source_episode_index": ep["episode_index"],
                }
            )
        print(f"converted episode {ep['episode_index']} ({length} frames)", flush=True)
    if skipped:
        (out / "skipped_episodes.json").write_text(json.dumps(skipped))

    def write_audit_report():
        # ship the stage-1 audit with the dataset: per-episode records under
        # their new indices + what got dropped on the way in. A later stage-2
        # run (audit_dataset.py) overwrites this with its own report.
        summary_file = src / "audit_summary.json"
        stage1 = json.loads(summary_file.read_text()) if summary_file.exists() else None
        report = make_report(
            str(src),
            "conversion",
            AuditCfg(),
            shipped_records,
            stage1["checks_run"] if stage1 else ["stage1_verdicts"],
            stage1["checks_skipped"] if stage1 else None,
        )
        if stage1:
            report["cfg"] = stage1["cfg"]
        n_skip = len(audit_rejected) + len(label_rejected) + len(skipped)
        report["summary"].update(
            {
                "source_episodes": len(episodes),
                "skipped": {
                    "convert_error": skipped,
                    "audit_reject": audit_rejected,
                    "label_reject": label_rejected,
                },
                "relabeled": relabeled,
                "label_policy": args.label_policy,
                "rejection_rate": round(n_skip / len(episodes), 4),
            }
        )
        write_report(out / "audit_report.json", report)
        print(
            f"AUDIT_REPORT: {n_skip}/{len(episodes)} source episodes dropped "
            f"(audit {len(audit_rejected)}, label {len(label_rejected)}, error {len(skipped)}), "
            f"{len(relabeled)} relabeled",
            flush=True,
        )

    if not params_rows:
        # every episode in this slice was rejected/skipped — leave a marker and
        # exit cleanly (finalize/verification on an empty dataset falls back to
        # hub lookups and crashes; convert_parallel drops empty shards but still
        # merges this shard's rejection accounting from its audit report)
        out.mkdir(parents=True, exist_ok=True)
        (out / "EMPTY_SHARD").write_text(
            json.dumps(
                {"audit_reject": audit_rejected, "label_reject": label_rejected, "errors": skipped}
            )
        )
        if verdicts:
            write_audit_report()
        print(
            f"EMPTY_SHARD_OK: 0 of {len(episodes)} episodes survived "
            f"(audit {len(audit_rejected)}, label {len(label_rejected)}, error {len(skipped)})",
            flush=True,
        )
        return

    dataset.finalize()
    pd.DataFrame(params_rows).to_parquet(out / "params.parquet", index=False)

    if verdicts:
        write_audit_report()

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
