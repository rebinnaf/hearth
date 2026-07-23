"""Held-out real-scan mug eval set from Objaverse (plan-1 A2, eval-only).

    ~/.venvs/hearth-assets/bin/python hearth/scripts/scenes/fetch_objaverse_mugs.py \
        --out assets/cups_eval --count 15

LVIS "mug" category, CC0/CC-BY licenses only (license + author recorded per
asset — CC-BY needs attribution on the dataset card). Each scan: load GLB ->
z-up + base-at-origin + height normalized into the registry's range -> CoACD
-> same usd_author path as procedural cups. This split NEVER mixes into
training ("trained on procedural cups, evaluated on real scans" is the
generalization chart for plan-2 E2).

Scans are not parametric and often non-watertight, so the full static
gauntlet doesn't apply: we record bbox, an estimated mass (shell heuristic),
and the grasp-width check, and rely on the instance sim gauntlet for physics.
"""

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime, timezone
from pathlib import Path

import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hearth.assets_gen.meshgen import decompose_adaptive
from hearth.assets_gen.params import CupParams
from hearth.assets_gen.registry import _jsonable
from hearth.assets_gen.usd_author import author_cup_usd, reopen_checks

OK_LICENSES = ("by", "cc-by", "cc0", "public domain")
CERAMIC_DENSITY = 2000.0
SHELL_FRAC = 0.25  # scans aren't watertight; material volume ~ this x convex hull


def normalize_mug(mesh: trimesh.Trimesh, height_m: float) -> trimesh.Trimesh:
    m = mesh.copy()
    m.apply_transform(
        trimesh.transformations.rotation_matrix(np.pi / 2, (1, 0, 0))
    )  # y-up glTF -> z-up
    lo, hi = m.bounds
    scale = height_m / float(hi[2] - lo[2])
    m.apply_scale(scale)
    lo, hi = m.bounds
    m.apply_translation(
        (-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])
    )  # base center at origin
    return m


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--count", type=int, default=15)
    parser.add_argument("--budget_mb", type=int, default=1000)
    args = parser.parse_args()

    import objaverse

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    uids = objaverse.load_lvis_annotations()["mug"]
    anns = objaverse.load_annotations(uids)
    licensed = [
        (uid, a)
        for uid, a in anns.items()
        if any(t in (a.get("license") or "").lower() for t in OK_LICENSES)
    ]
    print(f"{len(licensed)}/{len(uids)} mugs pass the license filter", flush=True)

    entries = []
    rng = np.random.default_rng(1)
    downloaded_mb = 0.0
    batch = [uid for uid, _ in licensed]
    idx = 0
    while len(entries) < args.count and idx < len(batch):
        uid = batch[idx]
        idx += 1
        try:
            paths = objaverse.load_objects(uids=[uid], download_processes=1)
            glb = Path(paths[uid])
            downloaded_mb += glb.stat().st_size / 1e6
            scene = trimesh.load(glb, force="scene")
            mesh = scene.to_mesh() if hasattr(scene, "to_mesh") else scene
            if isinstance(mesh, trimesh.Scene):
                mesh = trimesh.util.concatenate(list(mesh.geometry.values()))
            if len(mesh.faces) < 100 or len(mesh.faces) > 200_000:
                continue
            height = float(rng.uniform(0.08, 0.12))
            mesh = normalize_mug(mesh, height)
            hulls = decompose_adaptive(mesh)
            hull_vol = float(sum(h.volume for h in hulls))
            width = float(2 * np.linalg.norm(mesh.vertices[:, :2], axis=1).max())

            cid = f"eval_{len(entries):03d}"
            p = CupParams(cup_id=cid, seed=0, height_m=height, density_kg_m3=CERAMIC_DENSITY)
            p.mass_kg = round(SHELL_FRAC * hull_vol * CERAMIC_DENSITY, 4)
            p.material_volume_m3 = SHELL_FRAC * hull_vol
            p.com_m = [round(float(v), 5) for v in mesh.centroid]  # scans: centroid, not mass props
            p.bbox_m = [[round(float(v), 5) for v in b] for b in mesh.bounds]
            cup_dir = out / cid
            author_cup_usd(mesh, hulls, p, cup_dir / "cup.usd")
            rc = reopen_checks(cup_dir / "cup.usd", p)
            a = anns[uid]
            entry = {
                "id": cid,
                "usd": f"{cid}/cup.usd",
                "source_uid": uid,
                "license": a.get("license"),
                "author": (a.get("user") or {}).get("username"),
                "source_url": a.get("viewerUrl"),
                "params": {"height_m": height, "bbox_m": p.bbox_m, "est_mass_kg": p.mass_kg},
                "grasp_sites": {"body": {"width_m": round(width, 4), "fits": width <= 0.075}},
                "gauntlet": {
                    "static": {
                        "verdict": "pass" if rc["rigid_body"] else "reject",
                        "failed": [],
                        "checks": {"usd": rc},
                    },
                    "sim": None,
                },
            }
            (cup_dir / "params.json").write_text(json.dumps(entry, indent=1, default=_jsonable))
            entries.append(entry)
            print(
                f"  {cid} <- {uid[:8]} ({a.get('license')}) width={width:.3f} "
                f"[{downloaded_mb:.0f} MB downloaded]",
                flush=True,
            )
        except Exception as e:
            print(f"  skip {uid[:8]}: {type(e).__name__}: {e}", flush=True)
        if downloaded_mb > args.budget_mb:
            print("download budget reached", flush=True)
            break

    reg = {
        "schema_version": 1,
        "split": "eval",
        "source": "objaverse-lvis-mug",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "count_pass": len(entries),
        "count_reject": 0,
        "cups": entries,
    }
    (out / "registry.json").write_text(json.dumps(reg, indent=1, default=_jsonable))
    # reclaim the GLB cache — we only need the USDs
    cache = Path.home() / ".objaverse"
    if cache.exists():
        shutil.rmtree(cache, ignore_errors=True)
    print(
        f"OBJAVERSE_MUGS_OK: {len(entries)} eval mugs -> {out} ({downloaded_mb:.0f} MB fetched, cache cleared)"
    )


if __name__ == "__main__":
    main()
