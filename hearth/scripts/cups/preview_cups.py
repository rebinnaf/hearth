"""Preview the cup registry as a rerun 3D grid — user QA for shape variety.

    ~/.venvs/hearth-assets/bin/python hearth/scripts/cups/preview_cups.py \
        --cups assets/cups --limit 100 --out media/cups-preview.rrd

Open the .rrd in the rerun viewer. Visual meshes are read back from the
SHIPPED USDs (QA the artifact, not the generator); collision hulls are logged
on a second entity path, hidden by default — toggle it to spot-check
decompositions.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import rerun as rr
from pxr import Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hearth.assets_gen.registry import load_registry


def read_mesh(stage: Usd.Stage, path: str):
    m = UsdGeom.Mesh(stage.GetPrimAtPath(path))
    pts = np.array(m.GetPointsAttr().Get(), dtype=np.float32)
    idx = np.array(m.GetFaceVertexIndicesAttr().Get(), dtype=np.uint32).reshape(-1, 3)
    return pts, idx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cups", type=str, required=True)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--spacing", type=float, default=0.16)
    args = parser.parse_args()

    cups_dir = Path(args.cups)
    reg = load_registry(cups_dir)
    if reg is None:
        raise SystemExit(f"no registry.json in {cups_dir}")
    passing = [c for c in reg["cups"] if c["gauntlet"]["static"]["verdict"] == "pass"][: args.limit]

    rr.init("hearth/cup-registry")
    rr.save(args.out)
    cols = math.ceil(math.sqrt(len(passing)))
    rng = np.random.default_rng(0)

    for k, cup in enumerate(passing):
        gx, gy = (k % cols) * args.spacing, (k // cols) * args.spacing
        stage = Usd.Stage.Open(str(cups_dir / cup["usd"]))
        pts, idx = read_mesh(stage, "/Cup/Visual")
        color = (rng.uniform(0.35, 0.9, 3) * 255).astype(np.uint8)
        p = cup["params"]
        label = (
            f"{cup['id']} | h={p['height_m'] * 100:.1f}cm "
            f"⌀={p['top_radius_m'] * 200:.1f}cm | "
            f"{'handle' if p['has_handle'] else 'no handle'} | "
            f"{cup['derived']['mass_kg'] * 1000:.0f} g | {p['profile']}"
        )
        rr.log(
            f"cups/{cup['id']}",
            rr.Mesh3D(
                vertex_positions=pts + np.array([gx, gy, 0], dtype=np.float32),
                triangle_indices=idx,
                albedo_factor=[int(color[0]), int(color[1]), int(color[2])],
            ),
            static=True,
        )
        rr.log(f"cups/{cup['id']}", rr.AnyValues(label=label), static=True)
        # collision hulls, hidden layer
        coll_pts = []
        coll_idx = []
        base = 0
        for prim in stage.Traverse():
            if prim.GetPath().pathString.startswith("/Cup/Collisions/piece"):
                cp, ci = read_mesh(stage, prim.GetPath().pathString)
                coll_pts.append(cp)
                coll_idx.append(ci + base)
                base += len(cp)
        if coll_pts:
            rr.log(
                f"hulls/{cup['id']}",
                rr.Mesh3D(
                    vertex_positions=np.vstack(coll_pts) + np.array([gx, gy, 0], dtype=np.float32),
                    triangle_indices=np.vstack(coll_idx),
                    albedo_factor=[255, 120, 60],
                ),
                static=True,
            )

    print(
        f"PREVIEW_OK: {len(passing)} cups -> {args.out} "
        f"(toggle 'hulls/' in the viewer to inspect collision shapes)"
    )


if __name__ == "__main__":
    main()
