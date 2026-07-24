"""Shared scene composable: the manipulated cup object + its placement.

Extracted verbatim from `lift_cup/env.py` so both robot variants (and, later,
other tasks) assemble the cup identically. Robot-agnostic. The event-term
assignment order here is load-bearing — the event manager runs same-mode terms in
definition order, so reordering changes the randomization RNG stream. Keep it.
"""

from __future__ import annotations

from isaaclab.managers import SceneEntityCfg
from isaaclab.sim.schemas.schemas_cfg import MassPropertiesCfg, RigidBodyPropertiesCfg
from isaaclab.sim.spawners.from_files.from_files_cfg import UsdFileCfg
from isaaclab.assets import RigidObjectCfg


def add_cup(env_cfg, cup, rand):
    """Add the cup rigid object + its reset-pose wiring (was env.py L122-153)."""
    # object: the cup
    env_cfg.scene.object = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Object",
        init_state=RigidObjectCfg.InitialStateCfg(pos=list(cup.pos), rot=list(cup.rot)),
        spawn=UsdFileCfg(
            usd_path=cup.usd_path,
            scale=cup.scale,
            mass_props=MassPropertiesCfg(mass=cup.mass_kg),
            rigid_props=RigidBodyPropertiesCfg(
                solver_position_iteration_count=16,
                solver_velocity_iteration_count=1,
                max_angular_velocity=1000.0,
                max_linear_velocity=1000.0,
                max_depenetration_velocity=5.0,
                disable_gravity=False,
            ),
        ),
    )

    # the base cfg's reset event assumes a rigid body literally named "Object";
    # the cup's body name comes from its USD, so match the asset as a whole
    env_cfg.events.reset_object_position.params["asset_cfg"] = SceneEntityCfg("object")

    # --- week-2 randomization (all ranges from RandomizationCfg) ---
    # per-env cup scale requires each env's USD to be parsed individually
    env_cfg.scene.replicate_physics = False

    env_cfg.events.reset_object_position.params["pose_range"] = {
        "x": rand.cup_x,
        "y": rand.cup_y,
        "z": (0.0, 0.0),
        "yaw": rand.cup_yaw,
    }
