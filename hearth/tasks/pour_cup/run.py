"""Run scripted pour episodes (plan-1 Part B, M2).

Assembles: PourScene (Franka + 2 cups + fluid, one PhysX scene, low-level
stepping) + PourController (12-state machine) + Isaac Lab's DifferentialIKController
(pure math — it takes a Jacobian as input, so it works without a ManagerBasedEnv).

    python hearth/tasks/pour_cup/run.py --headless --episodes 1 --smoke

Randomization note: without a ManagerBasedEnv there is no Isaac Lab event
manager, which repo conventions normally require. `randomize_fn` is a pluggable
hook so the chosen approach (adapter over the existing event terms, vs
hand-rolled) is a one-function change, not an architectural one.
"""

import argparse
import os

from isaaclab.app import AppLauncher

from hearth import paths

parser = argparse.ArgumentParser()
parser.add_argument("--episodes", type=int, default=1)
parser.add_argument("--steps", type=int, default=900)
parser.add_argument("--substeps", type=int, default=4)
parser.add_argument(
    "--source_cup", type=str, default=str(paths.CUPS / "cup_0000" / "cup.usd")
)
parser.add_argument(
    "--target_cup", type=str, default=str(paths.CUPS / "cup_0000" / "cup.usd")
)
parser.add_argument("--smoke", action="store_true", help="build + report only, no success gate")
parser.add_argument("--out", type=str, default="/home/ubuntu/gen/pour")
parser.add_argument("--capture_every", type=int, default=25)
parser.add_argument("--tilt_deg", type=float, default=120.0)
parser.add_argument("--hold_s", type=float, default=1.5)
parser.add_argument("--tilt_sign", type=float, default=1.0)
parser.add_argument("--tilt_rate", type=float, default=120.0)
parser.add_argument("--side_pitch", type=float, default=40.0)
parser.add_argument("--side_frac", type=float, default=0.50)  # keep in step with PourCfg
parser.add_argument("--standoff", type=float, default=0.08)  # keep in step with PourCfg
parser.add_argument("--timeout_s", type=float, default=6.0)
parser.add_argument("--top_grasp", action="store_true", help="force the old top-down grasp")
parser.add_argument(
    "--iso_gate",
    action="store_true",
    help="enable isosurface only on capture steps (throughput test)",
)
parser.add_argument("--no_iso", action="store_true", help="disable isosurface entirely")
parser.add_argument(
    "--fill_frac",
    type=float,
    default=None,
    help="fraction of cavity filled; omit to SAMPLE per episode",
)
parser.add_argument("--fill_range", type=float, nargs=2, default=(0.25, 0.70))
parser.add_argument("--seed", type=int, default=0)
parser.add_argument("--no_realism", action="store_true", help="bare scene (debugging only)")
parser.add_argument(
    "--fluid_color",
    type=str,
    default=None,
    help="named drink from fluid.FLUID_COLORS; omit to SAMPLE per episode",
)
parser.add_argument(
    "--cam_jitter",
    type=float,
    default=1.0,
    help="scale on showcase-camera pose jitter (0 = bolted down)",
)
parser.add_argument(
    "--table_depth",
    type=float,
    default=0.75,
    help="tabletop-to-floor drop. 0.05 = the old floating slab",
)
parser.add_argument("--no_pedestal", action="store_true", help="omit the robot plinth")
parser.add_argument(
    "--spill_baseline_step",
    type=int,
    default=150,
    help="step at which pre-pour particle loss is measured and subtracted",
)
parser.add_argument(
    "--n_distractors",
    type=int,
    nargs=2,
    default=(2, 4),
    help="min/max distractor props; 0 0 disables them",
)
parser.add_argument("--record", type=str, default=None, help="dataset dir; enables recording")
parser.add_argument("--cam_res", type=int, default=256)
parser.add_argument(
    "--record_every",
    type=int,
    default=2,
    help="control steps per recorded frame (2 = 30 fps at a 60 Hz control rate)",
)
parser.add_argument(
    "--grip_force",
    type=float,
    default=40.0,
    help="finger max force (N). 200 = Isaac Lab default, ejects tapered cups",
)
parser.add_argument(
    "--no_task_rand",
    action="store_true",
    help="freeze the Phase-3 task axes (pose/scale/mass/friction/cam) at "
    "their known-good gate values — use for reproducible A/B gates",
)
parser.add_argument(
    "--fixed_geometry",
    action="store_true",
    help="freeze ONLY the cup pose/scale/yaw at the tuned values (the pour "
    "controller saturates joint6 when the tilt geometry deviates — "
    "session 8), while still randomizing the SAFE task axes "
    "(mass/friction/camera) plus fill/fluid/appearance/cup-identity. "
    "This is the dataset-generation setting.",
)
parser.add_argument(
    "--source_yaw",
    type=float,
    default=None,
    help="force the source cup yaw (rad), overriding sampling — for diagnosing handle placement",
)
parser.add_argument(
    "--no_reorient", action="store_true", help="disable the stage-1 reorient even for handled cups"
)
parser.add_argument(
    "--posture_gain",
    type=float,
    default=1.0,
    help="null-space posture bias toward the rest pose (0 = off). Keeps "
    "joint6 off its 215-deg limit under task randomization, the "
    "dominant pour-miss failure mode (NOTES item 6)",
)
parser.add_argument(
    "--squeeze",
    type=float,
    default=0.004,
    help="hold this much inside the measured contact gap (m)",
)
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import carb
import omni.kit.app

