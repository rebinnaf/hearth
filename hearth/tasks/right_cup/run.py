"""Run scripted cup-righting episodes on Hearth-Right-Cup-v0 (plan-1 A2).

Milestone-2 gate (canonical cup):
    python hearth/tasks/right_cup/run.py --headless --enable_cameras --num_envs 8 --episodes 20 --fixed --rest_z 0.03
Milestone-3 gate (registry cups, randomized tips):
    python hearth/tasks/right_cup/run.py --headless --enable_cameras --num_envs 8 --episodes 20

Adapted from run_grasp.py: same recorder-extras mechanism (cup_pos/cup_quat/
controller_state -> npz), same PARAMS record; the dense per-step tilt label
derives from cup_quat downstream. Cup identity under MultiUsd is resolved
from the spawned prim's composition arcs and joined with the registry.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Scripted cup-righting episodes with success logging.")
parser.add_argument("--task", type=str, default="Hearth-Right-Cup-v0")
parser.add_argument("--num_envs", type=int, default=1)
parser.add_argument("--episodes", type=int, default=5)
parser.add_argument(
    "--fixed", action="store_true", help="disable spawn randomization (canonical gate)"
)
parser.add_argument(
    "--record", type=str, default=None, help="record pipeline intermediates into this folder"
)
parser.add_argument(
    "--rest_z",
    type=float,
    default=0.0,
    help="upright rest z of the cup root (0 = base-origin registry cups; ~0.03 canonical center-origin mug)",
)
parser.add_argument(
    "--origin_frac",
    type=float,
    default=0.0,
    help="asset root position along the cup axis (0 = base-origin registry cups; 0.5 = canonical center-origin mug)",
)
parser.add_argument("--cam_res", type=int, default=0)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
if args_cli.cam_res:
    import os

    os.environ["HEARTH_CAM_RES"] = str(args_cli.cam_res)
if args_cli.record:
    args_cli.enable_cameras = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json
from pathlib import Path

import gymnasium as gym
import torch
from isaaclab_tasks.utils import parse_env_cfg

import hearth.tasks  # noqa: F401
from hearth.assets_gen.registry import cup_params_by_usd
from hearth.data.outcome import classify_righting_episode
from hearth.data.recorder import EpisodeRecorder
from hearth.tasks.lift_cup.events import param_store
from hearth.tasks.right_cup.controller import (
    CLOSE,
    HOME,
    RETREAT,
    STATE_NAMES,
    RightCfg,
    RightingController,
)
from hearth.tasks.right_cup.env import CUPS_DIR
from hearth.tasks.right_cup.success import RightingSuccessCfg, RightingSuccessTracker

CUP_LOOKUP = cup_params_by_usd(CUPS_DIR)  # empty when no registry (canonical mode)


def resolve_cup(env, env_id: int) -> dict:
    """cup_id + params of the USD this env spawned (MultiUsd random_choice)."""
    prim = env.unwrapped.scene.stage.GetPrimAtPath(f"/World/envs/env_{env_id}/Object")
    try:
        for spec in prim.GetPrimStack():
            for ref in spec.referenceList.prependedItems:
                ap = str(ref.assetPath)
                if ap in CUP_LOOKUP:
                    return CUP_LOOKUP[ap]
    except Exception:
        pass
    return {}


def collect_params(env, env_id: int, controller) -> dict:
    scene = env.unwrapped.scene
    out = {}
    for name, per_env in param_store(env.unwrapped).items():
        if env_id in per_env:
            out[name] = per_env[env_id]
    cup = resolve_cup(env, env_id)
    if cup:
        out["cup_id"] = cup["cup_id"]
        out["cup_params"] = {k: v for k, v in cup.items() if k != "cup_id"}
    obj = scene["object"]
    pos = (obj.data.root_pos_w - scene.env_origins)[env_id]
    out["cup_start_pos"] = [round(float(v), 4) for v in pos]
    quat = obj.data.root_quat_w[env_id]
    out["cup_start_quat_wxyz"] = [round(float(v), 4) for v in quat]
    out.update(controller.strategy_params(env_id))
    return out


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    if args_cli.fixed:
        env_cfg.events.reset_object_position.params["pose_range"] = {
            "x": (0.0, 0.0),
            "y": (0.0, 0.0),
            "z": (0.0, 0.0),
            "roll": (0.0, 0.0),
            "yaw": (0.0, 0.0),
        }
    env = gym.make(args_cli.task, cfg=env_cfg)
    env.reset()

    scene = env.unwrapped.scene
    device = env.unwrapped.device
    num_envs = env.unwrapped.num_envs
    step_dt = env_cfg.sim.dt * env_cfg.decimation

    controller = RightingController(
        RightCfg(cup_origin_frac=args_cli.origin_frac), num_envs, step_dt, device
    )
    tracker = RightingSuccessTracker(RightingSuccessCfg(), num_envs, device)
    tracker.rest_z[:] = args_cli.rest_z
    finger_joint_ids, _ = scene["robot"].find_joints("panda_finger.*")
    arm_joint_ids, _ = scene["robot"].find_joints("panda_joint.*")

    # per-env cup heights from the registry (falls back to cfg default)
    heights = torch.full((num_envs,), controller.cfg.cup_height_m, device=device)
    for i in range(num_envs):
        cup = resolve_cup(env, i)
        if cup:
            heights[i] = float(cup["height_m"])
    controller.set_cup_meta(torch.arange(num_envs, device=device), heights)

    recorder = None
    if args_cli.record:
        cam_names = [c for c in ("cam_front", "cam_side") if c in scene.sensors]
        recorder = EpisodeRecorder(
            out_dir=args_cli.record,
            num_envs=num_envs,
            fps=round(1.0 / step_dt),
            task="right the tipped cup",
            camera_names=cam_names,
        )

    def capture_obs(ee_pos, ee_quat):
        rgb = {}
        for cam in cam_names:
            rgb[cam] = scene[cam].data.output["rgb"][..., :3].to(torch.uint8).cpu().numpy()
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
        return rgb, state

    tracker.reset_idx(torch.arange(num_envs, device=device))
    controller.reset_idx(torch.arange(num_envs, device=device))

    results = []
    episode_results_params: list[
        dict
    ] = []  # params snapshot per finished episode, in results order
    episode_params: dict[int, dict] = {}
    timeout_episodes = 0
    last_up_z = torch.ones(
        num_envs, device=device
    )  # pre-reset tilt (done-handler reads post-reset state)
    actions = torch.zeros((num_envs, 8), device=device)
    actions[:, 3] = 1.0
    actions[:, 7] = 1.0

    with torch.inference_mode():
        while len(results) < args_cli.episodes:
            _, _, terminated, truncated, _ = env.step(actions)
            dones = (
                (terminated | truncated).squeeze(-1)
                if terminated.ndim > 1
                else (terminated | truncated)
            )

            cup_quat_all = scene["object"].data.root_quat_w
            if dones.any():
                done_ids = dones.nonzero(as_tuple=False).squeeze(-1)
                for i in done_ids.tolist():
                    ok = bool(tracker.succeeded[i])
                    results.append(ok)
                    episode_results_params.append(dict(episode_params.get(i, {})))
                    had_timeout = int(controller.timeouts[i]) > 0
                    timeout_episodes += int(had_timeout)
                    up_z = float(last_up_z[i])
                    end_tilt = float(
                        torch.rad2deg(torch.arccos(torch.tensor(max(min(up_z, 1.0), -1.0))))
                    )
                    print(
                        f"episode {len(results):3d} | env {i} | {'SUCCESS' if ok else 'FAIL'} | "
                        f"end tilt {end_tilt:.0f} deg{' (state timeouts!)' if had_timeout else ''}",
                        flush=True,
                    )
                    if recorder is not None:
                        arrs = recorder.buffers(i)
                        if "cup_pos" in arrs:
                            outcome, ev = classify_righting_episode(
                                arrs["state"],
                                arrs["action"],
                                arrs["cup_pos"],
                                arrs["cup_quat"],
                                arrs["controller_state"],
                                success_latch=ok,
                                timed_out=had_timeout,
                            )
                            episode_params.setdefault(i, {})["outcome"] = outcome
                            episode_params[i]["outcome_evidence"] = ev
                    record = {
                        "episode": len(results),
                        "env": i,
                        "success": ok,
                        "end_tilt_deg": round(end_tilt, 1),
                    }
                    record.update(episode_params.get(i, {}))
                    print("PARAMS " + json.dumps(record), flush=True)
                    if recorder is not None:
                        recorder.flush(i, ok, episode_params.get(i, {}))
                    if len(results) >= args_cli.episodes:
                        break
                controller.reset_idx(done_ids)
                tracker.reset_idx(done_ids)
                tracker.rest_z[done_ids] = args_cli.rest_z
                if len(results) >= args_cli.episodes:
                    break

            ee_pos = scene["ee_frame"].data.target_pos_w[..., 0, :] - scene.env_origins
            cup_pos = scene["object"].data.root_pos_w - scene.env_origins
            prev_state = controller.state.clone()
            actions = controller.compute(ee_pos, cup_pos, cup_quat_all)

            settled = (prev_state == HOME) & (controller.state != HOME)
            if settled.any():
                for i in settled.nonzero(as_tuple=False).squeeze(-1).tolist():
                    episode_params[i] = collect_params(env, i, controller)

            tracker.update(cup_pos, cup_quat_all, ee_pos)
            last_up_z = RightingSuccessTracker.up_z(cup_quat_all).clone()

            if recorder is not None:
                ee_quat = scene["ee_frame"].data.target_quat_w[..., 0, :]
                rgb, state = capture_obs(ee_pos, ee_quat)
                extras = {
                    "cup_pos": cup_pos.float().cpu().numpy(),
                    "cup_quat": cup_quat_all.float().cpu().numpy(),
                    "controller_state": controller.state.cpu().numpy(),
                }
                recorder.add_frames(rgb, state, actions.float().cpu().numpy(), None, extras)

    n = len(results)
    print(
        f"\nRESULT: {sum(results)}/{n} successes ({sum(results) / n:.0%}) | episodes with timeouts: {timeout_episodes}",
        flush=True,
    )
    stalls = {STATE_NAMES[i]: int(c) for i, c in enumerate(controller.timeouts_by_state) if c > 0}
    print(f"timeouts by state: {stalls or 'none'}", flush=True)
    # handled vs handleless success split (plan-1 A2: "their success rates will
    # differ and customers will ask") — needs registry cup params
    by_handle: dict[str, list[bool]] = {}
    for k, ok in enumerate(results):
        cp = episode_results_params[k] if k < len(episode_results_params) else {}
        hh = cp.get("cup_params", {}).get("has_handle")
        if hh is not None:
            by_handle.setdefault("handled" if hh else "handleless", []).append(ok)
    for grp, rs in sorted(by_handle.items()):
        print(f"  {grp}: {sum(rs)}/{len(rs)} ({sum(rs) / len(rs):.0%})", flush=True)
    if recorder is not None:
        recorder.close()
    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
