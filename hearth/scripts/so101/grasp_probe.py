"""SO-101 grasp validation (M3 step 2, D2). Sweeps wrist_flex; reports lift.

Exercises the re-split action (IK on 3 proximal + joint wrist + gripper), runs a
scripted pick (pre-grasp -> descend -> close -> lift) at the canonical cup for a
few wrist_flex angles, and reports the jaw orientation at grasp + the cup's rise.
The wrist_flex that lifts the cup is the grasp orientation the controller will use.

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

# NOTE: ActionManager orders terms ALPHABETICALLY -> [ik_pos(0:3), gripper(3),
# wrist_flex(4), wrist_roll(5)]. (arm_action, gripper_action, wrist_action.)
# wrist_flex~1.0 reaches within 3cm with a down gripper; now seat the jaws by
# targeting BELOW the cup center (gripper_frame_link sits above the jaw tips).
WRIST_FLEX_SWEEP = [1.0, 1.2]
GRASP_DZ = [-0.02, -0.04, -0.06]  # target this far below cup center
BASE = torch.tensor([0.12, 0.0, 0.05])  # so101 edge-mount (env-local); IK cmd is base-relative


def _r(t, n=3):
    return [round(float(x), n) for x in t]


def gripper_axes(q):  # gripper local x,y,z axes expressed in world
    w, x, y, z = [float(v) for v in q]
    lx = (1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y))
    ly = (2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x))
    lz = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))
    return lx, ly, lz


def main():
    cfg = parse_env_cfg("Hearth-Lift-Cup-SO101-v0", device=a.device, num_envs=1)
    env = gym.make("Hearth-Lift-Cup-SO101-v0", cfg=cfg)
    dev = env.unwrapped.device
    env.reset()
    scene = env.unwrapped.scene
    act_dim = env.unwrapped.action_manager.total_action_dim
    print(f"[grasp] act_dim={act_dim} (expect 6: ik_pos3 + wrist2 + grip1)", flush=True)
    base = BASE.to(dev)

    def act(pos_base, wrist_flex, grip):
        # alphabetical term order: [ik_pos(0:3), gripper(3), wrist_flex(4), wrist_roll(5)]
        v = torch.zeros((1, act_dim), device=dev)
        v[0, 0:3] = pos_base
        v[0, 3] = grip  # gripper (BinaryJoint: >0 open, <0 close)
        v[0, 4] = wrist_flex  # wrist_flex (down-pitch)
        v[0, 5] = 0.0  # wrist_roll
        return v

    def hold(a_vec, n):
        for _ in range(n):
            env.step(a_vec)

    import itertools

    for wf, gdz in itertools.product(WRIST_FLEX_SWEEP, GRASP_DZ):
        env.reset()
        obj = scene["object"]
        origin = scene.env_origins[0]
        cup0 = (obj.data.root_pos_w[0] - origin).cpu()
        grasp_env = torch.tensor([float(cup0[0]), float(cup0[1]), float(cup0[2]) + gdz])
        grasp_base = (grasp_env - BASE).to(dev)
        pre_base = grasp_base + torch.tensor([0.0, 0.0, 0.11], device=dev)
        lift_base = grasp_base + torch.tensor([0.0, 0.0, 0.16], device=dev)

        hold(act(pre_base, wf, 1.0), 45)  # PRE-GRASP (open)
        hold(act(grasp_base, wf, 1.0), 60)  # DESCEND (open) — extra settle for IK
        ee = scene["ee_frame"]
        lx, ly, lz = gripper_axes(ee.data.target_quat_w[0, 0].cpu())
        robot = scene["robot"]
        jp = robot.data.joint_pos[0]
        jd = {n: round(float(jp[i]), 3) for i, n in enumerate(robot.data.joint_names)}
        ee_env = (ee.data.target_pos_w[0, 0] - origin).cpu()
        reach_err = float(torch.linalg.norm(ee_env - grasp_env))
        print(
            f"  [diag wf={wf} gdz={gdz}] ee_env={_r(ee_env)} grasp_env={_r(grasp_env)} "
            f"reach_err={reach_err:.3f} | grip_z={_r(lz,2)}",
            flush=True,
        )
        hold(act(grasp_base, wf, -1.0), 40)  # CLOSE
        hold(act(lift_base, wf, -1.0), 55)  # LIFT
        cup1 = (obj.data.root_pos_w[0] - origin).cpu()
        dz = float(cup1[2] - cup0[2])
        print(
            f"[grasp] wf={wf:.2f} gdz={gdz:+.2f}  cup_z {float(cup0[2]):.3f}->{float(cup1[2]):.3f}  "
            f"lift_dz={dz:+.3f}  {'LIFTED' if dz > 0.05 else 'no'}",
            flush=True,
        )

    print("GRASP_PROBE_DONE", flush=True)
    env.close()


if __name__ == "__main__":
    main()
    app.close()
