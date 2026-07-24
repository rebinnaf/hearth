"""Static (Mac-side) validation gauntlet for generated cups — plan-1 A2.

Checks G1–G7 run at generation time with no simulator; the dynamic checks
(spawn-and-settle) live in hearth/scripts/cups/gauntlet_sim.py and fill the
registry's `gauntlet.sim` slot on the instance.

A cup REJECTS if any hard check fails — most importantly G4: a cup no grasp
site fits is unusable for the manipulation tasks, and G3: a sealed cavity or
rounded bottom ruins righting physics (the historical 35-degree handle-lean
bug came exactly from a bad collision bottom).
"""

import numpy as np
import trimesh

from hearth.assets_gen.meshgen import analytic_shell_volume, quality_check
from hearth.assets_gen.params import RANGES, CupParams
from hearth.assets_gen.profile import floor_thickness, outer_radius
from hearth.robots import FRANKA

# jaw opening — single source of truth is the robot descriptor. G4 filters cups by
# this; epic M4 makes it a per-robot parameter (SO-101 jaw is much smaller).
FRANKA_OPENING_M = FRANKA.jaw_width_m
GRASP_FIT_M = 0.075  # leave a few mm of finger travel
HANDLE_ENTRY_MIN_M = 0.020  # finger must fit through the handle opening
MAX_HULL_VOLUME_RATIO = 1.9  # decomposition bloat cap (sweep showed ~1.6 typical)
MIN_TIP_ANGLE_DEG = 20.0
BASE_COVERAGE_FRAC = 0.7  # collision bottom must span this much of the base disc


def grasp_sites(p: CupParams) -> dict:
    """Candidate grasp widths from params (what the expert can close on)."""
    z = np.linspace(0.0, p.height_m, 64)
    r = outer_radius(p, z)
    sites = {
        "rim": {"width_m": round(2 * float(r[-1]), 4)},
        "body": {"width_m": round(2 * float(r.max()), 4)},
    }
    if p.has_handle:
        sites["handle"] = {
            "width_m": round(2 * p.handle_tube_radius_m, 4),
            "entry_m": round(2 * (p.handle_major_m - p.handle_tube_radius_m), 4),
        }
    for name, s in sites.items():
        fits = s["width_m"] <= GRASP_FIT_M
        if name == "handle":
            fits = fits and s["entry_m"] >= HANDLE_ENTRY_MIN_M
        s["fits"] = bool(fits)
    return sites


def run_gauntlet(
    p: CupParams,
    visual: trimesh.Trimesh,
    collision: list[trimesh.Trimesh],
    usd_checks: dict | None = None,
) -> dict:
    checks: dict[str, dict] = {}

    q = quality_check(visual, p)
    checks["G1_geometry"] = {
        "ok": q["watertight"]
        and q["winding_consistent"]
        and q["body_count"] == 1
        and q["faces"] < 50_000,
        **q,
    }

    ratio = q["volume_m3"] / analytic_shell_volume(p)
    checks["G2_volume_mass"] = {
        "ok": 0.75 < ratio < 1.25 and 0.02 < (p.mass_kg or 0) < 0.8,
        "volume_ratio": round(ratio, 3),
        "mass_kg": p.mass_kg,
    }

    hull_vol = sum(h.volume for h in collision)
    cavity_z = np.linspace(floor_thickness(p) + 0.01, p.height_m - 0.005, 4)
    probes = np.column_stack([np.zeros_like(cavity_z), np.zeros_like(cavity_z), cavity_z])
    sealed = any(h.contains(probes).any() for h in collision)
    base_pts = (
        np.vstack(
            [h.vertices[h.vertices[:, 2] < 0.003] for h in collision if h.bounds[0][2] < 0.002]
        )
        if any(h.bounds[0][2] < 0.002 for h in collision)
        else np.zeros((0, 3))
    )
    base_r = float(np.linalg.norm(base_pts[:, :2], axis=1).max()) if len(base_pts) else 0.0
    checks["G3_collision"] = {
        "ok": (2 <= len(collision) <= 32)
        and not sealed
        and hull_vol / q["volume_m3"] <= MAX_HULL_VOLUME_RATIO
        and base_r >= BASE_COVERAGE_FRAC * p.base_radius_m,
        "pieces": len(collision),
        "cavity_sealed": bool(sealed),
        "hull_volume_ratio": round(hull_vol / q["volume_m3"], 3),
        "base_coverage": round(base_r / p.base_radius_m, 3),
    }

    sites = grasp_sites(p)
    checks["G4_grasp_sites"] = {"ok": any(s["fits"] for s in sites.values()), **sites}

    com = np.asarray(p.com_m)
    tip_deg = float(np.degrees(np.arctan2(p.base_radius_m, com[2])))
    checks["G5_stability"] = {
        "ok": tip_deg >= MIN_TIP_ANGLE_DEG and float(np.linalg.norm(com[:2])) < p.base_radius_m,
        "tip_angle_deg": round(tip_deg, 1),
        "com_xy_offset_m": round(float(np.linalg.norm(com[:2])), 4),
    }

    in_range = all(
        lo - 1e-9 <= getattr(p, k) <= hi + 1e-9
        for k, (lo, hi) in RANGES.items()
        if not (k == "bulge_frac" and p.profile == "straight")
    )
    checks["G6_params"] = {"ok": in_range}

    if usd_checks is not None:
        checks["G7_usd"] = {
            "ok": usd_checks["rigid_body"]
            and usd_checks["mass_api"]
            and usd_checks["approximation_convex_hull"]
            and usd_checks["z_up"]
            and usd_checks["meters"]
            and abs(usd_checks["bbox_height_m"] - p.height_m) / p.height_m < 0.05
            and abs(usd_checks["mass_kg"] - p.mass_kg) < 1e-3,
            **usd_checks,
        }

    verdict = "pass" if all(c["ok"] for c in checks.values()) else "reject"
    failed = [k for k, c in checks.items() if not c["ok"]]
    return {"verdict": verdict, "failed": failed, "checks": checks, "grasp_sites": sites}
