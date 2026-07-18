"""Gym registration for the cup-righting task."""

import gymnasium as gym

gym.register(
    id="Hearth-Right-Cup-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={"env_cfg_entry_point": f"{__name__}.right_cup_env_cfg:HearthRightCupEnvCfg"},
)

gym.register(
    id="Hearth-Right-Cup-Play-v0",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={"env_cfg_entry_point": f"{__name__}.right_cup_env_cfg:HearthRightCupEnvCfg_PLAY"},
)
