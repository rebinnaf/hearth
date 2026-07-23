"""Hearth lift-cup task registration."""

import gymnasium as gym

gym.register(
    id="Hearth-Lift-Cup-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.env:HearthLiftCupEnvCfg"},
    disable_env_checker=True,
)

gym.register(
    id="Hearth-Lift-Cup-Play-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    kwargs={"env_cfg_entry_point": f"{__name__}.env:HearthLiftCupEnvCfg_PLAY"},
    disable_env_checker=True,
)
