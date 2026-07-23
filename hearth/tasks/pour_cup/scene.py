"""Pour scene: Franka + two registry cups + PBD fluid, in ONE PhysX scene.

Plan-1 Part B step 3. This deliberately does NOT use a ManagerBasedEnv.

**Why not.** An initialised `SimulationContext` stops the PBD particle solver —
nine configurations tested (NOTES 2026-07-21), matching IsaacLab issue #2004,
which states fluid is not supported through the Isaac Lab API. So the scene is
built and stepped manually via the low-level `omni.physx` interface, which is
the only path where particles actually simulate.

**What we keep from Isaac Lab.** Everything that is pure math or pure data:
`DifferentialIKController` (it takes a Jacobian as an *input*), the Franka asset
and its tuned gains, and the `hearth.data` recorder (plain arrays).

**The ordering rule that makes it work:** physics must be RUNNING before
`omni.physics.tensors` views can bind. Step a few times first, THEN create the
simulation/articulation views — otherwise `create_articulation_view` silently
returns None.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import omni.physx
import omni.usd
import torch
from omni.physx.scripts import physicsUtils
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdPhysics

from hearth import paths
from hearth.tasks.pour_cup.fluid import (
    FluidCfg,
    add_fluid_system,
    cavity_of,
    configure_physics_scene,
    fill_container,
    particles_in_bounds,
    prepare_container,
    spawn_particles,
)

# Matched to FRANKA_PANDA_HIGH_PD_CFG (isaaclab_assets/robots/franka.py). These
# are NOT free parameters: the shipped lift/righting datasets were generated
# with them, and diverging here would make the pour set behave differently for
# reasons unrelated to the task.
ARM_STIFFNESS = 400.0
ARM_DAMPING = 80.0
FINGER_STIFFNESS = 2e3
FINGER_DAMPING = 1e2
ARM_EFFORT = {1: 87.0, 2: 87.0, 3: 87.0, 4: 87.0, 5: 12.0, 6: 12.0, 7: 12.0}
FINGER_EFFORT = 200.0
# Isaac Lab runs the arm with gravity DISABLED (gravity compensation). Without
# this the arm sags under its own weight and behaves nothing like our datasets.
DISABLE_ARM_GRAVITY = True
DEFAULT_JOINT_POS = {
    "panda_joint1": 0.0,
    "panda_joint2": -0.569,
    "panda_joint3": 0.0,
    "panda_joint4": -2.810,
    "panda_joint5": 0.0,
    "panda_joint6": 3.037,
    "panda_joint7": 0.741,
}
# panda_joint6's upper limit is ~3.75 rad (~215 deg). The SIDE-grasp approach
# drives joint6 UPWARD: from the lift/right default start of 3.037 rad (174 deg)
# the IK immediately pins it at the 215 deg limit during PRE_GRASP and cannot get
# out, so the arm never reaches the side-grasp point — it closes on air and the
# whole episode fails. Starting lower (2.0 rad = 115 deg) gives joint6 the
# headroom to rise through the approach (~150 deg at PRE_GRASP) and then fall
# through the tilt (~38 deg at HOLD) without ever saturating.
#
# Phase 1b A/B, VERIFIED (session 8, cup_0000 seed 5, known-good 150/40/3.0):
#   joint6=2.0   -> 97.1% transfer, 0 timeouts, lift OK
#   joint6=3.037 -> 0% transfer, grasp fails (j6 pinned at 215 deg), 3 timeouts
# So this override is LOAD-BEARING and must stay. NB the original comment blamed
# joint6 saturation during the TILT (a top-down-grasp story that the side grasp
# made obsolete); the trace shows the tilt is fine — it is the GRASP APPROACH
# that saturates joint6. Env-overridable to keep that A/B one command away.
POUR_START_JOINT6 = float(os.environ.get("HEARTH_POUR_JOINT6", "2.0"))
GRIPPER_OPEN_M = 0.04
GRIPPER_CLOSED_M = 0.0
TCP_OFFSET = (0.0, 0.0, 0.107)  # panda_hand -> TCP, same as the lift task


def _set_trs(prim_or_schema, translate, scale):
    """Author translate+scale as EXPLICIT xform ops.

    `UsdGeom.XformCommonAPI(...).SetTranslate/SetScale` silently did nothing on
    the `UsdGeom.Cube` prims here — it returns a bool that nobody checks, and the
    table kept the raw cube extent. The consequence went unnoticed for a long
    time because it is invisible on a white scene: `/World/Table` was a
    2 x 2 x 2 m cube sitting at the ORIGIN, not a 0.9 x 1.4 counter at x=0.4, and
    the cups only looked correctly supported because `physicsUtils.add_ground_plane`
    is what they actually rest on. It surfaced the moment the table got a texture
    and a giant slab filled the frame.

    Explicit ops cannot fail this way, and asserting keeps it that way.
    """
    xf = UsdGeom.Xformable(prim_or_schema)
    xf.ClearXformOpOrder()
    xf.AddTranslateOp().Set(Gf.Vec3d(*translate))
    xf.AddScaleOp().Set(Gf.Vec3f(*scale))
    return xf


def _cup_params(cup_usd: str) -> dict:
    """Authoring params written beside every registry cup (metres, base at z=0)."""
    p = Path(cup_usd).parent / "params.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _scaled_params(cup_usd: str, scale: float) -> dict:
    """Cup params with every LENGTH scaled — the cavity moves with the cup."""
    p = dict(_cup_params(cup_usd))
    for k in ("height_m", "base_radius_m", "top_radius_m", "wall_thickness_m"):
        if k in p:
            p[k] = p[k] * scale
    return p


@dataclass
class PourSceneCfg:
    robot_usd: str = ""  # filled from FRANKA_PANDA_HIGH_PD_CFG at build time
    source_cup_usd: str = ""
    target_cup_usd: str = ""
    table_z: float = 0.0
    table_size: tuple[float, float, float] = (0.9, 1.4, 0.05)
    robot_xy: tuple[float, float] = (0.0, 0.0)
    source_xy: tuple[float, float] = (0.45, -0.12)
    target_xy: tuple[float, float] = (0.45, 0.12)
    # The Franka gripper opens to 8 cm; registry cups are up to ~8.2 cm across at
    # the base, i.e. physically ungraspable at scale 1. The lift/righting tasks
    # randomize cup_scale over 0.55-0.72 for exactly this reason (NOTES week 2:
    # "cup scale capped at 0.82 — gripper-width collision"). Unscaled cups get
    # shoved across the table instead of grasped.
    cup_scale: float = 0.65
    # --- task-fidelity physics randomization (Phase 3), all sampled per episode
    # in run_pour.py and recorded in params. Ranges mirror the lift/right tasks
    # (RandomizationCfg) so the pour set generalizes over the same axes. Applied
    # by hand here because there is no event manager (no ManagerBasedEnv).
    source_yaw: float = 0.0  # source cup yaw (rad); grasp reads it live
    cup_mass_kg: float = 0.3  # overrides the cup USD's authored MassAPI
    static_friction: float = 1.0  # cup contact material
    dynamic_friction: float = 0.8
    restitution: float = 0.02  # ceramic barely bounces
    # fraction of the cavity height filled with liquid, sampled per episode.
    # Nearly free: the M1 cost sweep measured 820 -> 1804 particles as +2% wall
    # time, so particle count is not the cost driver (fixed per-step overhead is).
    fill_frac: float = 0.45
    fluid: FluidCfg = field(default_factory=lambda: FluidCfg(units_per_m=1.0))
    scene_path: str = "/World/physicsScene"
    warmup_steps: int = 5  # physics must RUN before tensor views bind
    realism: bool = True  # HDRI + PBR floor/table + cup colours + props
    realism_seed: int = 0
    # drop from the tabletop to the visual floor. The table block and the robot
    # pedestal are both this deep, so nothing floats.
    floor_drop: float = 0.75
    pedestal: bool = True
    # distractor props on the table, sampled per episode over this range
    n_distractors: tuple[int, int] = (2, 4)
    # sampled liquid colour, recorded in params (see fluid.FLUID_COLORS). The rgb
    # is also handed to add_realism() so cup colours can be pushed away from it.
    fluid_color_name: str = "coffee"
    fluid_rgb: tuple[float, float, float] = (0.55, 0.27, 0.10)


class PourScene:
    """Builds and steps the pour scene; owns the physics stepping."""

    def __init__(self, cfg: PourSceneCfg, device: str = "cuda:0"):
        self.cfg = cfg
        self.device = device
        self.stage = omni.usd.get_context().get_stage()
        self.art_view = None
        self.sim_view = None
        self._t = 0.0

    # ---------------------------------------------------------------- build
    def build(self):
        cfg, stage = self.cfg, self.stage
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
        UsdGeom.SetStageMetersPerUnit(stage, 1.0)  # metres: fluid works here too
        UsdGeom.Xform.Define(stage, "/World")
        stage.SetDefaultPrim(stage.GetPrimAtPath("/World"))

        configure_physics_scene(stage, cfg.scene_path, cfg.fluid)
        physicsUtils.add_ground_plane(
            stage, "/World/ground", "Z", 5.0, Gf.Vec3f(0.0), Gf.Vec3f(0.5)
        )
        UsdGeom.Xform.Define(stage, "/World/Lights")
        from pxr import UsdLux

        UsdLux.DomeLight.Define(stage, "/World/Lights/dome").CreateIntensityAttr(1200.0)
        # Sphere key light, not a distant one: a DistantLight is directional and
        # infinitely far, so its only randomizable axis is angle — every episode
        # gets the same flat wash. The lift task's per-episode look comes from a
        # LOCAL sphere light whose position, intensity and colour temperature all
        # re-roll (events.randomize_key_light); add_realism() re-rolls this one.
        key = UsdLux.SphereLight.Define(stage, "/World/Lights/key")
        key.CreateIntensityAttr(30_000.0)
        key.CreateRadiusAttr(0.08)
        UsdGeom.XformCommonAPI(key).SetTranslate(Gf.Vec3d(0.3, 0.5, cfg.table_z + 1.0))
        # NOTE: the sphere's geometry IS visible to camera rays — it renders as a
        # white ball over the counter. Authoring `visibleInPrimaryRay` on the prim
        # (the attribute Isaac Lab's light spawner writes) was tried and is a
        # NO-OP here: the ball still rendered. Left unhidden deliberately rather
        # than carrying dead code; the fix is to keep the light out of frame.
        self._add_table()
        self._add_robot()
        self.source = self._add_cup(
            "/World/SourceCup", cfg.source_cup_usd, cfg.source_xy, yaw=cfg.source_yaw
        )
        self.target = self._add_cup("/World/TargetCup", cfg.target_cup_usd, cfg.target_xy)
        self._add_fluid()
        if cfg.realism:
            import numpy as _np

            self.realism = add_realism(
                stage, cfg, _np.random.default_rng(cfg.realism_seed), table_z=cfg.table_z
            )
        return self

    def _add_table(self):
        """Full-height counter block + a pedestal under the robot base.

        The pour table used to be a 5 cm slab, and with the realism floor 0.75 m
        below it the tabletop and the robot base visibly FLOATED — the same
        defect user QA caught on the lift task on 2026-07-15, which is why
        `lift_cup/env.py` uses a 1.045 m kitchen-island block plus a
        pedestal rather than a thin slab. The tabletop stays at `table_z`, so
        nothing the grasp was tuned on moves; only what hangs below it changes.
        """
        cfg = self.cfg
        sx, sy, _ = cfg.table_size
        depth = cfg.floor_drop  # bottom of the block rests exactly on the floor
        cube = UsdGeom.Cube.Define(self.stage, "/World/Table")
        cube.CreateSizeAttr(2.0)
        _set_trs(cube, (0.4, 0.0, cfg.table_z - depth / 2), (sx / 2, sy / 2, depth / 2))
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        px = PhysxSchema.PhysxCollisionAPI.Apply(cube.GetPrim())
        px.CreateContactOffsetAttr(self.cfg.fluid.collider_contact)
        px.CreateRestOffsetAttr(self.cfg.fluid.fluid_rest)

        if not cfg.pedestal:
            return
        # visual-only pedestal grounding the robot base (no collider: the arm
        # must not be able to hit its own plinth)
        ped = UsdGeom.Cube.Define(self.stage, "/World/Pedestal")
        ped.CreateSizeAttr(2.0)
        _set_trs(
            ped,
            (cfg.robot_xy[0], cfg.robot_xy[1], cfg.table_z - depth / 2),
            (0.21, 0.21, depth / 2),
        )

    def _add_robot(self):
        """Reference the Franka USD and drive it through UsdPhysics.DriveAPI.

        Isaac Lab's `Articulation` cannot be used (it needs a SimulationContext,
        which freezes the fluid), so the actuator gains it would have applied are
        authored directly onto the joint drives here.
        """
        stage, cfg = self.stage, self.cfg
        xf = UsdGeom.Xform.Define(stage, "/World/Robot")
        xf.GetPrim().GetReferences().AddReference(cfg.robot_usd)
        UsdGeom.XformCommonAPI(xf).SetTranslate(
            Gf.Vec3d(cfg.robot_xy[0], cfg.robot_xy[1], cfg.table_z)
        )

        n_arm = n_fin = 0
        for prim in Usd.PrimRange(xf.GetPrim()):
            name = prim.GetName()
            if DISABLE_ARM_GRAVITY and prim.HasAPI(UsdPhysics.RigidBodyAPI):
                PhysxSchema.PhysxRigidBodyAPI.Apply(prim).CreateDisableGravityAttr(True)
            if not prim.IsA(UsdPhysics.RevoluteJoint) and not prim.IsA(UsdPhysics.PrismaticJoint):
                continue
            if name.startswith("panda_joint"):
                idx = int(name[-1]) if name[-1].isdigit() else 1
                d = UsdPhysics.DriveAPI.Apply(prim, "angular")
                d.CreateTypeAttr().Set("force")
                d.CreateStiffnessAttr().Set(ARM_STIFFNESS)
                d.CreateDampingAttr().Set(ARM_DAMPING)
                d.CreateMaxForceAttr().Set(ARM_EFFORT.get(idx, 87.0))
                d.CreateTargetPositionAttr().Set(np.degrees(DEFAULT_JOINT_POS.get(name, 0.0)))
                n_arm += 1
            elif "finger_joint" in name:
                d = UsdPhysics.DriveAPI.Apply(prim, "linear")
                d.CreateTypeAttr().Set("force")
                d.CreateStiffnessAttr().Set(FINGER_STIFFNESS)
                d.CreateDampingAttr().Set(FINGER_DAMPING)
                d.CreateMaxForceAttr().Set(FINGER_EFFORT)
                d.CreateTargetPositionAttr().Set(GRIPPER_OPEN_M)
                n_fin += 1
        print(
            f"[pour_scene] drives: {n_arm} arm, {n_fin} finger "
            f"(stiffness {ARM_STIFFNESS}/{FINGER_STIFFNESS}, gravity_disabled={DISABLE_ARM_GRAVITY})",
            flush=True,
        )

    def _add_cup(self, path: str, usd: str, xy, yaw: float = 0.0):
        """Cups are DYNAMIC rigid bodies — the robot has to actually grasp them.

        Phase 3: mass, contact friction and (source) yaw are randomized per
        episode. Mass overrides the USD's authored `MassAPI`; friction binds a
        per-cup physics material to the reference root (propagates to the child
        colliders); yaw rotates the whole cup about Z (the grasp reads it live).
        """
        cfg = self.cfg
        xf = UsdGeom.Xform.Define(self.stage, path)
        xf.GetPrim().GetReferences().AddReference(usd)
        api = UsdGeom.XformCommonAPI(xf)
        api.SetTranslate(Gf.Vec3d(xy[0], xy[1], cfg.table_z))
        # rotate BEFORE scale so XformCommonAPI keeps a clean T*R*S order
        if abs(yaw) > 1e-9:
            api.SetRotate(Gf.Vec3f(0.0, 0.0, float(np.degrees(yaw))))
        api.SetScale(Gf.Vec3f(cfg.cup_scale, cfg.cup_scale, cfg.cup_scale))
        # mass override on the reference root (that is where build_cup_asset put
        # RigidBodyAPI + MassAPI); set as an over so it wins over the referenced
        # authored value
        UsdPhysics.MassAPI.Apply(xf.GetPrim()).CreateMassAttr().Set(float(cfg.cup_mass_kg))
        # per-cup contact material
        mat_path = f"/World/Looks/{path.rsplit('/', 1)[-1]}PhysMat"
        self._bind_phys_material(
            xf.GetPrim(), mat_path, cfg.static_friction, cfg.dynamic_friction, cfg.restitution
        )
        n = prepare_container(self.stage, path, cfg.fluid)
        if n == 0:
            raise RuntimeError(f"{path}: no collidable meshes — cup USD failed to load?")
        return xf

    def _bind_phys_material(self, prim, mat_path, static_f, dynamic_f, restitution):
        from pxr import UsdShade

        mat = UsdShade.Material.Define(self.stage, mat_path)
        m = UsdPhysics.MaterialAPI.Apply(mat.GetPrim())
        m.CreateStaticFrictionAttr().Set(float(static_f))
        m.CreateDynamicFrictionAttr().Set(float(dynamic_f))
        m.CreateRestitutionAttr().Set(float(restitution))
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(
            mat, bindingStrength=UsdShade.Tokens.weakerThanDescendants, materialPurpose="physics"
        )

    def _add_fluid(self):
        cfg = self.cfg
        psys = "/World/particleSystem"
        add_fluid_system(self.stage, psys, cfg.scene_path, cfg.fluid)
        self.cavity = cavity_of(_scaled_params(cfg.source_cup_usd, cfg.cup_scale), cfg.fluid)
        # The TARGET is usually a different cup, so its cavity is a different
        # cylinder. Counting arrivals against the SOURCE cavity (what this did
        # before) under-counts whenever the target is wider — which is the normal
        # case, since the reel deliberately pairs a source with a target at least
        # 0.95x its top radius. Same cup -> identical numbers, so this cannot
        # move any single-cup result.
        self.target_cavity = cavity_of(_scaled_params(cfg.target_cup_usd, cfg.cup_scale), cfg.fluid)
        fill_h = self.cavity["height"] * cfg.fill_frac
        pts = fill_container(
            self.cavity,
            cfg.fluid,
            origin=(cfg.source_xy[0], cfg.source_xy[1], cfg.table_z),
            fill_height=fill_h,
        )
        self.n_particles = spawn_particles(self.stage, "/World/fluid", pts, psys, cfg.fluid)
        print(
            f"[pour_scene] fluid: {self.n_particles} particles, "
            f"fill_frac={cfg.fill_frac:.2f} (depth {fill_h:.3f} m)",
            flush=True,
        )

    # ----------------------------------------------------------------- sim
    def start(self, dt: float):
        """Attach, warm up, THEN build tensor views (order matters — see module docstring)."""
        self.dt = dt
        self.physx = omni.physx.get_physx_simulation_interface()
        self.physx.attach_stage(omni.usd.get_context().get_stage_id())
        for i in range(self.cfg.warmup_steps):
            self.physx.simulate(dt, i * dt)
            self.physx.fetch_results()
        self._t = self.cfg.warmup_steps * dt

        import omni.physics.tensors as pt

        self.sim_view = pt.create_simulation_view("torch")
        roots = [
            p.GetPath().pathString
            for p in Usd.PrimRange(self.stage.GetPrimAtPath("/World/Robot"))
            if p.HasAPI(UsdPhysics.ArticulationRootAPI)
        ]
        self.art_view = self.sim_view.create_articulation_view(
            roots[0] if roots else "/World/Robot"
        )
        if self.art_view is None:
            raise RuntimeError(
                "articulation view is None — physics not running before view creation?"
            )
        # NB: the tensor API wants the INDEX tensor on CPU (device -1), even
        # though the data tensors are on GPU
        self._all_idx = torch.arange(self.art_view.count, dtype=torch.int32)
        # apply the Franka gains through the tensor view (more reliable than the
        # USD drive attrs) and match Isaac Lab's gravity compensation
        stiff = self.art_view.get_dof_stiffnesses()
        damp = self.art_view.get_dof_dampings()
        stiff[:, self.ARM_DOFS] = ARM_STIFFNESS
        damp[:, self.ARM_DOFS] = ARM_DAMPING
        stiff[:, self.FINGER_DOFS] = FINGER_STIFFNESS
        damp[:, self.FINGER_DOFS] = FINGER_DAMPING
        self.art_view.set_dof_stiffnesses(stiff, self._all_idx)
        self.art_view.set_dof_dampings(damp, self._all_idx)
        if DISABLE_ARM_GRAVITY:
            g = self.art_view.get_disable_gravities()
            g[:] = 1
            self.art_view.set_disable_gravities(g, self._all_idx)
        self.reset_joints()
        print(
            f"[pour_scene] articulation view: count={self.art_view.count} "
            f"dofs={self.art_view.max_dofs}; gains + gravity applied",
            flush=True,
        )
        return self

    # ------------------------------------------------------------ kinematics
    # Index conventions verified on-instance by hearth/scripts/kin_probe.py:
    #   dofs [0:7] = panda_joint1..7, [7:9] = fingers
    #   links: panda_hand is index 8 of 11
    #   jacobians are (N, 10, 6, 9): a FIXED base drops the root link, so the
    #   jacobian row for a link is (link_index - 1) -> 7 for panda_hand
    #   get_link_transforms returns quats as XYZW; Isaac Lab wants WXYZ
    HAND_LINK = 8
    HAND_JACOBI = HAND_LINK - 1
    ARM_DOFS = slice(0, 7)
    FINGER_DOFS = slice(7, 9)

    def ee_state(self):
        """TCP pose (wxyz), arm jacobian and arm joint positions."""
        from isaaclab.utils.math import quat_apply

        xf = self.art_view.get_link_transforms()
        pos = xf[:, self.HAND_LINK, 0:3]
        quat_xyzw = xf[:, self.HAND_LINK, 3:7]
        quat = torch.roll(quat_xyzw, 1, dims=-1)  # XYZW -> WXYZ
        off = torch.tensor(TCP_OFFSET, device=pos.device, dtype=pos.dtype).repeat(pos.shape[0], 1)
        tcp = pos + quat_apply(quat, off)
        jac = self.art_view.get_jacobians()[:, self.HAND_JACOBI, :, self.ARM_DOFS]
        q = self.art_view.get_dof_positions()[:, self.ARM_DOFS]
        return tcp, quat, jac, q

    def set_isosurface(self, on: bool):
        """Toggle isosurface generation.

        Isosurface costs ~3x (4.8s -> 14.5s per episode) and that was measured
        with ONE captured frame, so the mesh is being rebuilt every physics step
        regardless of capture. If it can be gated to capture steps only, most of
        that 3x is recoverable.
        """
        prim = self.stage.GetPrimAtPath("/World/particleSystem")
        api = PhysxSchema.PhysxParticleIsosurfaceAPI(prim)
        attr = api.GetIsosurfaceEnabledAttr()
        if attr:
            attr.Set(bool(on))

    def set_grip_force(self, newtons: float):
        """Force-limit the fingers instead of position-limiting them.

        Commanding a target just inside the measured contact gap yields only
        stiffness x error ~= 4 N — far too weak to hold a cup of liquid (the cup
        stayed on the table while the arm lifted away). Commanding FULL close
        with a capped max force grips firmly without the 200 N squeeze that
        wedges tapered cups out of the gripper.
        """
        f = self.art_view.get_dof_max_forces()
        f[:, self.FINGER_DOFS] = newtons
        self.art_view.set_dof_max_forces(f, self._all_idx)

    def measure_grip_gap(self) -> float:
        """Actual finger gap right now (metres, both fingers)."""
        q = self.art_view.get_dof_positions()
        return float(q[0, 7] + q[0, 8])

    def set_targets(self, q_arm: torch.Tensor, gripper_m: float):
        targets = self.art_view.get_dof_position_targets()
        targets[:, self.ARM_DOFS] = q_arm
        targets[:, self.FINGER_DOFS] = gripper_m
        self.art_view.set_dof_position_targets(targets, self._all_idx)

    def reset_joints(self):
        """Lift/righting start pose, but with wrist headroom for the pour tilt."""
        q = self.art_view.get_dof_positions()
        for i, (name, val) in enumerate(DEFAULT_JOINT_POS.items()):
            q[:, i] = POUR_START_JOINT6 if name == "panda_joint6" else val
        q[:, self.FINGER_DOFS] = GRIPPER_OPEN_M
        self.art_view.set_dof_positions(q, self._all_idx)
        self.art_view.set_dof_position_targets(q, self._all_idx)

    def body_pose(self, path: str):
        """World pose of a cup, read from USD (updateToUsd is on)."""
        m = UsdGeom.Xformable(self.stage.GetPrimAtPath(path)).ComputeLocalToWorldTransform(0)
        t = np.array(m.ExtractTranslation(), dtype=np.float32)
        q = m.ExtractRotationQuat()
        wxyz = np.array([q.GetReal(), *q.GetImaginary()], dtype=np.float32)
        return t, wxyz

    def step(self, substeps: int):
        for _ in range(substeps):
            self.physx.simulate(self.dt, self._t)
            self.physx.fetch_results()
            self._t += self.dt

    def particle_positions(self) -> np.ndarray:
        pts = self.stage.GetPrimAtPath("/World/fluid").GetAttribute("points").Get()
        return np.array([[p[0], p[1], p[2]] for p in pts])

    def in_target(self) -> int:
        """Count against the target cup's LIVE pose — it is a dynamic body and a
        fixed origin silently reads 0 the moment the cup is nudged."""
        p, _ = self.body_pose("/World/TargetCup")
        return particles_in_bounds(
            self.particle_positions(),
            self.target_cavity,
            origin=(float(p[0]), float(p[1]), float(p[2])),
            slack=self.cfg.fluid.fluid_rest,
        )

    def particle_report(self) -> dict:
        """Full mass balance — every particle in exactly one bucket, summing to N."""
        from hearth.tasks.pour_cup.fluid import classify_particles

        sp, _ = self.body_pose("/World/SourceCup")
        tp, _ = self.body_pose("/World/TargetCup")
        sx, sy, sz = self.cfg.table_size
        return classify_particles(
            self.particle_positions(),
            source_cavity=self.cavity,
            source_origin=(float(sp[0]), float(sp[1]), float(sp[2])),
            target_cavity=self.target_cavity,
            target_origin=(float(tp[0]), float(tp[1]), float(tp[2])),
            table_z=self.cfg.table_z,
            cfg=self.cfg.fluid,
            table_xy=((0.4 - sx / 2, 0.4 + sx / 2), (-sy / 2, sy / 2)),
        )

    def spilled(self) -> int:
        z = self.particle_positions()[:, 2]
        return int((z < self.cfg.table_z + self.cfg.fluid.fluid_rest * 2).sum())


# --- realism -----------------------------------------------------------------
# The pour scene was built bare (white cube table, grey ground, one dome light),
# which is why renders are white-on-white and the wrist camera sees ~85%
# identical frames. The lift/righting scenes get their look from event terms, but
# those are ordinary USD calls underneath — no manager required. Assets already
# live on NFS from the realism sprint.

HDRI_DIR = str(paths.HDRIS)
PBR_DIR = str(paths.PBR)
PROPS_DIR = str(paths.PROPS)


def _kelvin_to_rgb(temp_k: float) -> tuple[float, float, float]:
    """Approximate blackbody colour (Tanner Helland fit), normalized to [0, 1].

    Copied rather than imported from `lift_cup/events.py`: that module pulls in
    the Isaac Lab manager stack, and this scene deliberately does not.
    """
    import math

    t = temp_k / 100.0
    if t <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19.0 else 138.5177312231 * math.log(t - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60.0) ** -0.0755148492)
        b = 255.0
    clamp = lambda v: max(0.0, min(255.0, v)) / 255.0  # noqa: E731
    return (clamp(r), clamp(g), clamp(b))


def _omnipbr(
    stage,
    mtl_path,
    *,
    diffuse_tex=None,
    color=None,
    rough=0.4,
    uvw=True,
    scale=(0.5, 0.5),
    specular=None,
    metallic=None,
):
    """OmniPBR material; texture if given, else a flat colour."""
    from pxr import UsdShade

    mat = UsdShade.Material.Define(stage, mtl_path)
    sh = UsdShade.Shader.Define(stage, mtl_path + "/Shader")
    sh.CreateImplementationSourceAttr(UsdShade.Tokens.sourceAsset)
    sh.SetSourceAsset("OmniPBR.mdl", "mdl")
    sh.SetSourceAssetSubIdentifier("OmniPBR", "mdl")
    if diffuse_tex:
        sh.CreateInput("diffuse_texture", Sdf.ValueTypeNames.Asset).Set(diffuse_tex)
        sh.CreateInput("project_uvw", Sdf.ValueTypeNames.Bool).Set(uvw)
        sh.CreateInput("world_or_object", Sdf.ValueTypeNames.Bool).Set(True)
        sh.CreateInput("texture_scale", Sdf.ValueTypeNames.Float2).Set(scale)
    if color is not None:
        sh.CreateInput("diffuse_color_constant", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
    sh.CreateInput("reflection_roughness_constant", Sdf.ValueTypeNames.Float).Set(rough)
    if specular is not None:
        sh.CreateInput("specular_level", Sdf.ValueTypeNames.Float).Set(specular)
    if metallic is not None:
        sh.CreateInput("metallic_constant", Sdf.ValueTypeNames.Float).Set(metallic)
    mat.CreateSurfaceOutput("mdl").ConnectToSource(sh.ConnectableAPI(), "out")
    return mat


def _make_decorative(stage, root):
    """Strip physics from a referenced prop so it is pure set dressing.

    The prop USDs are physics-ready (`PhysicsRigidBodyAPI` on the root, convex-
    decomposition colliders on the mesh) because they were built with
    `build_cup_asset.py`, the same script that builds graspable cups. On the pour
    table that is a liability, not a feature: the Franka's LINKS sweep a far
    wider volume than its TCP (measured envelope is only x in [0.29, 0.46],
    |y| <= 0.17), so a prop that looks safely off to the side can still foul the
    forearm. Adding props at all — anywhere, even 0.4 m off the lane — turned a
    97.1% pour into a total grasp failure, while the identical seed with zero
    props passed.

    Nothing in this task needs them to be dynamic: they are background clutter
    for the cameras. Disabling the rigid body AND the colliders makes them
    incapable of touching the robot, the cups or the fluid, so scene dressing
    can never again change an outcome.
    """
    for prim in Usd.PrimRange(root):
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            UsdPhysics.RigidBodyAPI(prim).CreateRigidBodyEnabledAttr(False)
        if prim.HasAPI(UsdPhysics.CollisionAPI):
            UsdPhysics.CollisionAPI(prim).CreateCollisionEnabledAttr(False)


def add_realism(stage, cfg, rng, table_z=0.0):
    """HDRI dome, textured floor, PBR table, coloured cups, distractor props.

    Prints a wiring summary: asset-gated features that fail silently hide path
    bugs (the realism sprint lost hours to exactly that).
    """
    import glob
    import os

    from pxr import UsdGeom, UsdLux, UsdShade

    # Bisect switch: HEARTH_SKIP=floor,table,cups,props,hdri disables parts of the
    # dressing so a render regression can be attributed to one of them without
    # editing code between runs.
    _skip = {x for x in os.environ.get("HEARTH_SKIP", "").split(",") if x}
    if _skip:
        print(f"[hearth] realism SKIPPING: {sorted(_skip)}", flush=True)

    wired = {}

    # --- dome HDRI: background AND lighting, replaces the flat white dome ---
    # The dome is both the BACKDROP and the LIGHT, so the wrong dome puts the pour
    # in the wrong room AND lights the counter in the wrong colour. The pour scene
    # was reading the whole 40-HDRI pool (filtered to a loose "domestic" tag set
    # of 11, of which only 3 were kitchens), so its backdrop was usually a lounge
    # — while the lift/right datasets look like kitchens because they were pointed
    # at a CURATED subdir, `assets/hdris-kitchen` (7 domestic interiors). Default
    # to that same curated dir when it exists so the pour backdrops match the
    # other datasets; HEARTH_HDRI_DIR overrides, and the raw pool + manifest tag
    # filter is the fallback when the curated dir is absent.
    hdri_dir = os.environ.get("HEARTH_HDRI_DIR", "")
    if not hdri_dir:
        _curated = str(Path(HDRI_DIR).parent / "hdris-kitchen")
        hdri_dir = _curated if glob.glob(f"{_curated}/*.hdr") else HDRI_DIR
    hdris = sorted(glob.glob(f"{hdri_dir}/*.hdr")) + sorted(glob.glob(f"{hdri_dir}/*.exr"))
    print(f"[hearth] HDRI dir = {hdri_dir} ({len(hdris)} domes)", flush=True)
    # HEARTH_HDRI must win over any filter, not be silently swallowed by it:
    # forcing a specific dome is a debugging tool, and an override that quietly
    # does nothing when the named file is filtered out wastes a run.
    _forced = os.environ.get("HEARTH_HDRI", "")
    _manifest = Path(hdri_dir) / "manifest.json"
    if _forced or not _manifest.exists():
        pass  # curated dir (no manifest) or forced dome: use hdris as-is
    else:
        # Fallback path (raw pool): keep only kitchen-tagged domes plus their
        # close indoor food-prep/dining neighbours; drop lounge/bedroom/etc. that
        # put the pour somewhere it visibly is not. HEARTH_HDRI_TAGS overrides.
        KITCHEN = {
            t
            for t in os.environ.get(
                "HEARTH_HDRI_TAGS", "kitchen,counter,pantry,dining,kitchenette"
            ).split(",")
            if t
        }
        try:
            entries = json.loads(_manifest.read_text())
            keep = {e["file"] for e in entries if KITCHEN & {t.lower() for t in e.get("tags", [])}}
            kitchens = [h for h in hdris if h.rsplit("/", 1)[-1] in keep]
            if kitchens:
                hdris = kitchens
            print(
                f"[hearth] HDRI kitchen filter: {len(kitchens)} of {len(entries)} manifest entries",
                flush=True,
            )
        except (ValueError, KeyError, TypeError):
            pass  # malformed manifest: keep the unfiltered pool
    dome_prim = stage.GetPrimAtPath("/World/Lights/dome")
    if hdris and dome_prim.IsValid() and "hdri" not in _skip:
        pick = os.environ.get("HEARTH_HDRI", "")
        match = [h for h in hdris if h.endswith(pick)] if pick else []
        path = match[0] if match else hdris[rng.integers(len(hdris))]
        dome = UsdLux.DomeLight(dome_prim)
        dome.CreateTextureFileAttr().Set(Sdf.AssetPath(path))
        dome.CreateIntensityAttr().Set(float(os.environ.get("HEARTH_HDRI_INTENSITY", 1000.0)))
        wired["hdri"] = path.rsplit("/", 1)[-1]
    else:
        wired["hdri"] = f"MISSING ({len(hdris)} found)"

    # --- per-episode key light (ported from lift_cup/events.randomize_key_light) ---
    # Ranges are the lift task's (RandomizationCfg.light_*), which passed its
    # visual QA. This is what stops every episode being lit identically.
    key = stage.GetPrimAtPath("/World/Lights/key")
    if key.IsValid():
        light = UsdLux.SphereLight(key)
        intensity = float(rng.uniform(5_000.0, 80_000.0))
        temp_k = float(rng.uniform(3000.0, 7500.0))
        light.CreateIntensityAttr().Set(intensity)
        light.CreateColorAttr().Set(Gf.Vec3f(*_kelvin_to_rgb(temp_k)))
        jit = rng.uniform(-0.35, 0.35, size=3)
        UsdGeom.XformCommonAPI(key).SetTranslate(
            Gf.Vec3d(0.3 + float(jit[0]), 0.5 + float(jit[1]), table_z + 1.0 + float(jit[2]))
        )
        wired["key_light"] = {"intensity": round(intensity), "temp_k": round(temp_k)}

    # --- PBR sets: one for the floor, a different one for the table ---
    pbr = sorted(glob.glob(f"{PBR_DIR}/*/*_Color.jpg"))
    # Mirror the lift task's selection, which encodes realism-sprint visual QA:
    # wood sets for the floor, and floor-ish sets EXCLUDED from the table because
    # checker tiles read as synthetic on a tabletop (RandomizationCfg
    # .table_material_exclude).
    # Fabric* sets are TABLECLOTHS in the lift task (a randomization axis), not
    # bare tabletops — picking one as the table is why the table rendered pale
    # white. Tiles/WoodFloor are excluded from tables outright (they read as
    # synthetic on a tabletop; RandomizationCfg.table_material_exclude).
    TABLE_EXCLUDE = ("Tiles074", "Tiles101", "WoodFloor")
    TABLECLOTH_PROB = 0.3
    if pbr and "pbr" not in _skip:
        # `WoodFloor*` matches exactly ONE set in the fetched PBR pool, so keying
        # the floor off that prefix pinned every episode to the same boards —
        # visible immediately once six scenes were put side by side. Any Wood* or
        # Tiles* set reads as a plausible floor; the exclusion list already keeps
        # those off the TABLE, which is where they looked synthetic.
        wood = [t for t in pbr if "WoodFloor" in t or "Wood0" in t or "Tiles" in t] or pbr
        cloths = [t for t in pbr if "Fabric" in t]
        table_pool = [
            t for t in pbr if not any(x in t for x in TABLE_EXCLUDE) and "Fabric" not in t
        ] or pbr
        floor_tex = wood[rng.integers(len(wood))]
        tablecloth = bool(cloths) and float(rng.random()) < TABLECLOTH_PROB
        table_tex = (
            cloths[rng.integers(len(cloths))]
            if tablecloth
            else table_pool[rng.integers(len(table_pool))]
        )
        wired["tablecloth"] = tablecloth

        # visual floor just above the physics ground plane (which keeps colliding)
        half = 8.0
        z = table_z - getattr(cfg, "floor_drop", 0.75)
        if "floor" not in _skip:
            gp = stage.GetPrimAtPath("/World/ground")
            if gp.IsValid():
                UsdGeom.Imageable(gp).MakeInvisible()
            floor = UsdGeom.Mesh.Define(stage, "/World/HearthFloor")
            floor.CreatePointsAttr(
                [(-half, -half, z), (half, -half, z), (half, half, z), (-half, half, z)]
            )
            floor.CreateFaceVertexCountsAttr([4])
            floor.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
            floor.CreateExtentAttr([(-half, -half, z - 0.001), (half, half, z + 0.001)])
            UsdShade.MaterialBindingAPI.Apply(floor.GetPrim()).Bind(
                _omnipbr(stage, "/World/Looks/FloorMat", diffuse_tex=floor_tex, scale=(0.35, 0.35))
            )

        tbl = stage.GetPrimAtPath("/World/Table")
        if tbl.IsValid() and "table" not in _skip:
            UsdShade.MaterialBindingAPI.Apply(tbl).Bind(
                _omnipbr(
                    stage,
                    "/World/Looks/TableMat",
                    diffuse_tex=table_tex,
                    scale=(1.5, 1.5),
                    rough=0.5,
                ),
                bindingStrength=UsdShade.Tokens.strongerThanDescendants,
            )
        wired["floor"] = floor_tex.rsplit("/", 1)[-1]
        wired["table"] = table_tex.rsplit("/", 1)[-1]
    else:
        wired["floor"] = wired["table"] = f"MISSING ({PBR_DIR})"

    # --- cups: GLAZED CERAMIC, not flat colour ---
    # The registry cups read as obviously synthetic next to the NVIDIA `sm_mug_*`
    # distractor props (user-spotted). The props are authored assets with real
    # surface response; ours were a flat `diffuse_color_constant` at roughness
    # 0.35, which renders as matte plastic — no highlight anywhere on the body,
    # so the eye gets no shape cue and the cup looks like a flat cutout.
    # Glazed ceramic is a low-roughness dielectric: a tight specular highlight,
    # zero metallic. Roughness is itself an axis (0.10 glossy glaze -> 0.35
    # satin) so the set does not look like one production run.
    # The liquid colour is drawn first and passed in, so a cup can be pushed off
    # it — a brown cup full of coffee reads as an empty cup.
    colours = {}
    avoid = getattr(cfg, "fluid_rgb", None)
    for name in ("SourceCup", "TargetCup"):
        prim = stage.GetPrimAtPath(f"/World/{name}")
        if not prim.IsValid() or "cups" in _skip:
            continue
        for _ in range(8):
            c = (
                float(rng.uniform(0.15, 0.95)),
                float(rng.uniform(0.15, 0.95)),
                float(rng.uniform(0.15, 0.95)),
            )
            if avoid is None or sum((a - b) ** 2 for a, b in zip(c, avoid)) > 0.09:
                break
        rough = float(rng.uniform(0.10, 0.35))
        UsdShade.MaterialBindingAPI.Apply(prim).Bind(
            _omnipbr(
                stage, f"/World/Looks/{name}Mat", color=c, rough=rough, specular=0.6, metallic=0.0
            ),
            bindingStrength=UsdShade.Tokens.strongerThanDescendants,
        )
        colours[name] = [round(v, 3) for v in c]
    wired["cup_colors"] = colours
    wired["cup_finish"] = "ceramic"

    # --- distractor props on the table ---
    # Count is an axis (2-4) rather than always exactly 2, with per-prop scale and
    # yaw. Placement is REJECTION-SAMPLED against two hard constraints, both of
    # which cost a gate run when they were missing:
    #
    # 1. **Pairwise separation.** Props are dynamic rigid bodies. Two of them
    #    spawned overlapping is not a cosmetic problem — PhysX depenetrates them
    #    by launching one, and a mug fired across the table wrecks the episode.
    #    A first cut at 4 props alternated two of them into the SAME y-band and
    #    did exactly this: seed 5 / cup_0000 went from 97.1% transfer to a total
    #    grasp failure (3 timeouts, gripper closing on air).
    # 2. **Arm keep-out.** The measured healthy TCP envelope for this task is
    #    x in [0.29, 0.46], |y| <= 0.17 (bisA trace), and the links sweep wider
    #    than the TCP. Props stay outside |y| < KEEPOUT_Y over the reachable x
    #    range, so they dress the scene without entering the working volume.
    props = sorted(glob.glob(f"{PROPS_DIR}/*.usd"))
    placed = []
    if props and "props" not in _skip:
        lo, hi = getattr(cfg, "n_distractors", (2, 4))
        n = int(rng.integers(lo, hi + 1)) if hi > 0 else 0
        KEEPOUT_Y, MIN_SEP = 0.32, 0.16
        bands = [(KEEPOUT_Y, 0.58), (-0.58, -KEEPOUT_Y)]
        spots = []
        for i in range(n):
            for _ in range(40):
                y0, y1 = bands[i % len(bands)]
                x = float(rng.uniform(0.28, 0.68))
                y = float(rng.uniform(y0, y1))
                if all((x - px) ** 2 + (y - py) ** 2 >= MIN_SEP**2 for px, py in spots):
                    break
            else:
                continue  # crowded draw: place fewer props rather than stack them
            spots.append((x, y))
            p = props[rng.integers(len(props))]
            xf = UsdGeom.Xform.Define(stage, f"/World/Distractor{len(spots) - 1}")
            xf.GetPrim().GetReferences().AddReference(p)
            # TRANSLATE ONLY, and via XformCommonAPI — do not "improve" this.
            # The referenced prop asset carries its OWN xformOpOrder
            # ([translate, rotateXYZ, scale]) which composition brings onto this
            # prim, so the ops already exist here. Calling AddTranslateOp raises
            # ("the xformOp 'xformOp:translate' already exists"), and layering
            # SetScale/SetRotate on top of the reference's ops silently corrupts
            # the transform: it destroyed the entire render (flat teal void, table
            # and cups gone) while physics stayed perfect at 98% transfer.
            # Bisecting add_realism with HEARTH_SKIP pinned it to the props.
            # Prop scale is ALSO the axis week 2 parked after the 100x
            # MultiUsd-scale incident (NOTES 2026-07-15) — twice now that scaling
            # these props has broken something. It stays off.
            UsdGeom.XformCommonAPI(xf).SetTranslate(Gf.Vec3d(x, y, table_z))
            _make_decorative(stage, xf.GetPrim())
            placed.append(f"{p.rsplit('/', 1)[-1]}@({x:.2f},{y:.2f})")
    wired["props"] = placed or f"MISSING ({PROPS_DIR})"

    print(f"[hearth] realism wiring: {wired}", flush=True)

    # Geometry/visibility audit. Added after a render regression where the pour
    # physics was perfect (98% transfer) but the frame showed a teal void: the
    # wiring summary above listed every asset as correctly chosen, because it
    # only reports what was SELECTED, never what the stage ended up containing.
    # Bounding boxes and visibility are the things that actually decide the image.
    import os as _os

    from pxr import UsdGeom as _UG

    for path in (
        "/World/Table",
        "/World/HearthFloor",
        "/World/SourceCup",
        "/World/TargetCup",
        "/World/Robot",
        "/World/Pedestal",
    ):
        prim = stage.GetPrimAtPath(path)
        if not prim.IsValid():
            print(f"[hearth] audit {path:22s} MISSING", flush=True)
            continue
        vis = _UG.Imageable(prim).ComputeVisibility()
        try:
            r = _UG.Imageable(prim).ComputeWorldBound(0, "default").GetRange()
            bb = (
                f"[{r.GetMin()[0]:.2f},{r.GetMin()[1]:.2f},{r.GetMin()[2]:.2f}] -> "
                f"[{r.GetMax()[0]:.2f},{r.GetMax()[1]:.2f},{r.GetMax()[2]:.2f}]"
            )
        except Exception as e:  # noqa: BLE001
            bb = f"bound failed: {e}"
        print(f"[hearth] audit {path:22s} vis={vis} bbox={bb}", flush=True)
    for label, tex in (("floor", wired.get("floor")), ("table", wired.get("table"))):
        cand = [t for t in pbr if t.endswith(str(tex))] if pbr else []
        print(
            f"[hearth] audit tex {label}={tex} exists={bool(cand) and _os.path.exists(cand[0])}",
            flush=True,
        )
    return wired
