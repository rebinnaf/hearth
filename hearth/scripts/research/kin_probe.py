"""Pin down the tensor-view kinematics conventions before wiring IK.

Three things must be exact or the IK silently produces garbage:
  1. which DOF indices are the 7 arm joints vs the 2 fingers
  2. which link index is `panda_hand`, and the matching Jacobian row
     (fixed-base articulations drop the root from the Jacobian, so
      jacobian_index = link_index - 1)
  3. whether `get_link_transforms()` returns quaternions as wxyz or xyzw
     — Isaac Lab's DifferentialIKController expects wxyz

    python hearth/scripts/research/kin_probe.py --headless
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.headless = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import carb
import numpy as np
import omni.kit.app
import omni.usd

omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate(
    "omni.physx.fabric", False
)
carb.settings.get_settings().set("/physics/updateToUsd", True)

import omni.physx
from isaaclab_assets.robots.franka import FRANKA_PANDA_HIGH_PD_CFG
from omni.physx.scripts import physicsUtils
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from hearth.tasks.pour_cup.fluid import FluidCfg, configure_physics_scene

SCENE = "/World/physicsScene"


def main():
    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))
    cfg = FluidCfg(units_per_m=1.0)
    configure_physics_scene(stage, SCENE, cfg)
    physicsUtils.add_ground_plane(stage, "/World/ground", "Z", 5.0, Gf.Vec3f(0.0), Gf.Vec3f(0.5))

    xf = UsdGeom.Xform.Define(stage, "/World/Robot")
    xf.GetPrim().GetReferences().AddReference(FRANKA_PANDA_HIGH_PD_CFG.spawn.usd_path)

    dt = 1.0 / 240.0
    physx = omni.physx.get_physx_simulation_interface()
    physx.attach_stage(omni.usd.get_context().get_stage_id())
    for i in range(10):  # physics must RUN before views bind
        physx.simulate(dt, i * dt)
        physx.fetch_results()

    import omni.physics.tensors as pt

    sv = pt.create_simulation_view("torch")
    roots = [
        p.GetPath().pathString
        for p in Usd.PrimRange(stage.GetPrimAtPath("/World/Robot"))
        if p.HasAPI(UsdPhysics.ArticulationRootAPI)
    ]
    av = sv.create_articulation_view(roots[0])
    print(f"articulation: count={av.count} dofs={av.max_dofs}", flush=True)

    print("\n--- DOF paths ---", flush=True)
    for i, p in enumerate(av.dof_paths[0]):
        print(f"  [{i}] {p}", flush=True)
    print("\n--- LINK paths ---", flush=True)
    for i, p in enumerate(av.link_paths[0]):
        print(f"  [{i}] {p}", flush=True)

    xforms = av.get_link_transforms()
    jac = av.get_jacobians()
    print(f"\nlink_transforms {tuple(xforms.shape)}  jacobians {tuple(jac.shape)}", flush=True)

    hand_idx = [i for i, p in enumerate(av.link_paths[0]) if p.endswith("panda_hand")]
    hi = hand_idx[0] if hand_idx else len(av.link_paths[0]) - 1
    t = xforms[0, hi].cpu().numpy()
    print(f"\npanda_hand link index = {hi}", flush=True)
    print(f"  tensor transform raw = {np.round(t, 4).tolist()}", flush=True)

    # ground truth from USD to decide the quaternion convention
    hp = stage.GetPrimAtPath(av.link_paths[0][hi])
    m = UsdGeom.Xformable(hp).ComputeLocalToWorldTransform(0)
    usd_pos = np.array(m.ExtractTranslation())
    q = m.ExtractRotationQuat()
    usd_wxyz = np.array([q.GetReal(), *q.GetImaginary()])
    print(f"  USD pos              = {np.round(usd_pos, 4).tolist()}", flush=True)
    print(f"  USD quat (wxyz)      = {np.round(usd_wxyz, 4).tolist()}", flush=True)

    tail = t[3:7]
    d_wxyz = float(np.linalg.norm(np.abs(tail) - np.abs(usd_wxyz)))
    d_xyzw = float(np.linalg.norm(np.abs(np.roll(tail, 1)) - np.abs(usd_wxyz)))
    print(f"\n  |tail - wxyz| = {d_wxyz:.5f}   |roll(tail) - wxyz| = {d_xyzw:.5f}", flush=True)
    print(
        f"  => get_link_transforms quat order is {'WXYZ' if d_wxyz < d_xyzw else 'XYZW'}",
        flush=True,
    )
    print("KIN_PROBE_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
