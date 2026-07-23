"""Run an Isaac Lab task and record an MP4.

Day-1 use: verify rendering + physics + video export on a shipped task:
    ./isaaclab.sh -p record_video.py --task Isaac-Lift-Cube-Franka-v0 --headless

Later weeks point --task at our own lift-cup task and swap the zero-action
policy for the scripted grasp controller.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Record a video of an Isaac Lab task.")
parser.add_argument("--task", type=str, default="Isaac-Lift-Cube-Franka-v0")
parser.add_argument("--steps", type=int, default=200, help="Number of env steps to record.")
parser.add_argument("--out", type=str, default="media/scratch", help="Output directory for MP4s.")
parser.add_argument("--num_envs", type=int, default=1)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
# video recording needs offscreen rendering even when headless
args_cli.enable_cameras = True

app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import gymnasium as gym
import isaaclab_tasks  # noqa: F401  (registers the Isaac-* gym tasks)
import torch
from isaaclab_tasks.utils import parse_env_cfg


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    env = gym.make(args_cli.task, cfg=env_cfg, render_mode="rgb_array")
    env = gym.wrappers.RecordVideo(
        env,
        video_folder=args_cli.out,
        name_prefix=args_cli.task,
        video_length=args_cli.steps,
        disable_logger=True,
    )

    env.reset()
    with torch.inference_mode():
        for _ in range(args_cli.steps):
            actions = torch.zeros(env.action_space.shape, device=env.unwrapped.device)
            env.step(actions)

    env.close()
    print(f"[record_video] wrote {args_cli.steps} steps to {args_cli.out}/")


if __name__ == "__main__":
    main()
    simulation_app.close()
