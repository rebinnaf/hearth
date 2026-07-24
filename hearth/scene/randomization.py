"""Shared scene composables: domain randomization event wiring.

Extracted verbatim from `lift_cup/env.py`. Robot-agnostic except that the
finger/jaw friction term needs the gripper contact-body pattern, which is a robot
fact passed in (`gripper_bodies`) rather than a hard-coded `panda_.*finger`.

Event-term assignment order is load-bearing (same-mode terms run in definition
order → RNG stream). The three functions here are called in a fixed order by the
task's `apply_shared_scene`; do not reorder the assignments within them.
"""

from __future__ import annotations

import glob
import math
import os

from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import SceneEntityCfg

from isaaclab_tasks.manager_based.manipulation.lift import mdp

from hearth.scene import events as hearth_events


def add_physics_randomization(env_cfg, rand, gripper_bodies):
    """Cup scale/mass/material + gripper-contact friction (was env.py L154-191)."""
    env_cfg.events.cup_scale = EventTerm(
        func=mdp.randomize_rigid_body_scale,
        mode="prestartup",
        params={"scale_range": rand.cup_scale, "asset_cfg": SceneEntityCfg("object")},
    )
    env_cfg.events.cup_mass = EventTerm(
        func=mdp.randomize_rigid_body_mass,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("object"),
            "mass_distribution_params": rand.cup_mass_kg,
            "operation": "abs",
        },
    )
    env_cfg.events.cup_physics_material = EventTerm(
        func=mdp.randomize_rigid_body_material,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("object"),
            "static_friction_range": rand.static_friction,
            "dynamic_friction_range": rand.dynamic_friction,
            "restitution_range": rand.restitution,
            "num_buckets": rand.friction_buckets,
            "make_consistent": True,
        },
    )
    env_cfg.events.finger_physics_material = EventTerm(
        func=mdp.randomize_rigid_body_material,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("robot", body_names=gripper_bodies),
            "static_friction_range": rand.static_friction,
            "dynamic_friction_range": rand.dynamic_friction,
            "restitution_range": rand.restitution,
            "num_buckets": rand.friction_buckets,
            "make_consistent": True,
        },
    )


def add_appearance_randomization(env_cfg, rand):
    """Cup color, key light, table texture, HDRI dome, floor (was env.py L229-275)."""
    env_cfg.events.cup_color = EventTerm(
        func=hearth_events.randomize_cup_color,
        mode="reset",
        params={"r": rand.cup_color_r, "g": rand.cup_color_g, "b": rand.cup_color_b},
    )
    env_cfg.events.key_light = EventTerm(
        func=hearth_events.randomize_key_light,
        mode="reset",
        params={
            "intensity_range": rand.light_intensity,
            "color_temp_range_k": rand.light_color_temp_k,
            "pos_jitter_m": rand.light_pos_jitter_m,
        },
    )
    # table texture: PBR sets preferred (Color+NormalGL+Roughness discovered by
    # the term), week-2 flat JPGs as fallback; wired only where assets exist
    _textures = [
        t
        for t in sorted(glob.glob(f"{rand.pbr_dir}/*/*_Color.jpg"))
        if not any(x in t for x in rand.table_material_exclude)
    ] or sorted(glob.glob(f"{rand.texture_dir}/*.jpg"))
    if _textures:
        env_cfg.events.table_texture = EventTerm(
            func=hearth_events.randomize_table_texture,
            mode="reset",
            params={
                "texture_paths": _textures,
                "tablecloth_prob": rand.tablecloth_prob,
                "fabric_prefixes": rand.fabric_prefixes,
            },
        )

    # --- realism sprint: kitchen HDRI dome (per RUN — global prim) ---
    if glob.glob(f"{rand.hdri_dir}/*.hdr") or glob.glob(f"{rand.hdri_dir}/*.exr"):
        env_cfg.events.dome_hdri = EventTerm(
            func=hearth_events.set_dome_hdri,
            mode="startup",
            params={"hdri_dir": rand.hdri_dir, "intensity": rand.hdri_intensity},
        )
    # textured visual floor instead of the synthetic grid (startup, cosmetic)
    _floor_tex = sorted(glob.glob(f"{rand.pbr_dir}/WoodFloor*/*_Color.jpg"))
    if _floor_tex:
        env_cfg.events.dress_floor = EventTerm(
            func=hearth_events.dress_floor,
            mode="startup",
            params={"texture_path": _floor_tex[0]},
        )
    return _textures


