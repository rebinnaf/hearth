"""Scripted pick-and-lift state machine for Hearth-Lift-Cup-v0.

Modeled on Isaac Lab's lift_cube_sm.py (PickAndLiftSm), reimplemented in plain
vectorized PyTorch: at our env counts the warp kernel buys nothing, and torch
keeps every threshold hackable while tuning. Same structure: per-env integer
state, dwell timers, transitions on "TCP close to target" or timeout.

The controller reads the cup pose from sim state (privileged — fine for data
generation: the pose is used by the expert only and never stored in the
dataset's observations). Actions are IK-Abs: (pos xyz, quat wxyz, gripper).
"""

import math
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

    # --- trajectory diversity (plan-1A step 7): one scripted style = policies
    # that overfit to one motion. All default OFF (regression-identical). ---
    side_grasp_frac: float = 0.0  # fraction of episodes grasping the body from the side
    # NOTE origin convention: SM_Mug_A2's root is the mug CENTER (rest z ~0.023
    # at our scales), so "upper body" is only ~1 cm above root. 0.045 closed on
    # air above the rim (2026-07-18 frame-strip debug). Procedural registry
    # cups have base-origin — right_cup's controller handles those separately.
    side_grasp_z: float = 0.010  # side grasp: TCP z target above cup root (upper body)
    # pure-horizontal approach at body height timed out in PRE_GRASP/DESCEND on
    # 16/20 gate episodes (wrist at table height, unreachable azimuths). Angled
    # approach from the reachable front hemisphere fixes both: the stand-off
    # backs off along -dir which now points up-and-back.
    side_pitch_deg: float = 40.0  # downward tilt of the approach from horizontal
    side_azimuth_range: tuple[float, float] = (-1.2, 1.2)  # rad, about +x (away from robot)
    # approach-speed jitter: per-episode cap on how far the commanded target may
    # lead the TCP during PRE_GRASP/DESCEND. (1.0, 1.0) disables the cap entirely.
    # Base must sit ABOVE the arm's natural peak (~1.8 m/s observed EE speed):
    # 1.2 slowed every episode into timeout territory (mixed60 run, 2026-07-18);
    # 2.0 makes scale>1 a near-no-op and scale<1 a moderate slowdown.
    approach_speed_mps: float = 2.0
    speed_scale: tuple[float, float] = (1.0, 1.0)
    pause_prob: float = 0.0  # chance of one extra dwell at PRE_GRASP or DESCEND arrival
    pause_s: tuple[float, float] = (0.2, 0.8)
    # side paths are longer; slow scales starved the 8 s episode budget (mixed60b:
    # side clean-episode success 3/10 at scale<0.9 vs 3/5 above). Timeout-artifact
    # failures aren't interesting data — floor the side-episode speed scale.
    side_speed_floor: float = 0.85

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

