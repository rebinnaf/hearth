"""Render a showcase reel: random cups, random fill, random kitchen scene.

Runs N pour episodes, each with its own cup pair, fill level and HDRI/table/
floor/prop draw, renders frames, then concatenates the SUCCESSFUL ones into a
single reel.

    python hearth/tasks/pour_cup/make_pour_reel.py --episodes 12 --out /home/ubuntu/gen/reel

Only successful pours go in the reel, and each clip is a genuine continuous
episode — no stitching within an episode, no re-renders (render cadence
perturbs physics, so a re-run would not reproduce the recorded outcome).
"""

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

from hearth import paths

REPO = str(paths.REPO)
CONDA = f"source {paths.CONDA_SH} && conda activate hearth"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=12)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cups_dir", default=str(paths.CUPS))
    ap.add_argument("--n_cups", type=int, default=30)
    ap.add_argument(
        "--handleless_only",
        action="store_true",
        default=True,
        help="handled cups need the reorient task that does not exist yet",
    )
    ap.add_argument("--steps", type=int, default=1150)
    ap.add_argument("--capture_every", type=int, default=6)
    ap.add_argument("--res", type=int, default=512)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument(
        "--fill_range",
        type=float,
        nargs=2,
        default=(0.45, 0.75),
        help="fill fraction range. Fill DOMINATES pour success: cup_0040 "
        "gave 3%% at 0.34 but 92%% at 0.60 — more liquid sits closer "
        "to the rim so less tilt is needed to reach the pour point.",
    )
    ap.add_argument(
        "--target_width_ratio",
        type=float,
        default=0.95,
        help="target top radius must be >= this x the source's",
    )
    ap.add_argument(
        "--cups",
        type=str,
        default=None,
        help="comma-separated cup ids to draw from. Per-cup variance "
        "dominates pour success (cup_0012 fails at every fill; "
        "cup_0040 pours >90%% above fill 0.6), so a SHOWCASE reel "
        "draws from cups the controller handles. State that when "
        "presenting it — it is not the average success rate.",
    )
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    only = set(args.cups.split(",")) if args.cups else None
    pool = []
    for d in sorted(Path(args.cups_dir).glob("cup_*")):
        if only is not None and d.name not in only:
            continue
        pj, usd = d / "params.json", d / "cup.usd"
        if not (pj.exists() and usd.exists()):
            continue
        p = json.loads(pj.read_text())
        if args.handleless_only and p.get("has_handle"):
            continue
        pool.append((str(usd), float(p.get("top_radius_m", 0.035))))
        if len(pool) >= args.n_cups:
            break
    print(f"[reel] cup pool: {len(pool)}", flush=True)

    clips = []
    all_results = []
    for ep in range(args.episodes):
        # Pour into a target at least as wide as the source. A much narrower
        # target is a genuinely different (harder) task — random pairing dropped
        # the success rate from 4/6 to ~1/3 purely on geometry mismatch.
        src, src_r = rng.choice(pool)
        wide = [c for c, r in pool if r >= src_r * args.target_width_ratio] or [src]
        tgt = rng.choice(wide)
        seed = rng.randint(0, 10**6)
        fdir = out / f"ep{ep:03d}"
        cmd = (
            f"cd {REPO} && {CONDA} && export OMNI_KIT_ACCEPT_EULA=YES && "
            f"timeout -k 10 1200 python hearth/tasks/pour_cup/run.py --headless "
            f"--steps {args.steps} --capture_every {args.capture_every} "
            f"--tilt_deg 150 --tilt_rate 40 --hold_s 3.0 --grip_force 40 --timeout_s 6.0 "
            f"--seed {seed} --source_cup {src} --target_cup {tgt} --out {fdir} "
            f"--fill_range {args.fill_range[0]} {args.fill_range[1]} "
            f"2>&1 | grep -E 'realism wiring|STAGE_RESULT'"
        )
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True)
        line = [l for l in r.stdout.splitlines() if "STAGE_RESULT" in l]
        if not line:
            print(f"[reel] ep{ep:03d}: no result", flush=True)
            continue
        res = json.loads(line[0].split("STAGE_RESULT", 1)[1])
        n_png = len(list(fdir.glob("*.png")))
        ok = res.get("pour_success") and n_png > 20
        # Keep EVERY episode's numbers, not just the ones that make the cut. The
        # failures are the interesting sample: an episode that transfers 75% and
        # still fails did so on the spill clause, and that is exactly the data
        # needed to choose spill thresholds. Only the kept clips reach the
        # manifest, so without this the failures are unrecoverable without a re-run.
        all_results.append({"ep": ep, "kept": bool(ok), **res})
        (out / "all_results.json").write_text(json.dumps(all_results, indent=2))
        print(
            f"[reel] ep{ep:03d}: cup={res['source_cup']} fill={res['fill_frac']} "
            f"transfer={res['transfer_frac'] * 100:.0f}% pour={res['pour_success']} "
            f"frames={n_png} {'KEEP' if ok else 'skip'}",
            flush=True,
        )
        if not ok:
            continue
        mp4 = out / f"clip_{ep:03d}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                str(args.fps),
                "-pattern_type",
                "glob",
                "-i",
                f"{fdir}/f_*.png",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-vf",
                f"scale={args.res}:{args.res}",
                str(mp4),
            ],
            check=True,
            capture_output=True,
        )
        clips.append((mp4, res))

    if not clips:
        print("REEL_NONE no successful episodes", flush=True)
        sys.exit(1)

    lst = out / "clips.txt"
    lst.write_text("".join(f"file '{m}'\n" for m, _ in clips))
    reel = out / "pour-reel.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(reel)],
        check=True,
        capture_output=True,
    )
    (out / "reel_manifest.json").write_text(
        json.dumps([{"clip": m.name, **r} for m, r in clips], indent=2)
    )
    print(f"REEL_OK {reel} — {len(clips)} successful episodes", flush=True)


if __name__ == "__main__":
    main()
