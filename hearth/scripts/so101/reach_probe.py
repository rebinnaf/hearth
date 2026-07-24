"""SO-101 reach + orientation probe (M3 step 1, D1+D2).

Builds the SO-101 lift env, commands the EE (position-only IK, current M2 action)
to a grid of target points, lets it settle, and logs for each: the achieved EE
position (env-local AND base-relative — to nail which frame the IK command is in),
the reach error, the arm joint angles, and the natural wrist orientation the 5-DOF
solver produced. From this we pick a canonical reachable cup pose and see whether a
forward-down grasp orientation falls out naturally or needs explicit wrist control.

    ./isaaclab.sh -p hearth/scripts/so101/reach_probe.py --headless --enable_cameras
"""

import argparse
import itertools

from isaaclab.app import AppLauncher

p = argparse.ArgumentParser()
p.add_argument("--settle", type=int, default=45, help="steps to hold each target")
AppLauncher.add_app_launcher_args(p)
a = p.parse_args()
a.headless = True
a.enable_cameras = True
app = AppLauncher(a).app

import json

import gymnasium as gym
import torch
from isaaclab_tasks.utils import parse_env_cfg

import hearth.tasks  # noqa: F401


def _r(t, n=4):
    return [round(float(x), n) for x in t]


def main():
    cfg = parse_env_cfg("Hearth-Lift-Cup-SO101-v0", device=a.device, num_envs=1)
    env = gym.make("Hearth-Lift-Cup-SO101-v0", cfg=cfg)
    env.reset()
    scene = env.unwrapped.scene
    robot = scene["robot"]
    ee = scene["ee_frame"]
    dev = env.unwrapped.device
    act_dim = env.unwrapped.action_manager.total_action_dim
    origin = scene.env_origins[0]

    base = (robot.data.root_pos_w[0] - origin).cpu()
    arm_names = robot.data.joint_names
    print(f"[probe] act_dim={act_dim} base(env-local)={_r(base)} joints={arm_names}", flush=True)

    # sweep targets; interpret against both env-local and base-relative achieved pos
    xs = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]
    ys = [-0.15, -0.075, 0.0, 0.075, 0.15]
    zs = [0.02, 0.08, 0.15]
    results = []
    for x, y, z in itertools.product(xs, ys, zs):
        tgt = torch.tensor([x, y, z], device=dev)
        action = torch.zeros((1, act_dim), device=dev)
        action[0, :3] = tgt
        action[0, -1] = 1.0  # gripper open
        for _ in range(a.settle):
            env.step(action)
        ee_w = ee.data.target_pos_w[0, 0]
        ee_local = (ee_w - origin).cpu()
        ee_base = (ee_w - robot.data.root_pos_w[0]).cpu()
        ee_quat = ee.data.target_quat_w[0, 0].cpu()
        err_local = float(torch.linalg.norm(ee_local - tgt.cpu()))
        err_base = float(torch.linalg.norm(ee_base - tgt.cpu()))
        results.append(
            {
                "target": _r(tgt.cpu()),
                "ee_local": _r(ee_local),
                "ee_base": _r(ee_base),
                "err_local": round(err_local, 4),
                "err_base": round(err_base, 4),
                "wrist_quat_wxyz": _r(ee_quat),
                "arm_joints": _r(robot.data.joint_pos[0], 3),
            }
        )
        env.reset()

    print("REACH_PROBE_JSON_START", flush=True)
    print(json.dumps(results), flush=True)
    print("REACH_PROBE_JSON_END", flush=True)
    env.close()


if __name__ == "__main__":
    main()
    app.close()
