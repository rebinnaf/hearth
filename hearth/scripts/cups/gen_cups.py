"""Generate the procedural cup registry (plan-1 Part A2).

    ~/.venvs/hearth-assets/bin/python hearth/scripts/cups/gen_cups.py \
        --out assets/cups --count 300 --seed 42

Per cup: sample params -> build mesh -> CoACD -> author USD -> static
gauntlet -> cup_XXXX/{cup.usd,params.json}. Rejects keep their params.json
(with the failure reasons) but ship no USD and stay out of the sampling pool.
Oversamples until --count cups PASS (cap: 2x).
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hearth.assets_gen.gauntlet import run_gauntlet
from hearth.assets_gen.meshgen import build_cup_mesh, decompose_adaptive, fill_derived
from hearth.assets_gen.params import sample_params
from hearth.assets_gen.registry import coverage_stats, write_registry
from hearth.assets_gen.usd_author import author_cup_usd, reopen_checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--count", type=int, default=300, help="passing cups to produce")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start_index", type=int, default=0)
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    git_rev = (
        subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        ).stdout.strip()
        or "unknown"
    )

    entries = []
    n_pass = 0
    i = args.start_index
    t0 = time.time()
    while n_pass < args.count and i - args.start_index < 2 * args.count:
        cup_id = f"cup_{i:04d}"
        p = sample_params(rng, cup_id)
        cup_dir = out / cup_id
        cup_dir.mkdir(exist_ok=True)
        try:
            mesh = build_cup_mesh(p)
            fill_derived(p, mesh)
            hulls = decompose_adaptive(mesh)
            usd_path = cup_dir / "cup.usd"
            author_cup_usd(mesh, hulls, p, usd_path)
            g = run_gauntlet(p, mesh, hulls, reopen_checks(usd_path, p))
        except Exception as e:  # a bad sample must not kill the batch
            g = {
                "verdict": "reject",
                "failed": ["exception"],
                "checks": {"exception": {"ok": False, "error": str(e)}},
                "grasp_sites": {},
            }
        ok = g["verdict"] == "pass"
        if not ok and (cup_dir / "cup.usd").exists():
            (cup_dir / "cup.usd").unlink()  # rejects ship no USD
        entry = {
            "id": cup_id,
            "usd": f"{cup_id}/cup.usd" if ok else None,
            "seed": p.seed,
            "params": {
                k: getattr(p, k)
                for k in (
                    "height_m",
                    "base_radius_m",
                    "top_radius_m",
                    "profile",
                    "bulge_frac",
                    "wall_thickness_m",
                    "has_handle",
                    "handle_major_m",
                    "handle_tube_radius_m",
                    "handle_z_frac",
                    "density_kg_m3",
                )
            },
            "derived": {
                "mass_kg": p.mass_kg,
                "material_volume_m3": p.material_volume_m3,
                "com_m": p.com_m,
                "bbox_m": p.bbox_m,
            },
            "grasp_sites": g["grasp_sites"],
            "gauntlet": {
                "static": {"verdict": g["verdict"], "failed": g["failed"], "checks": g["checks"]},
                "sim": None,
            },
        }
        p.to_json(cup_dir / "params.json")
        entries.append(entry)
        n_pass += ok
        i += 1
        if i % 20 == 0:
            rate = n_pass / (i - args.start_index)
            eta = (args.count - n_pass) * (time.time() - t0) / max(n_pass, 1)
            print(
                f"{i - args.start_index} sampled, {n_pass} pass ({rate:.0%}), eta {eta / 60:.0f} min",
                flush=True,
            )

    write_registry(
        out,
        entries,
        {
            "generator": "trimesh+manifold3d+coacd",
            "git_rev": git_rev,
            "seed": args.seed,
        },
    )
    print(
        f"GEN_CUPS_OK: {n_pass} passing / {len(entries)} sampled in {(time.time() - t0) / 60:.1f} min"
    )
    print("coverage:", coverage_stats(out))


if __name__ == "__main__":
    main()
