"""Build a demo clip from a RECORDED episode's frames.

Re-running an episode to render it does NOT reliably reproduce it: rendering
cadence perturbs the physics outcome (same seed + cup gave 69% / 0% / 67% at
~0 / 325 / 650 render updates per episode, NOTES 2026-07-22). So a showcase clip
must come from the frames that were actually recorded alongside the label.

    python hearth/scripts/media/clip_from_episode.py --root /home/ubuntu/gen/pourset \
        --require pour_success --out /home/ubuntu/gen/clips

Picks the best-scoring episode matching the filter, writes an mp4 per camera.
"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def episodes(root: Path):
    # episodes live at w*/ep*/episodes.jsonl (one record dir PER EPISODE),
    # so search recursively rather than one level down
    for man in sorted(root.glob("**/episodes.jsonl")):
        for line in man.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            rec["_dir"] = man.parent
            yield rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--require", default="pour_success", choices=["pour_success", "lift_success", "any"]
    )
    ap.add_argument("--rank_by", default="transfer_frac")
    ap.add_argument("--fps", type=int, default=20)
    ap.add_argument("--scale", type=int, default=512)
    args = ap.parse_args()

    root, out = Path(args.root), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cands = []
    for rec in episodes(root):
        p = rec.get("params", {})
        if args.require != "any" and not p.get(args.require):
            continue
        cands.append((float(p.get(args.rank_by, 0.0)), rec))
    if not cands:
        print(f"CLIP_NONE no episode satisfies {args.require}", flush=True)
        return
    cands.sort(key=lambda t: -t[0])
    score, rec = cands[0]
    p = rec["params"]
    npz = rec["_dir"] / rec["file"]
    print(
        f"CLIP_PICK {npz} {args.rank_by}={score:.3f} cup={p.get('source_cup')} "
        f"fill={p.get('fill_frac')} lift={p.get('lift_success')} pour={p.get('pour_success')} "
        f"(of {len(cands)} candidates)",
        flush=True,
    )

    data = np.load(npz)
    cams = [k[4:] for k in data.files if k.startswith("rgb_")]
    for cam in cams:
        frames = data[f"rgb_{cam}"]
        with tempfile.TemporaryDirectory() as td:
            for i, fr in enumerate(frames):
                Image.fromarray(fr.astype(np.uint8)).save(Path(td) / f"f_{i:05d}.png")
            mp4 = out / f"pour-{cam}.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-framerate",
                    str(args.fps),
                    "-i",
                    f"{td}/f_%05d.png",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-vf",
                    f"scale={args.scale}:{args.scale}:flags=neighbor",
                    str(mp4),
                ],
                check=True,
                capture_output=True,
            )
            print(f"CLIP_WROTE {mp4} ({len(frames)} frames)", flush=True)

    (out / "clip_source.json").write_text(json.dumps({"episode": str(npz), "params": p}, indent=2))
    print("CLIP_DONE", flush=True)


if __name__ == "__main__":
    main()
