"""Fluid sandbox — plan-1 Part B, milestone 1 (particles pour believably, no robot).

Standalone PhysX PBD fluid spike: build a fluid, drop it into a container,
render frames, report whether it behaves like a liquid (falls, pools, no NaN).
Default container is an open box basin (isolates fluid sim + rendering);
`--cup <registry.usd>` swaps in a real generated cup; `--tilt_deg` pours.

    python hearth/scripts/research/fluid_sandbox.py --headless --out ~/gen/fluid-sandbox --steps 200

Key spike findings (NOTES 2026-07-21): PhysX writes particle state to Fabric,
so the `omni.physx.fabric` extension must be DISABLED for USD reads/renders to
see live positions (per ParticleDemoBase). Offsets are unit-sensitive; the
PhysX particle solver is tuned around the demo's regime (particle contact
offset a few % of the container). Meters, Z-up.
"""

import argparse
import json
import math

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--out", type=str, default="/home/ubuntu/gen/fluid-sandbox")
parser.add_argument("--cup", type=str, default=None, help="registry cup USD; default = box basin")
parser.add_argument("--steps", type=int, default=200)
parser.add_argument("--capture_every", type=int, default=10)
parser.add_argument(
    "--grid",
    type=int,
    default=None,
    help="fluid grid dim per axis; default = derived from --fill_dim",
)
parser.add_argument(
    "--fill_dim",
    type=float,
    default=0.03,
    help="fluid blob edge length (m); grid auto-sized from spacing",
)
parser.add_argument("--max_particles", type=int, default=20000, help="clamp on the auto-sized grid")
parser.add_argument(
    "--fill_radius_frac",
    type=float,
    default=0.85,
    help="shrink the fill cylinder vs the cavity: registry cups have a convex bulge, "
    "so a straight-bore fill overlaps the wall and ejects particles on step 0",
)
parser.add_argument(
    "--contact_offset", type=float, default=0.008, help="particle contact offset (m)"
)
parser.add_argument(
    "--collider_contact",
    type=float,
    default=None,
    help="container collision margin (m); decoupled from particle size so fine fluid "
    "does not tunnel thin walls. Default max(contact_offset, 6mm)",
)
parser.add_argument(
    "--substeps",
    type=int,
    default=4,
    help="physics substeps per frame; per-step travel must stay under the contact offset",
)
parser.add_argument("--viscous", action="store_true", help="viscous liquid instead of water")
parser.add_argument(
    "--fluid_color",
    type=float,
    nargs=3,
    default=(0.32, 0.14, 0.05),
    help="liquid diffuse colour (coffee by default; white liquid is invisible in a white cup)",
)
parser.add_argument(
    "--isosurface", action="store_true", help="render a smoothed liquid surface, not spheres"
)
parser.add_argument("--tilt_deg", type=float, default=0.0, help="tip the container to pour")
parser.add_argument(
    "--pour", action="store_true", help="two cups: animate a tilt of source over target"
)
parser.add_argument(
    "--pour_deg", type=float, default=110.0, help="final tilt angle of the source cup"
)
parser.add_argument("--pour_start", type=int, default=60, help="step at which the tilt begins")
parser.add_argument("--pour_ramp", type=int, default=120, help="steps taken to reach --pour_deg")
parser.add_argument(
    "--cam_dist",
    type=float,
    default=None,
    help="camera horizontal distance (m); default auto from scene extent",
)
parser.add_argument(
    "--cam_elev",
    type=float,
    default=0.9,
    help="camera height as a multiple of cam_dist. Cups are opaque, so the camera "
    "must look DOWN into them or the liquid is never visible",
)
parser.add_argument(
    "--stepper",
    type=str,
    default="physx",
    choices=["physx", "simcontext"],
    help="physx = low-level omni.physx interface (the proven path). simcontext = "
    "isaacsim.core SimulationContext, which session 2 found did NOT wire "
    "particle<->collider collision. Re-testable now that offsets/substeps are right; "
    "if it works, the pour env can use the standard Isaac Lab pipeline.",
)
parser.add_argument(
    "--units_per_m",
    type=float,
    default=100.0,
    help="stage units per meter (100=cm, PhysX PBD's tuned regime; 1=meters)",
)
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

from pathlib import Path

import carb
import numpy as np
import omni.kit.app
import omni.usd
from PIL import Image

# 1) disable the omni.physx.fabric extension so PhysX writes particle state to
#    USD (renderer + numpy readback see live positions), per ParticleDemoBase
omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate(
    "omni.physx.fabric", False
)
# 2) belt-and-suspenders: force PhysX->USD write-back
_s = carb.settings.get_settings()
_s.set("/physics/updateToUsd", True)
_s.set("/physics/updateParticlesToUsd", True)

