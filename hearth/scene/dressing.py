"""Shared scene composable: static set dressing (table, pedestal, key light).

Extracted verbatim from `lift_cup/env.py` L201-227. Robot-agnostic — no events,
so order-independent, but kept as one block to mirror the original assembly.
"""

from __future__ import annotations

import isaaclab.sim as sim_utils
from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
from isaaclab.sim.schemas.schemas_cfg import RigidBodyPropertiesCfg


def add_table_and_lights(env_cfg):
    """Table slab, pedestal, per-env key light; dim the dome (was env.py L201-227)."""
    # the stock SeattleLab table is instanceable (shared master prim — per-env
    # material changes can't stick), so use a plain slab we fully control.
    # kinematic RigidObject rather than AssetBase: the texture randomization term
    # requires an asset with a .cfg, and kinematic = still immovable
    # full-height block (kitchen-island look): with the realism floor a meter
    # below, a thin slab + the robot base visibly FLOAT (user QA 2026-07-15).
    # Top stays at z=0 (same tabletop the grasp was tuned on).
    env_cfg.scene.table = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Table",
        init_state=RigidObjectCfg.InitialStateCfg(pos=[0.5, 0.0, -0.5225]),
        spawn=sim_utils.CuboidCfg(
            size=(0.8, 1.6, 1.045),
            rigid_props=RigidBodyPropertiesCfg(kinematic_enabled=True),
            collision_props=sim_utils.CollisionPropertiesCfg(),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.55, 0.4, 0.25)),
        ),
    )
    # cabinet pedestal under the robot base (visual grounding; static)
    env_cfg.scene.pedestal = AssetBaseCfg(
        prim_path="{ENV_REGEX_NS}/Pedestal",
        init_state=AssetBaseCfg.InitialStateCfg(pos=[0.0, 0.0, -0.5225]),
        spawn=sim_utils.CuboidCfg(
            size=(0.42, 0.42, 1.045),
            collision_props=sim_utils.CollisionPropertiesCfg(),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.35, 0.35, 0.38)),
        ),
    )
    # per-env key light (the dome light is one global prim; see events.py)
    env_cfg.scene.key_light = AssetBaseCfg(
        prim_path="{ENV_REGEX_NS}/KeyLight",
        init_state=AssetBaseCfg.InitialStateCfg(pos=[0.3, 0.5, 1.0]),
        spawn=sim_utils.SphereLightCfg(intensity=30_000.0, radius=0.08),
    )
    env_cfg.scene.light.spawn.intensity = 1500.0  # dim the dome so the key light matters
