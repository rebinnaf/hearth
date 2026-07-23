"""Scripted pour controller for Hearth-Pour-Cup-v0 (plan-1 Part B, step 4).

State machine, mirroring grasp/righting controllers:

    HOME -> PRE_GRASP -> DESCEND -> CLOSE -> LIFT -> TRANSPORT
         -> TILT -> HOLD -> RETURN -> REPLACE -> RELEASE -> RETREAT

The TILT phase reuses the rim-tracking math validated in M1 (NOTES 2026-07-21
session 3). Driving the cup's RIM along an arc and solving the body from it is
what makes the pour land in the target; rotating about the cup's own origin
swings the mouth away instead. With the gripper holding the cup at
`grasp_axis_frac * H` along its axis, the EE target during the tilt is

    ee = rim_world(frac) + R_y(theta) * (0, 0, (grasp_axis_frac - 1) * H)

Defaults come from the M1 parameter sweep, not from guesswork:
* **tilt must go past vertical.** 90 deg only lays the cup on its side and the
  liquid pools against the lower wall: 15% transfer. 110-130 deg: 88-97%.
* **the angle is a cliff, not a gradient.** 90->110 deg took cup_0042 from 1.8%
  to 68% and cup_0000 from 15% to 97%; above 110 deg the curve is flat. Default
  120 deg sits safely past the cliff rather than near its edge.
* **tilt RATE barely matters** (1-3 points across the grid, within noise), which
  makes it a good randomization axis: it varies the trajectory without
  dominating the outcome.
"""

import math
from dataclasses import dataclass

import torch

# shared quaternion helpers — same conventions (wxyz), no point duplicating them
from hearth.tasks.right_cup.controller import quat_from_angle_axis, quat_mul

HOME = 0
PRE_GRASP = 1
DESCEND = 2
CLOSE = 3
LIFT = 4
TRANSPORT = 5
TILT = 6
HOLD = 7
RETURN = 8
REPLACE = 9
RELEASE = 10
RETREAT = 11

# REORIENT sub-machine (stage 1). It runs BEFORE the pour states when a handled
# cup's handle is not already clear of the side-grasp/pour axes: the robot grasps
# the cup top-down, lifts it a little, twists it about its own vertical axis so
# the handle points AWAY from the target, sets it down and releases. Then the
# normal pour sequence (HOME..RETREAT) runs against the re-oriented cup. States
# are numbered from RO_BASE so they never collide with the pour states, and so the
# ordering comparisons in the pour path (state > CLOSE, >= TILT, ...) are never
# tripped while reorienting. NOTE: the reorient path assumes num_envs == 1, which
# is what the generation pipeline uses (one env per process).
RO_BASE = 20
RO_PRE = 20
RO_DESCEND = 21
RO_CLOSE = 22
RO_LIFT = 23
RO_TWIST = 24
RO_PLACE = 25
RO_RELEASE = 26
RO_RETREAT = 27
RO_DONE = 28

STATE_NAMES = [
    "HOME",
    "PRE_GRASP",
    "DESCEND",
    "CLOSE",
    "LIFT",
    "TRANSPORT",
    "TILT",
    "HOLD",
    "RETURN",
    "REPLACE",
    "RELEASE",
    "RETREAT",
]

RO_STATE_NAMES = {
    RO_PRE: "RO_PRE",
    RO_DESCEND: "RO_DESCEND",
    RO_CLOSE: "RO_CLOSE",
    RO_LIFT: "RO_LIFT",
    RO_TWIST: "RO_TWIST",
    RO_PLACE: "RO_PLACE",
    RO_RELEASE: "RO_RELEASE",
    RO_RETREAT: "RO_RETREAT",
    RO_DONE: "RO_DONE",
}


def state_name(s: int) -> str:
    return RO_STATE_NAMES.get(s, STATE_NAMES[s] if 0 <= s < len(STATE_NAMES) else f"S{s}")


GRIPPER_OPEN = 1.0
GRIPPER_CLOSE = -1.0


