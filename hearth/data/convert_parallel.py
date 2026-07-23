"""Parallel stage-2 conversion: N converter processes + official aggregation.

Single-process conversion tops out around 55–60 eps/hr (per-episode stats +
arrow mapping + encode; ~2 cores busy of 30 — measured, NOTES.md week 3/4).
This orchestrator shards the intermediate episodes into contiguous ranges,
runs one `convert_to_lerobot.py` per shard, then merges the shard datasets
with lerobot's own `aggregate_datasets` and rebuilds the params.parquet
sidecar with globally-renumbered episode indices.

Runs in the `lerobot` env:
    python hearth/data/convert_parallel.py --src <intermediates> --out <dataset> --workers 8
"""

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2])
)  # repo root (hearth not installed in the lerobot env)

from hearth.data.audit_common import merge_conversion_reports, write_report


def main():
    parser = argparse.ArgumentParser(description="Parallel npz -> LeRobotDataset conversion.")
    parser.add_argument("--src", type=str, required=True)
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--repo_id", type=str, default="hearth/lift-cup")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--vcodec", type=str, default="libsvtav1")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--keep_shards", action="store_true", help="don't delete shard datasets after aggregation"
    )
    parser.add_argument(
        "--start",
        type=int,
        default=0,
        help="first episode (wave conversion while recording continues)",
    )
    parser.add_argument("--end", type=int, default=None, help="one past the last episode")
    parser.add_argument(
        "--audit",
        type=str,
        default="auto",
        choices=("auto", "require", "off"),
        help="passed through to shard converters (see convert_to_lerobot.py)",
    )
    parser.add_argument(
        "--label_policy",
        type=str,
        default="keep",
        choices=("keep", "relabel", "reject"),
        help="passed through to shard converters",
    )
    args = parser.parse_args()

    src, out = Path(args.src), Path(args.out)
    if out.exists():
        if not args.overwrite:
            raise SystemExit(f"{out} exists — pass --overwrite")
        shutil.rmtree(out)

    total = len((src / "episodes.jsonl").read_text().splitlines())
    lo, hi = args.start, min(args.end, total) if args.end is not None else total
    n_eps = hi - lo
    workers = min(args.workers, n_eps)
    per = -(-n_eps // workers)  # ceil
    shard_root = out.parent / (out.name + ".shards")
    if shard_root.exists():
        shutil.rmtree(shard_root)
    shard_root.mkdir(parents=True)

    print(f"CONVERT_PARALLEL: {n_eps} episodes, {workers} workers x {per} eps", flush=True)
    t0 = time.monotonic()
    procs = []
    shards = []
    converter = Path(__file__).parent / "convert_to_lerobot.py"
    for w in range(workers):
        start, end = lo + w * per, min(lo + (w + 1) * per, hi)
        if start >= end:
            break
        shard = shard_root / f"shard-{w:03d}"
        shards.append(shard)
        log = open(shard_root / f"shard-{w:03d}.log", "w")
        procs.append(
            subprocess.Popen(
                [
                    sys.executable,
                    str(converter),
                    "--src",
                    str(src),
                    "--out",
                    str(shard),
                    "--repo_id",
                    f"{args.repo_id}-shard{w}",
                    "--vcodec",
                    args.vcodec,
                    "--start",
                    str(start),
                    "--end",
                    str(end),
                    "--audit",
                    args.audit,
                    "--label_policy",
                    args.label_policy,
                ],
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        )

    fails = 0
    for w, p in enumerate(procs):
        if p.wait() != 0:
            print(f"SHARD {w} FAILED — see {shard_root}/shard-{w:03d}.log", flush=True)
            fails += 1
    if fails:
        raise SystemExit(
            f"{fails} shard(s) failed; aggregation aborted (shards kept for inspection)"
        )
    t_convert = time.monotonic() - t0
    print(f"shards done in {t_convert:.0f}s = {3600 * n_eps / t_convert:.0f} eps/hr", flush=True)

    # empty shards (all episodes audit-rejected) carry no dataset — exclude
    # them from aggregation; their rejection accounting still merges via their
    # audit reports below
    full = [(w, s) for w, s in enumerate(shards) if not (s / "EMPTY_SHARD").exists()]
    if len(full) < len(shards):
        print(
            f"NOTE: {len(shards) - len(full)} empty shard(s) excluded from aggregation", flush=True
        )
    if not full:
        raise SystemExit("all shards empty — nothing to aggregate (check the audit rejection rate)")

    # merge through the official API, then rebuild the sidecar in shard order
    # (aggregate renumbers episodes sequentially in repo_ids order = our order)
    from lerobot.datasets.aggregate import aggregate_datasets

    aggregate_datasets(
        repo_ids=[f"{args.repo_id}-shard{w}" for w, _ in full],
        aggr_repo_id=args.repo_id,
        roots=[s for _, s in full],
        aggr_root=out,
    )
    params = pd.concat([pd.read_parquet(s / "params.parquet") for _, s in full], ignore_index=True)
    params["episode_index"] = range(len(params))
    params.to_parquet(out / "params.parquet", index=False)

    skipped = []
    for s in shards:
        f = s / "skipped_episodes.json"
        if f.exists():
            skipped += json.loads(f.read_text())
    if skipped:
        (out / "skipped_episodes.json").write_text(json.dumps(sorted(skipped)))
        print(f"WARNING: {len(skipped)} source episodes skipped: {sorted(skipped)}", flush=True)

    shard_reports = [
        json.loads((s / "audit_report.json").read_text())
        for s in shards
        if (s / "audit_report.json").exists()
    ]
    if len(shard_reports) == len(shards):
        merged = merge_conversion_reports(shard_reports, str(src))
        write_report(out / "audit_report.json", merged)
        ms = merged["summary"]
        print(
            f"AUDIT_REPORT: rejection rate {ms['rejection_rate']:.1%} "
            f"({ms['source_episodes']} source episodes)",
            flush=True,
        )
    elif shard_reports:
        print(
            "WARNING: only some shards produced audit reports — merged report not written",
            flush=True,
        )

    # verification load, as a consumer would
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    ds = LeRobotDataset(repo_id=args.repo_id, root=out)
    assert ds.num_episodes == len(params), (ds.num_episodes, len(params))
    sample = ds[0]
    elapsed = time.monotonic() - t0
    print(
        f"AGGREGATE_OK: episodes={ds.num_episodes} frames={ds.num_frames} "
        f"state={tuple(sample['observation.state'].shape)} total {elapsed:.0f}s "
        f"= {3600 * n_eps / elapsed:.0f} eps/hr end-to-end",
        flush=True,
    )
    if not args.keep_shards:
        # NFS: in-flight .nfs silly-rename files can make rmtree race with
        # itself ("Directory not empty" after a successful aggregation)
        shutil.rmtree(shard_root, ignore_errors=True)
    print("CONVERT_PARALLEL_OK", flush=True)


if __name__ == "__main__":
    main()
