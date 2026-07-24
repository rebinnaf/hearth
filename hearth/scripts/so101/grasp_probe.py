"""SO-101 grasp search (M3 step 2). 5-joint IK + closed-loop descend.

Action is now 5-joint position IK + gripper (act_dim=4, order [ik_pos(0:3),
gripper(3)]). Sweeps the grasp height, runs pre->descend->correct->close->lift with
a corrective descend (re-command target+residual to null IK undershoot), reports
the cup's rise. Finds a lifting config for the canonical cup.

    ./isaaclab.sh -p hearth/scripts/so101/grasp_probe.py --headless --enable_cameras
"""

import argparse

from isaaclab.app import AppLauncher

p = argparse.ArgumentParser()
AppLauncher.add_app_launcher_args(p)
a = p.parse_args()
a.headless = True
a.enable_cameras = True
app = AppLauncher(a).app

import gymnasium as gym
import torch
from isaaclab_tasks.utils import parse_env_cfg

import hearth.tasks  # noqa: F401

GRASP_Z_ENV = [0.03]
X_OFF = [0.0]
BASE = torch.tensor([0.12, 0.0, 0.0])


def _r(t, n=3):
    return [round(float(x), n) for x in t]


def quat_to_R(q):  # wxyz -> 3x3 rotation matrix (torch)
    w, x, y, z = q
    return torch.tensor(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
        ]
    )


def main():
    cfg = parse_env_cfg("Hearth-Lift-Cup-SO101-v0", device=a.device, num_envs=1)
    env = gym.make("Hearth-Lift-Cup-SO101-v0", cfg=cfg)
    dev = env.unwrapped.device
    env.reset()
    scene = env.unwrapped.scene
    obj = scene["object"]
    ee = scene["ee_frame"]
    act_dim = env.unwrapped.action_manager.total_action_dim
    # measure the (scaled) cup width vs the gripper opening — does it fit?
    from pxr import Usd, UsdGeom

    stage = env.unwrapped.sim.stage
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_])
    rng = cache.ComputeWorldBound(stage.GetPrimAtPath("/World/envs/env_0/Object")).GetRange()
    cw = tuple(round(rng.GetMax()[i] - rng.GetMin()[i], 4) for i in range(3))
    print(f"[grasp] act_dim={act_dim} | cup_aabb(m)={cw} (jaw ~0.03)", flush=True)

    def act(pos_base, grip):
        v = torch.zeros((1, act_dim), device=dev)
        v[0, 0:3] = pos_base
        v[0, 3] = grip
        return v

    def hold(v, n):
        for _ in range(n):
            env.step(v)

    def ee_env():
        return (ee.data.target_pos_w[0, 0] - scene.env_origins[0]).cpu()

    import itertools
    for gz, xo in itertools.product(GRASP_Z_ENV, X_OFF):
        env.reset()
        origin = scene.env_origins[0]
        cup0 = (obj.data.root_pos_w[0] - origin).cpu()
        grasp_env = torch.tensor([float(cup0[0]) - xo, float(cup0[1]), gz])
        grasp_base = (grasp_env - BASE).to(dev)
        pre_base = grasp_base + torch.tensor([0.0, 0.0, 0.12], device=dev)
        lift_base = grasp_base + torch.tensor([0.0, 0.0, 0.16], device=dev)

        hold(act(pre_base, 1.0), 45)  # PRE (open)
        hold(act(grasp_base, 1.0), 55)  # DESCEND (open)
        resid = (grasp_env - ee_env()).to(dev)
        corr = grasp_base + resid
        hold(act(corr, 1.0), 40)  # CORRECT
        err = float(torch.linalg.norm(ee_env() - grasp_env))
        # --- measure the jaw-opening center as a body_offset in gripper_link's local frame ---
        robot = scene["robot"]
        bn = robot.data.body_names
        gl = bn.index("gripper_link")
        mj = bn.index("moving_jaw_so101_v1_link")
        gl_pos = robot.data.body_pos_w[0, gl].cpu()
        gl_quat = robot.data.body_quat_w[0, gl].cpu()
        mj_pos = robot.data.body_pos_w[0, mj].cpu()
        jaw_center_w = 0.5 * (gl_pos + mj_pos)  # midpoint of fixed side + moving jaw
        off_world = jaw_center_w - gl_pos
        R = quat_to_R(gl_quat)
        off_local = R.T @ off_world  # express in gripper_link local frame
        print(f"    BODY_OFFSET_LOCAL={_r(off_local,4)}  (jaw center rel. gripper_link)", flush=True)
        hold(act(corr, -1.0), 40)  # CLOSE
        hold(act(lift_base + resid, -1.0), 55)  # LIFT
        cup1 = (obj.data.root_pos_w[0] - origin).cpu()
        dz = float(cup1[2] - cup0[2])
        print(
            f"[grasp] gz={gz} xoff={xo}  err={err:.3f}  "
            f"cup_z {float(cup0[2]):.3f}->{float(cup1[2]):.3f} dz={dz:+.3f}  "
            f"{'*** LIFTED ***' if dz > 0.05 else 'no'}",
            flush=True,
        )

    print("GRASP_SEARCH_DONE", flush=True)
    env.close()


if __name__ == "__main__":
    main()
    app.close()
