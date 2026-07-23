"""PhysX PBD fluid for the pour task (plan-1 Part B, step 2).

Every non-obvious constant here was paid for on the instance; the debug trail is
in NOTES 2026-07-21. The load-bearing findings:

* **Stepping.** Particle<->collider collision is only wired into the PhysX SDK
  when the stage is driven through `omni.physx.get_physx_simulation_interface()`
  (`attach_stage` + `simulate` + `fetch_results`). Under `isaacsim.core`'s
  SimulationContext particles simulate and self-cohere but fall through every
  collider. The pour env must therefore own its stepping.
* **Fabric.** `omni.physx.fabric` must be DISABLED or PhysX writes particle
  state to Fabric only and USD reads (renderer + numpy readback) see frozen
  initial positions. We need USD reads for the in-target particle counts.
* **Units.** cm (`metersPerUnit = 0.01`). The PBD solver is tuned around this
  regime; gravity/velocities/offsets all scale by U.
* **Particle size vs wall margin are independent knobs.** Fine particles look
  like liquid but tunnel thin walls: a 2 cm fall reaches ~63 cm/s, i.e. 1.05 cm
  of travel per 1/60 s step against a 0.3 cm contact offset. Keep the particle
  contact offset small for looks, keep the CONTAINER's collision margin fat,
  and substep so per-step travel stays under the offset.
"""

from dataclasses import dataclass

import omni.kit.commands
from omni.physx.scripts import particleUtils
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade


@dataclass
class FluidCfg:
    """Tunables for the poured liquid. Lengths in METERS; scaled by units_per_m."""

    units_per_m: float = 100.0  # stage units per meter (cm = the PBD tuned regime)

    # --- particle sizing ---
    particle_contact_offset: float = 0.003  # 3 mm: fine enough to read as liquid
    # container collision margin, deliberately decoupled from particle size so
    # fine fluid does not tunnel a ~3 mm cup wall
    collider_contact_offset: float = 0.006
    substeps: int = 4  # physics steps per frame; per-step travel < contact offset

    # --- volume ---
    fill_height: float = 0.03  # depth of liquid in the source cup
    max_particles: int = 20000  # GPU particle-contact buffer guard
    # registry cups have a convex bulge, so a straight-bore fill overlaps the
    # wall and PhysX ejects the overlapping particles on the very first step
    fill_radius_frac: float = 0.85

    # --- look / behaviour ---
    viscous: bool = True  # viscous reads better than water at low particle counts
    isosurface: bool = True  # smoothed surface instead of discrete spheres
    color: tuple[float, float, float] = (0.55, 0.27, 0.10)  # coffee

    # --- solver ---
    solver_position_iterations: int = 16
    max_velocity: float = 5.0  # m/s clamp

    @property
    def U(self) -> float:
        return self.units_per_m

    @property
    def contact(self) -> float:
        """Particle contact offset in stage units."""
        return self.particle_contact_offset * self.U

    @property
    def fluid_rest(self) -> float:
        """PhysX's tuned relationship between contact and rest offsets."""
        return 0.99 * 0.6 * self.contact

    @property
    def spacing(self) -> float:
        """Spawn spacing that yields a rest-density fluid."""
        return 2.0 * self.fluid_rest

    @property
    def collider_contact(self) -> float:
        return max(self.collider_contact_offset, self.particle_contact_offset) * self.U


# Named drinks rather than uniform RGB: a uniform draw produces liquids that
# read as paint (pure blue/green), and the point of the axis is variety that
# still looks like something you would pour into a cup. Recorded per episode as
# `fluid_color` / `fluid_color_name` so the axis is filterable like every other.
FLUID_COLORS: dict[str, tuple[float, float, float]] = {
    "coffee": (0.55, 0.27, 0.10),  # the previous fixed default
    "espresso": (0.20, 0.10, 0.05),
    "tea": (0.72, 0.42, 0.12),
    "orange_juice": (0.92, 0.47, 0.06),
    "cranberry": (0.55, 0.07, 0.13),
    "milk": (0.93, 0.91, 0.86),
    "limeade": (0.72, 0.84, 0.32),
    "water_tint": (0.52, 0.74, 0.86),
}


