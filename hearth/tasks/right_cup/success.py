"""Success criterion for Hearth-Right-Cup-v0 (plan-1 Part A2).

Success = cup upright (tilt < max_tilt_deg), base on the table (root z near
its upright rest height), stable for min_hold_steps consecutive steps, AND
the gripper retreated (EE far from the cup) — mirrors utils/success.py's
latch structure so the audit/outcome machinery treats both tasks alike.
"""

from dataclasses import dataclass

import torch


@dataclass
class RightingSuccessCfg:
    max_tilt_deg: float = 10.0
    base_z_tol_m: float = 0.02  # |cup_z - table rest z| below this = base down
    min_hold_steps: int = 60
    min_retreat_m: float = 0.10  # EE at least this far from the cup


class RightingSuccessTracker:
    def __init__(self, cfg: RightingSuccessCfg, num_envs: int, device):
        self.cfg = cfg
        self.cos_max_tilt = torch.cos(torch.deg2rad(torch.tensor(float(cfg.max_tilt_deg)))).item()
        self.rest_z = torch.zeros(num_envs, device=device)  # upright rest height (set per episode)
        self.hold_count = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.succeeded = torch.zeros(num_envs, dtype=torch.bool, device=device)

    def reset_idx(self, env_ids):
        self.rest_z[env_ids] = 0.0
        self.hold_count[env_ids] = 0
        self.succeeded[env_ids] = False

    def set_rest_z(self, env_ids, rest_z: torch.Tensor):
        """Upright rest height of each env's cup root ≈ half its... no: the cup
        root sits at the base, so upright rest z ≈ table z. Caller supplies the
        value (registry bbox or a settled readback)."""
        self.rest_z[env_ids] = rest_z[env_ids] if rest_z.numel() > len(env_ids) else rest_z

    @staticmethod
    def up_z(cup_quat: torch.Tensor) -> torch.Tensor:
        """z-component of the cup's local +z in world frame (wxyz quats):
        1 - 2(qx^2 + qy^2) — torch twin of outcome._tilt_deg."""
        return 1.0 - 2.0 * (cup_quat[:, 1] ** 2 + cup_quat[:, 2] ** 2)

    def update(
        self, cup_pos: torch.Tensor, cup_quat: torch.Tensor, ee_pos: torch.Tensor
    ) -> torch.Tensor:
        upright = self.up_z(cup_quat) > self.cos_max_tilt
        based = (cup_pos[:, 2] - self.rest_z).abs() < self.cfg.base_z_tol_m
        retreated = torch.linalg.norm(ee_pos - cup_pos, dim=-1) > self.cfg.min_retreat_m
        active = upright & based & retreated
        self.hold_count = torch.where(
            active, self.hold_count + 1, torch.zeros_like(self.hold_count)
        )
        self.succeeded |= self.hold_count >= self.cfg.min_hold_steps
        return self.succeeded