# grasp strategies
STRAT_TOP_DOWN = 0
STRAT_SIDE = 1
STRAT_NAMES = ["top_down", "side"]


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
        self.timeouts_by_state = torch.zeros(
            6, dtype=torch.long, device=device
        )  # which states stall
        # per-episode grasp orientation (wxyz); top-down default = gripper down.
        # Sampled in _sample_strategy alongside the approach direction.
        self.down_quat = torch.tensor([0.0, 1.0, 0.0, 0.0], device=device)
        self.grasp_quat = self.down_quat.repeat(num_envs, 1)
        # strategy state (plan-1A step 7)
        self.strategy = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.approach_dir = torch.tensor([0.0, 0.0, -1.0], device=device).repeat(num_envs, 1)
        self.approach_azim = torch.zeros(num_envs, device=device)
        self.speed_scale_val = torch.ones(num_envs, device=device)
        self.step_cap = torch.full((num_envs,), torch.inf, device=device)  # m per control step
        self.pause_state = torch.full((num_envs,), -1, dtype=torch.long, device=device)
        self.pause_extra = torch.zeros(num_envs, device=device)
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
        self._sample_strategy(env_ids)

    def _sample_strategy(self, env_ids):
        """Draw this episode's trajectory variant for the given envs."""
        cfg = self.cfg
        if not torch.is_tensor(env_ids):
            env_ids = torch.as_tensor(env_ids, device=self.device)
        n = len(env_ids)

        side = torch.rand(n, device=self.device) < cfg.side_grasp_frac
        azim = torch.empty(n, device=self.device).uniform_(*cfg.side_azimuth_range)
        self.strategy[env_ids] = side.long()
        self.approach_azim[env_ids] = torch.where(side, azim, torch.zeros_like(azim))
        # approach direction points TOWARD the cup: top-down = straight down,
        # side = front-hemisphere azimuth tilted side_pitch_deg below horizontal
        pitch = math.radians(cfg.side_pitch_deg)
        cp, sp = math.cos(pitch), math.sin(pitch)
        side_dir = torch.stack(
            [cp * torch.cos(azim), cp * torch.sin(azim), torch.full_like(azim, -sp)], dim=-1
        )
        down_dir = torch.tensor([0.0, 0.0, -1.0], device=self.device).expand(n, 3)
        self.approach_dir[env_ids] = torch.where(side.unsqueeze(-1), side_dir, down_dir)
        # side grasp orientation: hand z along the approach direction, finger
        # travel kept horizontal — q = qz(azim) * qy(90deg + pitch); Hamilton
        # product of (w1,0,0,z1) * (w2,0,y2,0) = (w1w2, -z1y2, w1y2, z1w2)
        half = azim / 2
        w1, z1 = torch.cos(half), torch.sin(half)
        b = 0.5 * (math.pi / 2 + pitch)
        cb, sb = math.cos(b), math.sin(b)
        side_quat = torch.stack([w1 * cb, -z1 * sb, w1 * sb, z1 * cb], dim=-1)
        self.grasp_quat[env_ids] = torch.where(
            side.unsqueeze(-1), side_quat, self.down_quat.expand(n, 4)
        )

        lo, hi = cfg.speed_scale
        if lo == 1.0 and hi == 1.0:  # jitter off: no cap at all (regression-identical)
            self.speed_scale_val[env_ids] = 1.0
            self.step_cap[env_ids] = torch.inf
        else:
            scale = lo + (hi - lo) * torch.rand(n, device=self.device)
            scale = torch.where(side, scale.clamp(min=cfg.side_speed_floor), scale)
            self.speed_scale_val[env_ids] = scale
            self.step_cap[env_ids] = scale * cfg.approach_speed_mps * self.dt

        paused = torch.rand(n, device=self.device) < cfg.pause_prob
        p_lo, p_hi = cfg.pause_s
        extra = p_lo + (p_hi - p_lo) * torch.rand(n, device=self.device)
        where = torch.randint(PRE_GRASP, DESCEND + 1, (n,), device=self.device)
        self.pause_state[env_ids] = torch.where(paused, where, torch.full_like(where, -1))
        self.pause_extra[env_ids] = torch.where(paused, extra, torch.zeros_like(extra))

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
        offset = torch.stack(
            [mag * torch.cos(angle), mag * torch.sin(angle), torch.zeros(n, device=self.device)],
            dim=-1,
        )
        chosen = self.failure_mode[env_ids] == FAIL_OFFSET
        self.fail_offset[env_ids] = torch.where(
            chosen.unsqueeze(-1), offset, torch.zeros_like(offset)
        )

        shallow = _uniform(*cfg.fail_shallow_m)
        chosen = self.failure_mode[env_ids] == FAIL_SHALLOW
        self.fail_shallow[env_ids] = torch.where(chosen, shallow, torch.zeros_like(shallow))

        release = _uniform(*cfg.fail_release_s)
        chosen = self.failure_mode[env_ids] == FAIL_RELEASE
        self.fail_release_s[env_ids] = torch.where(
            chosen, release, torch.full_like(release, torch.inf)
        )

    def strategy_params(self, env_id: int) -> dict:
        """This env's trajectory variant, for the episode PARAMS record."""
        out = {"strategy": STRAT_NAMES[int(self.strategy[env_id])]}
        if int(self.strategy[env_id]) == STRAT_SIDE:
            out["approach_azimuth_rad"] = round(float(self.approach_azim[env_id]), 4)
        if torch.isfinite(self.step_cap[env_id]):
            out["speed_scale"] = round(float(self.speed_scale_val[env_id]), 3)
        if float(self.pause_extra[env_id]) > 0:
            out["pause_s"] = round(float(self.pause_extra[env_id]), 3)
            out["pause_state"] = ["", "PRE_GRASP", "DESCEND"][int(self.pause_state[env_id])]
        return out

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

        # grasp height depends on strategy: top-down at grasp_z_offset, side at mid-body
        grasp_z = torch.where(
            self.strategy == STRAT_SIDE,
            torch.full_like(self.wait, cfg.side_grasp_z),
            torch.full_like(self.wait, cfg.grasp_z_offset),
        )
        grasp_pos = cup_pos + torch.stack(
            [torch.zeros_like(grasp_z), torch.zeros_like(grasp_z), grasp_z], dim=-1
        )
        # failure injection: lateral miss and/or stopping short of the grasp height
        grasp_pos = grasp_pos + self.fail_offset
        grasp_pos[:, 2] += self.fail_shallow
        # pre-grasp backs off along the approach direction (top-down: straight
        # above, exactly the pre-step-7 geometry; side: horizontal stand-off)
        pre_pos = grasp_pos - self.approach_dir * cfg.pre_grasp_height

        # target position per state (HOME holds current pose)
        target = torch.where(
            (self.state == HOME).unsqueeze(-1),
            ee_pos,
            torch.where(
                (self.state == PRE_GRASP).unsqueeze(-1),
                pre_pos,
                torch.where(
                    ((self.state == DESCEND) | (self.state == CLOSE)).unsqueeze(-1),
                    grasp_pos,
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

        # pause injection: one extra dwell at the sampled state's arrival
        dwell = cfg.dwell_s + torch.where(
            self.state == self.pause_state, self.pause_extra, torch.zeros_like(self.pause_extra)
        )
        advance = torch.zeros_like(arrived)
        advance |= (self.state == HOME) & (self.wait >= cfg.home_s)
        advance |= (self.state == PRE_GRASP) & arrived & (self.wait >= dwell)
        advance |= (self.state == DESCEND) & arrived & (self.wait >= dwell)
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

        # approach-speed jitter: cap how far the commanded target may lead the
        # TCP during the approach states (arrival still checks the true target;
        # HOME must keep echoing ee_pos exactly — the alignment witness relies on it)
        moving = (self.state == PRE_GRASP) | (self.state == DESCEND)
        delta = target - ee_pos
        dist = torch.linalg.norm(delta, dim=-1)
        needs_cap = moving & torch.isfinite(self.step_cap) & (dist > self.step_cap)
        if needs_cap.any():
            capped = ee_pos + delta * (self.step_cap / dist.clamp_min(1e-9)).unsqueeze(-1)
            target = torch.where(needs_cap.unsqueeze(-1), capped, target)

        return torch.cat([target, self.grasp_quat, gripper.unsqueeze(-1)], dim=-1)
