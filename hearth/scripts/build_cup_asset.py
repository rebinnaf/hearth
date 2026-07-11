"""Build assets/cup/cup.usd: YCB mug referenced + physics applied in our layer.

The bundled YCB mug (Props/YCB/Axis_Aligned/025_mug.usd) is visual-only. Isaac Lab's
spawner only modifies existing physics properties, so we author a wrapper stage that
references the mug and applies RigidBodyAPI + MassAPI on the root and
convex-decomposition colliders on the meshes (a mug is concave — a convex hull would
seal the opening). The source asset is never modified. Must run inside Kit: the
remote reference resolves through omni.client.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Build the physics-ready cup USD.")
parser.add_argument("--out", type=str, default="assets/cup/cup.usd")
parser.add_argument("--mass", type=float, default=0.3)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.headless = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

from pxr import Usd, UsdGeom, UsdPhysics

from isaaclab.utils.assets import ISAAC_NUCLEUS_DIR

MUG_URL = f"{ISAAC_NUCLEUS_DIR}/Props/YCB/Axis_Aligned/025_mug.usd"


def main():
    stage = Usd.Stage.CreateNew(args_cli.out)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)

    cup = UsdGeom.Xform.Define(stage, "/Cup").GetPrim()
    cup.GetReferences().AddReference(MUG_URL)
    stage.SetDefaultPrim(cup)

    # physics: dynamic rigid body with explicit mass
    UsdPhysics.RigidBodyAPI.Apply(cup)
    mass_api = UsdPhysics.MassAPI.Apply(cup)
    mass_api.CreateMassAttr(args_cli.mass)

    # colliders: convex decomposition on every mesh under the reference
    n_meshes = 0
    for prim in Usd.PrimRange(cup):
        if prim.IsA(UsdGeom.Mesh):
            UsdPhysics.CollisionAPI.Apply(prim)
            mesh_col = UsdPhysics.MeshCollisionAPI.Apply(prim)
            mesh_col.CreateApproximationAttr(UsdPhysics.Tokens.convexDecomposition)
            n_meshes += 1

    if n_meshes == 0:
        raise RuntimeError(f"No meshes found under reference {MUG_URL} — nothing to collide.")

    stage.Save()
    print(f"CUP_ASSET_OK: wrote {args_cli.out} ({n_meshes} collider mesh(es), mass {args_cli.mass} kg)")


if __name__ == "__main__":
    main()
    simulation_app.close()
