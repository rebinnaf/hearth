"""Merge the per-batch datasets from run_batched_generation.py into one.

Runs in the `lerobot` env after all batches converted:

    python hearth/data/aggregate_batches.py --root /home/ubuntu/gen --out /home/ubuntu/hearth-lift-cup-v2
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

import pandas as pd
from lerobot.datasets.aggregate import aggregate_datasets
from lerobot.datasets.lerobot_dataset import LeRobotDataset

sys.path.insert(
    0, str(Path(__file__).resolve().parents[2])
)  # repo root (hearth not installed in the lerobot env)

from hearth.data.audit_common import flag, merge_conversion_reports, write_report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=str, required=True, help="record_root of the batched run")
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--repo_id", type=str, default="hearth/lift-cup-v2")
    parser.add_argument(
        "--repo_prefix",
        type=str,
        default="hearth/lift-cup",
        help="must match run_batched_generation's --repo_prefix",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--min_hdris",
        type=int,
        default=3,
        help="backdrop coverage floor (plan-1A step 8): warn below this many distinct HDRIs",
    )
    args = parser.parse_args()

    root, out = Path(args.root), Path(args.out)
    shards = sorted(root.glob("batch-*-dataset"))
    if not shards:
        raise SystemExit(f"no batch-*-dataset dirs under {root}")
    if out.exists():
        if not args.overwrite:
            raise SystemExit(f"{out} exists — pass --overwrite")
        shutil.rmtree(out)

    repo_ids = [f"{args.repo_prefix}-batch{i}" for i in range(len(shards))]
    aggregate_datasets(repo_ids=repo_ids, aggr_repo_id=args.repo_id, roots=shards, aggr_root=out)

    params = pd.concat([pd.read_parquet(s / "params.parquet") for s in shards], ignore_index=True)
    params["batch"] = sum(
        ([i] * len(pd.read_parquet(s / "params.parquet")) for i, s in enumerate(shards)), []
    )
    params["episode_index"] = range(len(params))
    params.to_parquet(out / "params.parquet", index=False)

    ds = LeRobotDataset(repo_id=args.repo_id, root=out)
    assert ds.num_episodes == len(params), (ds.num_episodes, len(params))
    hdris = params["hdri"].nunique() if "hdri" in params.columns else 0

    batch_reports = [
        json.loads((s / "audit_report.json").read_text())
        for s in shards
        if (s / "audit_report.json").exists()
    ]
    hdri_low = hdris < args.min_hdris
    if batch_reports:
        merged = merge_conversion_reports(batch_reports, str(root))
        if hdri_low:
            merged["summary"]["dataset_flags"].append(
                flag("hdri_coverage", f"{hdris} distinct HDRIs < {args.min_hdris} minimum")
            )
        write_report(out / "audit_report.json", merged)
        print(
            f"AUDIT_REPORT: rejection rate {merged['summary']['rejection_rate']:.1%} "
            f"({merged['summary']['source_episodes']} source episodes)",
            flush=True,
        )
    if hdri_low:
        print(
            f"WARNING: only {hdris} distinct HDRIs (< {args.min_hdris}) — backdrop "
            f"coverage below the plan-1A floor; add batches with other kitchens",
            flush=True,
        )

    print(
        f"AGGREGATE_BATCHES_OK: {ds.num_episodes} episodes / {ds.num_frames} frames "
        f"from {len(shards)} batches · {hdris} distinct HDRIs · "
        f"failures {int((~params.success).sum())} ({100 * float((~params.success).mean()):.1f}%)",
        flush=True,
    )
    print(json.dumps({"episodes": ds.num_episodes, "batches": len(shards)}), flush=True)


if __name__ == "__main__":
    main()
