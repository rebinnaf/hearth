"""Dump a registry cup's composed prim tree — what a raw USD reference actually sees.

Diagnostic for Part B: the sandbox references cup USDs directly (no Isaac Lab
spawner), so we need the real prim names, types and applied schemas.

    python hearth/scripts/cups/inspect_cup_usd.py --cup assets/cups/cup_0000/cup.usd
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--cup", type=str, required=True)
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.headless = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import omni.usd
from pxr import Sdf, Usd, UsdGeom, UsdPhysics


def dump(stage, label):
    print(f"\n===== {label} =====", flush=True)
    for prim in Usd.PrimRange.AllPrims(stage.GetPseudoRoot()):
        if prim.GetPath() == Sdf.Path("/"):
            continue
        schemas = [s for s in prim.GetAppliedSchemas()]
        print(
            f"  {str(prim.GetPath()):46s} type={str(prim.GetTypeName()):10s} "
            f"active={prim.IsActive()} isMesh={prim.IsA(UsdGeom.Mesh)} schemas={schemas}",
            flush=True,
        )


def main():
    # 1) the cup layer on its own
    src = Usd.Stage.Open(args.cup)
    print(
        f"defaultPrim = {src.GetDefaultPrim().GetPath() if src.GetDefaultPrim() else None}",
        flush=True,
    )
    dump(src, "cup layer, opened directly")

    # 2) the cup as composed through a reference, exactly as the sandbox does it
    stage = omni.usd.get_context().get_stage()
    UsdGeom.Xform.Define(stage, "/World")
    x = UsdGeom.Xform.Define(stage, "/World/container")
    ok = x.GetPrim().GetReferences().AddReference(args.cup)
    print(f"\nAddReference returned {ok}", flush=True)
    dump(stage, "sandbox stage after AddReference")
    print("INSPECT_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
