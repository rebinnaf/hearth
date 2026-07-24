"""Run scripted grasp episodes on Hearth-Lift-Cup-v0 and report the success rate.

Day 4 gate:  python hearth/tasks/lift_cup/run.py --headless --num_envs 1 --episodes 5 --fixed
Day 5 gate:  python hearth/tasks/lift_cup/run.py --headless --num_envs 8 --episodes 20
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Scripted cup-grasp episodes with success logging.")
parser.add_argument("--task", type=str, default=None, help="gym id (default: derived from --robot)")
parser.add_argument(
    "--robot",
    type=str,
    default="franka",
    choices=["franka", "so101"],
    help="which arm: selects the task variant + controller (so101 is spawn-only, M2)",
)
parser.add_argument(
    "--smoke",
    action="store_true",
    help="spawn-only smoke: reset + step zero actions + assert the arm stays finite/bounded "
    "(the SO-101 M2 gate; no grasp — that is epic M3). Forced on for --robot so101.",
)
parser.add_argument("--num_envs", type=int, default=1)
parser.add_argument("--episodes", type=int, default=5, help="total episodes across all envs")
parser.add_argument("--fixed", action="store_true", help="disable cup spawn randomization")
parser.add_argument(
    "--video", type=str, default=None, help="record MP4s of the episodes into this folder"
)
parser.add_argument(
    "--record",
    type=str,
    default=None,
    help="record episodes as pipeline intermediates into this folder (stage 1 of 2; see hearth/data/)",
)
parser.add_argument(
    "--record_depth", action="store_true", help="also record float16 depth into the intermediates"
)
parser.add_argument(
    "--fail_frac",
    type=float,
    default=0.0,
    help="fraction of episodes given an injected failure (offset/early-release/shallow, evenly split)",
)
parser.add_argument(
    "--side_frac",
    type=float,
    default=0.0,
    help="fraction of episodes using a side grasp (plan-1A trajectory diversity)",
)
parser.add_argument(
    "--speed_jitter", action="store_true", help="per-episode approach-speed scale 0.7-1.3"
)
parser.add_argument(
    "--pause_prob",
    type=float,
    default=0.0,
    help="chance of one injected pause at PRE_GRASP/DESCEND arrival",
)
parser.add_argument(
    "--cam_res",
    type=int,
    default=0,
    help="square camera resolution override (default: CamCfg, 256; 512 for showcase sets)",
)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
# derive the gym id from --robot when --task is not given; SO-101 has no scripted
# grasp controller yet (epic M3), so it only runs the spawn smoke.
if args_cli.task is None:
    args_cli.task = "Hearth-Lift-Cup-SO101-v0" if args_cli.robot == "so101" else "Hearth-Lift-Cup-v0"
if args_cli.robot == "so101":
    args_cli.smoke = True
if args_cli.cam_res:
    import os

    # must land before parse_env_cfg instantiates the env cfg
    os.environ["HEARTH_CAM_RES"] = str(args_cli.cam_res)
if args_cli.video and args_cli.record:
    parser.error("--video and --record are mutually exclusive")
if args_cli.video or args_cli.record:
    args_cli.enable_cameras = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json

import gymnasium as gym
import torch
from isaaclab_tasks.utils import parse_env_cfg

import hearth.tasks  # noqa: F401
from hearth.data.outcome import classify_episode
from hearth.data.recorder import EpisodeRecorder
from hearth.robots import ROBOTS
from hearth.scene.events import param_store
from hearth.tasks.lift_cup.success import SuccessCfg, SuccessTracker

# the scripted grasp controller is Franka-only (SO-101's is epic M3); import it
# only on the Franka path so a missing/stub SO-101 controller can't break the smoke.
if args_cli.robot == "franka":
    from hearth.tasks.lift_cup.franka.controller import CLOSE, HOME, GraspCfg, GraspController


def spawn_smoke(env, steps: int = 60):
    """M2 spawn-only gate: reset + hold zero actions; assert the arm stays finite
    and bounded (joint limits keep a spawned-but-idle arm from exploding). Proves
    the env constructs, resets, and steps end-to-end — not that it grasps."""
    device = env.unwrapped.device
    num_envs = env.unwrapped.num_envs
    act_dim = env.unwrapped.action_manager.total_action_dim
    robot = env.unwrapped.scene["robot"]
    for _ in range(steps):
        env.step(torch.zeros((num_envs, act_dim), device=device))
    q = robot.data.joint_pos
    qmax = float(q.abs().max())
    ok = bool(torch.isfinite(q).all()) and qmax < 1e3
    print(
        f"[so101-smoke] steps={steps} envs={num_envs} act_dim={act_dim} "
        f"joints_finite_bounded={ok} qmax={qmax:.3f}",
        flush=True,
    )
    assert ok, "SPAWN SMOKE FAILED: robot joints non-finite or exploded"
    print("[so101-smoke] PASS — env spawns, resets, and steps stably", flush=True)


def collect_params(env, env_id: int) -> dict:
    """Everything this episode's world was made of: hearth-term samples + sim readback."""
    scene = env.unwrapped.scene
    out = {}
    # values our event terms explicitly recorded (color, texture, light, cam poses)
    for name, per_env in param_store(env.unwrapped).items():
        if env_id in per_env:
            out[name] = per_env[env_id]
    # physics readback (startup/prestartup terms sample internally; sim state is truth)
    obj = scene["object"]
    out["cup_mass_kg"] = round(float(obj.root_physx_view.get_masses()[env_id, 0]), 4)
    mat = obj.root_physx_view.get_material_properties()[env_id]
    out["cup_friction_static"] = round(float(mat[0, 0]), 3)
    out["cup_friction_dynamic"] = round(float(mat[0, 1]), 3)
    scale_attr = scene.stage.GetPrimAtPath(f"/World/envs/env_{env_id}/Object").GetAttribute(
        "xformOp:scale"
    )
    if scale_attr.IsValid():
        out["cup_scale"] = round(float(scale_attr.Get()[0]), 4)
    # settled cup pose (env-local)
    pos = (obj.data.root_pos_w - scene.env_origins)[env_id]
    out["cup_pos_xy"] = [round(float(pos[0]), 4), round(float(pos[1]), 4)]
    quat = obj.data.root_quat_w[env_id]
    out["cup_yaw_rad"] = round(
        float(
            torch.atan2(
                2 * (quat[0] * quat[3] + quat[1] * quat[2]),
                1 - 2 * (quat[2] ** 2 + quat[3] ** 2),
            )
        ),
        4,
    )
    return out


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    if args_cli.fixed:
        env_cfg.events.reset_object_position.params["pose_range"] = {
            "x": (0.0, 0.0),
            "y": (0.0, 0.0),
            "z": (0.0, 0.0),
            "yaw": (0.0, 0.0),
        }
    if args_cli.video:
        # the video wrapper records the viewport camera — frame env_0's table, not the void
        env_cfg.viewer.eye = (1.7, 1.3, 0.85)
        env_cfg.viewer.lookat = (0.45, 0.0, 0.1)
    env = gym.make(args_cli.task, cfg=env_cfg, render_mode="rgb_array" if args_cli.video else None)
    if args_cli.video:
        env = gym.wrappers.RecordVideo(
            env,
            video_folder=args_cli.video,
            episode_trigger=lambda ep: True,
            name_prefix="grasp",
            disable_logger=True,
        )
    env.reset()

    # M2 spawn-only gate (default for --robot so101): prove the env wires end-to-end
    # without the Franka grasp controller, then exit. No success bar (that is M3).
    if args_cli.smoke:
        spawn_smoke(env)
        env.close()
        simulation_app.close()
        return

    scene = env.unwrapped.scene
    device = env.unwrapped.device
    num_envs = env.unwrapped.num_envs
    step_dt = env_cfg.sim.dt * env_cfg.decimation

    grasp_cfg = GraspCfg(
        fail_frac=args_cli.fail_frac,
        side_grasp_frac=args_cli.side_frac,
        speed_scale=(0.7, 1.3) if args_cli.speed_jitter else (1.0, 1.0),
        pause_prob=args_cli.pause_prob,
    )
    controller = GraspController(grasp_cfg, num_envs, step_dt, device)
    tracker = SuccessTracker(SuccessCfg(), num_envs, device)
    _facts = ROBOTS[args_cli.robot]
    finger_joint_ids, _ = scene["robot"].find_joints(_facts.gripper_joints)
    arm_joint_ids, _ = scene["robot"].find_joints(_facts.arm_joints)

    recorder = None
    if args_cli.record:
        fps = 1.0 / step_dt
        assert abs(fps - round(fps)) < 1e-6, f"non-integer fps {fps} — check sim.dt/decimation"
        cam_names = [c for c in ("cam_front", "cam_side") if c in scene.sensors]
        assert cam_names, "--record needs at least one camera in the scene"
        print(
            f"RECORDING: cams={cam_names} fps={round(fps)} "
            f"render_interval={env_cfg.sim.render_interval} decimation={env_cfg.decimation}",
            flush=True,
        )
        recorder = EpisodeRecorder(
            out_dir=args_cli.record,
            num_envs=num_envs,
            fps=round(fps),
            task="pick up the cup and lift it",
            camera_names=cam_names,
            record_depth=args_cli.record_depth,
        )
        rgb_checked = False

        def capture_obs(ee_pos: torch.Tensor, ee_quat: torch.Tensor):
            """Camera images + 16-d proprio, read at the same sim state the controller saw."""
            nonlocal rgb_checked
            rgb, depth = {}, {}
            for cam in cam_names:
                out = scene[cam].data.output
                img = out["rgb"][..., :3]
                if not rgb_checked:  # decide dtype at the recorder boundary, assert once per run
                    assert not img.dtype.is_floating_point or img.max() > 1.5, (
                        f"rgb is float in 0-1 ({img.dtype}, max {img.max():.3f}) — scaling needed"
                    )
                    rgb_checked = True
                rgb[cam] = img.to(torch.uint8).cpu().numpy()
                if args_cli.record_depth:
                    depth[cam] = out["distance_to_image_plane"].squeeze(-1).cpu().numpy()
            state = (
                torch.cat(
                    [
                        scene["robot"].data.joint_pos[:, arm_joint_ids],
                        scene["robot"].data.joint_pos[:, finger_joint_ids],
                        ee_pos,
                        ee_quat,
                    ],
                    dim=-1,
                )
                .float()
                .cpu()
                .numpy()
            )
            return rgb, state, depth

    def cup_z_local():
        return (scene["object"].data.root_pos_w - scene.env_origins)[:, 2]

    tracker.reset_idx(torch.arange(num_envs, device=device))
    # sample the first episodes' failure injection too (reset_idx otherwise
    # only runs at episode boundaries)
    controller.reset_idx(torch.arange(num_envs, device=device))

    results: list[bool] = []
    results_by_strategy: dict[str, list[bool]] = {}
    episode_params: dict[int, dict] = {}
    timeout_episodes = 0
    actions = torch.zeros((num_envs, 8), device=device)
    actions[:, 3] = 1.0  # identity quat until first compute
    actions[:, 7] = 1.0  # gripper open — 0.0 reads as a close command (binary term)

    with torch.inference_mode():
        while len(results) < args_cli.episodes:
            _, _, terminated, truncated, _ = env.step(actions)
            dones = (
                (terminated | truncated).squeeze(-1)
                if terminated.ndim > 1
                else (terminated | truncated)
            )

            # handle done envs BEFORE computing new actions: the sim state we read
            # below is already post-reset for them (auto-reset happens inside step),
            # so (a) their buffered episode is flushed without the post-reset frame,
            # (b) the controller is back in HOME before it computes — previously the
            # first applied action of a new episode came from the stale HOLD state
            if dones.any():
                done_ids = dones.nonzero(as_tuple=False).squeeze(-1)
                for i in done_ids.tolist():
                    ok = bool(tracker.succeeded[i])
                    results.append(ok)
                    strat = episode_params.get(i, {}).get("strategy", "top_down")
                    results_by_strategy.setdefault(strat, []).append(ok)
                    had_timeout = int(controller.timeouts[i]) > 0
                    timeout_episodes += int(had_timeout)
                    print(
                        f"episode {len(results):3d} | env {i} | "
                        f"{'SUCCESS' if ok else 'FAIL'}{' (state timeouts!)' if had_timeout else ''}",
                        flush=True,
                    )
                    if recorder is not None:
                        # classify the observed outcome from the buffered privileged
                        # signals before the buffer is flushed away
                        arrs = recorder.buffers(i)
                        if "cup_pos" in arrs:
                            outcome, ev = classify_episode(
                                arrs["state"],
                                arrs["action"],
                                arrs["cup_pos"],
                                arrs["cup_quat"],
                                success_latch=ok,
                                timed_out=had_timeout,
                            )
                            episode_params.setdefault(i, {})["outcome"] = outcome
                            episode_params[i]["outcome_evidence"] = ev
                    record = {"episode": len(results), "env": i, "success": ok}
                    record.update(episode_params.get(i, {}))
                    print("PARAMS " + json.dumps(record), flush=True)
                    if recorder is not None:
                        recorder.flush(i, ok, episode_params.get(i, {}))
                    if len(results) >= args_cli.episodes:
                        break
                controller.reset_idx(done_ids)
                tracker.reset_idx(done_ids)
                if len(results) >= args_cli.episodes:
                    break

            ee_pos = scene["ee_frame"].data.target_pos_w[..., 0, :] - scene.env_origins
            cup_pos = scene["object"].data.root_pos_w - scene.env_origins
            prev_state = controller.state.clone()
            actions = controller.compute(ee_pos, cup_pos)

            # cup has settled by the end of HOME — take the success baseline there
            # (and snapshot this episode's randomization params while the world is at rest)
            settled = (prev_state == HOME) & (controller.state != HOME)
            if settled.any():
                settled_ids = settled.nonzero(as_tuple=False).squeeze(-1)
                tracker.set_baseline(settled_ids, cup_z_local())
                for i in settled_ids.tolist():
                    episode_params[i] = collect_params(env, i)
                    episode_params[i].update(controller.failure_params(i))
                    episode_params[i].update(controller.strategy_params(i))

            finger_gap = scene["robot"].data.joint_pos[:, finger_joint_ids].sum(dim=-1)
            tracker.update(cup_z_local(), controller.state >= CLOSE, finger_gap)

            # frame = (obs_t, action_t): action_t was computed from this state and is
            # applied at the next env.step — the alignment contract in recorder.py
            if recorder is not None:
                ee_quat = scene["ee_frame"].data.target_quat_w[..., 0, :]
                rgb, state, depth = capture_obs(ee_pos, ee_quat)
                extras = {
                    # privileged, intermediates-only (outcome classifier + stage-1 audit)
                    "cup_pos": cup_pos.float().cpu().numpy(),
                    "cup_quat": scene["object"].data.root_quat_w.float().cpu().numpy(),
                    "controller_state": controller.state.cpu().numpy(),
                }
                recorder.add_frames(rgb, state, actions.float().cpu().numpy(), depth, extras)

    n = len(results)
    rate = sum(results) / n if n else 0.0
    print(
        f"\nRESULT: {sum(results)}/{n} successes ({rate:.0%}) | episodes with timeouts: {timeout_episodes}",
        flush=True,
    )
    if len(results_by_strategy) > 1:
        for strat, rs in sorted(results_by_strategy.items()):
            print(f"  {strat}: {sum(rs)}/{len(rs)} ({sum(rs) / len(rs):.0%})", flush=True)
    state_names = ["HOME", "PRE_GRASP", "DESCEND", "CLOSE", "LIFT", "HOLD"]
    stalls = {state_names[i]: int(c) for i, c in enumerate(controller.timeouts_by_state) if c > 0}
    print(f"timeouts by state: {stalls or 'none'}", flush=True)

    if recorder is not None:
        recorder.close()
    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
