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

    # --- deliberate failure injection (week 4; labs want failure data) ---
    # fraction of episodes that get an injected failure, split evenly across
    # modes. Injected params are exposed via failure_params() and recorded in
    # PARAMS; the success label stays honest (an injected episode that still
    # succeeds is labeled success=true).
    fail_frac: float = 0.0
    fail_offset_m: tuple[float, float] = (0.02, 0.05)  # offset_grasp: lateral miss distance
    fail_shallow_m: tuple[float, float] = (0.02, 0.04)  # shallow_descend: stop short of grasp z
    # early_release: delay after LIFT begins. Capped at 1.0 s: in the 5k run the
    # 1.5 s tail let 20% of releases land AFTER the 60-step success latch
    # ("success" episodes ending in a drop — see NOTES 2026-07-14)
    fail_release_s: tuple[float, float] = (0.3, 1.0)


# failure modes
FAIL_NONE = 0
FAIL_OFFSET = 1
FAIL_RELEASE = 2
FAIL_SHALLOW = 3
FAIL_NAMES = ["none", "offset_grasp", "early_release", "shallow_descend"]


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
        # failure injection (sampled per episode in reset_idx)
        self.failure_mode = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.fail_offset = torch.zeros(num_envs, 3, device=device)  # offset_grasp: lateral
        self.fail_shallow = torch.zeros(num_envs, device=device)  # shallow_descend: +z stop
        self.fail_release_s = torch.full((num_envs,), torch.inf, device=device)  # early_release
        self.lift_elapsed = torch.zeros(num_envs, device=device)

    def reset_idx(self, env_ids):
        self.state[env_ids] = HOME
        self.wait[env_ids] = 0.0
        self.timeouts[env_ids] = 0
        self._sample_failures(env_ids)

    def _sample_failures(self, env_ids):
        """Draw this episode's failure injection for the given envs."""
        cfg = self.cfg
        if not torch.is_tensor(env_ids):
            env_ids = torch.as_tensor(env_ids, device=self.device)
        n = len(env_ids)
        self.failure_mode[env_ids] = FAIL_NONE
        self.fail_offset[env_ids] = 0.0
        self.fail_shallow[env_ids] = 0.0
        self.fail_release_s[env_ids] = torch.inf
        self.lift_elapsed[env_ids] = 0.0
        if cfg.fail_frac <= 0.0:
            return
        inject = torch.rand(n, device=self.device) < cfg.fail_frac
        # split injected episodes evenly across the three modes
        mode = torch.randint(FAIL_OFFSET, FAIL_SHALLOW + 1, (n,), device=self.device)
        self.failure_mode[env_ids] = torch.where(inject, mode, torch.zeros_like(mode))

        def _uniform(lo, hi):
            return lo + (hi - lo) * torch.rand(n, device=self.device)

        # offset_grasp: random direction in the xy plane, magnitude from cfg
        angle = 2 * torch.pi * torch.rand(n, device=self.device)
        mag = _uniform(*cfg.fail_offset_m)
        offset = torch.stack([mag * torch.cos(angle), mag * torch.sin(angle), torch.zeros(n, device=self.device)], dim=-1)
        chosen = self.failure_mode[env_ids] == FAIL_OFFSET
        self.fail_offset[env_ids] = torch.where(chosen.unsqueeze(-1), offset, torch.zeros_like(offset))

        shallow = _uniform(*cfg.fail_shallow_m)
        chosen = self.failure_mode[env_ids] == FAIL_SHALLOW
        self.fail_shallow[env_ids] = torch.where(chosen, shallow, torch.zeros_like(shallow))

        release = _uniform(*cfg.fail_release_s)
        chosen = self.failure_mode[env_ids] == FAIL_RELEASE
        self.fail_release_s[env_ids] = torch.where(
            chosen, release, torch.full_like(release, torch.inf)
        )

    def failure_params(self, env_id: int) -> dict:
        """This env's current injection, for the episode PARAMS record."""
        mode = int(self.failure_mode[env_id])
        out = {"failure_mode": FAIL_NAMES[mode]}
        if mode == FAIL_OFFSET:
            out["failure_offset_m"] = [round(float(v), 4) for v in self.fail_offset[env_id, :2]]
        elif mode == FAIL_SHALLOW:
            out["failure_shallow_m"] = round(float(self.fail_shallow[env_id]), 4)
        elif mode == FAIL_RELEASE:
            out["failure_release_s"] = round(float(self.fail_release_s[env_id]), 4)
        return out

    def compute(self, ee_pos: torch.Tensor, cup_pos: torch.Tensor) -> torch.Tensor:
        """ee_pos, cup_pos: (N, 3) in env-local frame. Returns (N, 8) IK-Abs actions."""
        cfg = self.cfg

        grasp_pos = cup_pos + torch.tensor([0.0, 0.0, cfg.grasp_z_offset], device=self.device)
        # failure injection: lateral miss and/or stopping short of the grasp height
        grasp_pos = grasp_pos + self.fail_offset
        grasp_pos[:, 2] += self.fail_shallow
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
        # early_release injection: once the lift has run for the sampled delay,
        # open the gripper (the cup drops from height)
        self.lift_elapsed = torch.where(
            self.state >= LIFT, self.lift_elapsed + self.dt, self.lift_elapsed
        )
        released = self.lift_elapsed > self.fail_release_s
        gripper = torch.where(
            (self.state >= CLOSE) & ~released,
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