def sample_fluid_color(rng) -> tuple[str, tuple[float, float, float]]:
    """Pick a drink colour for one episode. Returns (name, rgb)."""
    names = sorted(FLUID_COLORS)
    name = names[int(rng.integers(len(names)))]
    return name, FLUID_COLORS[name]


def configure_physics_scene(stage, scene_path: str, cfg: FluidCfg) -> None:
    """GPU dynamics + TGS: the particle solver does not run without these."""
    scene = UsdPhysics.Scene.Define(stage, scene_path)
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0, 0, -1))
    scene.CreateGravityMagnitudeAttr().Set(9.81 * cfg.U)
    physx = PhysxSchema.PhysxSceneAPI.Apply(stage.GetPrimAtPath(scene_path))
    physx.CreateEnableGPUDynamicsAttr().Set(True)
    physx.CreateBroadphaseTypeAttr().Set("GPU")
    physx.CreateSolverTypeAttr("TGS")
    physx.CreateGpuMaxParticleContactsAttr().Set(2**20)
    physx.CreateEnableExternalForcesEveryIterationAttr().Set(True)


def add_fluid_system(
    stage, path: str, scene_path: str, cfg: FluidCfg, material_path: str = "/World/Looks/Fluid"
) -> str:
    """Particle system + PBD material (+ optional isosurface rendering).

    The isosurface renders with the material bound to the PARTICLE SYSTEM, and
    that material must be the SAME prim carrying the PBD material (per
    ParticlePostProcessingDemo). Authoring them as separate prims leaves the
    liquid default-white — invisible inside a light-coloured cup.
    """
    particleUtils.add_physx_particle_system(
        stage,
        path,
        simulation_owner=scene_path,
        particle_contact_offset=cfg.contact,
        fluid_rest_offset=cfg.fluid_rest,
        max_velocity=cfg.max_velocity * cfg.U,
        solver_position_iterations=cfg.solver_position_iterations,
        global_self_collision_enabled=True,
        non_particle_collision_enabled=True,
    )

    created = []
    omni.kit.commands.execute(
        "CreateAndBindMdlMaterialFromLibrary",
        mdl_name="OmniPBR.mdl",
        mtl_name="OmniPBR",
        mtl_created_list=created,
        bind_selected_prims=False,
        select_new_prim=False,
    )
    if created[0] != material_path:
        omni.kit.commands.execute("MovePrims", paths_to_move={created[0]: material_path})
    shader = UsdShade.Shader.Get(stage, material_path + "/Shader")
    shader.CreateInput("diffuse_color_constant", Sdf.ValueTypeNames.Color3f).Set(
        Gf.Vec3f(*cfg.color)
    )
    shader.CreateInput("reflection_roughness_constant", Sdf.ValueTypeNames.Float).Set(0.15)

    particleUtils.add_pbd_particle_material(stage, material_path)
    setter = (
        particleUtils.AddPBDMaterialViscous if cfg.viscous else particleUtils.AddPBDMaterialWater
    )
    setter(stage.GetPrimAtPath(material_path))
    omni.kit.commands.execute(
        "BindMaterialCommand", prim_path=path, material_path=material_path, strength=None
    )
    mat_path = material_path

    if cfg.isosurface:
        # NB: these apply their API to the particle system prim itself.
        # min=1.0 is the demo's value and avoids gaps in the surface.
        particleUtils.add_physx_particle_smoothing(stage, path, enabled=True, strength=0.8)
        particleUtils.add_physx_particle_anisotropy(
            stage, path, enabled=True, scale=5.0, min=1.0, max=2.0
        )
        particleUtils.add_physx_particle_isosurface(
            stage,
            path,
            enabled=True,
            grid_spacing=cfg.fluid_rest * 1.5,
            surface_distance=cfg.fluid_rest * 1.6,
            grid_filtering_passes="GSRS",
            grid_smoothing_radius=cfg.fluid_rest * 2.0,
            num_mesh_smoothing_passes=4,
            num_mesh_normal_smoothing_passes=4,
        )
    return mat_path


