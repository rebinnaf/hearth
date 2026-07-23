"""Merge per-worker intermediate dirs into one, renumbering episodes.

`run_pour_batch.py` gives each worker its own record dir (w0..wN), each with
episode indices starting at 0. The converter takes a single intermediate dir, so
merge first: copy every npz under a new sequential index and rewrite the
manifest to match.

    python hearth/scripts/datasets/merge_intermediates.py --root /home/ubuntu/gen/pourset \
        --out /home/ubuntu/gen/pourset_merged
"""

import argparse
import json
import shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pattern", default="w*/ep*")
    args = ap.parse_args()

    root, out = Path(args.root), Path(args.out)
    (out / "episodes").mkdir(parents=True, exist_ok=True)

    manifest, idx, meta_written = [], 0, False
    for wdir in sorted(root.glob(args.pattern)):
        man = wdir / "episodes.jsonl"
        if not man.exists():
            continue
        if not meta_written and (wdir / "meta.json").exists():
            shutil.copy(wdir / "meta.json", out / "meta.json")
            meta_written = True
        for line in man.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            src = wdir / rec["file"]
            if not src.exists():
                print(f"  skip missing {src}", flush=True)
                continue
            dst_rel = f"episodes/episode_{idx:06d}.npz"
            shutil.copy(src, out / dst_rel)
            rec["episode_index"] = idx
            rec["file"] = dst_rel
            rec.setdefault("params", {})["source_worker"] = wdir.name
            manifest.append(rec)
            idx += 1

    (out / "episodes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in manifest))
    lift = sum(bool(r["params"].get("lift_success")) for r in manifest)
    pour = sum(bool(r["params"].get("pour_success")) for r in manifest)
    n = max(1, len(manifest))
    print(f"MERGED {len(manifest)} episodes -> {out}", flush=True)
    print(
        f"  lift_success {lift}/{len(manifest)} ({lift / n * 100:.0f}%)  "
        f"pour_success {pour}/{len(manifest)} ({pour / n * 100:.0f}%)",
        flush=True,
    )


if __name__ == "__main__":
    main()
