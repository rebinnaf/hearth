"""Round-trip check for the imported SO-101 USD (bring-up B step 2 + jaw B step 4).

After `import_urdf.sh` produces `assets/so101/so101.usd`, this asserts the schema
survived the URDF->USD import: the 6 expected joints (5 pose DOF + gripper) with
their limits, and the `gripper_frame_link` EE body (must NOT have been merged away
— that is why we import WITHOUT --merge-joints). It also dumps the moving-jaw and
gripper-body bounding boxes so the jaw opening (RobotFacts.SO101.jaw_width_m,
gauntlet G4 / epic M4) can be read off. Same spirit as the cup G7 round-trip.

    ./isaaclab.sh -p hearth/scripts/so101/verify_usd.py --headless
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--usd", type=str, default="assets/so101/so101.usd")
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.headless = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

from pxr import Usd, UsdGeom, UsdPhysics

EXPECTED_JOINTS = {
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
}
EE_BODY = "gripper_frame_link"


def main():
    stage = Usd.Stage.Open(args.usd)
    assert stage, f"could not open {args.usd}"
    dp = stage.GetDefaultPrim()
    print(f"defaultPrim = {dp.GetPath() if dp else None}", flush=True)

    joints, bodies = {}, []
    for prim in Usd.PrimRange.AllPrims(stage.GetPseudoRoot()):
        name = prim.GetName()
        if prim.IsA(UsdPhysics.Joint) or prim.HasAPI(UsdPhysics.DriveAPI):
            jt = prim.GetTypeName()
            lo = hi = None
            rj = UsdPhysics.RevoluteJoint(prim)
            if rj:
                lo = rj.GetLowerLimitAttr().Get()
                hi = rj.GetUpperLimitAttr().Get()
            joints[name] = (str(jt), lo, hi)
        if prim.IsA(UsdPhysics.CollisionAPI) or prim.HasAPI(UsdPhysics.RigidBodyAPI):
            bodies.append(str(prim.GetPath()))

    print("\n--- joints ---", flush=True)
    for n, (jt, lo, hi) in sorted(joints.items()):
        print(f"  {n:16s} {jt:16s} limit=[{lo}, {hi}]", flush=True)

    found = set(joints) & EXPECTED_JOINTS
    missing = EXPECTED_JOINTS - set(joints)
    print(f"\nexpected pose+gripper joints found: {sorted(found)}", flush=True)
    assert not missing, f"MISSING joints after import: {sorted(missing)}"

    # EE frame body must survive (imported WITHOUT --merge-joints)
    ee = [p for p in Usd.PrimRange.AllPrims(stage.GetPseudoRoot()) if p.GetName() == EE_BODY]
    assert ee, f"EE body '{EE_BODY}' not found — was it merged? re-import WITHOUT --merge-joints"
    print(f"EE body '{EE_BODY}': present at {ee[0].GetPath()}", flush=True)

    # jaw geometry: dump AABBs of the moving jaw + gripper bodies for the opening measure
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
    print("\n--- gripper geometry (for jaw_width_m) ---", flush=True)
    for prim in Usd.PrimRange.AllPrims(stage.GetPseudoRoot()):
        nm = prim.GetName().lower()
        if ("jaw" in nm or "gripper" in nm) and prim.IsA(UsdGeom.Xformable):
            try:
                bb = cache.ComputeWorldBound(prim).GetRange()
                mn, mx = bb.GetMin(), bb.GetMax()
                span = tuple(round(mx[i] - mn[i], 4) for i in range(3))
                print(f"  {prim.GetName():28s} aabb_span(m)={span}", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"  {prim.GetName():28s} (bbox n/a: {e})", flush=True)
    print(
        "\nNOTE: jaw opening = jaw-tip travel between open/closed gripper targets; "
        "confirm against the spawn smoke, then write RobotFacts.SO101.jaw_width_m.",
        flush=True,
    )
    print("VERIFY_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
