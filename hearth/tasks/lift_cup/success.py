"""Episode success labeling for cup-lift episodes.

Definition (week-1 spec): success = cup is at least `min_lift` above where it
started AND the gripper has been holding it (commanded closed, fingers not
pinched empty) for `min_hold_steps` consecutive steps. This same function
labels the week-3 dataset episodes.
"""

from dataclasses import dataclass

import torch


@dataclass
class SuccessCfg:
    min_lift: float = 0.08  # cup must rise this far above its episode-start z
    min_hold_steps: int = 60  # consecutive steps the hold must persist
    min_finger_gap: float = 0.008  # fingers closer than this = pinched air, not a hold


class SuccessTracker:
    """Vectorized per-env success tracking. Call reset_idx on env reset, update each step."""

    def __init__(self, cfg: SuccessCfg, num_envs: int, device):
        self.cfg = cfg
        self.baseline_z = torch.zeros(num_envs, device=device)
        self.hold_count = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.succeeded = torch.zeros(num_envs, dtype=torch.bool, device=device)

    def reset_idx(self, env_ids):
        """Clear counters. Baseline is set separately once the cup has settled —
        at reset it still hangs at spawn height, which would inflate the bar."""
        self.baseline_z[env_ids] = torch.inf  # no success until a baseline exists
        self.hold_count[env_ids] = 0
        self.succeeded[env_ids] = False

    def set_baseline(self, env_ids, cup_z: torch.Tensor):
        """cup_z: (N,) current cup root z; call when the cup is at rest."""
        self.baseline_z[env_ids] = cup_z[env_ids]

    def update(
        self, cup_z: torch.Tensor, gripper_closed_cmd: torch.Tensor, finger_gap: torch.Tensor
    ):
        """All args (N,). finger_gap = sum of both finger joint positions (0 = fully shut)."""
        lifted = cup_z > self.baseline_z + self.cfg.min_lift
        holding = gripper_closed_cmd & (finger_gap > self.cfg.min_finger_gap)
        active = lifted & holding
        # consecutive: reset the streak the moment the hold breaks
        self.hold_count = torch.where(
            active, self.hold_count + 1, torch.zeros_like(self.hold_count)
        )
        self.succeeded |= self.hold_count >= self.cfg.min_hold_steps
        return self.succeeded
