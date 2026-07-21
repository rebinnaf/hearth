"""Fluid sandbox — plan-1 Part B, milestone 1 (particles pour believably, no robot).

Standalone PhysX PBD fluid spike: build a fluid, drop it into a container,
render frames, report whether it behaves like a liquid (falls, pools, no NaN).
Default container is an open box basin (isolates fluid sim + rendering);
`--cup <registry.usd>` swaps in a real generated cup; `--tilt_deg` pours.

    python hearth/scripts/fluid_sandbox.py --headless --out ~/gen/fluid-sandbox --steps 200

Key spike findings (NOTES 2026-07-21): PhysX writes particle state to Fabric,
so the `omni.physx.fabric` extension must be DISABLED for USD reads/renders to
see live positions (per ParticleDemoBase). Offsets are unit-sensitive; the
PhysX particle solver is tuned around the demo's regime (particle contact
offset a few % of the container). Meters, Z-up.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--out", type=str, default="/home/ubuntu/gen/fluid-sandbox")
parser.add_argument("--cup", type=str, default=None, help="registry cup USD; default = box basin")
parser.add_argument("--steps", type=int, default=200)
parser.add_argument("--capture_every", type=int, default=10)
parser.add_argument("--grid", type=int, default=10, help="fluid grid dim per axis (grid^3 particles)")
parser.add_argument("--contact_offset", type=float, default=0.008, help="particle contact offset (m)")
parser.add_argument("--viscous", action="store_true", help="viscous liquid instead of water")
parser.add_argument("--tilt_deg", type=float, default=0.0, help="tip the container to pour")
parser.add_argument("--units_per_m", type=float, default=100.0,
                    help="stage units per meter (100=cm, PhysX PBD's tuned regime; 1=meters)")
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

from pathlib import Path

import numpy as np
from PIL import Image

import carb
import omni.kit.app
import omni.usd

# 1) disable the omni.physx.fabric extension so PhysX writes particle state to
#    USD (renderer + numpy readback see live positions), per ParticleDemoBase
omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate("omni.physx.fabric", False)
# 2) belt-and-suspenders: force PhysX->USD write-back
_s = carb.settings.get_settings()
_s.set("/physics/updateToUsd", True)
_s.set("/physics/updateParticlesToUsd", True)

from omni.physx.scripts import particleUtils, physicsUtils
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdLux, UsdPhysics

import omni.replicator.core as rep
import omni.physx

SCENE = "/World/physicsScene"
U = args.units_per_m  # stage units per meter; work in cm (U=100) to match PhysX's tuned regime
MPU = 1.0 / U  # metersPerUnit


def make_physics_scene(stage):
    scene = UsdPhysics.Scene.Define(stage, SCENE)
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0, 0, -1))
    scene.CreateGravityMagnitudeAttr().Set(9.81 * U)  # gravity in stage units/s^2
    physx = PhysxSchema.PhysxSceneAPI.Apply(stage.GetPrimAtPath(SCENE))
    physx.CreateEnableGPUDynamicsAttr().Set(True)
    physx.CreateBroadphaseTypeAttr().Set("GPU")
    physx.CreateSolverTypeAttr("TGS")  # the particle test sets this explicitly
    physx.CreateGpuMaxParticleContactsAttr().Set(2**20)
    physx.CreateEnableExternalForcesEveryIterationAttr().Set(True)


def static_box(stage, path, center, half, contact, rest):
    """Plain static collider box (demo uses UsdPhysics.CollisionAPI on Cubes)."""
    cube = UsdGeom.Cube.Define(stage, path)
    cube.CreateSizeAttr(2.0)
    UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(*center))
    UsdGeom.XformCommonAPI(cube).SetScale(Gf.Vec3f(*half))
    UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
    px = PhysxSchema.PhysxCollisionAPI.Apply(cube.GetPrim())
    px.CreateContactOffsetAttr(contact)
    px.CreateRestOffsetAttr(rest)
    return cube


def make_box_basin(stage, path, inner=0.05, height=0.08, wall=0.010, z0=0.0, contact=0.008, rest=0.002):
    UsdGeom.Xform.Define(stage, path)
    h = inner / 2
    static_box(stage, f"{path}/floor", (0, 0, z0 + wall / 2), (h + wall, h + wall, wall / 2), contact, rest)
    for name, cx, cy, sx, sy in [
        ("front", 0, h + wall / 2, h + wall, wall / 2),
        ("back", 0, -h - wall / 2, h + wall, wall / 2),
        ("left", h + wall / 2, 0, wall / 2, h),
        ("right", -h - wall / 2, 0, wall / 2, h),
    ]:
        static_box(stage, f"{path}/{name}", (cx, cy, z0 + wall + height / 2), (sx, sy, height / 2), contact, rest)


def make_cup_container(stage, path, cup_usd, scale=1.0):
    xform = UsdGeom.Xform.Define(stage, path)
    xform.GetPrim().GetReferences().AddReference(cup_usd)
    UsdGeom.XformCommonAPI(xform).SetScale(Gf.Vec3f(scale, scale, scale))  # cup authored in meters
    rb = UsdPhysics.RigidBodyAPI.Apply(xform.GetPrim())
    rb.CreateKinematicEnabledAttr(True)
    return xform


def main():
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, MPU)
    UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))

    make_physics_scene(stage)
    UsdLux.DomeLight.Define(stage, "/World/dome").CreateIntensityAttr(1200.0)
    key = UsdLux.DistantLight.Define(stage, "/World/key")
    key.CreateIntensityAttr(2500.0)
    UsdGeom.XformCommonAPI(key).SetRotate(Gf.Vec3f(-45, 15, 0))

    contact = args.contact_offset * U
    fluid_rest = 0.99 * 0.6 * contact
    # ground via the proven helper (UsdPhysics.Plane collider, as the particle test uses)
    physicsUtils.add_ground_plane(stage, "/World/groundPlane", "Z", 5.0 * U, Gf.Vec3f(0.0), Gf.Vec3f(0.5))
    if args.cup:
        make_cup_container(stage, "/World/container", args.cup, scale=U)
        fill_z = 0.05 * U
    else:
        make_box_basin(stage, "/World/container", inner=0.05 * U, height=0.08 * U, wall=0.010 * U,
                       contact=contact, rest=fluid_rest)
        fill_z = 0.03 * U  # start inside the basin so fluid settles in, not over the rim
    if args.tilt_deg:
        UsdGeom.XformCommonAPI(stage.GetPrimAtPath("/World/container")).SetRotate(Gf.Vec3f(args.tilt_deg, 0, 0))

    # particle system + PBD material
    psys_path = "/World/particleSystem"
    particleUtils.add_physx_particle_system(
        stage, psys_path, simulation_owner=SCENE,
        particle_contact_offset=contact, fluid_rest_offset=fluid_rest,
        max_velocity=5.0 * U, solver_position_iterations=16,
        global_self_collision_enabled=True, non_particle_collision_enabled=True,
    )
    mat_path = "/World/pbdMaterial"
    particleUtils.add_pbd_particle_material(stage, mat_path)
    (particleUtils.AddPBDMaterialViscous if args.viscous else particleUtils.AddPBDMaterialWater)(
        stage.GetPrimAtPath(mat_path))
    physicsUtils.add_physics_material_to_prim(stage, stage.GetPrimAtPath(psys_path), mat_path)

    spacing = 2.0 * fluid_rest
    n = args.grid
    lower = Gf.Vec3f(-spacing * n / 2, -spacing * n / 2, fill_z)
    positions, velocities = particleUtils.create_particles_grid(lower, spacing, n, n, n)
    widths = [fluid_rest * 2.0] * len(positions)
    particleUtils.add_physx_particleset_points(
        stage, "/World/fluid", positions, velocities, widths, psys_path,
        self_collision=True, fluid=True, particle_group=0, particle_mass=0.0, density=1000.0)
    n_particles = len(positions)

    cam = rep.create.camera(position=(0.12 * U, -0.12 * U, 0.09 * U), look_at=(0, 0, 0.03 * U))
    rp = rep.create.render_product(cam, (512, 512))
    rgb_annot = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb_annot.attach(rp)

    # step physics via the low-level interface with the stage attached to
    # PhysX (the recipe the particle tests use — isaacsim.core SimulationContext
    # did NOT wire particle<->collider collision into the SDK; NOTES 2026-07-21)
    physx_sim = omni.physx.get_physx_simulation_interface()
    physx_sim.attach_stage(omni.usd.get_context().get_stage_id())
    fluid_points = UsdGeom.Points(stage.GetPrimAtPath("/World/fluid"))
    dt = 1.0 / 60.0
    print(f"FLUID_SANDBOX: {n_particles} particles, contact={contact} fluid_rest={fluid_rest:.4f} "
          f"fabric_disabled container={'cup' if args.cup else 'basin'}", flush=True)

    for i in range(args.steps):
        physx_sim.simulate(dt, i * dt)
        physx_sim.fetch_results()
        if i % args.capture_every == 0:
            simulation_app.update()  # drive the render pipeline for the capture
            pts = np.array(fluid_points.GetPointsAttr().Get())
            zmin, zmax = float(pts[:, 2].min()), float(pts[:, 2].max())
            pooled = int(((np.abs(pts[:, 0]) < 0.03 * U) & (np.abs(pts[:, 1]) < 0.03 * U) &
                          (pts[:, 2] > 0.0) & (pts[:, 2] < fill_z)).sum())
            print(f"  step {i:3d}: z[{zmin:.3f},{zmax:.3f}] pooled~{pooled}/{n_particles} "
                  f"finite={np.isfinite(pts).all()}", flush=True)
            rgba = rgb_annot.get_data()
            if rgba is not None and getattr(rgba, "size", 0):
                Image.fromarray(np.asarray(rgba)[:, :, :3].astype(np.uint8)).save(out / f"frame_{i:04d}.png")

    print("FLUID_SANDBOX_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