def prepare_container(stage, path: str, cfg: FluidCfg) -> int:
    """Give an already-referenced cup particle-scale collision offsets.

    Registry cups ship 13 convex-hull `Collisions/piece_*` meshes with
    PhysicsCollisionAPI already applied — what they lack is a contact/rest
    offset sized for particles. Returns the collider count so callers can fail
    loudly: a cup USD that did not load composes to an empty reference and
    yields a silently fluid-transparent container.
    """
    coll_root = stage.GetPrimAtPath(f"{path}/Collisions")
    meshes = (
        [p for p in Usd.PrimRange(coll_root) if p.IsA(UsdGeom.Mesh)] if coll_root.IsValid() else []
    )
    approx = "convexHull"
    if not meshes:  # cup without baked pieces: let PhysX decompose the visual mesh
        vis = stage.GetPrimAtPath(f"{path}/Visual")
        meshes = [p for p in Usd.PrimRange(vis) if p.IsA(UsdGeom.Mesh)] if vis.IsValid() else []
        approx = "convexDecomposition"
    for prim in meshes:
        UsdPhysics.CollisionAPI.Apply(prim)
        UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr().Set(approx)
        px = PhysxSchema.PhysxCollisionAPI.Apply(prim)
        px.CreateContactOffsetAttr(cfg.collider_contact)
        px.CreateRestOffsetAttr(cfg.fluid_rest)
    return len(meshes)


def cavity_of(cup_params: dict, cfg: FluidCfg) -> dict:
    """Interior cylinder of a registry cup, in stage units (base at z=0).

    Keys: cx, cy, z0 (inner floor), radius, height.
    """
    U = cfg.U
    height = cup_params.get("height_m", 0.10) * U
    wall = cup_params.get("wall_thickness_m", 0.004) * U
    r_min = min(cup_params.get("base_radius_m", 0.04), cup_params.get("top_radius_m", 0.04)) * U
    return dict(
        cx=0.0,
        cy=0.0,
        z0=wall + cfg.fluid_rest,
        radius=max(r_min - wall - cfg.fluid_rest, cfg.spacing),
        height=height - wall,
    )


def fill_container(cavity: dict, cfg: FluidCfg, origin=(0.0, 0.0, 0.0), fill_height=None):
    """Particle positions filling a cup cavity, clipped to its cylinder.

    A cube of fluid would start half its particles inside the wall, so the grid
    is clipped to the cavity radius.
    """
    spacing = cfg.spacing
    radius = cavity["radius"] * cfg.fill_radius_frac
    height = min(
        fill_height if fill_height is not None else cfg.fill_height * cfg.U, cavity["height"] * 0.6
    )
    n_side = max(2, int(2 * radius / spacing))
    n_up = max(2, int(height / spacing))
    offs = [(i - (n_side - 1) / 2) * spacing for i in range(n_side)]
    r2 = radius * radius
    pts = []
    for k in range(n_up):
        for dx in offs:
            for dy in offs:
                if dx * dx + dy * dy <= r2:
                    pts.append(
                        Gf.Vec3f(
                            origin[0] + cavity["cx"] + dx,
                            origin[1] + cavity["cy"] + dy,
                            origin[2] + cavity["z0"] + k * spacing,
                        )
                    )
    if len(pts) > cfg.max_particles:
        step = len(pts) / cfg.max_particles
        pts = [pts[int(i * step)] for i in range(cfg.max_particles)]
    return pts


def spawn_particles(stage, path: str, positions, system_path: str, cfg: FluidCfg) -> int:
    particleUtils.add_physx_particleset_points(
        stage,
        path,
        positions,
        [Gf.Vec3f(0.0)] * len(positions),
        [cfg.fluid_rest * 2.0] * len(positions),
        system_path,
        self_collision=True,
        fluid=True,
        particle_group=0,
        particle_mass=0.0,
        density=1000.0,
    )
    return len(positions)


def particles_in_bounds(points, cavity: dict, origin=(0.0, 0.0, 0.0), slack: float = 0.0) -> int:
    """Count particles inside a cavity cylinder — the raw signal behind pour success."""
    import numpy as np

    pts = np.asarray(points)
    if pts.size == 0:
        return 0
    dx = pts[:, 0] - (origin[0] + cavity["cx"])
    dy = pts[:, 1] - (origin[1] + cavity["cy"])
    z = pts[:, 2] - origin[2]
    return int(
        (
            (np.hypot(dx, dy) < cavity["radius"] + slack)
            & (z > cavity["z0"] - slack)
            & (z < cavity["z0"] + cavity["height"])
        ).sum()
    )


