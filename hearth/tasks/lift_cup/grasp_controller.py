"""Scripted pick-and-lift state machine for Hearth-Lift-Cup-v0.

Modeled on Isaac Lab's lift_cube_sm.py (PickAndLiftSm), reimplemented in plain
vectorized PyTorch: at our env counts the warp kernel buys nothing, and torch
keeps every threshold hackable while tuning. Same structure: per-env integer
state, dwell timers, transitions on "TCP close to target" or timeout.

The controller reads the cup pose from sim state (privileged — fine for data
generation: the pose is used by the expert only and never stored in the
dataset's observations). Actions are IK-Abs: (pos xyz, quat wxyz, gripper).
"""

from dataclasses import dataclass

import torch

# states
HOME = 0
PRE_GRASP = 1
DESCEND = 2
CLOSE = 3
LIFT = 4
HOLD = 5

GRIPPER_OPEN = 1.0
GRIPPER_CLOSE = -1.0


@dataclass
class GraspCfg:
    """All grasp tunables. Log changes per attempt in NOTES.md while tuning."""

    # geometry (meters, relative to the cup root)
    pre_grasp_height: float = 0.10  # PRE_GRASP: hover this far above the grasp point
    grasp_z_offset: float = 0.0  # DESCEND: TCP z target = cup root z + this
    # (tried 0.015 against DESCEND stalls — made success worse; stalls were cup-width
    # collisions, fixed by narrowing the scale range in RandomizationCfg instead)
    lift_height: float = 0.15  # LIFT: raise this far above the grasp point
    # (success bar is +0.08 from rest; 0.15 leaves margin for ~1 cm IK undershoot)
    # transitions
    position_threshold: float = 0.01  # "arrived" when TCP within this of target
    dwell_s: float = 0.3  # settle time after arrival before advancing
    home_s: float = 0.2  # time spent in HOME before starting
    close_s: float = 0.5  # time given to CLOSE before lifting
    timeout_s: float = 3.0  # per-state cap: advance anyway (logs as timeout)


class GraspController:
    """Vectorized state machine; one instance drives all envs."""

    def __init__(self, cfg: GraspCfg, num_envs: int, dt: float, device):
        self.cfg = cfg
        self.num_envs = num_envs
        self.dt = float(dt)
        self.device = device
        self.state = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.wait = torch.zeros(num_envs, device=device)
        self.timeouts = torch.zeros(num_envs, dtype=torch.long, device=device)  # diagnostics
        self.timeouts_by_state = torch.zeros(6, dtype=torch.long, device=device)  # which states stall
        # fixed top-down orientation: gripper pointing down (wxyz)
        self.down_quat = torch.tensor([0.0, 1.0, 0.0, 0.0], device=device).repeat(num_envs, 1)
        # frozen at CLOSE→LIFT: the cup rises with the hand, so a live "cup + lift_height"
        # target climbs away from the arm forever and LIFT can never arrive
        self.lift_target = torch.zeros(num_envs, 3, device=device)

    def reset_idx(self, env_ids):
        self.state[env_ids] = HOME
        self.wait[env_ids] = 0.0
        self.timeouts[env_ids] = 0

    def compute(self, ee_pos: torch.Tensor, cup_pos: torch.Tensor) -> torch.Tensor:
        """ee_pos, cup_pos: (N, 3) in env-local frame. Returns (N, 8) IK-Abs actions."""
        cfg = self.cfg

        grasp_pos = cup_pos + torch.tensor([0.0, 0.0, cfg.grasp_z_offset], device=self.device)
        pre_pos = grasp_pos + torch.tensor([0.0, 0.0, cfg.pre_grasp_height], device=self.device)

        # target position per state (HOME holds current pose)
        target = torch.where(
            (self.state == HOME).unsqueeze(-1), ee_pos,
            torch.where(
                (self.state == PRE_GRASP).unsqueeze(-1), pre_pos,
                torch.where(
                    ((self.state == DESCEND) | (self.state == CLOSE)).unsqueeze(-1), grasp_pos,
                    self.lift_target,  # LIFT and HOLD
                ),
            ),
        )
        gripper = torch.where(
            self.state >= CLOSE,
            torch.full_like(self.wait, GRIPPER_CLOSE),
            torch.full_like(self.wait, GRIPPER_OPEN),
        )

        # transitions
        self.wait += self.dt
        arrived = torch.linalg.norm(ee_pos - target, dim=-1) < cfg.position_threshold
        timed_out = self.wait > cfg.timeout_s

        advance = torch.zeros_like(arrived)
        advance |= (self.state == HOME) & (self.wait >= cfg.home_s)
        advance |= (self.state == PRE_GRASP) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == DESCEND) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == CLOSE) & (self.wait >= cfg.close_s)
        advance |= (self.state == LIFT) & arrived & (self.wait >= cfg.dwell_s)
        # timeout: move on rather than stall forever (HOLD never advances)
        hit_timeout = timed_out & (self.state != HOLD) & ~advance
        self.timeouts += hit_timeout.long()
        if hit_timeout.any():
            self.timeouts_by_state += torch.bincount(self.state[hit_timeout], minlength=6)
        advance |= hit_timeout

        # freeze the lift destination as the grasp closes
        leaving_close = advance & (self.state == CLOSE)
        if leaving_close.any():
            frozen = grasp_pos + torch.tensor([0.0, 0.0, cfg.lift_height], device=self.device)
            self.lift_target[leaving_close] = frozen[leaving_close]

        self.state = torch.where(advance & (self.state != HOLD), self.state + 1, self.state)
        self.wait = torch.where(advance, torch.zeros_like(self.wait), self.wait)

        return torch.cat([target, self.down_quat, gripper.unsqueeze(-1)], dim=-1)
