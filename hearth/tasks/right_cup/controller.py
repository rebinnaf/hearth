"""Scripted cup-righting state machine for Hearth-Right-Cup-v0 (plan-1 A2).

Grasp a side-lying cup from above (fingers straddling the body, travel
perpendicular to the lying axis), lift, rotate the wrist 90 deg about the
horizontal axis that brings the base down, lower until the base meets the
table, release, retreat. Same vectorized-torch skeleton as
lift_cup/controller.py (per-env state ints, dwell/timeout transitions,
IK-Abs (N, 8) actions, frozen targets once the grasp closes).

Quaternion helpers are implemented inline (wxyz Hamilton products) so the
module stays importable without isaaclab; tests/test_righting_math.py checks
the math against numpy references.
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
ROTATE = 5  # bulk of the rotation, up high (to rotate_deg)
LOWER = 6
SQUARE = 7  # finish the last degrees at the bottom (to rotate_full_deg)
RELEASE = 8
RETREAT = 9  # terminal — never advances

STATE_NAMES = [
    "HOME",
    "PRE_GRASP",
    "DESCEND",
    "CLOSE",
    "LIFT",
    "ROTATE",
    "LOWER",
    "SQUARE",
    "RELEASE",
    "RETREAT",
]

GRIPPER_OPEN = 1.0
GRIPPER_CLOSE = -1.0


@dataclass
class RightCfg:
    """Righting tunables. Tune grasp_axis_frac so the rotated base clears the table."""

    # geometry
    pre_grasp_standoff: float = 0.10  # hover height above the grasp point
    grasp_axis_frac: float = 0.5  # grasp point along the body axis, measured FROM THE BASE
    # where the asset root sits along that axis: 0.0 = base-origin (procedural
    # registry cups), 0.5 = center-origin (SM_Mug_A2 canonical — the same
    # convention trap that broke the side grasp; see NOTES 2026-07-18)
    cup_origin_frac: float = 0.0
    cup_height_m: float = 0.060  # fallback when the runner has no per-cup registry data
    lift_height: float = 0.10
    # two-phase rotation (2026-07-18 debug): full-vertical UP HIGH leaves the
    # wrist in a config whose IK floor is ~10 cm, and releasing with ANY
    # residual tilt rolls the mug onto its handle (the 35-degree lean). So:
    # rotate to 78 up high (friendly wrist), LOWER to base height, then SQUARE
    # the last degrees at the bottom before releasing.
    rotate_deg: float = 78.0
    rotate_full_deg: float = 90.0
    # squaring trades position for orientation and drifts the TCP ~2 cm UP,
    # re-creating the release drop. Dip the SQUARE position target below the
    # floor so the tradeoff nets out at the table, and give it time to sink.
    square_dip_m: float = 0.03
    square_s: float = 1.0
    rotate_rate_dps: float = 90.0  # wrist angle step rate during ROTATE
    table_z: float = 0.0  # env-local table-top height
    lower_clearance: float = 0.005  # cup base ends this far above the table
    retreat_dist: float = 0.12  # RETREAT: back up this far above the release point
    # transitions (mirroring GraspCfg)
    position_threshold: float = 0.01
    dwell_s: float = 0.3
    home_s: float = 0.2
    close_s: float = 0.5
    release_s: float = 0.4
    timeout_s: float = 3.0


def quat_mul(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    """Hamilton product, wxyz, batched (N, 4) x (N, 4)."""
    aw, ax, ay, az = a.unbind(-1)
    bw, bx, by, bz = b.unbind(-1)
    return torch.stack(
        [
            aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
        ],
        dim=-1,
    )


def quat_from_angle_axis(angle: torch.Tensor, axis: torch.Tensor) -> torch.Tensor:
    """(N,) angle rad + (N, 3) unit axis -> (N, 4) wxyz."""
    half = 0.5 * angle
    return torch.cat([torch.cos(half).unsqueeze(-1), axis * torch.sin(half).unsqueeze(-1)], dim=-1)


def cup_up_axis(cup_quat: torch.Tensor) -> torch.Tensor:
    """World direction of the cup's local +z (base->mouth), wxyz quats, (N, 4) -> (N, 3)."""
    w, x, y, z = cup_quat.unbind(-1)
    return torch.stack([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)], dim=-1)


