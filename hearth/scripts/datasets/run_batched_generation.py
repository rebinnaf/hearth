"""Batched dataset generation: N runs of run_grasp.py + interleaved conversion.

Why batches (vs one long run):
- startup/prestartup axes (cup scale/mass/friction, dome HDRI) sample once per
  RUN — one 5k run has only `num_envs` body-variants and ONE kitchen
  (NOTES 2026-07-15). k batches → k× the variety on those axes.
- intermediates can be deleted per converted batch (10k-scale disk math).

Runs in the `hearth` sim env; conversion is shelled out to the `lerobot` env
python (--convert_python) and overlaps the next batch's recording (GPU records
while CPUs encode — the week-4 wave pattern). Final merge: aggregate_batches.py.

    python hearth/scripts/datasets/run_batched_generation.py \
        --episodes 5000 --batch_size 500 --num_envs 8 --fail_frac 0.3 \
        --record_root /home/ubuntu/gen --convert_python /lambda/nfs/hearth/miniconda3/envs/lerobot/bin/python \
        --workers 10 [--delete_intermediates] [--cam_res 512]
"""

import argparse
import glob
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from hearth import paths

REPO = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episodes", type=int, required=True)
    parser.add_argument("--batch_size", type=int, default=500)
    parser.add_argument("--num_envs", type=int, default=8)
    parser.add_argument(
        "--fail_frac",
        type=float,
        default=None,
        help="grasp-task failure injection (appended only when given)",
    )
    parser.add_argument("--cam_res", type=int, default=0)
    parser.add_argument("--record_root", type=str, required=True)
    parser.add_argument("--hdri_dir", type=str, default=str(paths.HDRIS))
    parser.add_argument(
        "--script",
        type=str,
        default="hearth/tasks/lift_cup/run.py",
        help="recording script (e.g. hearth/tasks/right_cup/run.py); unknown args pass through to it",
    )
    parser.add_argument("--repo_prefix", type=str, default="hearth/lift-cup")
    parser.add_argument(
        "--convert_python",
        type=str,
        default=None,
        help="lerobot-env python; batches are converted as they finish",
    )
    parser.add_argument("--workers", type=int, default=10, help="converter shards per batch")
    parser.add_argument(
        "--delete_intermediates",
        action="store_true",
        help="delete a batch's npz dir after its conversion verifies",
    )
    parser.add_argument(
        "--batch_timeout_s",
        type=int,
        default=7200,
        help="hard cap per batch recording (Kit shutdown hangs are a known failure mode)",
    )
    parser.add_argument(
        "--start_batch",
        type=int,
        default=0,
        help="resume from this batch index (earlier batch dirs are left alone)",
    )
    args, passthrough = parser.parse_known_args()
    passthrough = [a for a in passthrough if a != "--"]  # allow a conventional separator

    root = Path(args.record_root)
    root.mkdir(parents=True, exist_ok=True)
    hdris = sorted(glob.glob(f"{args.hdri_dir}/*.hdr")) + sorted(
        glob.glob(f"{args.hdri_dir}/*.exr")
    )
    n_batches = -(-args.episodes // args.batch_size)
    print(
        f"BATCHED_GEN: {args.episodes} eps in {n_batches} batches of {args.batch_size}; "
        f"{len(hdris)} HDRIs to rotate",
        flush=True,
    )

    converter = None  # at most one concurrent conversion (CPU) behind the recorder (GPU)
    report = []
    for k in range(args.start_batch, n_batches):
        batch_dir = root / f"batch-{k:03d}"
        n_eps = min(args.batch_size, args.episodes - k * args.batch_size)
        env = os.environ.copy()
        if hdris:
            env["HEARTH_HDRI"] = Path(hdris[k % len(hdris)]).name
        # -k: Kit traps SIGTERM into a shutdown that can hang with render
        # threads alive (batch-6 zombie, 2026-07-18) — follow up with SIGKILL
        cmd = [
            "timeout",
            "-k",
            "60",
            str(args.batch_timeout_s),
            sys.executable,
            str(REPO / args.script),
            "--headless",
            "--enable_cameras",
            "--num_envs",
            str(args.num_envs),
            "--episodes",
            str(n_eps),
            "--record",
            str(batch_dir),
        ]
        if args.fail_frac is not None:
            cmd += ["--fail_frac", str(args.fail_frac)]
        if args.cam_res:
            cmd += ["--cam_res", str(args.cam_res)]
        cmd += passthrough
        t0 = time.monotonic()
        print(f"--- batch {k}: {n_eps} eps, HDRI={env.get('HEARTH_HDRI', '-')}", flush=True)
        r = subprocess.run(cmd, env=env)
        if r.returncode != 0:
            # rc 124 = our timeout; if the manifest is complete the process only
            # hung at Kit shutdown (known failure mode) — the data is fine
            manifest = batch_dir / "episodes.jsonl"
            recorded = sum(1 for _ in manifest.open()) if manifest.exists() else 0
            if r.returncode == 124 and recorded >= n_eps:
                print(
                    f"    batch {k}: recording complete ({recorded} eps), reaped at Kit shutdown",
                    flush=True,
                )
            else:
                print(
                    f"BATCH {k} RECORDING FAILED (rc {r.returncode}, {recorded}/{n_eps} eps) — stopping; "
                    f"resume by rerunning (existing batches are kept)",
                    flush=True,
                )
                break
        # stage-1 audit before conversion (numpy-only, seconds) so the
        # converter's --audit auto path has verdicts to enforce
        subprocess.run(
            [sys.executable, "-m", "hearth.data.audit_intermediates", "--src", str(batch_dir)],
            cwd=str(REPO),
            env=env,
        )
        report.append(
            {
                "batch": k,
                "episodes": n_eps,
                "hdri": env.get("HEARTH_HDRI", ""),
                "record_s": round(time.monotonic() - t0, 1),
            }
        )

        if args.convert_python:
            if converter is not None:  # wait for the previous batch's conversion
                _wait_converter(converter, args)
            converter = _start_conversion(k, batch_dir, args)

    if converter is not None:
        _wait_converter(converter, args)

    (root / "batches.json").write_text(json.dumps(report, indent=1))
    print(
        f"BATCHED_GEN_DONE: {sum(b['episodes'] for b in report)} episodes in {len(report)} batches."
        f"{' Merge: hearth/data/aggregate_batches.py' if args.convert_python else ''}",
        flush=True,
    )


def _start_conversion(k: int, batch_dir: Path, args) -> tuple:
    out = batch_dir.parent / f"{batch_dir.name}-dataset"
    log = open(batch_dir.parent / f"{batch_dir.name}-convert.log", "w")
    cmd = [
        args.convert_python,
        str(REPO / "hearth/data/convert_parallel.py"),
        "--src",
        str(batch_dir),
        "--out",
        str(out),
        "--repo_id",
        f"{args.repo_prefix}-batch{k}",
        "--workers",
        str(args.workers),
        "--overwrite",
    ]
    print(f"    conversion of batch {k} started (log: {log.name})", flush=True)
    return (k, subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), batch_dir)


def _wait_converter(converter: tuple, args):
    k, proc, batch_dir = converter
    rc = proc.wait()
    if rc != 0:
        print(f"    CONVERSION of batch {k} FAILED (rc {rc}) — intermediates kept", flush=True)
    else:
        print(f"    conversion of batch {k} OK", flush=True)
        if args.delete_intermediates:
            import shutil

            shutil.rmtree(batch_dir)
            print(f"    intermediates of batch {k} deleted", flush=True)


if __name__ == "__main__":
    main()
