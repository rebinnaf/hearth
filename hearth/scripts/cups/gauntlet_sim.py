"""Dynamic (instance) gauntlet for registry cups: spawn, settle, verify.

Phase 1: spawn each cup UPRIGHT just above the table -> after settle_s the
root must be within pos/tilt tolerances (flat-bottom stability — the whole
point of the CoACD bottom probe). Phase 2: spawn ON ITS SIDE -> must come to
rest (velocities ~0) without jitter. Results are written into each cup's
`gauntlet.sim` slot in registry.json.

One BATCH per process — a second SimulationContext in the same Kit process
hangs (same startup-quantization issue run_batched_generation.py fixed with
fresh processes). Drive the full registry with a shell loop:

    for s in $(seq 0 32 300); do
        python hearth/scripts/cups/gauntlet_sim.py --cups <dir> --start $s --batch 32
    done
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
parser.add_argument("--cups", type=str, required=True)
parser.add_argument("--start", type=int, default=0, help="offset into the passing-cup list")
parser.add_argument("--batch", type=int, default=32, help="cups THIS process validates")
parser.add_argument("--settle_s", type=float, default=5.0)
parser.add_argument("--side_settle_s", type=float, default=3.0)
AppLauncher.add_app_launcher_args(parser)
args_cli = parser.parse_args()
args_cli.headless = True
app_launcher = AppLauncher(args_cli)
simulation_app = app_launcher.app

import json
import math
from pathlib import Path

import isaaclab.sim as sim_utils
import torch
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
from isaaclab.scene import InteractiveScene, InteractiveSceneCfg
from isaaclab.utils import configclass

POS_TOL_M = 0.005
TILT_TOL_DEG = 5.0
# side-lying cups legitimately ROLL (plan-1: "handleless cups roll freely —
# the characteristic failure"); pilot showed 3-7 cm/s residual roll on round
# cups. Only explosive/jittery physics rejects; rolling is recorded, not failed.
SIDE_VEL_EXPLODED = 0.5
SIDE_VEL_SETTLED = 0.05  # informational: fully at rest below this


@configclass
class GauntletSceneCfg(InteractiveSceneCfg):
    # local cuboid slab, NOT GroundPlaneCfg: the default ground references a
    # remote S3 USD, and a stale omniverse-cache lock (left by any killed Kit
    # process) makes every later process busy-wait on the fetch forever —
    # the 100% CPU / 0% GPU hang signature (2026-07-18)
    ground = AssetBaseCfg(
        prim_path="/World/ground",
        spawn=sim_utils.CuboidCfg(
            size=(10.0, 10.0, 0.1),
            collision_props=sim_utils.CollisionPropertiesCfg(),
            rigid_props=sim_utils.RigidBodyPropertiesCfg(kinematic_enabled=True),
        ),
        init_state=AssetBaseCfg.InitialStateCfg(pos=(0.0, 0.0, -0.05)),
    )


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
        pose = torch.tensor(
            [[k % 8 * 0.4, k // 8 * 0.4, 0.002, 1.0, 0.0, 0.0, 0.0]], device=sim.device
        )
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
        pose = torch.cat(
            [
                torch.tensor([[k % 8 * 0.4, k // 8 * 0.4, 0.06]], device=sim.device),
                side.unsqueeze(0),
            ],
            dim=-1,
        )
        obj.write_root_pose_to_sim(pose)
        obj.write_root_velocity_to_sim(torch.zeros(1, 6, device=sim.device))
    settle(args_cli.side_settle_s)
    for k, obj in enumerate(objs):
        vel = float(torch.linalg.norm(obj.data.root_vel_w[0]))
        finite = bool(torch.isfinite(obj.data.root_pos_w).all())
        side_ok = finite and vel < SIDE_VEL_EXPLODED
        ok = upright_ok[k] and side_ok
        results.append(
            {
                "verdict": "pass" if ok else "reject",
                "upright": upright_info[k],
                "side_rest_vel": round(vel, 4),
                "side_settled": bool(
                    vel < SIDE_VEL_SETTLED
                ),  # rolling cups: false, and that's fine
            }
        )
    return results


def main():
    cups_dir = Path(args_cli.cups)
    reg = json.loads((cups_dir / "registry.json").read_text())
    todo = [c for c in reg["cups"] if c["usd"] is not None]
    batch = todo[args_cli.start : args_cli.start + args_cli.batch]
    if not batch:
        print("GAUNTLET_SIM_OK: no cups in this slice")
        return

    sim = sim_utils.SimulationContext(sim_utils.SimulationCfg(dt=1 / 120))
    scene_cfg = GauntletSceneCfg(num_envs=1, env_spacing=0.0)
    for k, cup in enumerate(batch):
        setattr(
            scene_cfg,
            f"cup_{k}",
            RigidObjectCfg(
                prim_path=f"/World/cup_{k}",
                init_state=RigidObjectCfg.InitialStateCfg(pos=(k % 8 * 0.4, k // 8 * 0.4, 0.002)),
                spawn=sim_utils.UsdFileCfg(usd_path=str(cups_dir / cup["usd"])),
            ),
        )
    scene = InteractiveScene(scene_cfg)
    sim.reset()
    results = run_batch(sim, scene, batch, cups_dir)
    n_pass = 0
    for cup, res in zip(batch, results):
        cup["gauntlet"]["sim"] = res
        n_pass += res["verdict"] == "pass"
        if res["verdict"] != "pass":
            print(f"SIM-REJECT {cup['id']}: {res}", flush=True)

    (cups_dir / "registry.json").write_text(json.dumps(reg, indent=1))
    done = sum(1 for c in todo if c["gauntlet"]["sim"] is not None)
    print(
        f"GAUNTLET_SIM_OK: slice {args_cli.start}+{len(batch)}: {n_pass}/{len(batch)} pass "
        f"({done}/{len(todo)} validated overall)"
    )


if __name__ == "__main__":
    main()
    # simulation_app.close() hangs headless (spins in the on-stop render
    # handler — py-spy verified 2026-07-18); results are already on disk,
    # so skip Kit shutdown entirely
    import os

    os._exit(0)
