"""Hearth lift-cup task registration (per-robot variants).

Franka is the incumbent; SO-101 is additive (epic `so101-robot`). Both reuse the
shared scene (`hearth.scene`) and differ only in their `<robot>/env.py` +
`<robot>/controller.py`. The SO-101 env is spawn-ready (bring-up M2); its scripted
lift controller is a stub until epic M3.
"""

import gymnasium as gym

# --- Franka (default) ---
gym.register(
    id="Hearth-Lift-Cup-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.franka.env:HearthLiftCupEnvCfg"},
    disable_env_checker=True,
)

gym.register(
    id="Hearth-Lift-Cup-Play-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.franka.env:HearthLiftCupEnvCfg_PLAY"},
    disable_env_checker=True,
)

# --- SO-101 (bring-up M2: spawnable; no success bar yet) ---
gym.register(
    id="Hearth-Lift-Cup-SO101-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.so101.env:HearthLiftCupSO101EnvCfg"},
    disable_env_checker=True,
)

gym.register(
    id="Hearth-Lift-Cup-SO101-Play-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.so101.env:HearthLiftCupSO101EnvCfg_PLAY"},
    disable_env_checker=True,
)

# Which gym id backs each --robot choice (used by run.py dispatch).
ROBOT_TASKS = {"franka": "Hearth-Lift-Cup-v0", "so101": "Hearth-Lift-Cup-SO101-v0"}
