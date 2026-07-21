"""Fluid sandbox — plan-1 Part B, milestone 1 (particles pour believably, no robot).

Standalone feasibility spike: build a PhysX PBD fluid, drop it into a container,
render frames, and report whether it behaves like a liquid (falls, pools, no NaN).
Default container is a simple open box basin (isolates fluid sim + rendering);
`--cup <registry.usd>` swaps in a real generated cup to test pooling in our
convex-decomposition cavities. `--tilt_deg` tips the container to test pouring.

    python hearth/scripts/fluid_sandbox.py --headless --out ~/gen/fluid-sandbox --steps 250
    python hearth/scripts/fluid_sandbox.py --headless --cup /lambda/nfs/hearth/assets/cups/cup_0000/cup.usd

Meters, Z-up. PBD offsets are unit-sensitive; everything here is in meters.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--out", type=str, default="/home/ubuntu/gen/fluid-sandbox")
parser.add_argument("--cup", type=str, default=None, help="registry cup USD; default = box basin")
parser.add_argument("--steps", type=int, default=250)
parser.add_argument("--capture_every", type=int, default=10)
parser.add_argument("--grid", type=int, default=10, help="fluid grid dim per axis (grid^3 particles)")
parser.add_argument("--contact_offset", type=float, default=0.006, help="particle contact offset (m)")
parser.add_argument("--viscous", action="store_true", help="viscous liquid instead of water")
parser.add_argument("--tilt_deg", type=float, default=0.0, help="tip the container to pour")
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import math
from pathlib import Path

import numpy as np
from PIL import Image

import carb
import omni.usd

# PhysX simulates particles on the GPU into Fabric; force write-back to USD so
# both the (USD-based) renderer and our numpy readback see live positions
_s = carb.settings.get_settings()
_s.set("/physics/updateToUsd", True)
_s.set("/physics/updateParticlesToUsd", True)
from omni.physx.scripts import particleUtils, physicsUtils
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdLux, UsdPhysics

import omni.replicator.core as rep
import isaaclab.sim as sim_utils

PHYSICS_SCENE = "/physicsScene"  # isaaclab's SimulationContext owns the scene here


def box_wall(stage, path, center, half, contact=0.006, rest=0.003):
    cube = UsdGeom.Cube.Define(stage, path)
    cube.CreateSizeAttr(2.0)
    UsdGeom.XformCommonAPI(cube).SetTranslate(Gf.Vec3d(*center))
    UsdGeom.XformCommonAPI(cube).SetScale(Gf.Vec3f(*half))
    UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
    # PBD particles collide with rigid bodies, not pure static colliders —
    # make each wall a kinematic (fixed) rigid body
    rb = UsdPhysics.RigidBodyAPI.Apply(cube.GetPrim())
    rb.CreateKinematicEnabledAttr(True)
    px = PhysxSchema.PhysxCollisionAPI.Apply(cube.GetPrim())
    px.CreateContactOffsetAttr(contact)
    px.CreateRestOffsetAttr(rest)
    return cube


def make_box_basin(stage, path, inner=0.05, height=0.08, wall=0.010, z0=0.0):
    """Open-top square basin centered at xy origin, floor at z0."""
    UsdGeom.Xform.Define(stage, path)
    h = inner / 2
    box_wall(stage, f"{path}/floor", (0, 0, z0 + wall / 2), (h + wall, h + wall, wall / 2))
    for name, cx, cy, sx, sy in [
        ("front", 0, h + wall / 2, h + wall, wall / 2),
        ("back", 0, -h - wall / 2, h + wall, wall / 2),
        ("left", h + wall / 2, 0, wall / 2, h),
        ("right", -h - wall / 2, 0, wall / 2, h),
    ]:
        box_wall(stage, f"{path}/{name}", (cx, cy, z0 + wall + height / 2), (sx, sy, height / 2))


def make_cup_container(stage, path, cup_usd, z0=0.0):
    """Reference a registry cup as a fixed (kinematic) fluid container."""
    xform = UsdGeom.Xform.Define(stage, path)
    xform.GetPrim().GetReferences().AddReference(cup_usd)
    UsdGeom.XformCommonAPI(xform).SetTranslate(Gf.Vec3d(0, 0, z0))
    rb = UsdPhysics.RigidBodyAPI.Apply(xform.GetPrim())
    rb.CreateKinematicEnabledAttr(True)  # fixed in place, still collides with fluid
    return xform


def main():
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # isaaclab owns the physics scene + GPU-dynamics setup (proven pattern,
    # gauntlet_sim.py); just raise the particle-contact buffer
    sim_cfg = sim_utils.SimulationCfg(dt=1.0 / 60.0, device="cuda")
    sim_cfg.physx.gpu_max_particle_contacts = 2**20
    sim_cfg.physx.enable_ccd = True
    sim = sim_utils.SimulationContext(sim_cfg)
    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))

    # lighting so the render isn't a flat gray
    UsdLux.DomeLight.Define(stage, "/World/dome").CreateIntensityAttr(1500.0)
    key = UsdLux.DistantLight.Define(stage, "/World/key")
    key.CreateIntensityAttr(3000.0)
    UsdGeom.XformCommonAPI(key).SetRotate(Gf.Vec3f(-45, 15, 0))
    # thin ground floor (a giant cube dwarfs the 5 cm scene)
    box_wall(stage, "/World/ground", (0, 0, -0.02), (0.5, 0.5, 0.02))

    # container
    if args.cup:
        make_cup_container(stage, "/World/container", args.cup)
        fill_z, fill_span = 0.05, 0.04
    else:
        make_box_basin(stage, "/World/container")
        fill_z, fill_span = 0.02, 0.045  # start just above the basin floor (low-drop diagnostic)
    if args.tilt_deg:
        UsdGeom.XformCommonAPI(stage.GetPrimAtPath("/World/container")).SetRotate(
            Gf.Vec3f(args.tilt_deg, 0, 0)
        )

    # particle system + PBD material (offsets in meters)
    psys_path = "/World/particleSystem"
    contact = args.contact_offset
    fluid_rest = 0.99 * 0.6 * contact
    psys = particleUtils.add_physx_particle_system(
        stage, psys_path, simulation_owner=PHYSICS_SCENE,
        particle_contact_offset=contact, rest_offset=0.99 * contact,
        solid_rest_offset=0.99 * 0.6 * contact, fluid_rest_offset=fluid_rest,
        max_velocity=1.0, solver_position_iterations=16, enable_ccd=True,
        non_particle_collision_enabled=True,
    )
    mat_path = "/World/pbdMaterial"
    particleUtils.add_pbd_particle_material(stage, mat_path)
    (particleUtils.AddPBDMaterialViscous if args.viscous else particleUtils.AddPBDMaterialWater)(
        stage.GetPrimAtPath(mat_path)
    )
    physicsUtils.add_physics_material_to_prim(stage, stage.GetPrimAtPath(psys_path), mat_path)

    # fluid particle grid dropped above the container
    spacing = 2.0 * fluid_rest
    n = args.grid
    lower = Gf.Vec3f(-spacing * n / 2, -spacing * n / 2, fill_z)
    positions, velocities = particleUtils.create_particles_grid(lower, spacing, n, n, n)
    widths = [fluid_rest * 2.0] * len(positions)
    particleUtils.add_physx_particleset_points(
        stage, "/World/fluid", positions, velocities, widths, psys_path,
        self_collision=True, fluid=True, particle_group=0, particle_mass=0.0,
        density=1000.0,  # water kg/m^3
    )
    n_particles = len(positions)

    # camera framed tight on the ~5 cm container
    cam = rep.create.camera(position=(0.11, -0.11, 0.07), look_at=(0, 0, 0.03))
    render_product = rep.create.render_product(cam, (512, 512))
    rgb_annot = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb_annot.attach(render_product)

    sim.reset()
    fluid_points = UsdGeom.Points(stage.GetPrimAtPath("/World/fluid"))
    print(f"FLUID_SANDBOX: {n_particles} particles, contact={contact} fluid_rest={fluid_rest:.4f} "
          f"container={'cup:' + Path(args.cup).parent.name if args.cup else 'box basin'}", flush=True)

    for i in range(args.steps):
        sim.step(render=(i % args.capture_every == 0))
        if i % args.capture_every == 0:
            pts = np.array(fluid_points.GetPointsAttr().Get())
            finite = np.isfinite(pts).all()
            zmin, zmax = float(pts[:, 2].min()), float(pts[:, 2].max())
            inside = int(((np.abs(pts[:, 0]) < 0.03) & (np.abs(pts[:, 1]) < 0.03) &
                          (pts[:, 2] < fill_z)).sum())
            print(f"  step {i:3d}: z[{zmin:.3f},{zmax:.3f}] pooled~{inside}/{n_particles} finite={finite}", flush=True)
            rgba = rgb_annot.get_data()
            if rgba is not None and getattr(rgba, "size", 0):
                Image.fromarray(np.asarray(rgba)[:, :, :3].astype(np.uint8)).save(out / f"frame_{i:04d}.png")

    print("FLUID_SANDBOX_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