def add_distractors(env_cfg, rand):
    """Distractor props: per-env asset + per-episode pose (was env.py L279-351)."""
    _props = sorted(glob.glob(f"{rand.distractor_dir}/*.usd"))
    _distractors = []
    if _props:
        from isaaclab.sim.spawners.from_files.from_files_cfg import UsdFileCfg  # noqa: F401
        import isaaclab.sim as sim_utils
        from isaaclab.assets import RigidObjectCfg
        from isaaclab.sim.schemas.schemas_cfg import RigidBodyPropertiesCfg

        for k, band in enumerate(rand.distractor_y_bands):
            name = f"distractor_{k}"
            _distractors.append(name)
            setattr(
                env_cfg.scene,
                name,
                RigidObjectCfg(
                    prim_path="{ENV_REGEX_NS}/" + f"Distractor{k}",
                    init_state=RigidObjectCfg.InitialStateCfg(
                        # z=0.12: a 1.15-scale mug centered lower intersects the
                        # tabletop at spawn -> PhysX depenetration launch
                        pos=(0.5, (band[0] + band[1]) / 2, 0.12)
                    ),
                    spawn=sim_utils.MultiUsdFileCfg(
                        usd_path=_props,
                        random_choice=True,
                        rigid_props=RigidBodyPropertiesCfg(
                            solver_position_iteration_count=16,
                            solver_velocity_iteration_count=1,
                        ),
                    ),
                ),
            )
        # library reset term per distractor (own custom pose-writer teleported
        # mugs onto cameras with MultiUsd assets — view-indexing subtlety;
        # NOTES 2026-07-15). pose_range is RELATIVE to each asset's init_state.
        for k, name in enumerate(_distractors):
            band = rand.distractor_y_bands[k]
            half_band = (band[1] - band[0]) / 2
            setattr(
                env_cfg.events,
                f"{name}_pose",
                EventTerm(
                    func=mdp.reset_root_state_uniform,
                    mode="reset",
                    params={
                        "pose_range": {
                            "x": rand.distractor_x,
                            "y": (-half_band, half_band),
                            "z": (0.0, 0.0),
                            "yaw": (-math.pi, math.pi),
                        },
                        "velocity_range": {},
                        "asset_cfg": SceneEntityCfg(name),
                    },
                ),
            )
        # NO scale randomization on MultiUsd distractors: randomize_rigid_body_scale
        # SETS absolute scale on a prim carrying the asset's internal unit
        # correction -> 100x mugs filling the cameras (NOTES 2026-07-15).
        # Size variety comes from the three prop variants themselves.
        # Prop COLOR binding also produced camera-filling artifacts on MultiUsd
        # assets — parked (HEARTH_PROP_COLOR=1 re-enables for future debugging).
        for k, name in enumerate(_distractors):
            if os.environ.get("HEARTH_PROP_COLOR"):  # experimental, see above
                setattr(
                    env_cfg.events,
                    f"{name}_color",
                    EventTerm(
                        func=hearth_events.randomize_cup_color,
                        mode="reset",
                        params={
                            "r": rand.cup_color_r,
                            "g": rand.cup_color_g,
                            "b": rand.cup_color_b,
                            "prim_name": f"Distractor{k}",
                            "record_key": f"{name}_color_rgb",
                        },
                    ),
                )
    return _props, _distractors