class RightingController:
    """Vectorized righting state machine; one instance drives all envs."""

    def __init__(self, cfg: RightCfg, num_envs: int, dt: float, device):
        self.cfg = cfg
        self.num_envs = num_envs
        self.dt = float(dt)
        self.device = device
        self.state = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.wait = torch.zeros(num_envs, device=device)
        self.timeouts = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.timeouts_by_state = torch.zeros(len(STATE_NAMES), dtype=torch.long, device=device)
        # per-cup metadata (registry-fed via set_cup_meta; falls back to cfg)
        self.cup_height = torch.full((num_envs,), cfg.cup_height_m, device=device)
        # frozen at CLOSE: lying axis, rotation axis, grasp quat, pivot target
        self.lying_axis = torch.zeros(num_envs, 3, device=device)
        self.rot_axis = torch.zeros(num_envs, 3, device=device)
        self.grasp_quat = torch.zeros(num_envs, 4, device=device)
        self.lift_target = torch.zeros(num_envs, 3, device=device)
        self.angle = torch.zeros(num_envs, device=device)  # ROTATE progress, rad

    def set_cup_meta(self, env_ids, heights: torch.Tensor):
        self.cup_height[env_ids] = heights

    def reset_idx(self, env_ids):
        self.state[env_ids] = HOME
        self.wait[env_ids] = 0.0
        self.timeouts[env_ids] = 0
        self.angle[env_ids] = 0.0

    def strategy_params(self, env_id: int) -> dict:
        return {
            "grasp_axis_frac": self.cfg.grasp_axis_frac,
            "rotate_deg": self.cfg.rotate_deg,
            "cup_height_m": round(float(self.cup_height[env_id]), 4),
        }

    def compute(
        self, ee_pos: torch.Tensor, cup_pos: torch.Tensor, cup_quat: torch.Tensor
    ) -> torch.Tensor:
        """All args (N, ...) env-local. Returns (N, 8) IK-Abs actions."""
        cfg = self.cfg
        n = self.num_envs
        z_hat = torch.tensor([0.0, 0.0, 1.0], device=self.device).expand(n, 3)

        # live lying geometry (used until CLOSE freezes it)
        u = cup_up_axis(cup_quat)
        u_h = u.clone()
        u_h[:, 2] = 0.0
        u_norm = torch.linalg.norm(u_h, dim=-1, keepdim=True).clamp_min(1e-6)
        u_h = u_h / u_norm  # horizontal lying direction (base -> mouth)

        # axial offset from the ROOT to the grasp point (origin-aware); the
        # grip-to-base distance used by LOWER stays grasp_axis_frac * height
        grip_offset = cfg.grasp_axis_frac * self.cup_height
        root_offset = (cfg.grasp_axis_frac - cfg.cup_origin_frac) * self.cup_height
        grasp_pos = cup_pos + u_h * root_offset.unsqueeze(-1)
        # grasp orientation: hand down, finger travel perpendicular to the axis.
        # A top-down grasp is symmetric under a 180-degree yaw flip — fold psi
        # into [-pi/2, pi/2] so the wrist stays in the reachable half-plane
        # (random tip directions otherwise put half the episodes into DESCEND/
        # LOWER timeout configs — milestone-3 gate, 2026-07-18)
        psi = torch.atan2(-u_h[:, 1], -u_h[:, 0])
        psi = torch.where(psi > math.pi / 2, psi - math.pi, psi)
        psi = torch.where(psi < -math.pi / 2, psi + math.pi, psi)
        half = 0.5 * psi
        live_quat = torch.stack(
            [torch.zeros_like(half), torch.cos(half), torch.sin(half), torch.zeros_like(half)],
            dim=-1,
        )  # qz(psi) * (0,1,0,0)

        pre_pos = grasp_pos + z_hat * cfg.pre_grasp_standoff

        before_close = self.state <= CLOSE
        quat = torch.where(before_close.unsqueeze(-1), live_quat, self.grasp_quat)

        # ROTATE/SQUARE: step the wrist angle about the frozen horizontal axis
        rotating = (self.state == ROTATE) | (self.state == SQUARE)
        max_angle = torch.where(
            self.state >= SQUARE,
            torch.full_like(self.angle, math.radians(cfg.rotate_full_deg)),
            torch.full_like(self.angle, math.radians(cfg.rotate_deg)),
        )
        self.angle = torch.where(
            rotating,
            torch.minimum(self.angle + math.radians(cfg.rotate_rate_dps) * self.dt, max_angle),
            self.angle,
        )
        rot_quat = quat_mul(quat_from_angle_axis(self.angle, self.rot_axis), self.grasp_quat)
        after_rotate = self.state >= ROTATE
        quat = torch.where(after_rotate.unsqueeze(-1), rot_quat, quat)

        # position target per state
        lower_z = cfg.table_z + cfg.lower_clearance + grip_offset
        lower_pos = self.lift_target.clone()
        lower_pos[:, 2] = lower_z
        square_pos = lower_pos - z_hat * cfg.square_dip_m
        retreat_pos = lower_pos + z_hat * cfg.retreat_dist

        target = torch.where(
            (self.state == HOME).unsqueeze(-1),
            ee_pos,
            torch.where(
                (self.state == PRE_GRASP).unsqueeze(-1),
                pre_pos,
                torch.where(
                    ((self.state == DESCEND) | (self.state == CLOSE)).unsqueeze(-1),
                    grasp_pos,
                    torch.where(
                        ((self.state == LIFT) | (self.state == ROTATE)).unsqueeze(-1),
                        self.lift_target,
                        torch.where(
                            (self.state == SQUARE).unsqueeze(-1),
                            square_pos,
                            torch.where(
                                ((self.state == LOWER) | (self.state == RELEASE)).unsqueeze(-1),
                                lower_pos,
                                retreat_pos,
                            ),
                        ),
                    ),
                ),
            ),
        )

        gripper = torch.where(
            (self.state >= CLOSE) & (self.state <= SQUARE),
            torch.full_like(self.wait, GRIPPER_CLOSE),
            torch.full_like(self.wait, GRIPPER_OPEN),
        )

        # transitions
        self.wait += self.dt
        arrived = torch.linalg.norm(ee_pos - target, dim=-1) < cfg.position_threshold
        timed_out = self.wait > cfg.timeout_s
        angle_done = self.angle >= math.radians(cfg.rotate_deg) - 1e-6
        angle_full = self.angle >= math.radians(cfg.rotate_full_deg) - 1e-6

        advance = torch.zeros_like(arrived)
        advance |= (self.state == HOME) & (self.wait >= cfg.home_s)
        advance |= (self.state == PRE_GRASP) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == DESCEND) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == CLOSE) & (self.wait >= cfg.close_s)
        advance |= (self.state == LIFT) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == ROTATE) & angle_done & (self.wait >= cfg.dwell_s)
        advance |= (self.state == LOWER) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == SQUARE) & angle_full & (self.wait >= cfg.square_s)
        advance |= (self.state == RELEASE) & (self.wait >= cfg.release_s)
        hit_timeout = timed_out & (self.state != RETREAT) & ~advance
        self.timeouts += hit_timeout.long()
        if hit_timeout.any():
            self.timeouts_by_state += torch.bincount(
                self.state[hit_timeout], minlength=len(STATE_NAMES)
            )
        advance |= hit_timeout

        # freeze grasp geometry as the fingers close: lying axis, the rotation
        # axis that brings the base down (w = u x z: R(90, w) u = z), the
        # orientation, and the lift pivot
        leaving_close = advance & (self.state == CLOSE)
        if leaving_close.any():
            w_axis = torch.cross(u_h, z_hat, dim=-1)
            w_axis = w_axis / torch.linalg.norm(w_axis, dim=-1, keepdim=True).clamp_min(1e-6)
            ids = leaving_close
            self.lying_axis[ids] = u_h[ids]
            self.rot_axis[ids] = w_axis[ids]
            self.grasp_quat[ids] = live_quat[ids]
            frozen = grasp_pos + z_hat * cfg.lift_height
            self.lift_target[ids] = frozen[ids]

        self.state = torch.where(advance & (self.state != RETREAT), self.state + 1, self.state)
        self.wait = torch.where(advance, torch.zeros_like(self.wait), self.wait)

        return torch.cat([target, quat, gripper.unsqueeze(-1)], dim=-1)
