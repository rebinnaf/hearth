"""Introspect the omni.physx interfaces for particle result/fetch calls.

Testing the best remaining hypothesis for the robot+fluid freeze (NOTES
2026-07-21): PhysX 5 publishes particle results via
`PxScene::fetchResultsParticleSystem()`, a SEPARATE call from the rigid-body
`fetchResults()`. Our stepping loop calls only `fetch_results()`, and
SimulationContext presumably also never issues a particle-specific fetch — which
would explain "robot moves, particles frozen, scene config identical in both".

If such a call is exposed on the Python side, the fluid may have been simulating
all along in every "frozen" probe and only the readback was stale.

    python hearth/scripts/research/physx_api_probe.py --headless
"""

import argparse

from isaaclab.app import AppLauncher

parser = argparse.ArgumentParser()
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.headless = True
app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

import omni.physx


def dump(name, obj):
    print(f"\n===== {name} ({type(obj).__name__}) =====", flush=True)
    names = [n for n in dir(obj) if not n.startswith("__")]
    interesting = [
        n
        for n in names
        if any(
            k in n.lower()
            for k in ("particle", "fetch", "result", "simulate", "attach", "flush", "update")
        )
    ]
    print("  RELEVANT:", flush=True)
    for n in sorted(interesting):
        print(f"    {n}", flush=True)
    print(f"  (total {len(names)} attrs)", flush=True)


def main():
    dump("get_physx_simulation_interface", omni.physx.get_physx_simulation_interface())
    dump("get_physx_interface", omni.physx.get_physx_interface())
    try:
        dump("get_physx_scene_query_interface", omni.physx.get_physx_scene_query_interface())
    except Exception as e:
        print(f"  scene_query unavailable: {e}", flush=True)

    # any module-level factory that mentions particles
    mod = [n for n in dir(omni.physx) if "particle" in n.lower() or "interface" in n.lower()]
    print("\n===== omni.physx module-level =====", flush=True)
    for n in sorted(mod):
        print(f"    {n}", flush=True)
    print("\nAPI_PROBE_OK", flush=True)


if __name__ == "__main__":
    main()
    simulation_app.close()
