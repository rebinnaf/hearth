"""Run scripted grasp episodes on Hearth-Lift-Cup-v0 and report the success rate.

Day 4 gate:  python hearth/scripts/run_grasp.py --headless --num_envs 1 --episodes 5 --fixed
Day 5 gate:  python hearth/scripts/run_grasp.py --headless --num_envs 8 --episodes 20
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Scripted cup-grasp episodes with success logging.")
parser.add_argument("--task", type=str, default="Hearth-Lift-Cup-v0")
parser.add_argument("--num_envs", type=int, default=1)
parser.add_argument("--episodes", type=int, default=5, help="total episodes across all envs")
parser.add_argument("--fixed", action="store_true", help="disable cup spawn randomization")
parser.add_argument("--video", type=str, default=None, help="record MP4s of the episodes into this folder")
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
if args_cli.video:
    args_cli.enable_cameras = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json

import gymnasium as gym
import torch

import hearth.tasks  # noqa: F401
from hearth.tasks.lift_cup.events import param_store
from hearth.tasks.lift_cup.grasp_controller import CLOSE, HOME, GraspCfg, GraspController
from hearth.utils.success import SuccessCfg, SuccessTracker
from isaaclab_tasks.utils import parse_env_cfg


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
        float(torch.atan2(
            2 * (quat[0] * quat[3] + quat[1] * quat[2]),
            1 - 2 * (quat[2] ** 2 + quat[3] ** 2),
        )),
        4,
    )
    return out


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    if args_cli.fixed:
        env_cfg.events.reset_object_position.params["pose_range"] = {
            "x": (0.0, 0.0), "y": (0.0, 0.0), "z": (0.0, 0.0), "yaw": (0.0, 0.0)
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

    scene = env.unwrapped.scene
    device = env.unwrapped.device
    num_envs = env.unwrapped.num_envs
    step_dt = env_cfg.sim.dt * env_cfg.decimation

    controller = GraspController(GraspCfg(), num_envs, step_dt, device)
    tracker = SuccessTracker(SuccessCfg(), num_envs, device)
    finger_joint_ids, _ = scene["robot"].find_joints("panda_finger.*")

    def cup_z_local():
        return (scene["object"].data.root_pos_w - scene.env_origins)[:, 2]

    tracker.reset_idx(torch.arange(num_envs, device=device))

    results: list[bool] = []
    episode_params: dict[int, dict] = {}
    timeout_episodes = 0
    actions = torch.zeros((num_envs, 8), device=device)
    actions[:, 3] = 1.0  # identity quat until first compute

    with torch.inference_mode():
        while len(results) < args_cli.episodes:
            _, _, terminated, truncated, _ = env.step(actions)
            dones = (terminated | truncated).squeeze(-1) if terminated.ndim > 1 else (terminated | truncated)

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

            finger_gap = scene["robot"].data.joint_pos[:, finger_joint_ids].sum(dim=-1)
            tracker.update(cup_z_local(), controller.state >= CLOSE, finger_gap)

            if dones.any():
                done_ids = dones.nonzero(as_tuple=False).squeeze(-1)
                for i in done_ids.tolist():
                    ok = bool(tracker.succeeded[i])
                    results.append(ok)
                    had_timeout = int(controller.timeouts[i]) > 0
                    timeout_episodes += int(had_timeout)
                    print(
                        f"episode {len(results):3d} | env {i} | "
                        f"{'SUCCESS' if ok else 'FAIL'}{' (state timeouts!)' if had_timeout else ''}",
                        flush=True,
                    )
                    record = {"episode": len(results), "env": i, "success": ok}
                    record.update(episode_params.get(i, {}))
                    print("PARAMS " + json.dumps(record), flush=True)
                    if len(results) >= args_cli.episodes:
                        break
                controller.reset_idx(done_ids)
                tracker.reset_idx(done_ids)

    n = len(results)
    rate = sum(results) / n if n else 0.0
    print(f"\nRESULT: {sum(results)}/{n} successes ({rate:.0%}) | episodes with timeouts: {timeout_episodes}", flush=True)
    state_names = ["HOME", "PRE_GRASP", "DESCEND", "CLOSE", "LIFT", "HOLD"]
    stalls = {state_names[i]: int(c) for i, c in enumerate(controller.timeouts_by_state) if c > 0}
    print(f"timeouts by state: {stalls or 'none'}", flush=True)

    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