@dataclass
class PourCfg:
    """Pour tunables. Angles in degrees, lengths in metres."""

    # --- grasp geometry (mirrors RightCfg) ---
    pre_grasp_standoff: float = 0.08
    grasp_axis_frac: float = 0.70  # high on the body: bulged cups are widest at mid-body
    cup_origin_frac: float = 0.0  # registry cups are base-origin
    cup_height_m: float = 0.10  # fallback when the runner has no registry data
    lift_height: float = 0.12

    # --- pour geometry ---
    # rim clearance above the target's rim at the end of the pour
    pour_clearance: float = 0.03
    # rim standoff beside the target before the pour starts
    approach_offset: float = 0.08
    # Handles: meshgen.py always places the handle at the cup's LOCAL +x
    # (`ring.apply_translation((center_x, 0.0, handle_z))`), so its world
    # direction is just the cup's yaw. A two-finger gripper must close on the
    # handle-FREE axis (local +-y) or it clamps the handle — A2 measured the cost
    # as 41% vs 80% success, and both handled cups scored 0% in the M2 gate.
    # SIDE GRASP. With a top-down grasp, tilting the cup rotates about a
    # horizontal axis = panda_joint6 (pitch), whose range is ~[-0.02, 3.75] rad
    # and whose start pose leaves only ~41 deg of headroom — which is why the
    # effective tilt saturates at 105-112 deg against the ~110 deg pour cliff no
    # matter what we command. Approaching from the SIDE, perpendicular to the
    # pour direction, makes the tilt a roll about the gripper's own approach axis
    # = panda_joint7, range ~+-166 deg and symmetric. ~4x the headroom.
    side_grasp: bool = True
    # 40 deg is the lift task's proven value: a near-horizontal approach fouls
    # the hand on the table (at 15 deg the gripper never reached the grasp point
    # and closed on air)
    side_pitch_deg: float = 40.0
    # 0.50 (mid-body) beat 0.62 decisively: 97.4% transfer vs 21.1% on cup_0000.
    # Gripping mid-body straddles the widest part, so the fingers seat properly
    # (gap 0.057 = real straddle) instead of pinching near the rim.
    side_grasp_frac: float = 0.50
    handle_aware: bool = True
    tilt_sign: float = 1.0  # panda_joint6's range is asymmetric; one tilt
    # direction saturates the wrist far earlier
    tilt_deg: float = 120.0  # sweep: >=110 needed; 130 helped taller cups
    tilt_rate_dps: float = 120.0  # sweep: rate is near-neutral; safe to randomize
    hold_s: float = 1.5  # let the last of the liquid drain
    table_z: float = 0.0

    # --- transitions ---
    position_threshold: float = 0.01
    dwell_s: float = 0.3
    home_s: float = 0.2
    close_s: float = 0.5
    release_s: float = 0.4
    timeout_s: float = 4.0

    # --- reorient (stage 1) ---
    reorient_enable: bool = True
    # only reorient when the handle is more than this far from "away from target"
    # (handleless cups and already-clear handles skip the whole stage for free)
    reorient_trigger_deg: float = 45.0
    reorient_lift: float = 0.06  # clear the table before twisting
    ro_grasp_frac: float = 0.62  # top-down grasp height on the body
    ro_twist_rate_dps: float = 90.0  # wrist yaw speed during the twist