# fabric OFF so particle state reaches USD (the readback our counts depend on)
omni.kit.app.get_app().get_extension_manager().set_extension_enabled_immediate(
    "omni.physx.fabric", False
)
_s = carb.settings.get_settings()
_s.set("/physics/updateToUsd", True)
_s.set("/physics/updateParticlesToUsd", True)
# CRITICAL: stop Kit's update loop from stepping physics itself. We drive PhysX
# manually via omni.physx, but `simulation_app.update()` (needed to drive the
# render pipeline) ALSO advances simulations — so every rendered frame injected
# an extra, uncontrolled physics step. That is why the same seed+cup gave
# 69% / 0% / 67% transfer at ~0 / 325 / 650 render updates, and why heavily
# rendered reel episodes scored ~half what the unrendered gate measured.
_s.set("/app/player/playSimulations", False)

import json

import numpy as np
import omni.replicator.core as rep
import torch
from isaaclab.controllers import DifferentialIKController, DifferentialIKControllerCfg
from isaaclab_assets.robots.franka import FRANKA_PANDA_HIGH_PD_CFG
from PIL import Image
from pxr import Gf

from hearth.tasks.pour_cup.controller import HOLD as HOLD_STATE
from hearth.tasks.pour_cup.controller import LIFT as LIFT_STATE
from hearth.tasks.pour_cup.controller import (
    RO_BASE,
    STATE_NAMES,
    PourCfg,
    PourController,
    state_name,
)
from hearth.tasks.pour_cup.controller import TILT as TILT_STATE
from hearth.tasks.pour_cup.fluid import FLUID_COLORS, sample_fluid_color
from hearth.tasks.pour_cup.scene import (
    GRIPPER_CLOSED_M as GRIPPER_CLOSED,
)
from hearth.tasks.pour_cup.scene import (
    GRIPPER_OPEN_M as GRIPPER_OPEN,
)
from hearth.tasks.pour_cup.scene import (
    TCP_OFFSET as scene_cfg_tcp,
)
from hearth.tasks.pour_cup.scene import (
    PourScene,
    PourSceneCfg,
    _cup_params,
)
from hearth.tasks.pour_cup.stages import lift_succeeded, pour_succeeded


def _cup_h(usd: str, scale: float = 1.0) -> float:
    return float(_cup_params(usd).get("height_m", 0.10)) * scale


def _grip_closed_m(usd: str, scale: float, grasp_frac: float, squeeze: float = 0.004) -> float:
    """Per-finger closed target sized to the CUP, not to zero.

    UNUSED / DO NOT ENABLE AS-IS. Motivation was real (cup_0002 squirted out of a
    fully-closed grip, gap=0.000 mid-pour, and toppled), but this estimate is
    WRONG: it interpolates base->top radius linearly and ignores `bulge_frac`, so
    on convex cups it under-estimates the width. cup_0000's measured hold gap is
    0.054 m vs 0.048 m estimated, and commanding that crushed the one cup that
    worked (72% -> 0%). Fix the radius model (include the bulge, or probe the
    contact gap at CLOSE) before re-enabling.
    """
    p = _cup_params(usd)
    br = float(p.get("base_radius_m", 0.04)) * scale
    tr = float(p.get("top_radius_m", 0.04)) * scale
    r = br + (tr - br) * grasp_frac  # radius at the grasp height
    return max(0.0, (2.0 * r - squeeze) / 2.0)


