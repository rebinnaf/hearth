"""Save sample RGB + depth frames from the task cameras across randomized resets.

Week-2 day-3 deliverable: proves both cameras render headless and multi-env, and
gives eyes on framing/exposure. Output: <out>/reset<k>_env<i>_<cam>_{rgb,depth}.png
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="Save camera sample frames across resets.")
parser.add_argument("--task", type=str, default="Hearth-Lift-Cup-v0")
parser.add_argument("--num_envs", type=int, default=4)
parser.add_argument("--resets", type=int, default=3)
parser.add_argument("--out", type=str, default="camera_samples")
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.enable_cameras = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from PIL import Image

import hearth.tasks  # noqa: F401
from isaaclab_tasks.utils import parse_env_cfg

CAMS = ["cam_front", "cam_side"]


def save_frames(scene, out_dir: Path, reset_idx: int):
    for cam_name in CAMS:
        if cam_name not in scene.sensors:
            continue
        data = scene[cam_name].data
        rgb = data.output["rgb"].cpu().numpy()  # (N, H, W, 3/4)
        depth = data.output["distance_to_image_plane"].cpu().numpy()  # (N, H, W, 1?)
        for i in range(rgb.shape[0]):
            Image.fromarray(rgb[i][..., :3].astype(np.uint8)).save(
                out_dir / f"reset{reset_idx}_env{i}_{cam_name}_rgb.png"
            )
            d = depth[i].squeeze()
            d = np.clip(d / 2.0, 0.0, 1.0)  # 0–2 m → grayscale
            Image.fromarray((d * 255).astype(np.uint8)).save(
                out_dir / f"reset{reset_idx}_env{i}_{cam_name}_depth.png"
            )
        print(f"reset {reset_idx} | {cam_name}: rgb {rgb.shape}, depth {depth.shape}", flush=True)


def main():
    out_dir = Path(args_cli.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=args_cli.num_envs)
    env = gym.make(args_cli.task, cfg=env_cfg)

    with torch.inference_mode():
        actions = torch.zeros(env.action_space.shape, device=env.unwrapped.device)
        actions[:, 3] = 1.0  # identity quat — arm stays near home while settling
        for k in range(args_cli.resets):
            env.reset()
            # let the cup settle and the renderer flush a few frames
            for _ in range(10):
                env.step(actions)
            save_frames(env.unwrapped.scene, out_dir, k)

    print("CAMERA_SAMPLES_OK", flush=True)
    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
