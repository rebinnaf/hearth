"""Success criterion for Hearth-Pour-Cup-v0 (plan-1 Part B, step 5).

Success = enough of the liquid ended up in the TARGET cup, not enough of it on
the table, held stable for min_hold_steps, AND the source cup returned upright
(so an episode that dumps the liquid in and then drops the cup does not latch).
Mirrors utils/righting_success.py's latch structure so the audit/outcome
machinery treats all three tasks alike.

Thresholds come from the M1 sweep (NOTES 2026-07-21 session 3): transfer
fractions of 0.55-0.98 across four registry cups, zero spill in every fixed-cup
run. `min_transfer` is therefore 0.60 — a higher bar would fail cups for their
geometry rather than for the robot's behaviour. Keep this in step with
`PourOutcomeCfg.poured_frac`; the audit cross-checks the two
(`label_mismatch`).
"""

from dataclasses import dataclass

import torch


@dataclass
class PourSuccessCfg:
    min_transfer: float = 0.60   # share of particles inside the target cavity
    # Share loose on the table, measured as a DELTA over the pre-pour baseline
    # (see run_pour.py --spill_baseline_step): settling ejects up to ~3.6% of the
    # liquid before the robot moves, and charging that to the controller would
    # fail every episode. Tightened 0.15 -> 0.02 on session-7 reel data, where
    # delta spill across 8 successful pours ran 0.00 / 0.00 / 0.00 / 0.79 / 6.25
    # / 7.00 / 8.60 / 11.54 % — so 2% cleanly separates a tidy pour from a messy
    # one, and 15% was never reachable while the metric read 0. Keep in step with
    # `PourOutcomeCfg.spill_frac` and `StageSuccessCfg.max_spill`.
    max_spill: float = 0.02
    min_hold_steps: int = 30     # liquid must SETTLE, not just pass through
    max_source_tilt_deg: float = 30.0  # source returned near-upright by the end
    require_upright_source: bool = True


class PourSuccessTracker:
    """Per-env latch over particle counts.

    Counts arrive from the fluid module's `particles_in_bounds`, which reads
    live USD particle positions — that readback only works with the
    `omni.physx.fabric` extension disabled (see tasks/pour_cup/fluid.py).
    """

    def __init__(self, cfg: PourSuccessCfg, num_envs: int, device):
        self.cfg = cfg
        self.cos_max_tilt = torch.cos(
            torch.deg2rad(torch.tensor(float(cfg.max_source_tilt_deg)))).item()
        self.hold_count = torch.zeros(num_envs, dtype=torch.long, device=device)
        self.succeeded = torch.zeros(num_envs, dtype=torch.bool, device=device)
        self.peak_transfer = torch.zeros(num_envs, device=device)

    def reset_idx(self, env_ids):
        self.hold_count[env_ids] = 0
        self.succeeded[env_ids] = False
        self.peak_transfer[env_ids] = 0.0

    @staticmethod
    def up_z(quat: torch.Tensor) -> torch.Tensor:
        """z-component of the body's local +z in world frame (wxyz quats)."""
        return 1.0 - 2.0 * (quat[:, 1] ** 2 + quat[:, 2] ** 2)

    def update(
        self,
        in_target: torch.Tensor,    # (N,) particle count inside the target cavity
        spilled: torch.Tensor,      # (N,) particle count loose on the table
        n_particles: torch.Tensor,  # (N,) total particles for that env
        source_quat: torch.Tensor,  # (N, 4) wxyz of the source cup
    ) -> torch.Tensor:
        n = n_particles.clamp(min=1)
        transfer = in_target / n
        spill = spilled / n
        self.peak_transfer = torch.maximum(self.peak_transfer, transfer)

        ok = (transfer >= self.cfg.min_transfer) & (spill <= self.cfg.max_spill)
        if self.cfg.require_upright_source:
            ok &= self.up_z(source_quat) > self.cos_max_tilt
        self.hold_count = torch.where(ok, self.hold_count + 1, torch.zeros_like(self.hold_count))
        self.succeeded |= self.hold_count >= self.cfg.min_hold_steps
        return self.succeeded