def main():
    dt = 1.0 / (60.0 * args.substeps)
    rng = np.random.default_rng(args.seed)
    fill = args.fill_frac if args.fill_frac is not None else float(rng.uniform(*args.fill_range))
    # liquid colour: an episode axis like fill and the scene draw. Named drinks,
    # not uniform RGB — see fluid.FLUID_COLORS for why.
    if args.fluid_color:
        fluid_name, fluid_rgb = args.fluid_color, FLUID_COLORS[args.fluid_color]
    else:
        fluid_name, fluid_rgb = sample_fluid_color(rng)

    # --- Phase 3: task-fidelity randomization (the axes that change the TASK, not
    # just the look). Every appearance axis was already randomized; cup pose,
    # scale, mass, friction and the dataset cameras were FIXED, so a policy would
    # generalize over wallpaper but not over where the cup is or how big it is.
    # Ranges mirror lift_cup/randomization.py. Sampled from the SAME seeded rng so
    # a batch seed fully determines the episode; --no_task_rand freezes them for
    # reproducible gates. Base poses keep the source graspable and the target
    # under the pour arc; jitter is small so the grasp geometry stays reachable.
    # Pose randomization is COHERENT, not independent-per-cup. Jittering the
    # source and target each by +-0.03 changes the source->target vector by up to
    # ~+-25 deg in direction and ~+-25% in distance, which flips the DLS-IK branch
    # during the tilt: joint6 climbs into its 215-deg limit, the effective tilt
    # saturates below the ~110-deg pour cliff and the liquid misses the target
    # (verified session 8 — the dominant failure). Instead translate the whole
    # PAIR around the counter and vary the pour axis only slightly, preserving the
    # 0.24 m separation and near-+y direction the pour is tuned for. This is also
    # the physically sensible model — you place a pour SETUP somewhere on the
    # counter, you do not scatter the two cups independently.
    import math as _math

    if args.no_task_rand:
        src_xy, tgt_xy = (0.45, -0.12), (0.45, 0.12)
        src_yaw, cup_scale = 0.0, 0.65
        cup_mass, stat_fric, dyn_fric = 0.3, 1.0, 0.8
    elif args.fixed_geometry:
        # Geometry frozen at the tuned config (the pour only reliably completes
        # here); SAFE physics axes still randomized so the set is not monotone.
        # source YAW IS randomized: it is cosmetic for handleless cups (solids of
        # revolution) and, for handled cups, the reorient stage turns the handle
        # to the clear side before the pour — so a random initial handle position
        # is realistic AND exercises the reorient.
        src_xy, tgt_xy = (0.45, -0.12), (0.45, 0.12)
        cup_scale = 0.65
        src_yaw = float(rng.uniform(-_math.pi, _math.pi))
        cup_mass = float(rng.uniform(0.25, 0.40))  # narrow: grasp is 40 N force-limited
        stat_fric = float(rng.uniform(0.9, 1.15))
        dyn_fric = float(rng.uniform(0.7, 0.95))
    else:
        cx = 0.45 + float(rng.uniform(-0.04, 0.04))
        cy = 0.0 + float(rng.uniform(-0.03, 0.03))
        sep = 0.12  # fixed half-separation (0.24 m apart)
        ang = _math.pi / 2 + float(rng.uniform(-0.17, 0.17))  # pour axis ~+y, +-10 deg
        dx, dy = sep * _math.cos(ang), sep * _math.sin(ang)
        src_xy = (cx - dx, cy - dy)
        tgt_xy = (cx + dx, cy + dy)
        src_yaw = float(rng.uniform(-0.5, 0.5))  # rad; grasp is yaw-aware
        cup_scale = float(rng.uniform(0.55, 0.72))
        cup_mass = float(rng.uniform(0.2, 0.5))
        stat_fric = float(rng.uniform(0.7, 1.3))
        dyn_fric = float(rng.uniform(0.5, 1.1))
    if args.source_yaw is not None:
        src_yaw = float(args.source_yaw)  # diagnostic override
    print(
        f"[run_pour] task_rand src_xy={tuple(round(v, 3) for v in src_xy)} "
        f"tgt_xy={tuple(round(v, 3) for v in tgt_xy)} yaw={src_yaw:.2f} "
        f"scale={cup_scale:.3f} mass={cup_mass:.3f} "
        f"fric=({stat_fric:.2f},{dyn_fric:.2f})",
        flush=True,
    )

    scene_cfg = PourSceneCfg(
        fill_frac=fill,
        realism=not args.no_realism,
        realism_seed=args.seed,
        robot_usd=FRANKA_PANDA_HIGH_PD_CFG.spawn.usd_path,
        source_cup_usd=args.source_cup,
        target_cup_usd=args.target_cup,
        fluid_color_name=fluid_name,
        fluid_rgb=fluid_rgb,
        floor_drop=args.table_depth,
        pedestal=not args.no_pedestal,
        n_distractors=tuple(args.n_distractors),
        source_xy=src_xy,
        target_xy=tgt_xy,
        source_yaw=src_yaw,
        cup_scale=cup_scale,
        cup_mass_kg=cup_mass,
        static_friction=stat_fric,
        dynamic_friction=dyn_fric,
    )
    scene_cfg.fluid.color = fluid_rgb
    print(f"[run_pour] fluid = {fluid_name} {tuple(round(c, 3) for c in fluid_rgb)}", flush=True)
    if args.no_iso:
        scene_cfg.fluid.isosurface = False
    scene = PourScene(scene_cfg, device=args.device).build().start(dt)
    scene.set_grip_force(args.grip_force)
    if args.iso_gate:
        scene.set_isosurface(False)

    from isaaclab.utils.math import quat_apply

    # Derive the device from the physics tensors themselves rather than assuming
    # --device matches: everything downstream must live where the views live.
    tcp0, q0, _, _ = scene.ee_state()
    dev = tcp0.device
    print(f"[run_pour] tensor device = {dev}", flush=True)

    ik = DifferentialIKController(
        DifferentialIKControllerCfg(command_type="pose", use_relative_mode=False, ik_method="dls"),
        num_envs=1,
        device=str(dev),
    )
    ctrl = PourController(
        PourCfg(
            tilt_deg=args.tilt_deg,
            hold_s=args.hold_s,
            tilt_sign=args.tilt_sign,
            tilt_rate_dps=args.tilt_rate,
            side_grasp=not args.top_grasp,
            side_pitch_deg=args.side_pitch,
            side_grasp_frac=args.side_frac,
            pre_grasp_standoff=args.standoff,
            timeout_s=args.timeout_s,
        ),
        num_envs=1,
        dt=1.0 / 60.0,
        device=dev,
    )

    # rest pose for the null-space posture term (7 arm joints; joint6 uses the
    # pour start value, not the lift default — see POUR_START_JOINT6)
    from hearth.tasks.pour_cup.scene import DEFAULT_JOINT_POS, POUR_START_JOINT6

    q_rest = torch.tensor(
        [[POUR_START_JOINT6 if nm == "panda_joint6" else v for nm, v in DEFAULT_JOINT_POS.items()]],
        device=dev,
    )  # (1, 7)
    _I7 = torch.eye(7, device=dev)
    _I6 = torch.eye(6, device=dev)

    src_h = torch.tensor([_cup_h(args.source_cup, scene_cfg.cup_scale)], device=dev)
    tgt_h = torch.tensor([_cup_h(args.target_cup, scene_cfg.cup_scale)], device=dev)
    src_handle = torch.tensor(
        [bool(_cup_params(args.source_cup).get("has_handle", False))], device=dev
    )
    ctrl.set_cup_meta(torch.tensor([0], device=dev), src_h, tgt_h, src_handle)
    print(
        f"[run_pour] source cup has_handle={bool(src_handle[0])} "
        f"handle_aware={ctrl.cfg.handle_aware}",
        flush=True,
    )
    ctrl.grasp_quat[:] = q0  # sensible default until CLOSE freezes the real one

    # Stage 1 REORIENT: read the settled cup pose and decide whether the handle
    # must be turned away from the target before the pour. Handleless cups and
    # already-clear handles skip the stage (start straight at HOME).
    ctrl.cfg.reorient_enable = not args.no_reorient
    _sp0, _sq0 = scene.body_pose("/World/SourceCup")
    _tp0, _ = scene.body_pose("/World/TargetCup")
    _needs = ctrl.set_reorient_target(
        torch.tensor(_sq0, device=dev).unsqueeze(0),
        torch.tensor(_tp0, device=dev).unsqueeze(0),
        torch.tensor(_sp0, device=dev).unsqueeze(0),
    )
    ctrl.reset_idx(torch.tensor([0], device=dev))
    print(
        f"[run_pour] reorient: needs={bool(_needs[0])} "
        f"twist={float(np.degrees(ctrl.ro_twist_target[0])):.1f} deg "
        f"start={state_name(int(ctrl.state[0]))}",
        flush=True,
    )

    print(
        f"POUR_SCENE_READY particles={scene.n_particles} "
        f"tcp={np.round(tcp0[0].cpu().numpy(), 3).tolist()} "
        f"in_target={scene.in_target()} spilled={scene.spilled()}",
        flush=True,
    )

    # render: the numbers alone hid a mis-framed camera earlier today, so look
    from pathlib import Path

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    # Showcase camera. It used to be bolted to one pose, so every episode framed
    # identically and the reel read as one long shot of the same rig. Jitter the
    # eye AND the aim point (aim jitter is what changes the framing; moving only
    # the eye while still looking at a fixed point barely reads on camera).
    # Phase 1a: the cam used to aim at z=0.1 (the tabletop), so it looked steeply
    # DOWN and the floor filled the frame while the kitchen HDRI was a thin strip.
    # Lower the eye a touch and raise the aim to counter height (~0.32) so the view
    # is nearer horizontal: the pour sits in the lower-middle and the backdrop
    # fills the upper frame. HEARTH_CAM_AIM_Z tunes it by eye without a reinstall.
    _cj = args.cam_jitter
    _aim_z = float(os.environ.get("HEARTH_CAM_AIM_Z", "0.32"))
    _eye = (
        1.45 + float(rng.uniform(-0.18, 0.18)) * _cj,
        -1.15 + float(rng.uniform(-0.18, 0.18)) * _cj,
        0.82 + float(rng.uniform(-0.08, 0.08)) * _cj,
    )
    _aim = (
        0.45 + float(rng.uniform(-0.05, 0.05)) * _cj,
        0.0 + float(rng.uniform(-0.05, 0.05)) * _cj,
        _aim_z + float(rng.uniform(-0.03, 0.03)) * _cj,
    )
    print(
        f"[run_pour] showcase cam eye={tuple(round(v, 3) for v in _eye)} "
        f"aim={tuple(round(v, 3) for v in _aim)}",
        flush=True,
    )
    cam = rep.create.camera(position=_eye, look_at=_aim)
    rp = rep.create.render_product(cam, (640, 480))
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach(rp)

    # --- dataset cameras: one fixed table view, one wrist view on the hand ---
    recorder = None
    if args.record:
        from pxr import UsdGeom as _UG

        from hearth.data.recorder import EpisodeRecorder

        res = (args.cam_res, args.cam_res)
        # Phase 3: jitter the DATASET cameras too. They were bolted to one pose,
        # so every training frame framed the scene identically — a policy would
        # overfit the exact viewpoint. Ranges match lift_cup (RandomizationCfg
        # cam_pos_jitter_m 0.03, cam_rot_jitter_deg 3.0). --no_task_rand freezes.
        _cjit = 0.0 if args.no_task_rand else 1.0
        _fj = rng.uniform(-0.03, 0.03, size=3) * _cjit
        _fa = rng.uniform(-0.02, 0.02, size=3) * _cjit
        front = rep.create.camera(
            position=(1.05 + float(_fj[0]), -0.75 + float(_fj[1]), 0.72 + float(_fj[2])),
            look_at=(0.45 + float(_fa[0]), 0.0 + float(_fa[1]), 0.10 + float(_fa[2])),
        )
        rp_front = rep.create.render_product(front, res)
        a_front = rep.AnnotatorRegistry.get_annotator("rgb")
        a_front.attach(rp_front)

        # wrist cam: authored UNDER panda_hand so it rides with the gripper
        wrist_path = "/World/Robot/panda_hand/wrist_cam"
        wc = _UG.Camera.Define(scene.stage, wrist_path)
        # panda_hand's +z points at the fingers (TCP is +0.107 z). A camera AT
        # (0,0,0.05) sits BETWEEN the fingers and films gripper interior — the
        # audit flagged 83-87% identical frames on every episode. Mount it behind
        # and to one side, looking forward past the fingers at the grasp point.
        # Small mount jitter so the wrist view varies episode-to-episode too.
        _wj = rng.uniform(-0.01, 0.01, size=3) * _cjit
        _wr = rng.uniform(-3.0, 3.0, size=3) * _cjit
        _UG.XformCommonAPI(wc).SetTranslate(
            Gf.Vec3d(0.0 + float(_wj[0]), -0.09 + float(_wj[1]), -0.05 + float(_wj[2]))
        )
        _UG.XformCommonAPI(wc).SetRotate(
            Gf.Vec3f(-25.0 + float(_wr[0]), 180.0 + float(_wr[1]), 0.0 + float(_wr[2]))
        )
        rp_wrist = rep.create.render_product(wrist_path, res)
        a_wrist = rep.AnnotatorRegistry.get_annotator("rgb")
        a_wrist.attach(rp_wrist)

        recorder = EpisodeRecorder(
            args.record,
            num_envs=1,
            fps=int(round(60 / args.record_every)),
            task="pour_cup",
            camera_names=["front", "wrist"],
        )
        print(
            f"[run_pour] recording -> {args.record} "
            f"@{int(round(60 / args.record_every))} fps, {args.cam_res}px",
            flush=True,
        )

    grip_closed = _grip_closed_m(args.source_cup, scene_cfg.cup_scale, ctrl.cfg.grasp_axis_frac)
    print(
        f"[run_pour] gripper closed target = {grip_closed:.4f} m/finger "
        f"(gap {2 * grip_closed:.4f} m)",
        flush=True,
    )

    import time

    _t0 = time.time()
    cup_z0 = float(scene.body_pose("/World/SourceCup")[0][2])
    lift_snap = {}  # metrics sampled when the controller LEAVES the lift stage
    bal_baseline = [None]  # particle balance before the pour (settling loss)
    prev_state = [0]
    contact_gap = [0.0]  # latched finger gap at first contact with the cup
    last_gap = [1.0]
    stall_n = [0]
    homing = [0]  # steps left in the smooth arm-home after a reorient

    off = torch.tensor(scene_cfg_tcp, device=dev).unsqueeze(0)
    for i in range(args.steps):
        tcp, ee_quat, jac, q_arm = scene.ee_state()
        sp, sq = scene.body_pose("/World/SourceCup")
        tp, _ = scene.body_pose("/World/TargetCup")
        # Smooth arm-home between the reorient stage and the pour. The pour's IK
        # misbehaves if it starts the tilt from the contorted post-reorient
        # posture, so drive the arm back to the pour rest pose over a window of
        # steps (NOT a teleport — that would spike the audit's EE-step check).
        # The controller stays frozen at HOME here, whose action echoes the
        # current EE pose, so recorded frames stay alignment-clean.
        if homing[0] > 0:
            homing[0] -= 1
            scene.set_targets(q_rest[0], GRIPPER_OPEN)
            if recorder is not None and i % args.record_every == 0:
                simulation_app.update()
                f_im, w_im = a_front.get_data(), a_wrist.get_data()
                if f_im is not None and getattr(f_im, "size", 0) and w_im is not None:
                    q_all = scene.art_view.get_dof_positions()[0].cpu().numpy()
                    st = np.concatenate(
                        [q_all, tcp[0].cpu().numpy(), ee_quat[0].cpu().numpy()]
                    ).astype(np.float32)
                    hold = np.concatenate(
                        [tcp[0].cpu().numpy(), ee_quat[0].cpu().numpy(), [1.0]]
                    ).astype(np.float32)  # HOME hold, gripper open
                    recorder.add_frames(
                        rgb={
                            "front": np.asarray(f_im)[None, :, :, :3].astype(np.uint8),
                            "wrist": np.asarray(w_im)[None, :, :, :3].astype(np.uint8),
                        },
                        state=st[None, :],
                        action=hold[None, :],
                        extras={
                            "ctrl_state": np.array([0], dtype=np.int64),
                            "in_target": np.array([scene.in_target()], dtype=np.int64),
                            "spilled": np.array([scene.spilled()], dtype=np.int64),
                        },
                    )
            scene.step(args.substeps)
            continue
        src_pos = torch.tensor(sp, device=dev).unsqueeze(0)
        src_quat = torch.tensor(sq, device=dev).unsqueeze(0)
        tgt_pos = torch.tensor(tp, device=dev).unsqueeze(0)

        act = ctrl.compute(tcp, src_pos, src_quat, tgt_pos)  # (1, 8)
        des_tcp, des_quat, grip = act[:, :3], act[:, 3:7], act[:, 7]
        # IK drives the HAND body, so convert the TCP target back to a hand target
        des_hand = des_tcp - quat_apply(des_quat, off)
        ik.set_command(torch.cat([des_hand, des_quat], dim=-1))
        q_des = ik.compute(tcp - quat_apply(ee_quat, off), ee_quat, jac, q_arm)
        # Null-space posture bias, ACTIVE ONLY DURING TILT/HOLD. The DLS IK has no
        # redundancy resolution, so the Franka's 1 extra DOF drifts — under task
        # randomization it drifts joint6 UP into its 215-deg limit during the tilt,
        # saturating the effective pour angle below the ~110-deg cliff so the
        # liquid misses the target (the dominant Phase-3 failure). Project a pull
        # toward the rest pose into the Jacobian null space (I - J+ J): it nudges
        # the redundant DOF back toward nominal WITHOUT moving the commanded EE
        # pose. Gated to TILT/HOLD because during the REACH the arm is far from
        # rest by design, and biasing there fights the grasp (seed 5: 3 timeouts).
        if args.posture_gain > 0.0 and int(ctrl.state[0]) in (TILT_STATE, HOLD_STATE):
            J = jac[0]  # (6, 7)
            Jt = J.transpose(0, 1)
            Jpinv = Jt @ torch.linalg.inv(J @ Jt + 1e-4 * _I6)  # (7, 6)
            Nproj = _I7 - Jpinv @ J  # (7, 7)
            q_bias = Nproj @ (args.posture_gain * (q_rest[0] - q_arm[0]))
            q_des = q_des + q_bias.unsqueeze(0)
        # Gripper close target, measured rather than predicted.
        # Commanding fully-shut squeezes tapered cups until they wedge out
        # (cup_0002: gap -> 0.000 mid-pour, cup dropped). Predicting the cup
        # width from registry params FAILED — the linear base->top interpolation
        # ignores `bulge_frac` and over-squeezed cup_0000 from 72% to 0%. So:
        # close under force until the fingers STOP on the cup, latch that gap,
        # then hold slightly inside it.
        if float(grip[0]) > 0:
            gripper_m = GRIPPER_OPEN
            contact_gap[0] = 0.0
        elif True:
            gripper_m = GRIPPER_CLOSED  # full close; --grip_force limits the squeeze
        else:
            gap_now = scene.measure_grip_gap()
            if contact_gap[0] == 0.0:
                # Two guards, both needed. The fingers take a few steps to even
                # start moving, so "not decreasing" is TRUE on the first closing
                # step — latching then freezes the grip fully OPEN (0.08) and the
                # cup is never grasped. Require (a) the gripper has actually
                # travelled, and (b) it has stalled for several consecutive steps.
                started = gap_now < (2 * GRIPPER_OPEN) - 0.008
                stalled = gap_now > last_gap[0] - 1e-5
                stall_n[0] = stall_n[0] + 1 if (started and stalled) else 0
                if started and stall_n[0] >= 3:
                    contact_gap[0] = gap_now  # fingers stopped: on the cup
                    gripper_m = max(0.0, (gap_now - args.squeeze) / 2.0)
                else:
                    gripper_m = GRIPPER_CLOSED  # keep closing
            else:
                gripper_m = max(0.0, (contact_gap[0] - args.squeeze) / 2.0)
            last_gap[0] = gap_now
        scene.set_targets(q_des, gripper_m)

        if recorder is not None and i % args.record_every == 0:
            simulation_app.update()
            f_im, w_im = a_front.get_data(), a_wrist.get_data()
            if f_im is not None and getattr(f_im, "size", 0) and w_im is not None:
                q_all = scene.art_view.get_dof_positions()[0].cpu().numpy()
                st = np.concatenate([q_all, tcp[0].cpu().numpy(), ee_quat[0].cpu().numpy()]).astype(
                    np.float32
                )
                recorder.add_frames(
                    rgb={
                        "front": np.asarray(f_im)[None, :, :, :3].astype(np.uint8),
                        "wrist": np.asarray(w_im)[None, :, :, :3].astype(np.uint8),
                    },
                    state=st[None, :],
                    action=act[0].cpu().numpy().astype(np.float32)[None, :],
                    extras={
                        "ctrl_state": np.array([int(ctrl.state[0])], dtype=np.int64),
                        "in_target": np.array([scene.in_target()], dtype=np.int64),
                        "spilled": np.array([scene.spilled()], dtype=np.int64),
                    },
                )

        if i == args.spill_baseline_step:
            # fluid has settled, cup not yet lifted: this is the pre-pour floor
            bal_baseline[0] = scene.particle_report()
            print(f"SPILL_BASELINE step={i} " + json.dumps(bal_baseline[0]), flush=True)

        st_now = int(ctrl.state[0])
        if prev_state[0] >= RO_BASE > st_now:
            # reorient just handed off to the pour. The arm is left in whatever
            # posture the reorient ended in, and starting the pour's IK from there
            # sends the tilt into a bad branch (the cup gets flung off). The cup is
            # already placed and released, so smoothly drive the arm back to the
            # clean pour start pose (handled at the top of the loop) before the
            # pour proceeds — the same configuration the handleless pours use.
            homing[0] = 70
            print(
                f"[run_pour] reorient->pour: smooth home ({homing[0]} steps) at step {i}",
                flush=True,
            )
        if prev_state[0] <= LIFT_STATE < st_now < RO_BASE and not lift_snap:
            # end of the LIFT stage: this is where lift success must be judged,
            # (< RO_BASE so the init(0)->reorient(20) jump does not trip it)
            # NOT at episode end (RETREAT reopens the gripper and REPLACE puts
            # the cup back, so end-of-episode readings always look like failure)
            lift_snap["cup_z"] = float(scene.body_pose("/World/SourceCup")[0][2])
            lift_snap["gap"] = scene.measure_grip_gap()
        prev_state[0] = st_now

        scene.step(args.substeps)
        if i % args.capture_every == 0:
            if args.iso_gate:
                scene.set_isosurface(True)
                scene.step(1)  # let the surface build before we look
            simulation_app.update()
            im = rgb.get_data()
            if im is not None and getattr(im, "size", 0):
                Image.fromarray(np.asarray(im)[:, :, :3].astype(np.uint8)).save(
                    outdir / f"f_{i:04d}.png"
                )
            if args.iso_gate:
                scene.set_isosurface(False)
        if i % 100 == 0:
            # is the cup actually IN THE HAND? if src stays put while tcp moves,
            # the grasp failed and everything downstream is meaningless
            _q = scene.art_view.get_dof_positions()[0]
            grip_gap = float(_q[7]) * 2
            tilt = float(
                np.degrees(np.arccos(np.clip(1.0 - 2.0 * (sq[1] ** 2 + sq[2] ** 2), -1.0, 1.0)))
            )
            # Phase 1b: joints 6 (idx 5) and 7 (idx 6) in degrees. With the side
            # grasp the tilt should be a joint7 ROLL; if joint6 is NOT pinned near
            # its limit during TILT, the POUR_START_JOINT6 override is vestigial.
            j6 = float(np.degrees(_q[5].cpu()))
            j7 = float(np.degrees(_q[6].cpu()))
            cyaw = float(
                np.degrees(
                    np.arctan2(
                        2.0 * (sq[0] * sq[3] + sq[1] * sq[2]), 1.0 - 2.0 * (sq[2] ** 2 + sq[3] ** 2)
                    )
                )
            )
            print(
                f"  step {i:4d}: state={state_name(int(ctrl.state[0])):10s} "
                f"tcp={np.round(tcp[0].cpu().numpy(), 3).tolist()} "
                f"src={np.round(sp, 3).tolist()} src_tilt={tilt:5.1f} cyaw={cyaw:6.1f} "
                f"j6={j6:6.1f} j7={j7:6.1f} "
                f"gap={grip_gap:.3f} in_tgt={scene.in_target():4d} "
                f"spill={scene.spilled():4d}",
                flush=True,
            )

    lift_ok, lift_ev = lift_succeeded(
        lift_snap.get("cup_z", float(sp[2])), cup_z0, lift_snap.get("gap", scene.measure_grip_gap())
    )
    bal = scene.particle_report()
    # SPILL IS A DELTA, NOT A LEVEL. Settling ejects a few particles over the cup
    # rim before the robot has touched anything: cup_0000 loses 18 of 621 (2.9%)
    # every single time, identical in runs where the grasp failed and the cup
    # never moved. Reporting the raw level would charge the controller for that,
    # and a "spill <= 2%" success bar would then fail 100% of episodes on an
    # artifact. Subtract the pre-pour level so the number means "mess the POUR
    # made". `spill_baseline_frac` is recorded too — if it ever grows, the fill
    # geometry regressed and that should be visible rather than absorbed.
    base = bal_baseline[0] or {}
    spill_n = max(0, bal["on_table"] - int(base.get("on_table", 0)))
    pour_ok, pour_ev = pour_succeeded(scene.in_target(), spill_n, scene.n_particles)
    bal["spill_baseline"] = int(base.get("on_table", 0))
    bal["spill_delta"] = spill_n
    bal["spill_delta_frac"] = round(spill_n / max(1, bal["n"]), 4)
    print("PARTICLE_BALANCE " + json.dumps(bal), flush=True)
    print(
        "STAGE_RESULT "
        + json.dumps(
            {
                "bal_in_source": bal["in_source_frac"],
                "bal_on_table": bal["on_table_frac"],
                "spill_baseline_frac": round(bal["spill_baseline"] / max(1, bal["n"]), 4),
                "bal_elsewhere": bal["elsewhere_frac"],
                "seed": args.seed,
                "fill_frac": round(fill, 3),
                "fluid_color": fluid_name,
                "source_cup": Path(args.source_cup).parent.name,
                "cup_scale": round(cup_scale, 3),
                "cup_mass_kg": round(cup_mass, 3),
                "src_yaw": round(src_yaw, 2),
                "dyn_fric": round(dyn_fric, 2),
                "has_handle": bool(src_handle[0]),
                "lift_success": lift_ok,
                **lift_ev,
                "pour_success": pour_ok,
                **pour_ev,
                "timeouts": int(ctrl.timeouts[0]),
            }
        ),
        flush=True,
    )
    if recorder is not None:
        recorder.flush(
            0,
            success=bool(pour_ok),
            params={
                "task": "pour_cup",
                "seed": args.seed,
                "fill_frac": round(fill, 3),
                "fluid_color": fluid_name,
                "fluid_rgb": [round(c, 3) for c in fluid_rgb],
                "source_cup": Path(args.source_cup).parent.name,
                "target_cup": Path(args.target_cup).parent.name,
                "has_handle": bool(src_handle[0]),
                "cup_scale": round(scene_cfg.cup_scale, 3),
                # Phase 3 task-fidelity axes, recorded so the set is filterable by them
                "source_xy": [round(v, 3) for v in src_xy],
                "target_xy": [round(v, 3) for v in tgt_xy],
                "source_yaw": round(src_yaw, 3),
                "cup_mass_kg": round(cup_mass, 3),
                "static_friction": round(stat_fric, 3),
                "dynamic_friction": round(dyn_fric, 3),
                "task_rand": not args.no_task_rand,
                "tilt_deg": args.tilt_deg,
                "tilt_rate_dps": args.tilt_rate,
                "hold_s": args.hold_s,
                "substeps": args.substeps,
                "n_particles": scene.n_particles,
                "lift_success": bool(lift_ok),
                "pour_success": bool(pour_ok),
                **lift_ev,
                **pour_ev,
                "timeouts": int(ctrl.timeouts[0]),
                # full end-of-episode particle balance so the spill/outcome labels are
                # reconstructable offline if the bands change (Phase 4 item 2). The
                # per-step balance is too costly (classify every frame); the final
                # counts + the pre-pour baseline are enough to recompute the delta.
                "bal_in_source": bal["in_source"],
                "bal_in_target": bal["in_target"],
                "bal_on_table": bal["on_table"],
                "bal_elsewhere": bal["elsewhere"],
                "spill_baseline_n": bal["spill_baseline"],
                "spill_delta_n": bal["spill_delta"],
                "spill_delta_frac": bal["spill_delta_frac"],
                "posture_gain": args.posture_gain,
            },
        )
        recorder.close()
        print(f"POUR_RECORDED dir={args.record}", flush=True)

    print(f"POUR_TIMING sim_seconds={time.time() - _t0:.1f} steps={args.steps}", flush=True)
    print(
        f"POUR_DONE state={state_name(int(ctrl.state[0]))} "
        f"in_target={scene.in_target()} spilled={scene.spilled()} "
        f"of {scene.n_particles} timeouts={int(ctrl.timeouts[0])}",
        flush=True,
    )


if __name__ == "__main__":
    main()
    simulation_app.close()