import omni.kit.commands
import omni.physx
import omni.replicator.core as rep
from omni.physx.scripts import particleUtils, physicsUtils
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade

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


def make_box_basin(
    stage, path, inner=0.05, height=0.08, wall=0.010, z0=0.0, contact=0.008, rest=0.002
):
    UsdGeom.Xform.Define(stage, path)
    h = inner / 2
    static_box(
        stage, f"{path}/floor", (0, 0, z0 + wall / 2), (h + wall, h + wall, wall / 2), contact, rest
    )
    for name, cx, cy, sx, sy in [
        ("front", 0, h + wall / 2, h + wall, wall / 2),
        ("back", 0, -h - wall / 2, h + wall, wall / 2),
        ("left", h + wall / 2, 0, wall / 2, h),
        ("right", -h - wall / 2, 0, wall / 2, h),
    ]:
        static_box(
            stage,
            f"{path}/{name}",
            (cx, cy, z0 + wall + height / 2),
            (sx, sy, height / 2),
            contact,
            rest,
        )


def fill_cylinder(center, z0, radius, spacing, n_side, n_up, max_n):
    """Particle grid clipped to a cylinder — cups are round, a cube of fluid
    starts half its particles inside the wall."""
    cx, cy = center
    r2 = radius * radius
    offs = [(i - (n_side - 1) / 2) * spacing for i in range(n_side)]
    pts = []
    for k in range(n_up):
        for dx in offs:
            for dy in offs:
                if dx * dx + dy * dy <= r2:
                    pts.append(Gf.Vec3f(cx + dx, cy + dy, z0 + k * spacing))
    if len(pts) > max_n:
        step = len(pts) / max_n
        pts = [pts[int(i * step)] for i in range(max_n)]
    return pts


def cup_params(cup_usd):
    """Authoring params written next to every registry cup (meters, base at z=0)."""
    p = Path(cup_usd).parent / "params.json"
    return json.loads(p.read_text()) if p.exists() else {}


