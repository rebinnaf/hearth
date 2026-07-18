"""Dynamic (instance) gauntlet for registry cups: spawn, settle, verify.

Phase 1: spawn each cup UPRIGHT just above the table -> after settle_s the
root must be within pos/tilt tolerances (flat-bottom stability — the whole
point of the CoACD bottom probe). Phase 2: spawn ON ITS SIDE -> must come to
rest (velocities ~0) without jitter. Results are written into each cup's
`gauntlet.sim` slot in registry.json.

    python hearth/scripts/gauntlet_sim.py --cups /lambda/nfs/hearth/assets/cups --batch 32
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--cups", type=str, required=True)
parser.add_argument("--batch", type=int, default=32, help="cups per sim pass")
parser.add_argument("--settle_s", type=float, default=5.0)
parser.add_argument("--side_settle_s", type=float, default=3.0)
parser.add_argument("--limit", type=int, default=None)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.headless = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json
import math
from pathlib import Path

import torch

import isaaclab.sim as sim_utils
from isaaclab.assets import RigidObject, RigidObjectCfg
from isaaclab.scene import InteractiveScene, InteractiveSceneCfg
from isaaclab.utils import configclass

POS_TOL_M = 0.005
TILT_TOL_DEG = 5.0
SIDE_VEL_TOL = 0.02  # m/s and rad/s after side settle


@configclass
class GauntletSceneCfg(InteractiveSceneCfg):
    ground = sim_utils.GroundPlaneCfg()


def up_z(quat: torch.Tensor) -> torch.Tensor:
    return 1.0 - 2.0 * (quat[:, 1] ** 2 + quat[:, 2] ** 2)


def run_batch(sim, scene, cups: list[dict], cups_dir: Path) -> list[dict]:
    """One sim pass over a batch of cups placed on a grid."""
    results = []
    n = len(cups)
    objs = [scene[f"cup_{k}"] for k in range(n)]
    dt = sim.get_physics_dt()

    def settle(seconds: float):
        for _ in range(int(seconds / dt)):
            sim.step()
            scene.update(dt)

    # phase 1: upright
    for k, obj in enumerate(objs):
        pose = torch.tensor([[k % 8 * 0.4, k // 8 * 0.4, 0.002, 1.0, 0.0, 0.0, 0.0]], device=sim.device)
        obj.write_root_pose_to_sim(pose)
        obj.write_root_velocity_to_sim(torch.zeros(1, 6, device=sim.device))
    start = torch.stack([o.data.root_pos_w[0] for o in objs])
    settle(args_cli.settle_s)
    upright_ok, upright_info = [], []
    for k, obj in enumerate(objs):
        drift = float(torch.linalg.norm(obj.data.root_pos_w[0, :2] - start[k, :2]))
        tilt = math.degrees(math.acos(max(min(float(up_z(obj.data.root_quat_w)[0]), 1.0), -1.0)))
        finite = bool(torch.isfinite(obj.data.root_pos_w).all())
        upright_ok.append(finite and drift < POS_TOL_M and tilt < TILT_TOL_DEG)
        upright_info.append({"drift_m": round(drift, 4), "tilt_deg": round(tilt, 2)})

    # phase 2: on the side
    side = torch.tensor([math.sqrt(0.5), math.sqrt(0.5), 0.0, 0.0], device=sim.device)
    for k, obj in enumerate(objs):
        pose = torch.cat([
            torch.tensor([[k % 8 * 0.4, k // 8 * 0.4, 0.06]], device=sim.device), side.unsqueeze(0)
        ], dim=-1)
        obj.write_root_pose_to_sim(pose)
        obj.write_root_velocity_to_sim(torch.zeros(1, 6, device=sim.device))
    settle(args_cli.side_settle_s)
    for k, obj in enumerate(objs):
        vel = float(torch.linalg.norm(obj.data.root_vel_w[0]))
        finite = bool(torch.isfinite(obj.data.root_pos_w).all())
        side_ok = finite and vel < SIDE_VEL_TOL
        ok = upright_ok[k] and side_ok
        results.append({
            "verdict": "pass" if ok else "reject",
            "upright": upright_info[k],
            "side_rest_vel": round(vel, 4),
        })
    return results


def main():
    cups_dir = Path(args_cli.cups)
    reg = json.loads((cups_dir / "registry.json").read_text())
    todo = [c for c in reg["cups"] if c["usd"] is not None]
    if args_cli.limit:
        todo = todo[: args_cli.limit]

    n_pass = 0
    for lo in range(0, len(todo), args_cli.batch):
        batch = todo[lo: lo + args_cli.batch]
        sim = sim_utils.SimulationContext(sim_utils.SimulationCfg(dt=1 / 120))
        scene_cfg = GauntletSceneCfg(num_envs=1, env_spacing=0.0)
        for k, cup in enumerate(batch):
            setattr(scene_cfg, f"cup_{k}", RigidObjectCfg(
                prim_path=f"/World/cup_{k}",
                init_state=RigidObjectCfg.InitialStateCfg(pos=(k % 8 * 0.4, k // 8 * 0.4, 0.002)),
                spawn=sim_utils.UsdFileCfg(usd_path=str(cups_dir / cup["usd"])),
            ))
        scene = InteractiveScene(scene_cfg)
        sim.reset()
        results = run_batch(sim, scene, batch, cups_dir)
        for cup, res in zip(batch, results):
            cup["gauntlet"]["sim"] = res
            n_pass += res["verdict"] == "pass"
            if res["verdict"] != "pass":
                print(f"SIM-REJECT {cup['id']}: {res}", flush=True)
        print(f"batch {lo // args_cli.batch}: {sum(r['verdict'] == 'pass' for r in results)}/{len(batch)} pass", flush=True)
        sim.clear_instance()

    (cups_dir / "registry.json").write_text(json.dumps(reg, indent=1))
    print(f"GAUNTLET_SIM_OK: {n_pass}/{len(todo)} cups pass dynamic checks")


if __name__ == "__main__":
    main()
    simulation_app.close()
