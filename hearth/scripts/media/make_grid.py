"""Render a 3×3 grid of randomized scenes — the week-2 money shot.

Runs 9 resets on a single env, grabs the front camera after each, and tiles the
frames into one image. Usage:
    python hearth/scripts/media/make_grid.py --headless --out media/week2-grid.png
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser(description="3x3 grid of randomized scenes.")
parser.add_argument("--task", type=str, default="Hearth-Lift-Cup-v0")
parser.add_argument("--out", type=str, default="media/week2-grid.png")
parser.add_argument("--cell", type=int, default=512, help="cell resolution (uses cam_front)")
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.enable_cameras = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from isaaclab_tasks.utils import parse_env_cfg
from PIL import Image

import hearth.tasks  # noqa: F401


def main():
    env_cfg = parse_env_cfg(args_cli.task, device=args_cli.device, num_envs=1)
    # bump the front camera to grid-cell resolution
    env_cfg.scene.cam_front.width = args_cli.cell
    env_cfg.scene.cam_front.height = args_cli.cell
    env = gym.make(args_cli.task, cfg=env_cfg)

    actions = torch.zeros(env.action_space.shape, device=env.unwrapped.device)
    actions[:, 3] = 1.0

    frames = []
    with torch.inference_mode():
        for _ in range(9):
            env.reset()
            for _ in range(50):  # 1 s: land, stop rocking, let the renderer catch up
                env.step(actions)
            rgb = env.unwrapped.scene["cam_front"].data.output["rgb"][0].cpu().numpy()
            frames.append(rgb[..., :3].astype(np.uint8))

    cell = args_cli.cell
    grid = np.zeros((3 * cell, 3 * cell, 3), dtype=np.uint8)
    for k, frame in enumerate(frames):
        r, c = divmod(k, 3)
        grid[r * cell : (r + 1) * cell, c * cell : (c + 1) * cell] = frame

    out = Path(args_cli.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(grid).save(out)
    print(f"GRID_OK: {out} ({3 * cell}x{3 * cell})", flush=True)

    env.close()


if __name__ == "__main__":
    main()
    simulation_app.close()
