"""Hearth-Right-Cup-v0: right a side-lying cup (plan-1 Part A2).

Subclasses the lift task's cfg: same table/robot/cameras/randomization, but
the cup spawns LYING ON ITS SIDE with a random tip direction, and — when the
procedural registry exists — each env gets a different generated cup via
MultiUsdFileCfg. Per-cup size/mass are baked into the USDs; the inherited
runtime scale/mass randomization terms are REMOVED (the known 100x MultiUsd
scale bug — see lift_cup/env.py's realism notes and STATUS 2026-07-15).
"""

import math
import os
from pathlib import Path

import isaaclab.sim as sim_utils
from isaaclab.utils import configclass

from hearth.assets_gen.registry import passing_usd_paths
from hearth.tasks.lift_cup.franka.env import HearthLiftCupEnvCfg

_REPO_ROOT = Path(__file__).resolve().parents[3]
# instance keeps assets on NFS, not inside the repo copy — override via env
CUPS_DIR = Path(os.environ.get("HEARTH_CUPS_DIR", _REPO_ROOT / "assets" / "cups"))


@configclass
class HearthRightCupEnvCfg(HearthLiftCupEnvCfg):
    def __post_init__(self):
        super().__post_init__()
        # the full maneuver (9 states incl. two rotation phases) + the 60-step
        # success hold needs headroom: at 10 s, episodes that righted the cup
        # late ran out of latch time (gate6b: 15/20 ended upright, only 10 latched)
        self.episode_length_s = 12.0

        # side-lying spawn: 90 deg about x, dropped from just above the table;
        # reset term randomizes yaw (tip direction) + position via the library
        # reset_root_state_uniform the base cfg already wires
        obj = self.scene.object
        obj.init_state.pos = (0.5, 0.0, 0.05)
        obj.init_state.rot = (math.sqrt(0.5), math.sqrt(0.5), 0.0, 0.0)  # wxyz
        self.events.reset_object_position.params["pose_range"] = {
            "x": (-0.10, 0.10),
            "y": (-0.20, 0.20),
            "z": (0.0, 0.0),
            # roll spins the cup about its (now horizontal) axis; yaw sets the
            # tip direction — both relative to the side-lying init rot
            "roll": (-math.pi, math.pi),
            "yaw": (-math.pi, math.pi),
        }

        registry_cups = passing_usd_paths(CUPS_DIR)
        if registry_cups:
            # per-env cup variety; size/mass baked per USD -> NO scale/mass events
            obj.spawn = sim_utils.MultiUsdFileCfg(
                usd_path=registry_cups,
                random_choice=True,
                rigid_props=obj.spawn.rigid_props,
            )
            self.events.cup_scale = None
            self.events.cup_mass = None
            print(
                f"RIGHT_CUP: registry live — {len(registry_cups)} cups from {CUPS_DIR}", flush=True
            )
        else:
            # canonical-cup debugging mode (milestone 2): keep the single asset
            # and the inherited scale/mass randomization
            print(
                f"RIGHT_CUP: no registry at {CUPS_DIR} — falling back to the canonical cup",
                flush=True,
            )


@configclass
class HearthRightCupEnvCfg_PLAY(HearthRightCupEnvCfg):
    def __post_init__(self):
        super().__post_init__()
        self.scene.num_envs = 2
