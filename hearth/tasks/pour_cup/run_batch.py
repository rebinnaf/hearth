"""Batch-generate pour episodes across cups, seeds and fill levels.

One Kit process per episode is wasteful (~60 s startup vs ~80 s of sim), so this
driver runs K episodes per process and K processes concurrently. Multi-process is
the throughput lever that needs no new physics work — in-process env cloning is
the bigger win but is still unverified.

    python hearth/tasks/pour_cup/run_batch.py --episodes 200 --workers 4 \
        --out /lambda/nfs/hearth/gen/pour-set

Each worker appends to its own dataset dir; `hearth/data/aggregate_batches.py`
merges them afterwards, exactly as the lift/righting sets do.
"""

import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

from hearth import paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=200)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=str, required=True)
    ap.add_argument("--cups_dir", type=str, default=str(paths.CUPS))
    ap.add_argument("--n_cups", type=int, default=60, help="cup pool size to sample from")
    ap.add_argument(
        "--handleless_only",
        action="store_true",
        help="restrict to handleless cups (handled cups need the reorient task)",
    )
    ap.add_argument("--steps", type=int, default=1300)
    ap.add_argument("--tilt_deg", type=float, default=150.0)
    ap.add_argument("--tilt_rate", type=float, default=40.0)
    ap.add_argument("--grip_force", type=float, default=40.0)
    ap.add_argument("--cam_res", type=int, default=256)
    ap.add_argument(
        "--record_every",
        type=int,
        default=2,
        help="control steps per recorded frame; rendering is the GPU bottleneck",
    )
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument(
        "--fixed_geometry",
        action="store_true",
        help="freeze cup pose/scale/yaw (the pour saturates joint6 off the "
        "tuned geometry — session 8); still randomizes mass/friction/"
        "camera/fill/fluid/appearance/cup-identity. The dataset setting.",
    )
    ap.add_argument("--dry_run", action="store_true")
    args = ap.parse_args()

    cups_dir = Path(args.cups_dir)
    pool = []  # list of (usd, top_radius_m, has_handle)
    for d in sorted(cups_dir.glob("cup_*"))[: args.n_cups * 3]:
        pj, usd = d / "params.json", d / "cup.usd"
        if not (pj.exists() and usd.exists()):
            continue
        p = json.loads(pj.read_text())
        if args.handleless_only and p.get("has_handle"):
            continue
        pool.append((str(usd), float(p.get("top_radius_m", 0.04)), bool(p.get("has_handle"))))
        if len(pool) >= args.n_cups:
            break
    if not pool:
        sys.exit("no cups matched")
    print(
        f"[batch] cup pool: {len(pool)} ({'handleless only' if args.handleless_only else 'all'})",
        flush=True,
    )

    rng = random.Random(args.seed)
    jobs = []
    for ep in range(args.episodes):
        src, src_tr, src_handle = rng.choice(pool)
        # The TARGET must be wide enough to catch the pour, or the liquid misses
        # regardless of the source (a narrow target read as 0% in an 8-cup gate
        # while a wide one poured 88-97%). Restrict the target to cups whose top
        # radius is at least the source's; fall back to the widest if none.
        wide = [u for u, tr, _ in pool if tr >= src_tr] or [max(pool, key=lambda x: x[1])[0]]
        tgt = rng.choice(wide)
        # handled sources run the extra reorient stage, so give them more steps
        steps = 2000 if src_handle else 1400
        jobs.append((ep, src, tgt, rng.randint(0, 10**6), steps))

    # deal episodes round-robin so every worker sees a mix of cups
    shards = [jobs[i :: args.workers] for i in range(args.workers)]
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)

    procs = []
    for w, shard in enumerate(shards):
        if not shard:
            continue
        script = out_root / f"worker_{w}.sh"
        lines = [
            "set -e",
            f"cd {paths.REPO}",
            f"source {paths.CONDA_SH}",
            "conda activate hearth",
            "export OMNI_KIT_ACCEPT_EULA=YES",
        ]
        for ep, src, tgt, seed, steps in shard:
            lines.append(
                f"timeout -k 10 900 python hearth/tasks/pour_cup/run.py --headless "
                f"--steps {steps} --capture_every 100000 "
                f"--tilt_deg {args.tilt_deg} --tilt_rate {args.tilt_rate} "
                f"--grip_force {args.grip_force} --hold_s 3.0 "
                f"{'--fixed_geometry ' if args.fixed_geometry else ''}"
                f"--cam_res {args.cam_res} --record_every {args.record_every} --seed {seed} "
                f"--source_cup {src} --target_cup {tgt} "
                # EVERY episode gets its own record dir: each episode is a separate
                # process, so a shared dir means every EpisodeRecorder restarts at
                # episode_000000.npz and OVERWRITES the previous one (and truncates
                # episodes.jsonl, which it opens in "w" mode). Cost us most of a run.
                f"--record {out_root}/w{w}/ep{ep:05d} --out {out_root}/frames_w{w} "
                f"2>&1 | grep -E 'STAGE_RESULT|POUR_RECORDED|Traceback' || true"
            )
        script.write_text("\n".join(lines) + "\n")
        if args.dry_run:
            continue
        log = open(out_root / f"worker_{w}.log", "w")
        procs.append(subprocess.Popen(["bash", str(script)], stdout=log, stderr=log))
        print(f"[batch] worker {w}: {len(shard)} episodes -> {out_root}/w{w}", flush=True)

    if args.dry_run:
        print("[batch] dry run: worker scripts written, nothing launched", flush=True)
        return

    t0 = time.time()
    for p in procs:
        p.wait()
    dt = time.time() - t0
    print(
        f"[batch] BATCH_DONE {args.episodes} episodes in {dt / 60:.1f} min "
        f"= {args.episodes / (dt / 3600):.0f} eps/hr with {args.workers} workers",
        flush=True,
    )


if __name__ == "__main__":
    main()
