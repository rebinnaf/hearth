"""Author a physics-ready cup USD with usd-core — no Kit required.

Mirrors the wrapper structure of assets/cup/cup.usd (Kit-built): default prim
/Cup Xform carrying PhysicsRigidBodyAPI + PhysicsMassAPI. Difference: instead
of one visual mesh with approximation="convexDecomposition" (which asks PhysX
to decompose at load), we ship PRE-decomposed CoACD hulls as invisible child
meshes each with approximation="convexHull" — deterministic, inspectable, and
the cavity provably stays open (gauntlet G3).

RISK (validated by the one-cup instance check before anything depends on it):
Kit normally also authors PhysxSchema attrs we can't author here. Expectation
is that plain UsdPhysics suffices for pre-decomposed hulls; the fallback is
hearth/scripts/fix_cup_physics.py (Kit-side re-authoring over these meshes).
"""

from pathlib import Path

import trimesh
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

from hearth.assets_gen.params import CupParams

NEUTRAL_COLOR = (0.75, 0.73, 0.70)  # runtime randomize_cup_color re-binds anyway


def _write_mesh(stage: Usd.Stage, path: str, mesh: trimesh.Trimesh) -> UsdGeom.Mesh:
    m = UsdGeom.Mesh.Define(stage, path)
    m.CreatePointsAttr([Gf.Vec3f(*map(float, v)) for v in mesh.vertices])
    m.CreateFaceVertexCountsAttr([3] * len(mesh.faces))
    m.CreateFaceVertexIndicesAttr([int(i) for f in mesh.faces for i in f])
    lo, hi = mesh.bounds
    m.CreateExtentAttr([Gf.Vec3f(*map(float, lo)), Gf.Vec3f(*map(float, hi))])
    m.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    return m


def author_cup_usd(
    visual: trimesh.Trimesh,
    collision: list[trimesh.Trimesh],
    p: CupParams,
    out_path: Path,
) -> None:
    assert p.mass_kg is not None and p.com_m is not None, "call fill_derived() first"
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    stage = Usd.Stage.CreateNew(str(out_path))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)

    cup = UsdGeom.Xform.Define(stage, "/Cup")
    stage.SetDefaultPrim(cup.GetPrim())
    UsdPhysics.RigidBodyAPI.Apply(cup.GetPrim())
    mass = UsdPhysics.MassAPI.Apply(cup.GetPrim())
    mass.CreateMassAttr(float(p.mass_kg))
    mass.CreateCenterOfMassAttr(Gf.Vec3f(*p.com_m))

    vis = _write_mesh(stage, "/Cup/Visual", visual)
    vis.CreateDisplayColorAttr([Gf.Vec3f(*NEUTRAL_COLOR)])

    UsdGeom.Scope.Define(stage, "/Cup/Collisions")
    for i, hull in enumerate(collision):
        cm = _write_mesh(stage, f"/Cup/Collisions/piece_{i:02d}", hull)
        cm.CreatePurposeAttr(UsdGeom.Tokens.guide)
        UsdGeom.Imageable(cm.GetPrim()).MakeInvisible()
        UsdPhysics.CollisionAPI.Apply(cm.GetPrim())
        mca = UsdPhysics.MeshCollisionAPI.Apply(cm.GetPrim())
        mca.CreateApproximationAttr(UsdPhysics.Tokens.convexHull)

    # provenance breadcrumb on the prim itself (params.json is the real record)
    cup.GetPrim().CreateAttribute("hearth:cup_id", Sdf.ValueTypeNames.String).Set(p.cup_id)
    stage.GetRootLayer().Save()


def reopen_checks(usd_path: Path, p: CupParams) -> dict:
    """Round-trip facts for gauntlet G7 (no Kit; pure usd-core)."""
    stage = Usd.Stage.Open(str(usd_path))
    root = stage.GetDefaultPrim()
    schemas = list(root.GetAppliedSchemas())
    pieces = [
        pr for pr in stage.Traverse() if pr.GetPath().pathString.startswith("/Cup/Collisions/piece")
    ]
    approx_ok = all(
        UsdPhysics.MeshCollisionAPI(pr).GetApproximationAttr().Get() == UsdPhysics.Tokens.convexHull
        for pr in pieces
    )
    cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.guide]
    )
    rng = cache.ComputeWorldBound(root).ComputeAlignedRange()
    return {
        "default_prim": root.GetPath().pathString,
        "rigid_body": "PhysicsRigidBodyAPI" in schemas,
        "mass_api": "PhysicsMassAPI" in schemas,
        "mass_kg": float(UsdPhysics.MassAPI(root).GetMassAttr().Get()),
        "n_collision_pieces": len(pieces),
        "approximation_convex_hull": bool(approx_ok),
        "bbox_height_m": float(rng.GetMax()[2] - rng.GetMin()[2]),
        "z_up": UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z,
        "meters": UsdGeom.GetStageMetersPerUnit(stage) == 1.0,
    }
