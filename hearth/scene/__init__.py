"""Shared, robot-agnostic scene composables.

Reusable building blocks factored out of `lift_cup/env.py` so every robot variant
(and, later, other cup tasks) assembles the same cup + randomization + dressing +
cameras. Robot-specific wiring (articulation, action terms, EE frame, controller)
stays per-robot under `hearth/tasks/<task>/<robot>/`; the one robot fact this
layer needs — the gripper contact-body pattern for finger friction — is passed in
via `RobotFacts.gripper_bodies`.

`apply_shared_scene` calls the block builders in the SAME order as the original
monolithic `__post_init__`. That order is load-bearing: the event manager runs
same-mode terms in definition order, so reordering changes the randomization RNG
stream and therefore the generated data. Do not reorder.
"""

from __future__ import annotations

from hearth.scene.cameras import CAM, CamCfg, _look_at_quat, add_cameras
from hearth.scene.dressing import add_table_and_lights
from hearth.scene.objects import add_cup
from hearth.scene.randomization import (
    add_appearance_randomization,
    add_distractors,
    add_physics_randomization,
)

__all__ = [
    "apply_shared_scene",
    "CAM",
    "CamCfg",
    "add_cameras",
    "add_cup",
    "add_table_and_lights",
    "add_physics_randomization",
    "add_appearance_randomization",
    "add_distractors",
    "_look_at_quat",
]


def apply_shared_scene(env_cfg, *, cup, rand, robot_facts, cam=CAM):
    """Wire the robot-agnostic scene onto `env_cfg`, in the canonical order.

    Mirrors the original `HearthLiftCupEnvCfg.__post_init__` middle section
    (env.py L122-403). The caller sets robot-specific bits (robot articulation,
    actions, command body, EE frame) around this call; nothing here touches them.
    """
    add_cup(env_cfg, cup, rand)  # L122-153
    add_physics_randomization(env_cfg, rand, robot_facts.gripper_bodies)  # L154-191
    add_table_and_lights(env_cfg)  # L201-227
    _textures = add_appearance_randomization(env_cfg, rand)  # L229-275
    _props, _distractors = add_distractors(env_cfg, rand)  # L279-351
    add_cameras(env_cfg, rand, cam)  # L353-394

    # asset-gated features skip SILENTLY when dirs are empty — say what got wired
    print(
        f"[hearth] realism wiring: textures={len(_textures)} "
        f"hdri={'ON' if hasattr(env_cfg.events, 'dome_hdri') else 'off'} "
        f"floor={'ON' if hasattr(env_cfg.events, 'dress_floor') else 'off'} "
        f"distractors={len(_distractors) if _props else 0}",
        flush=True,
    )
