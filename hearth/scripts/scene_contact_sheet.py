"""Render one opening frame per seed and tile them into a contact sheet.

Scene-realism work (cup material, lighting, table, props, fluid colour) cannot
be judged from metrics — that lesson recurs through this project's notes, most
expensively when a "successful" pour rendered white-on-white and the numbers
looked fine. This script exists to put N independently randomized scenes side by
side so the variety, or the lack of it, is visible at a glance.

It deliberately runs only a few physics steps per seed: we are looking at the
scene draw, not at the pour.

    python hearth/scripts/scene_contact_sheet.py --seeds 8 --out /home/ubuntu/gen/sheet
"""

import argparse
import json
import subprocess
from pathlib import Path

REPO = "/lambda/nfs/hearth/repo"
CONDA = "source /lambda/nfs/hearth/miniconda3/etc/profile.d/conda.sh && conda activate hearth"
CUPS = "/lambda/nfs/hearth/assets/cups"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--seed0", type=int, default=0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cup", default=f"{CUPS}/cup_0000/cup.usd")
    ap.add_argument("--steps", type=int, default=150,
                    help="physics steps before the frame is grabbed (scene draw only)")
    ap.add_argument("--cols", type=int, default=4)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tiles, wiring = [], []

    for s in range(args.seed0, args.seed0 + args.seeds):
        fdir = out / f"s{s:03d}"
        cmd = (
            f"cd {REPO} && {CONDA} && export OMNI_KIT_ACCEPT_EULA=YES && "
            f"timeout -k 10 900 python hearth/scripts/run_pour.py --headless "
            f"--steps {args.steps} --capture_every 1 --seed {s} "
            f"--source_cup {args.cup} --target_cup {args.cup} --out {fdir} "
            f"2>&1 | grep -E 'realism wiring|run_pour\\] fluid|showcase cam'"
        )
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True, text=True)
        pngs = sorted(fdir.glob("f_*.png"))
        print(f"[sheet] seed {s}: {len(pngs)} frames", flush=True)
        for line in r.stdout.splitlines():
            print(f"    {line}", flush=True)
        wiring.append({"seed": s, "log": r.stdout.strip()})
        if pngs:
            tiles.append(str(pngs[-1]))

    if not tiles:
        print("SHEET_NONE no frames rendered", flush=True)
        return

    (out / "wiring.json").write_text(json.dumps(wiring, indent=2))
    # Tile with PIL, not ffmpeg's `tile` filter: that filter tiles successive
    # FRAMES OF ONE INPUT, so handing it six separate -i images silently yields a
    # grid with only the first cell filled and the rest black.
    from PIL import Image

    ims = [Image.open(t).convert("RGB") for t in tiles]
    w, h, pad = ims[0].width, ims[0].height, 6
    rows = (len(ims) + args.cols - 1) // args.cols
    sheet_im = Image.new("RGB", (args.cols * w + (args.cols + 1) * pad,
                                 rows * h + (rows + 1) * pad), (16, 16, 16))
    for i, im in enumerate(ims):
        r, c = divmod(i, args.cols)
        sheet_im.paste(im, (pad + c * (w + pad), pad + r * (h + pad)))
    sheet = out / "contact-sheet.png"
    sheet_im.save(sheet)
    print(f"SHEET_OK {sheet} — {len(tiles)} scenes", flush=True)


if __name__ == "__main__":
    main()
