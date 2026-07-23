"""Load a Hearth task and hold the arm still — for livestream inspection.

The arm is commanded to its own current EE pose each step (IK-Abs), so the scene
stays quiet while you look around. Run with LIVESTREAM=1 PUBLIC_IP=<ip> to stream.
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="View a Hearth scene with the arm held still.")
parser.add_argument("--task", type=str, default="Hearth-Lift-Cup-Play-v0")
parser.add_argument("--steps", type=int, default=100000)
parser.add_argument("--num_envs", type=int, default=None)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import gymnasium as gym
import torch
from isaaclab_tasks.utils import parse_env_cfg

import hearth.tasks  # noqa: F401 — registers Hearth-* tasks


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    env = gym.make(args_cli.task, cfg=env_cfg)
    env.reset()

    with torch.inference_mode():
        for i in range(args_cli.steps):
            # hold: command the EE to where it already is, gripper open
            ee = env.unwrapped.scene["ee_frame"].data
            pos = ee.target_pos_source[:, 0]
            quat = ee.target_quat_source[:, 0]
            gripper = torch.ones(pos.shape[0], 1, device=pos.device)
            actions = torch.cat([pos, quat, gripper], dim=-1)
            env.step(actions)
            if i % 200 == 0:
                cup = env.unwrapped.scene["object"].data.root_pos_w[0]
                print(f"step {i}: cup z = {cup[2].item():.4f}", flush=True)

    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
