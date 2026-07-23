"""Can an Isaac Lab robot and a PhysX PBD fluid run in ONE scene? (plan-1 Part B, M2 crux)

The conflict, established in NOTES 2026-07-21:
  * fluid particles only simulate when the stage is stepped through the
    low-level `omni.physx` simulation interface;
  * `SimulationContext.step()` leaves particles completely frozen;
  * but Isaac Lab's `Articulation` initialises its physics views *through*
    SimulationContext, and that is how the Franka is normally driven.

So this probe tests the hybrid: build the scene, let SimulationContext.reset()
initialise the articulation views, then drive the stepping ourselves with
`simulate()` + `fetch_results()`, and check BOTH of:

  1. the robot moves    (joint positions track a commanded target)
  2. the fluid moves    (particle z changes, i.e. not frozen)

If both hold, the pour env can use Isaac Lab assets/managers with custom
stepping. If only one holds, M2 needs a different architecture.

    python hearth/scripts/research/robot_fluid_probe.py --headless
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--steps", type=int, default=120)
parser.add_argument("--substeps", type=int, default=4)
parser.add_argument(
    "--mode",
    type=str,
    default="hybrid",
    choices=[
        "hybrid",
        "simcontext",
        "fabric",
        "native",
        "fluidonly",
        "hybrid2",
        "hybrid3",
        "og",
        "usddrive",
        "tensors",
    ],
    help="hybrid = SimulationContext views + low-level stepping; "
    "simcontext = plain sim.step() with fabric off (robot yes, fluid frozen); "
    "fabric = plain sim.step() with fabric ON, particles read back through "
    "Fabric instead of USD — tests whether 'frozen' was only ever a READ "
    "problem, which would let the pour env use the stock Isaac Lab pipeline; "
    "native = configure Isaac Lab ITSELF for particles (use_fabric=False + "
    "PhysxCfg.gpu_max_particle_contacts) and let it own the physics scene; "
    "fluidonly = CONTROL. No robot, no SimulationContext, pure proven "
    "low-level path. If the fluid does not move here, this scene's fluid is "
    "broken and every other mode's verdict is meaningless; "
    "og = OmniGibson's proven recipe: fabric ON, GPU dynamics via "
    "PhysicsContext, /physics/updateToUsd=False but "
    "/physics/updateParticlesToUsd=True, particle system bound to the "
    "simulator's OWN physics scene prim, stepped with sim.step(); "
    "usddrive = OPTION A feasibility: no Isaac Lab Articulation and no "
    "SimulationContext at all — reference the Franka USD, command its joints "
    "through UsdPhysics DriveAPI targets, step low-level. Both robot AND "
    "fluid should move if Option A is viable; "
    "tensors = can omni.physics.tensors give us DOF states AND JACOBIANS "
    "without a SimulationContext? That is what IK needs, and it would let "
    "Option A reuse Isaac Lab's DifferentialIKController.",
)
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import carb
import numpy as np
import omni.kit.app
import omni.usd

# fabric OFF before anything builds the stage (particle state must reach USD).
# In --mode fabric we deliberately LEAVE IT ON and read particles from Fabric.
if args.mode not in ("fabric", "og"):
    omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate(
        "omni.physx.fabric", False
    )
_s = carb.settings.get_settings()
_s.set("/physics/updateToUsd", True)
_s.set("/physics/updateParticlesToUsd", True)

import isaaclab.sim as sim_utils
import omni.physx
import torch
from isaaclab.assets import Articulation
from isaaclab_assets.robots.franka import FRANKA_PANDA_HIGH_PD_CFG
from omni.physx.scripts import particleUtils, physicsUtils
from pxr import Gf, Usd, UsdGeom

from hearth.tasks.pour_cup.fluid import FluidCfg, add_fluid_system, configure_physics_scene

SCENE = "/World/physicsScene"


def main():
    stage = omni.usd.get_context().get_stage()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)  # METRES — Isaac Lab's native world
    UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))

    cfg = FluidCfg(units_per_m=1.0, substeps=args.substeps, isosurface=False)
    dt = 1.0 / (60.0 * args.substeps)

    # Let Isaac Lab create and own the physics scene FIRST (it lands at
    # /physicsScene), then stamp our GPU-dynamics/TGS particle settings onto that
    # same prim. Authoring our own scene at a different path is what left the
    # particles bound to a scene nobody stepped (the session-2 "sim-owner path
    # mismatch"). Also: the articulation needs the TORCH backend — the default
    # numpy backend fails with "ndarray has no attribute 'clone'".
    scene_path = "/World/physicsScene" if args.mode == "fluidonly" else "/physicsScene"
    # hybrid2: attach the stage to PhysX BEFORE the views are built, so the views
    # are created against the attached stage instead of being invalidated by a
    # later attach (which is what broke plain `hybrid`).
    sim = None
    if args.mode in ("usddrive", "tensors"):
        configure_physics_scene(stage, scene_path, cfg)
    elif args.mode == "fluidonly":
        configure_physics_scene(stage, scene_path, cfg)
    elif args.mode == "og":
        # OmniGibson's configuration (OmniGibson/omnigibson/simulator.py):
        # fabric ON, GPU dynamics through the PhysicsContext API, rigid poses NOT
        # written to USD but PARTICLES explicitly written to USD. The two
        # write-back settings are INDEPENDENT — session 1 over-generalised the
        # rigid-body setting and disabled fabric wholesale, which is exactly what
        # a SimulationContext-owned scene does not want.
        sim = sim_utils.SimulationContext(
            sim_utils.SimulationCfg(
                dt=dt,
                device=args.device,
                use_fabric=True,
                physx=sim_utils.PhysxCfg(solver_type=1, gpu_max_particle_contacts=2**20),
            )
        )
        pc = sim.get_physics_context()
        pc.enable_fabric(True)
        pc.enable_gpu_dynamics(True)
        _s3 = carb.settings.get_settings()
        _s3.set_bool("/physics/updateToUsd", False)
        _s3.set_bool("/physics/updateParticlesToUsd", True)
        # bind to the simulator's OWN scene prim rather than assuming a path
        scene_path = pc.get_current_physics_scene_prim().GetPrimPath().pathString
        print(
            f"  og: physics scene = {scene_path}, gpu_dynamics={pc.is_gpu_dynamics_enabled()}",
            flush=True,
        )
    elif args.mode in ("native", "hybrid2", "hybrid3"):
        # Configure Isaac Lab FOR particles rather than hand-authoring a scene it
        # will rewrite during reset(): fabric off so particle state reaches USD,
        # TGS solver, and the particle-contact budget PhysxCfg already exposes.
        sim = sim_utils.SimulationContext(
            sim_utils.SimulationCfg(
                dt=dt,
                device=args.device,
                use_fabric=False,
                physx=sim_utils.PhysxCfg(solver_type=1, gpu_max_particle_contacts=2**20),
            )
        )
    else:
        sim = sim_utils.SimulationContext(sim_utils.SimulationCfg(dt=dt, device=args.device))
        configure_physics_scene(stage, scene_path, cfg)
    physicsUtils.add_ground_plane(stage, "/World/ground", "Z", 5.0, Gf.Vec3f(0.0), Gf.Vec3f(0.5))
    dome = sim_utils.DomeLightCfg(intensity=1500.0)
    dome.func("/World/dome", dome)

    # --- robot (Isaac Lab asset + Articulation wrapper) ---
    robot = None
    drive_joints = []
    if args.mode in ("usddrive", "tensors"):
        # plain USD reference + DriveAPI targets: PhysX reads these directly, so
        # no Isaac Lab views are involved and nothing can invalidate them
        from pxr import UsdPhysics as _UP

        rp = UsdGeom.Xform.Define(stage, "/World/Robot")
        rp.GetPrim().GetReferences().AddReference(FRANKA_PANDA_HIGH_PD_CFG.spawn.usd_path)
        for prim in Usd.PrimRange(rp.GetPrim()):
            if prim.IsA(_UP.RevoluteJoint):
                d = _UP.DriveAPI.Apply(prim, "angular")
                d.CreateTypeAttr().Set("force")
                d.CreateStiffnessAttr().Set(1e5)
                d.CreateDampingAttr().Set(1e4)
                d.CreateMaxForceAttr().Set(1e6)
                drive_joints.append(d)
        print(f"  usddrive: {len(drive_joints)} revolute joints given DriveAPI", flush=True)
    elif args.mode != "fluidonly":
        robot_cfg = FRANKA_PANDA_HIGH_PD_CFG.replace(prim_path="/World/Robot")
        robot = Articulation(robot_cfg)

    # --- fluid: a simple blob dropped just above the ground ---
    psys = "/World/particleSystem"
    add_fluid_system(stage, psys, scene_path, cfg)
    spacing = cfg.spacing
    pts = [
        Gf.Vec3f(0.45 + i * spacing, j * spacing, 0.25 + k * spacing)
        for i in range(6)
        for j in range(6)
        for k in range(6)
    ]
    particleUtils.add_physx_particleset_points(
        stage,
        "/World/fluid",
        pts,
        [Gf.Vec3f(0.0)] * len(pts),
        [cfg.fluid_rest * 2.0] * len(pts),
        psys,
        self_collision=True,
        fluid=True,
        particle_group=0,
        particle_mass=0.0,
        density=1000.0,
    )
    print(f"PROBE: {len(pts)} particles, mode={args.mode}", flush=True)

    if args.mode == "hybrid3":
        pass  # settings re-applied after reset(), below
    if args.mode in ("hybrid2", "hybrid3"):
        omni.physx.get_physx_simulation_interface().attach_stage(
            omni.usd.get_context().get_stage_id()
        )

    # --- initialise physics views (this is what Articulation needs) ---
    if sim is not None:
        sim.reset()
        robot.update(dt)
        print(
            f"  articulation initialised: {robot.num_instances} instance(s), "
            f"{robot.num_joints} joints",
            flush=True,
        )

    # NB: do NOT call attach_stage() here. SimulationContext.reset() has already
    # attached the stage; re-attaching tears down the physics tensor views the
    # Articulation reads through ("Failed to get DOF positions from backend").
    # We only need to DRIVE the stepping, not to re-attach.
    if args.mode == "hybrid3":
        # Isaac Lab may reset the PhysX->USD write-back during reset(); if so the
        # particles are simulating and only our READ is stale. Re-assert them.
        _s2 = carb.settings.get_settings()
        _s2.set("/physics/updateToUsd", True)
        _s2.set("/physics/updateParticlesToUsd", True)
        print(
            f"  carb after reset: updateToUsd={_s2.get('/physics/updateToUsd')} "
            f"updateParticlesToUsd={_s2.get('/physics/updateParticlesToUsd')}",
            flush=True,
        )

    # diagnose: what does the physics scene actually look like once Isaac Lab
    # has finished with it? (GPU dynamics off => the particle solver never runs)
    from pxr import PhysxSchema as _PxS

    for sp in ("/physicsScene", "/World/physicsScene"):
        pr = stage.GetPrimAtPath(sp)
        if pr.IsValid():
            api = _PxS.PhysxSceneAPI(pr)
            g = api.GetEnableGPUDynamicsAttr()
            b = api.GetBroadphaseTypeAttr()
            sv = api.GetSolverTypeAttr()
            print(
                f"  SCENE {sp}: gpu_dynamics={g.Get() if g else None} "
                f"broadphase={b.Get() if b else None} solver={sv.Get() if sv else None}",
                flush=True,
            )
    psys_prim = stage.GetPrimAtPath("/World/particleSystem")
    if psys_prim.IsValid():
        owner = psys_prim.GetRelationship("physics:simulationOwner")
        print(f"  PSYS owner: {owner.GetTargets() if owner else None}", flush=True)

    physx_sim = omni.physx.get_physx_simulation_interface()
    if args.mode in ("fluidonly", "usddrive", "tensors"):
        physx_sim.attach_stage(omni.usd.get_context().get_stage_id())

    art_view = None
    if args.mode == "tensors":
        # Build the physics tensor views OURSELVES, bypassing SimulationContext.
        # If this works it hands us dof positions + jacobians, which is precisely
        # what the EE-pose -> joint-target IK needs.
        import omni.physics.tensors as _pt
        from pxr import UsdPhysics as _UP2

        roots = [
            pr.GetPath().pathString
            for pr in Usd.PrimRange(stage.GetPrimAtPath("/World/Robot"))
            if pr.HasAPI(_UP2.ArticulationRootAPI)
        ]
        print(f"  tensors: ArticulationRootAPI prims = {roots}", flush=True)
        # physics must be RUNNING before tensor views can bind; step a few times
        # first (SimulationContext.reset() normally does this for you)
        for _w in range(5):
            physx_sim.simulate(dt, _w * dt)
            physx_sim.fetch_results()
        sim_view = _pt.create_simulation_view("torch")
        pattern = roots[0] if roots else "/World/Robot"
        try:
            art_view = sim_view.create_articulation_view(pattern)
            if art_view is None:
                for alt in ("/World/Robot/*", "/World/Robot/panda_link0", "/World/Robot"):
                    art_view = sim_view.create_articulation_view(alt)
                    print(f"    retry pattern {alt}: {'OK' if art_view else 'None'}", flush=True)
                    if art_view is not None:
                        break
            print(
                f"  tensors: articulation view OK — count={art_view.count} "
                f"dofs={art_view.max_dofs}",
                flush=True,
            )
        except Exception as e:
            print(f"  tensors: create_articulation_view FAILED: {e}", flush=True)

    # Re-acquire the stage AFTER reset(): SimulationContext.reset() can reload the
    # stage, which would leave a handle captured earlier pointing at a dead prim and
    # returning the originally-authored points forever (an exact dz of 0.0000 in
    # every mode, which is what we saw).
    stage = omni.usd.get_context().get_stage()
    _fp = stage.GetPrimAtPath("/World/fluid")
    print(f"  fluid prim valid after reset: {_fp.IsValid()}", flush=True)
    fluid_points = UsdGeom.Points(_fp)

    if args.mode == "fabric":
        from usdrt import Usd as RtUsd

        rt_stage = RtUsd.Stage.Attach(omni.usd.get_context().get_stage_id())
        rt_prim = rt_stage.GetPrimAtPath("/World/fluid")

        def read_z():
            attr = rt_prim.GetAttribute("points")
            return np.array([[p[0], p[1], p[2]] for p in attr.Get()])[:, 2]
    else:

        def read_z():
            # fetch the prim + attribute FRESH each call, never a cached handle
            pts = (
                omni.usd.get_context()
                .get_stage()
                .GetPrimAtPath("/World/fluid")
                .GetAttribute("points")
                .Get()
            )
            return np.array([[p[0], p[1], p[2]] for p in pts])[:, 2]

    def _hand_xf():
        for _p in Usd.PrimRange(stage.GetPrimAtPath("/World/Robot")):
            n = _p.GetName().lower()
            if "hand" in n or "link7" in n:
                m = UsdGeom.Xformable(_p).ComputeLocalToWorldTransform(0)
                return tuple(m.ExtractTranslation())
        return (0.0, 0.0, 0.0)

    _hand0 = _hand_xf()
    z0 = read_z().copy()
    q0 = robot.data.joint_pos.clone() if robot is not None else None
    target = None
    if robot is not None:
        target = robot.data.default_joint_pos.clone()
        target[:, 1] += 0.4
        target[:, 3] -= 0.4

    for i in range(args.steps):
        if drive_joints:
            for j, d in enumerate(drive_joints):
                d.CreateTargetPositionAttr().Set(25.0 if j in (1, 3) else 0.0)
        if robot is not None:
            robot.set_joint_position_target(target)
            robot.write_data_to_sim()
        for k in range(args.substeps):
            if args.mode in ("hybrid", "fluidonly", "hybrid2", "hybrid3", "usddrive", "tensors"):
                physx_sim.simulate(dt, (i * args.substeps + k) * dt)
                physx_sim.fetch_results()
            else:
                # Drive the app/render update too: the WORKING fluid_sandbox path
                # calls simulation_app.update() before reading particles, and the
                # probe never did. If particle->USD publication rides on that
                # update, its absence alone would produce frozen reads.
                sim.step(render=True)
        if robot is not None:
            robot.update(dt)
        if i % 40 == 0:
            if sim is not None:
                simulation_app.update()
            z = read_z()
            dq = (
                float((robot.data.joint_pos - q0).abs().max())
                if robot is not None
                else float("nan")
            )
            print(
                f"  step {i:3d}: fluid dz={float(np.abs(z - z0).max()):.4f} joint delta={dq:.4f}",
                flush=True,
            )

    z = read_z()
    fluid_moved = float(np.abs(z - z0).max()) > 1e-3
    if art_view is not None:
        try:
            dofs = art_view.get_dof_positions()
            print(
                f"  tensors: dof_positions {tuple(dofs.shape)} max|q|={float(dofs.abs().max()):.4f}",
                flush=True,
            )
            jac = art_view.get_jacobians()
            print(f"  tensors: JACOBIANS {tuple(jac.shape)} — IK is available", flush=True)
            meth = [m for m in dir(art_view) if not m.startswith("_")]
            print("  tensors: API =", flush=True)
            for m in sorted(meth):
                print(f"      {m}", flush=True)
            print("TENSORS_OK", flush=True)
        except Exception as e:
            print(f"  tensors: readback FAILED: {e}", flush=True)
            print("TENSORS_FAILED", flush=True)

    if drive_joints:
        # joint-state schemas proved unreadable here; measure something
        # unambiguous instead — how far the HAND LINK moved in world space
        moved = float(np.linalg.norm(np.array(_hand_xf()) - np.array(_hand0)))
        robot_moved = moved > 1e-2
        print(f"  usddrive: hand link moved {moved:.4f} m in world space", flush=True)
    else:
        robot_moved = (
            (float((robot.data.joint_pos - q0).abs().max()) > 1e-2) if robot is not None else None
        )
    print(
        f"PROBE_RESULT mode={args.mode} robot_moved={robot_moved} fluid_moved={fluid_moved}",
        flush=True,
    )
    if args.mode == "usddrive":
        print("OPTION_A_VIABLE" if (robot_moved and fluid_moved) else "OPTION_A_FAILED", flush=True)
    elif args.mode == "fluidonly":
        print(
            "CONTROL_OK: scene fluid simulates"
            if fluid_moved
            else "CONTROL_FAILED: this scene's fluid is broken — other verdicts are void",
            flush=True,
        )
    else:
        print("PROBE_OK" if (robot_moved and fluid_moved) else "PROBE_INCOMPATIBLE", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