def make_cup_container(
    stage, path, cup_usd, scale=1.0, contact=None, rest=None, translate=(0, 0, 0)
):
    """Reference a registry cup as a kinematic container.

    Registry cups (defaultPrim `/Cup`) already ship collision: 13 convex-hull
    `Collisions/piece_*` meshes carrying PhysicsCollisionAPI + MeshCollisionAPI.
    What they do NOT carry is a particle-scale contact/rest offset, and the
    fluid leaks through the ~3 mm wall without one — so that is what we author
    here (the CollisionAPI applies are idempotent no-ops on a healthy cup).

    The guard below matters: a cup USD that fails to load composes to an empty
    reference and yields a silently fluid-transparent container.
    """
    xform = UsdGeom.Xform.Define(stage, path)
    xform.GetPrim().GetReferences().AddReference(cup_usd)
    api = UsdGeom.XformCommonAPI(xform)
    api.SetTranslate(Gf.Vec3d(*translate))
    api.SetScale(Gf.Vec3f(scale, scale, scale))  # cup authored in meters
    rb = UsdPhysics.RigidBodyAPI.Apply(xform.GetPrim())
    rb.CreateKinematicEnabledAttr(True)

    # prefer the pre-decomposed hull pieces; fall back to letting PhysX
    # decompose the visual mesh if a cup lacks them
    coll_root = stage.GetPrimAtPath(f"{path}/Collisions")
    meshes = (
        [p for p in Usd.PrimRange(coll_root) if p.IsA(UsdGeom.Mesh)] if coll_root.IsValid() else []
    )
    approx = "convexHull"
    if not meshes:
        vis = stage.GetPrimAtPath(f"{path}/Visual")
        meshes = [p for p in Usd.PrimRange(vis) if p.IsA(UsdGeom.Mesh)] if vis.IsValid() else []
        approx = "convexDecomposition"
    for prim in meshes:
        UsdPhysics.CollisionAPI.Apply(prim)
        UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr().Set(approx)
        px = PhysxSchema.PhysxCollisionAPI.Apply(prim)
        px.CreateContactOffsetAttr(contact)
        px.CreateRestOffsetAttr(rest)
    print(f"  cup {path}: collision authored on {len(meshes)} prims ({approx})", flush=True)
    if not meshes:
        raise RuntimeError(f"no collidable meshes under {path} — cup would not contain fluid")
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
    spacing = 2.0 * fluid_rest
    # container collision margin is INDEPENDENT of particle size: run A showed fine
    # particles (3mm) tunnel a 1cm floor at 1/60s because a 2cm fall = 1.05cm travel
    # per step vs a 0.3cm offset. Keep the fluid fine, keep the walls' margin fat.
    col_contact = (
        args.collider_contact if args.collider_contact else max(args.contact_offset, 0.006)
    ) * U
    # ground via the proven helper (UsdPhysics.Plane collider, as the particle test uses)
    physicsUtils.add_ground_plane(
        stage, "/World/groundPlane", "Z", 5.0 * U, Gf.Vec3f(0.0), Gf.Vec3f(0.5)
    )

    source_xform = None  # the cup that gets tilted in --pour
    pour_rim = None  # (rim_start, rim_end, cup_height) for the pour arc
    if args.cup:
        cp = cup_params(args.cup)
        H = cp.get("height_m", 0.10) * U
        wall = cp.get("wall_thickness_m", 0.004) * U
        r_in = (
            min(cp.get("base_radius_m", 0.04), cp.get("top_radius_m", 0.04)) * U - wall - fluid_rest
        )
        # cavity the fluid may occupy: cylinder from the inner floor up
        cavity = dict(z0=wall + fluid_rest, radius=max(r_in, spacing), height=H - wall)
        if args.pour:
            # Target sits on the ground at the origin. The source starts beside it
            # (no interpenetration) and its RIM is what we choreograph: the rim
            # travels over the target while the body tilts up behind it — the arc a
            # hand or gripper actually makes. Rim tracking is done explicitly rather
            # than with XformCommonAPI.SetPivot, whose pivot lives in local
            # pre-scale space (meters) and silently throws a cm-scaled cup metres
            # out of the scene.
            base_r = cp.get("base_radius_m", 0.04) * U
            top_r = cp.get("top_radius_m", 0.04) * U
            rim_start = Gf.Vec3d(-(base_r + top_r + 0.01 * U), 0.0, H)
            rim_end = Gf.Vec3d(0.0, 0.0, H + 0.03 * U)
            make_cup_container(
                stage,
                "/World/target",
                args.cup,
                scale=U,
                contact=col_contact,
                rest=fluid_rest,
                translate=(0, 0, 0),
            )
            source_xform = make_cup_container(
                stage,
                "/World/container",
                args.cup,
                scale=U,
                contact=col_contact,
                rest=fluid_rest,
                translate=(rim_start[0], 0, 0),
            )
            pour_rim = (rim_start, rim_end, H)
            fill_center = (rim_start[0], 0.0)
            fill_z = cavity["z0"]
            target_cavity = dict(cavity, cx=0.0, cy=0.0)
            # both cups plus the raised source body
            cam_focus = (rim_start[0] * 0.5, 0.0, H * 0.9)
            cam_extent = abs(rim_start[0]) + 2 * base_r + H * 0.6
        else:
            make_cup_container(
                stage, "/World/container", args.cup, scale=U, contact=col_contact, rest=fluid_rest
            )
            fill_center = (0.0, 0.0)
            fill_z = cavity["z0"]
            target_cavity = dict(cavity, cx=0.0, cy=0.0)
            cam_focus = (0.0, 0.0, H * 0.8)  # look down over the rim, into the cavity
            cam_extent = H * 1.4
        fill_radius = cavity["radius"] * args.fill_radius_frac
        fill_height = min(args.fill_dim * U, cavity["height"] * 0.6)
    else:
        make_box_basin(
            stage,
            "/World/container",
            inner=0.05 * U,
            height=0.08 * U,
            wall=0.010 * U,
            contact=col_contact,
            rest=fluid_rest,
        )
        fill_center, fill_z = (0.0, 0.0), 0.03 * U  # inside the basin, not over the rim
        fill_radius = min(args.fill_dim * U, 0.045 * U) / 2
        fill_height = args.fill_dim * U
        cam_focus = (0.0, 0.0, 0.03 * U)
        cam_extent = 0.14 * U
        target_cavity = dict(cx=0.0, cy=0.0, z0=0.0, radius=0.03 * U, height=0.03 * U)
    if args.tilt_deg:
        UsdGeom.XformCommonAPI(stage.GetPrimAtPath("/World/container")).SetRotate(
            Gf.Vec3f(args.tilt_deg, 0, 0)
        )

    # particle system + PBD material
    psys_path = "/World/particleSystem"
    particleUtils.add_physx_particle_system(
        stage,
        psys_path,
        simulation_owner=SCENE,
        particle_contact_offset=contact,
        fluid_rest_offset=fluid_rest,
        max_velocity=5.0 * U,
        solver_position_iterations=16,
        global_self_collision_enabled=True,
        non_particle_collision_enabled=True,
    )
    # The isosurface renders with the material bound to the PARTICLE SYSTEM, and
    # that must be the SAME prim as the PBD material (per ParticlePostProcessingDemo).
    # Binding them separately leaves the liquid default-white — invisible in a
    # white cup, which is exactly how the first pour rendered.
    mat_path = "/World/Looks/Fluid"
    create_list = []
    omni.kit.commands.execute(
        "CreateAndBindMdlMaterialFromLibrary",
        mdl_name="OmniPBR.mdl",
        mtl_name="OmniPBR",
        mtl_created_list=create_list,
        bind_selected_prims=False,
        select_new_prim=False,
    )
    if create_list[0] != mat_path:
        omni.kit.commands.execute("MovePrims", paths_to_move={create_list[0]: mat_path})
    shader = UsdShade.Shader.Get(stage, mat_path + "/Shader")
    shader.CreateInput("diffuse_color_constant", Sdf.ValueTypeNames.Color3f).Set(
        Gf.Vec3f(*args.fluid_color)
    )
    shader.CreateInput("reflection_roughness_constant", Sdf.ValueTypeNames.Float).Set(0.15)

    particleUtils.add_pbd_particle_material(stage, mat_path)
    (particleUtils.AddPBDMaterialViscous if args.viscous else particleUtils.AddPBDMaterialWater)(
        stage.GetPrimAtPath(mat_path)
    )
    omni.kit.commands.execute(
        "BindMaterialCommand", prim_path=psys_path, material_path=mat_path, strength=None
    )

    if args.isosurface:
        # smoothed liquid surface instead of discrete spheres; anisotropy stretches
        # kernels along flow so a falling stream reads as a stream, not a bead chain
        # NB: these apply their API *to the particle system prim itself*
        particleUtils.add_physx_particle_smoothing(stage, psys_path, enabled=True, strength=0.8)
        particleUtils.add_physx_particle_anisotropy(
            stage, psys_path, enabled=True, scale=5.0, min=1.0, max=2.0
        )
        particleUtils.add_physx_particle_isosurface(
            stage,
            psys_path,
            enabled=True,
            grid_spacing=fluid_rest * 1.5,
            surface_distance=fluid_rest * 1.6,
            grid_filtering_passes="GSRS",
            grid_smoothing_radius=fluid_rest * 2.0,
            num_mesh_smoothing_passes=4,
            num_mesh_normal_smoothing_passes=4,
        )

    if args.grid:
        n_side, n_up = args.grid, args.grid
    else:
        n_side = max(2, int(2 * fill_radius / spacing))
        n_up = max(2, int(fill_height / spacing))
    positions = fill_cylinder(
        fill_center, fill_z, fill_radius, spacing, n_side, n_up, args.max_particles
    )
    velocities = [Gf.Vec3f(0.0)] * len(positions)
    widths = [fluid_rest * 2.0] * len(positions)
    particleUtils.add_physx_particleset_points(
        stage,
        "/World/fluid",
        positions,
        velocities,
        widths,
        psys_path,
        self_collision=True,
        fluid=True,
        particle_group=0,
        particle_mass=0.0,
        density=1000.0,
    )
    n_particles = len(positions)

    # Frame from the scene extent. A Replicator camera is ~41 deg FOV, so the old
    # fixed 17 cm standoff made a 12 cm cup subtend ~39 deg — the frame was pure
    # cup wall. Elevation matters as much as distance: these cups are opaque, so a
    # low side view can never show the liquid inside.
    d = (args.cam_dist * U) if args.cam_dist else cam_extent * 1.6
    cam = rep.create.camera(
        position=(d * 0.75, -d * 0.75, d * args.cam_elev), look_at=tuple(cam_focus)
    )
    print(
        f"  camera: dist={d:.1f} elev={d * args.cam_elev:.1f} focus={tuple(round(c, 1) for c in cam_focus)}",
        flush=True,
    )
    rp = rep.create.render_product(cam, (512, 512))
    rgb_annot = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb_annot.attach(rp)

    # Stepping. `physx` = the proven low-level path (the recipe the particle tests
    # use). `simcontext` re-tests isaacsim.core SimulationContext, which session 2
    # found did not wire particle<->collider collision — worth re-checking now that
    # offsets/substeps/collider margins are correct, because if it works the pour
    # env can use the standard Isaac Lab pipeline (event manager, recorder).
    dt = 1.0 / (60.0 * args.substeps)
    physx_sim = None
    sim_ctx = None
    if args.stepper == "physx":
        physx_sim = omni.physx.get_physx_simulation_interface()
        physx_sim.attach_stage(omni.usd.get_context().get_stage_id())
    else:
        from isaacsim.core.api import SimulationContext as CoreSimContext

        sim_ctx = CoreSimContext(physics_dt=dt, rendering_dt=dt, stage_units_in_meters=MPU)
        sim_ctx.reset()

    def step_physics(i, k):
        if physx_sim is not None:
            physx_sim.simulate(dt, (i * args.substeps + k) * dt)
            physx_sim.fetch_results()
        else:
            sim_ctx.step(render=False)

    fluid_points = UsdGeom.Points(stage.GetPrimAtPath("/World/fluid"))
    print(
        f"FLUID_SANDBOX: {n_particles} particles, contact={contact} fluid_rest={fluid_rest:.4f} "
        f"col_contact={col_contact} substeps={args.substeps} "
        f"fabric_disabled container={'cup' if args.cup else 'basin'}",
        flush=True,
    )

    src_api = UsdGeom.XformCommonAPI(source_xform) if source_xform is not None else None

    import time as _time

    _t0 = _time.time()
    for i in range(args.steps):
        if src_api is not None:
            # Drive the RIM along its arc and solve the body position from it.
            # Rotating the cup about its own origin by theta sends the rim to
            # R_y(theta)*(0,0,H), so translate = rim_target - that offset.
            frac = min(1.0, max(0.0, (i - args.pour_start) / max(1, args.pour_ramp)))
            rim_start, rim_end, cup_h = pour_rim
            theta = math.radians(args.pour_deg * frac)
            rim = rim_start + (rim_end - rim_start) * frac
            offs = Gf.Vec3d(cup_h * math.sin(theta), 0.0, cup_h * math.cos(theta))
            src_api.SetTranslate(rim - offs)
            src_api.SetRotate(Gf.Vec3f(0, args.pour_deg * frac, 0))
        for k in range(args.substeps):
            step_physics(i, k)
        if i % args.capture_every == 0:
            simulation_app.update()  # drive the render pipeline for the capture
            pts = np.array(fluid_points.GetPointsAttr().Get())
            zmin, zmax = float(pts[:, 2].min()), float(pts[:, 2].max())
            in_target = int(
                (
                    (
                        np.hypot(pts[:, 0] - target_cavity["cx"], pts[:, 1] - target_cavity["cy"])
                        < target_cavity["radius"]
                    )
                    & (pts[:, 2] > target_cavity["z0"] - fluid_rest)
                    & (pts[:, 2] < target_cavity["z0"] + target_cavity["height"])
                ).sum()
            )
            spilled = int((pts[:, 2] < fluid_rest * 2).sum())
            print(
                f"  step {i:3d}: z[{zmin:.3f},{zmax:.3f}] in_target={in_target}/{n_particles} "
                f"spilled={spilled} finite={np.isfinite(pts).all()}",
                flush=True,
            )
            rgba = rgb_annot.get_data()
            if rgba is not None and getattr(rgba, "size", 0):
                Image.fromarray(np.asarray(rgba)[:, :, :3].astype(np.uint8)).save(
                    out / f"frame_{i:04d}.png"
                )

    # machine-readable summary so sweeps can aggregate without scraping step lines
    pts = np.array(fluid_points.GetPointsAttr().Get())
    final_in = int(
        (
            (
                np.hypot(pts[:, 0] - target_cavity["cx"], pts[:, 1] - target_cavity["cy"])
                < target_cavity["radius"] + fluid_rest
            )
            & (pts[:, 2] > target_cavity["z0"] - fluid_rest)
            & (pts[:, 2] < target_cavity["z0"] + target_cavity["height"])
        ).sum()
    )
    final_spill = int((pts[:, 2] < fluid_rest * 2).sum())
    _elapsed = _time.time() - _t0
    print(
        "FLUID_RESULT "
        + json.dumps(
            {
                "sim_seconds": round(_elapsed, 2),
                "steps_per_s": round(args.steps / max(1e-6, _elapsed), 1),
                "cup": Path(args.cup).parent.name if args.cup else "basin",
                "pour": bool(args.pour),
                "viscous": bool(args.viscous),
                "pour_deg": args.pour_deg,
                "pour_ramp": args.pour_ramp,
                "contact_offset": args.contact_offset,
                "substeps": args.substeps,
                "n_particles": n_particles,
                "in_target": final_in,
                "spilled": final_spill,
                "transfer_frac": round(final_in / max(1, n_particles), 4),
                "spill_frac": round(final_spill / max(1, n_particles), 4),
            }
        ),
        flush=True,
    )
    print("FLUID_SANDBOX_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