def classify_particles(
    points,
    *,
    source_cavity,
    source_origin,
    target_cavity,
    target_origin,
    table_z,
    cfg,
    table_xy=None,
):
    """Mass balance over every particle: in_source / in_target / on_table / elsewhere.

    The original accounting counted only two things — particles inside the target
    cavity, and particles below a hard z cut near the table — so the two did not
    sum to N. Reel episodes showed 0.6-10% of the liquid in NEITHER bucket, and
    `spill_frac` read 0.0% on every episode despite visible droplets on the table,
    because anything resting slightly high (on a tablecloth, on the cup's outer
    wall, piled on other particles, on a prop) fell through both tests. That made
    the "poured but made a mess" failure mode undetectable.

    Every particle lands in exactly one bucket here, and the four are asserted to
    sum to N, so an unaccounted fraction becomes visible instead of silent.
    """
    import numpy as np

    p = np.asarray(points, dtype=np.float64)
    n = len(p)
    if n == 0:
        return {"n": 0, "in_source": 0, "in_target": 0, "on_table": 0, "elsewhere": 0}

    def _in_cavity(cav, origin, radius_scale=1.0):
        d = np.hypot(p[:, 0] - (origin[0] + cav["cx"]), p[:, 1] - (origin[1] + cav["cy"]))
        z = p[:, 2] - origin[2]
        return (
            (d < cav["radius"] * radius_scale + cfg.fluid_rest)
            & (z > cav["z0"] - cfg.fluid_rest)
            & (z < cav["z0"] + cav["height"])
        )

    in_tgt = _in_cavity(target_cavity, target_origin)
    in_src = _in_cavity(source_cavity, source_origin) & ~in_tgt

    # `cavity["radius"]` is deliberately CONSERVATIVE — it is min(base, top)
    # radius minus the wall, so on a cup with a convex bulge the widest part of
    # the interior lies OUTSIDE it. Liquid resting against the cup wall therefore
    # failed the cavity test, and because it also sits within a particle diameter
    # or two of the tabletop it was then swept into `on_table` and reported as
    # spill. That is a misclassification, not a mess: it never left the cup.
    # `_WALL_SLACK` widens the test purely for the purpose of deciding whether a
    # particle is still INSIDE a cup, without widening the transfer count.
    _WALL_SLACK = 1.45
    near_src = _in_cavity(source_cavity, source_origin, _WALL_SLACK)
    near_tgt = _in_cavity(target_cavity, target_origin, _WALL_SLACK)

    # On the table: resting within a few particle diameters of the top surface,
    # inside the table footprint, and not already inside a cup. Proximity, not a
    # hard cut — that is what the old spill test got wrong.
    slab = 6.0 * cfg.fluid_rest
    on_tbl = (
        (p[:, 2] > table_z - slab)
        & (p[:, 2] < table_z + slab)
        & ~in_tgt
        & ~in_src
        & ~near_src
        & ~near_tgt
    )
    if table_xy is not None:
        (x0, x1), (y0, y1) = table_xy
        on_tbl &= (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)

    elsewhere = ~(in_tgt | in_src | on_tbl)
    out = {
        "n": n,
        "in_source": int(in_src.sum()),
        "in_target": int(in_tgt.sum()),
        "on_table": int(on_tbl.sum()),
        "elsewhere": int(elsewhere.sum()),
        # how many of the leftovers are hugging a cup wall rather than loose:
        # if this is large, the cavity radius is what needs fixing, not the robot
        "wall_hugging": int(((near_src | near_tgt) & ~in_src & ~in_tgt).sum()),
    }
    assert sum(out[k] for k in ("in_source", "in_target", "on_table", "elsewhere")) == n, out
    out.update(
        {
            k + "_frac": round(out[k] / n, 4)
            for k in ("in_source", "in_target", "on_table", "elsewhere")
        }
    )
    return out