class PourController:
    """Vectorized pour state machine; one instance drives all envs."""

    def __init__(self, cfg: PourCfg, num_envs: int, dt: float, device):
        self.cfg = cfg
        self.num_envs = num_envs
        self.dt = float(dt)
        self.device = device
        self.state = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.wait = torch.zeros(num_envs, device=device)
        self.timeouts = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.timeouts_by_state = torch.zeros(len(STATE_NAMES), dtype=torch.long, device=device)

        self.src_has_handle = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.src_height = torch.full((num_envs,), cfg.cup_height_m, device=device)
        self.tgt_height = torch.full((num_envs,), cfg.cup_height_m, device=device)
        # frozen at CLOSE
        self.grasp_quat = torch.zeros(num_envs, 4, device=device)
        self.home_pos = torch.zeros(num_envs, 3, device=device)  # grasp point at CLOSE
        self.home_src = torch.zeros(num_envs, 3, device=device)  # cup ROOT at CLOSE
        self.angle = torch.zeros(num_envs, device=device)  # TILT progress, rad

        # reorient (stage 1) frozen state
        self.ro_grasp_quat = torch.zeros(num_envs, 4, device=device)  # top-down grasp, at RO_CLOSE
        self.ro_home_pos = torch.zeros(num_envs, 3, device=device)  # grasp point, at RO_CLOSE
        self.ro_twist = torch.zeros(num_envs, device=device)  # twist progress, rad
        self.ro_twist_target = torch.zeros(num_envs, device=device)  # signed twist to apply, rad
        self.reoriented = torch.zeros(num_envs, dtype=torch.bool, device=device)

    def set_cup_meta(
        self,
        env_ids,
        src_heights: torch.Tensor,
        tgt_heights: torch.Tensor,
        src_has_handle: torch.Tensor | None = None,
    ):
        self.src_height[env_ids] = src_heights
        self.tgt_height[env_ids] = tgt_heights
        if src_has_handle is not None:
            self.src_has_handle[env_ids] = src_has_handle

    def reset_idx(self, env_ids):
        # start in the reorient stage only when it is enabled, the cup has a
        # handle, and set_reorient_target() decided the handle is not already
        # clear; otherwise start straight in the pour at HOME.
        start = torch.where(
            self.reoriented[env_ids] & self.cfg.reorient_enable,
            torch.full_like(self.state[env_ids], RO_PRE),
            torch.full_like(self.state[env_ids], HOME),
        )
        self.state[env_ids] = start
        self.wait[env_ids] = 0.0
        self.timeouts[env_ids] = 0
        self.angle[env_ids] = 0.0
        self.ro_twist[env_ids] = 0.0

    def set_reorient_target(
        self, src_quat: torch.Tensor, tgt_pos: torch.Tensor, src_pos: torch.Tensor
    ):
        """Decide, per env, whether a reorient is needed and by how much.

        The handle sits at the cup's LOCAL +x, so its world azimuth is the cup
        yaw. It must end up on the FAR side of where the side grasp approaches
        from — NOT merely "away from the target". The side grasp comes in
        perpendicular to the pour (front-hemisphere `approach = psi +- 90 deg`,
        picking the +x-ish one), and its fingers close on the axis 90 deg off the
        approach. So a handle sitting "away from the target" (at `psi + 180`) lands
        right in the finger path. Putting it at `approach + 180` instead keeps it
        (a) out of the fingers, (b) off the gripper's approach corridor, and (c)
        ALONG the tilt axis, so it barely moves during the pour. That is the one
        azimuth clear of all three.
        """
        to_tgt = tgt_pos[:, :2] - src_pos[:, :2]
        psi = torch.atan2(to_tgt[:, 1], to_tgt[:, 0])
        yaw = torch.atan2(
            2.0 * (src_quat[:, 0] * src_quat[:, 3] + src_quat[:, 1] * src_quat[:, 2]),
            1.0 - 2.0 * (src_quat[:, 2] ** 2 + src_quat[:, 3] ** 2),
        )
        # front-hemisphere side-grasp approach azimuth (mirror _compute_pour)
        cand = torch.stack([psi + math.pi / 2, psi - math.pi / 2], dim=-1)
        approach = cand.gather(-1, torch.cos(cand).argmax(dim=-1, keepdim=True)).squeeze(-1)
        target_az = approach + math.pi  # handle to the far side of the grasp
        delta = torch.atan2(torch.sin(target_az - yaw), torch.cos(target_az - yaw))
        needs = self.src_has_handle & (delta.abs() > math.radians(self.cfg.reorient_trigger_deg))
        self.reoriented = needs
        self.ro_twist_target = torch.where(needs, delta, torch.zeros_like(delta))
        return needs

    def strategy_params(self, env_id: int) -> dict:
        return {
            "grasp_axis_frac": self.cfg.grasp_axis_frac,
            "tilt_deg": self.cfg.tilt_deg,
            "tilt_rate_dps": self.cfg.tilt_rate_dps,
            "pour_clearance": self.cfg.pour_clearance,
            "src_height_m": round(float(self.src_height[env_id]), 4),
            "tgt_height_m": round(float(self.tgt_height[env_id]), 4),
        }

    def rim_arc(self, src_pos: torch.Tensor, tgt_pos: torch.Tensor, frac: torch.Tensor):
        """Where the source RIM should be, as the pour progresses 0 -> 1.

        Starts beside the target (approach_offset along the source->target
        direction, at the source's own rim height) and ends centred over the
        target rim plus clearance.
        """
        cfg = self.cfg
        to_tgt = tgt_pos[:, :2] - src_pos[:, :2]
        dist = torch.linalg.norm(to_tgt, dim=-1, keepdim=True).clamp(min=1e-6)
        unit = to_tgt / dist

        start = torch.zeros_like(src_pos)
        start[:, :2] = tgt_pos[:, :2] - unit * cfg.approach_offset
        start[:, 2] = tgt_pos[:, 2] + self.tgt_height + cfg.pour_clearance

        end = torch.zeros_like(src_pos)
        end[:, :2] = tgt_pos[:, :2]
        end[:, 2] = tgt_pos[:, 2] + self.tgt_height + cfg.pour_clearance

        f = frac.unsqueeze(-1)
        return start + (end - start) * f, unit

    def tilt_pose(self, rim: torch.Tensor, unit: torch.Tensor, theta: torch.Tensor):
        """EE position + orientation for a given rim target and tilt angle.

        Solves the body from the rim (the M1 result): rotating the cup by theta
        about an axis horizontal-perpendicular to the pour direction sends the
        grasp point to rim + R*(0,0,(grasp_frac-1)*H).
        """
        gf = self.cfg.grasp_axis_frac
        h = self.src_height
        # Tilt axis: horizontal, perpendicular to the pour direction. With
        # side_grasp the approach azimuth is psi+90 deg, so this axis IS the
        # gripper's approach axis — the tilt becomes a joint-7 ROLL rather than a
        # joint-6 pitch, which is the whole point of the side grasp.
        axis = torch.zeros_like(rim)
        axis[:, 0] = -unit[:, 1] * self.cfg.tilt_sign
        axis[:, 1] = unit[:, 0] * self.cfg.tilt_sign
        axis = axis / torch.linalg.norm(axis, dim=-1, keepdim=True).clamp(min=1e-6)

        # R * (0,0,(gf-1)*H) via Rodrigues on the z axis
        L = (gf - 1.0) * h
        z = torch.zeros_like(rim)
        z[:, 2] = 1.0
        c, s = torch.cos(theta).unsqueeze(-1), torch.sin(theta).unsqueeze(-1)
        cross = torch.cross(axis, z, dim=-1)
        dot = (axis * z).sum(-1, keepdim=True)
        rot_z = z * c + cross * s + axis * dot * (1.0 - c)
        ee = rim + rot_z * L.unsqueeze(-1)

        quat = quat_mul(quat_from_angle_axis(theta, axis), self.grasp_quat)
        return ee, quat

    def compute(self, ee_pos, src_pos, src_quat, tgt_pos):
        """Dispatch to the reorient sub-machine or the pour, by current state.

        Reorient states are numbered from RO_BASE, so a single check on env 0's
        state routes the whole call (num_envs == 1 in the generation pipeline).
        """
        if int(self.state[0]) >= RO_BASE:
            return self.compute_reorient(ee_pos, src_pos, src_quat, tgt_pos)
        return self._compute_pour(ee_pos, src_pos, src_quat, tgt_pos)

    def compute_reorient(
        self,
        ee_pos: torch.Tensor,
        src_pos: torch.Tensor,
        src_quat: torch.Tensor,
        tgt_pos: torch.Tensor,
    ) -> torch.Tensor:
        """Stage 1: grasp top-down, lift, twist the cup about its own vertical
        axis so the handle points away from the target, set down, release.

        A two-finger top-down grasp straddles the cup, so the TCP sits on the
        cup's CENTRAL vertical axis — twisting the gripper about world-z therefore
        spins the cup about its own axis without translating it.
        """
        cfg = self.cfg
        n = self.num_envs
        z_hat = torch.tensor([0.0, 0.0, 1.0], device=self.device).expand(n, 3)

        # top-down grasp yaw on the handle-FREE axis (cup yaw +- 90 deg); pick the
        # front-reachable finger axis
        yaw = torch.atan2(
            2.0 * (src_quat[:, 0] * src_quat[:, 3] + src_quat[:, 1] * src_quat[:, 2]),
            1.0 - 2.0 * (src_quat[:, 2] ** 2 + src_quat[:, 3] ** 2),
        )
        cand = torch.stack([yaw + math.pi / 2, yaw - math.pi / 2], dim=-1)
        pick = torch.cos(cand).argmax(dim=-1)
        grasp_yaw = cand.gather(-1, pick.unsqueeze(-1)).squeeze(-1)
        half = 0.5 * grasp_yaw
        zeros = torch.zeros_like(half)
        live_quat = torch.stack([zeros, torch.cos(half), torch.sin(half), zeros], dim=-1)

        # grasp point on the central axis; frozen at RO_CLOSE (cup then follows EE)
        root_offset = (cfg.ro_grasp_frac - cfg.cup_origin_frac) * self.src_height
        held = (self.state > RO_CLOSE).unsqueeze(-1)
        grasp_pos = torch.where(held, self.ro_home_pos, src_pos + z_hat * root_offset.unsqueeze(-1))
        pre_pos = grasp_pos + z_hat * cfg.pre_grasp_standoff
        lift_pos = torch.where(held, self.ro_home_pos, grasp_pos) + z_hat * cfg.reorient_lift
        place_pos = self.ro_home_pos  # set back where grasped
        retreat_pos = self.ro_home_pos + z_hat * cfg.pre_grasp_standoff

        # twist progress: ramp ro_twist toward ro_twist_target during RO_TWIST
        twisting = self.state == RO_TWIST
        step = math.radians(cfg.ro_twist_rate_dps) * self.dt * torch.sign(self.ro_twist_target)
        self.ro_twist = torch.where(twisting, self.ro_twist + step, self.ro_twist)
        self.ro_twist = torch.where(
            self.ro_twist_target >= 0,
            torch.minimum(self.ro_twist, self.ro_twist_target),
            torch.maximum(self.ro_twist, self.ro_twist_target),
        )

        # orientation: live top-down before CLOSE, frozen after; twist about world-z
        base_quat = torch.where(
            (self.state <= RO_CLOSE).unsqueeze(-1), live_quat, self.ro_grasp_quat
        )
        quat = quat_mul(quat_from_angle_axis(self.ro_twist, z_hat), base_quat)

        gripper = torch.where(
            (self.state >= RO_CLOSE) & (self.state <= RO_PLACE),
            torch.full_like(self.wait, GRIPPER_CLOSE),
            torch.full_like(self.wait, GRIPPER_OPEN),
        )

        target = torch.where(
            (self.state == RO_PRE).unsqueeze(-1),
            pre_pos,
            torch.where(
                ((self.state == RO_DESCEND) | (self.state == RO_CLOSE)).unsqueeze(-1),
                grasp_pos,
                torch.where(
                    ((self.state == RO_LIFT) | (self.state == RO_TWIST)).unsqueeze(-1),
                    lift_pos,
                    torch.where(
                        ((self.state == RO_PLACE) | (self.state == RO_RELEASE)).unsqueeze(-1),
                        place_pos,
                        retreat_pos,
                    ),
                ),
            ),
        )

        # transitions
        self.wait += self.dt
        arrived = torch.linalg.norm(ee_pos - target, dim=-1) < cfg.position_threshold
        timed_out = self.wait > cfg.timeout_s
        twist_done = (self.ro_twist - self.ro_twist_target).abs() < 1e-3

        advance = torch.zeros_like(arrived)
        advance |= (self.state == RO_PRE) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RO_DESCEND) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RO_CLOSE) & (self.wait >= cfg.close_s)
        advance |= (self.state == RO_LIFT) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RO_TWIST) & twist_done & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RO_PLACE) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RO_RELEASE) & (self.wait >= cfg.release_s)
        advance |= (self.state == RO_RETREAT) & arrived & (self.wait >= cfg.dwell_s)
        hit_timeout = timed_out & ~advance
        self.timeouts += hit_timeout.long()
        if hit_timeout.any():
            self.timeouts_by_state += torch.bincount(
                self.state[hit_timeout].clamp(max=len(STATE_NAMES) - 1), minlength=len(STATE_NAMES)
            )
        advance |= hit_timeout

        leaving_close = advance & (self.state == RO_CLOSE)
        if leaving_close.any():
            self.ro_grasp_quat[leaving_close] = live_quat[leaving_close]
            self.ro_home_pos[leaving_close] = grasp_pos[leaving_close]

        nxt = torch.where(advance, self.state + 1, self.state)
        # hand off to the pour: RO_RETREAT -> RO_DONE becomes HOME, and the pour
        # machine starts fresh (its grasp re-freezes against the re-oriented cup)
        done = nxt >= RO_DONE
        if done.any():
            nxt[done] = HOME
        self.state = nxt
        self.wait = torch.where(advance, torch.zeros_like(self.wait), self.wait)

        return torch.cat([target, quat, gripper.unsqueeze(-1)], dim=-1)

    def _compute_pour(
        self,
        ee_pos: torch.Tensor,  # (N, 3) env-local end-effector position
        src_pos: torch.Tensor,  # (N, 3) source cup root
        src_quat: torch.Tensor,  # (N, 4) source cup orientation, wxyz
        tgt_pos: torch.Tensor,  # (N, 3) target cup root
    ) -> torch.Tensor:
        """All args (N, ...) env-local. Returns (N, 8) IK-Abs actions."""
        cfg = self.cfg
        n = self.num_envs
        z_hat = torch.tensor([0.0, 0.0, 1.0], device=self.device).expand(n, 3)

        # --- pour direction and grasp azimuth (must come first: the side-grasp
        #     standoff direction depends on it) ---
        to_tgt = tgt_pos[:, :2] - src_pos[:, :2]
        psi = torch.atan2(to_tgt[:, 1], to_tgt[:, 0])
        # world direction of the handle: it always sits at the cup's LOCAL +x,
        # so its azimuth is just the cup's yaw
        yaw = torch.atan2(
            2.0 * (src_quat[:, 0] * src_quat[:, 3] + src_quat[:, 1] * src_quat[:, 2]),
            1.0 - 2.0 * (src_quat[:, 2] ** 2 + src_quat[:, 3] ** 2),
        )

        if cfg.side_grasp:
            # Approach PERPENDICULAR to the pour direction, so the tilt becomes a
            # roll about the gripper's approach axis (panda_joint7, ~+-166 deg)
            # instead of a pitch (panda_joint6, ~41 deg of headroom from our start
            # pose) — that headroom is what capped effective tilt at 105-112 deg.
            cand = torch.stack([psi + math.pi / 2, psi - math.pi / 2], dim=-1)
            # REACHABILITY FIRST. The lift task restricts the approach to the
            # FRONT hemisphere (+-1.2 rad about +x, away from the robot base);
            # the other candidate points back into the robot and the IK cannot
            # get there. Score front-hemisphere alignment (cos of the azimuth)
            # far above handle avoidance, then break ties on the handle.
            front = torch.cos(cand)  # +1 = straight out from base
            if cfg.handle_aware:
                d = torch.atan2(
                    torch.sin(cand - yaw.unsqueeze(-1)), torch.cos(cand - yaw.unsqueeze(-1))
                ).abs()
                handle_bonus = torch.where(
                    self.src_has_handle.unsqueeze(-1), d / math.pi, torch.zeros_like(d)
                )
            else:
                handle_bonus = torch.zeros_like(front)
            pick = (2.0 * front + handle_bonus).argmax(dim=-1)
            azim = cand.gather(-1, pick.unsqueeze(-1)).squeeze(-1)
            pitch = math.radians(cfg.side_pitch_deg)
            appr = torch.stack(
                [
                    math.cos(pitch) * torch.cos(azim),
                    math.cos(pitch) * torch.sin(azim),
                    torch.full_like(azim, -math.sin(pitch)),
                ],
                dim=-1,
            )
            # hand z along the approach direction, finger travel horizontal:
            # q = qz(azim) * qy(90deg + pitch)  — the lift task's construction
            h = azim / 2
            w1, z1 = torch.cos(h), torch.sin(h)
            b = 0.5 * (math.pi / 2 + pitch)
            cb, sb = math.cos(b), math.sin(b)
            live_quat = torch.stack([w1 * cb, -z1 * sb, w1 * sb, z1 * cb], dim=-1)
            self.approach_azim, self.approach_dir = azim, appr
        else:
            # top-down: fingers across the handle-free axis
            if cfg.handle_aware:
                cand = torch.stack([yaw + math.pi / 2, yaw - math.pi / 2], dim=-1)
                e = torch.atan2(
                    torch.sin(cand - psi.unsqueeze(-1)), torch.cos(cand - psi.unsqueeze(-1))
                ).abs()
                best = cand.gather(-1, e.argmin(dim=-1, keepdim=True)).squeeze(-1)
                psi = torch.where(self.src_has_handle, best, psi)
            half = 0.5 * psi
            live_quat = torch.stack(
                [torch.zeros_like(half), torch.cos(half), torch.sin(half), torch.zeros_like(half)],
                dim=-1,
            )
            appr = -z_hat

        # --- grasp point on the cup body ---
        grasp_frac = cfg.side_grasp_frac if cfg.side_grasp else cfg.grasp_axis_frac
        root_offset = (grasp_frac - cfg.cup_origin_frac) * self.src_height
        # Once the cup is held its pose FOLLOWS the gripper, so any target derived
        # from it chases itself. Use the pose frozen at CLOSE from LIFT onwards.
        held = (self.state > CLOSE).unsqueeze(-1)
        src_ref = torch.where(held, self.home_src, src_pos)
        grasp_pos = torch.where(held, self.home_pos, src_pos + z_hat * root_offset.unsqueeze(-1))
        # stand off ALONG the approach direction (a top-down standoff would drive
        # a side-approaching gripper down through the cup rim on the way in)
        pre_pos = grasp_pos - appr * cfg.pre_grasp_standoff

        before_close = self.state <= CLOSE
        quat = torch.where(before_close.unsqueeze(-1), live_quat, self.grasp_quat)

        # --- pour arc ---
        # TRANSPORT holds the cup upright at the arc start; TILT ramps the angle
        # while the rim slides to sit over the target; HOLD keeps the end pose.
        tilting = (self.state == TILT) | (self.state == HOLD)
        max_angle = torch.full_like(self.angle, math.radians(cfg.tilt_deg))
        self.angle = torch.where(
            tilting,
            torch.minimum(self.angle + math.radians(cfg.tilt_rate_dps) * self.dt, max_angle),
            self.angle,
        )
        frac = (self.angle / max(1e-6, math.radians(cfg.tilt_deg))).clamp(0.0, 1.0)
        rim, unit = self.rim_arc(src_ref, tgt_pos, frac)
        pour_pos, pour_quat = self.tilt_pose(rim, unit, self.angle)
        # the arc's own start pose, used by TRANSPORT (upright, beside the target)
        rim0, unit0 = self.rim_arc(src_ref, tgt_pos, torch.zeros_like(frac))
        approach_pos, _ = self.tilt_pose(rim0, unit0, torch.zeros_like(self.angle))

        after_tilt = self.state >= TILT
        quat = torch.where(after_tilt.unsqueeze(-1), pour_quat, quat)

        lift_pos = torch.where(held, self.home_pos, grasp_pos) + z_hat * cfg.lift_height
        # RETURN un-tilts back to upright, then REPLACE sets the cup down where
        # it came from and RELEASE opens; RETREAT backs off above it.
        # frozen at CLOSE — using the LIVE grasp_pos here makes the set-down
        # target chase the cup that is being carried, so it never lands
        replace_pos = self.home_pos
        retreat_pos = self.home_pos + z_hat * cfg.pre_grasp_standoff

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
                        (self.state == LIFT).unsqueeze(-1),
                        lift_pos,
                        torch.where(
                            (self.state == TRANSPORT).unsqueeze(-1),
                            approach_pos,
                            torch.where(
                                ((self.state == TILT) | (self.state == HOLD)).unsqueeze(-1),
                                pour_pos,
                                torch.where(
                                    (self.state == RETURN).unsqueeze(-1),
                                    lift_pos,
                                    torch.where(
                                        (
                                            (self.state == REPLACE) | (self.state == RELEASE)
                                        ).unsqueeze(-1),
                                        replace_pos,
                                        retreat_pos,
                                    ),
                                ),
                            ),
                        ),
                    ),
                ),
            ),
        )

        gripper = torch.where(
            (self.state >= CLOSE) & (self.state <= REPLACE),
            torch.full_like(self.wait, GRIPPER_CLOSE),
            torch.full_like(self.wait, GRIPPER_OPEN),
        )

        # --- transitions ---
        self.wait += self.dt
        arrived = torch.linalg.norm(ee_pos - target, dim=-1) < cfg.position_threshold
        timed_out = self.wait > cfg.timeout_s
        angle_done = self.angle >= math.radians(cfg.tilt_deg) - 1e-6

        advance = torch.zeros_like(arrived)
        advance |= (self.state == HOME) & (self.wait >= cfg.home_s)
        advance |= (self.state == PRE_GRASP) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == DESCEND) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == CLOSE) & (self.wait >= cfg.close_s)
        advance |= (self.state == LIFT) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == TRANSPORT) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == TILT) & angle_done
        advance |= (self.state == HOLD) & (self.wait >= cfg.hold_s)
        # RETURN must finish UN-TILTING too: advancing on position alone sets the
        # cup down still tilted, which pours the remaining liquid onto the table
        advance |= (
            (self.state == RETURN) & arrived & (self.angle <= 1e-6) & (self.wait >= cfg.dwell_s)
        )
        advance |= (self.state == REPLACE) & arrived & (self.wait >= cfg.dwell_s)
        advance |= (self.state == RELEASE) & (self.wait >= cfg.release_s)
        hit_timeout = timed_out & (self.state != RETREAT) & ~advance
        self.timeouts += hit_timeout.long()
        if hit_timeout.any():
            self.timeouts_by_state += torch.bincount(
                self.state[hit_timeout], minlength=len(STATE_NAMES)
            )
        advance |= hit_timeout

        # freeze the grasp orientation as the fingers close (mirrors righting)
        leaving_close = advance & (self.state == CLOSE)
        if leaving_close.any():
            self.grasp_quat[leaving_close] = live_quat[leaving_close]
            self.home_pos[leaving_close] = grasp_pos[leaving_close]
            self.home_src[leaving_close] = src_pos[leaving_close]

        # RETURN must un-tilt: wind the angle back down so the cup rides upright
        returning = self.state == RETURN
        self.angle = torch.where(
            returning,
            (self.angle - math.radians(cfg.tilt_rate_dps) * self.dt).clamp(min=0.0),
            self.angle,
        )

        self.state = torch.where(advance & (self.state != RETREAT), self.state + 1, self.state)
        self.wait = torch.where(advance, torch.zeros_like(self.wait), self.wait)

        return torch.cat([target, quat, gripper.unsqueeze(-1)], dim=-1)
