"""FALLBACK: re-author cup physics with Kit, over Mac-generated meshes.

Only needed if the instance one-cup check shows that usd-core-authored
UsdPhysics (pre-decomposed convexHull pieces) misbehaves under PhysX. Adapted
from build_cup_asset.py's physics block: deletes our piece prims and lets
PhysX decompose the visual mesh itself with the tuned parameters.

    python hearth/scripts/cups/fix_cup_physics.py --cups /lambda/nfs/hearth/assets/cups
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--cups", type=str, required=True, help="registry dir")
parser.add_argument("--limit", type=int, default=None)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.headless = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json
from pathlib import Path

from pxr import PhysxSchema, Usd, UsdGeom, UsdPhysics


def fix_cup(usd_path: Path) -> None:
    stage = Usd.Stage.Open(str(usd_path))
    # drop our pre-decomposed pieces
    coll_scope = stage.GetPrimAtPath("/Cup/Collisions")
    if coll_scope.IsValid():
        stage.RemovePrim(coll_scope.GetPath())
    # PhysX-side decomposition on the visual mesh (build_cup_asset.py preset)
    vis = stage.GetPrimAtPath("/Cup/Visual")
    UsdPhysics.CollisionAPI.Apply(vis)
    mesh_api = UsdPhysics.MeshCollisionAPI.Apply(vis)
    mesh_api.CreateApproximationAttr().Set("convexDecomposition")
    px = PhysxSchema.PhysxConvexDecompositionCollisionAPI.Apply(vis)
    px.CreateMaxConvexHullsAttr().Set(64)
    px.CreateHullVertexLimitAttr().Set(64)
    px.CreateShrinkWrapAttr().Set(True)
    px.CreateErrorPercentageAttr().Set(1.0)
    stage.GetRootLayer().Save()


def main():
    cups_dir = Path(args_cli.cups)
    reg = json.loads((cups_dir / "registry.json").read_text())
    done = 0
    for cup in reg["cups"]:
        if cup["usd"] is None:
            continue
        fix_cup(cups_dir / cup["usd"])
        done += 1
        if args_cli.limit and done >= args_cli.limit:
            break
    print(f"FIX_CUP_PHYSICS_OK: {done} cups re-authored (PhysX convexDecomposition)")


if __name__ == "__main__":
    main()
    simulation_app.close()
