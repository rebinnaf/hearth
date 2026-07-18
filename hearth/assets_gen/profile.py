"""Closed (r, z) cross-section profile for a cup, ready for revolve.

The profile traces the MATERIAL of the cup (outer wall up, across the rim,
inner wall down, across the floor, along the axis, back out) as a closed
counterclockwise loop — so the revolved mesh is a watertight solid whose
volume IS the material volume (mass = volume x density comes for free).
"""

import numpy as np

from hearth.assets_gen.params import FLOOR_MIN_M, MIN_INNER_RADIUS_M, CupParams


def outer_radius(p: CupParams, z: np.ndarray) -> np.ndarray:
    """Outer wall radius at height(s) z: linear base->top taper + bulge."""
    t = z / p.height_m
    r = p.base_radius_m + (p.top_radius_m - p.base_radius_m) * t
    if p.profile != "straight" and p.bulge_frac > 0:
        sign = 1.0 if p.profile == "convex" else -1.0
        mean_r = 0.5 * (p.base_radius_m + p.top_radius_m)
        r = r + sign * p.bulge_frac * mean_r * np.sin(np.pi * t)
    return r


def floor_thickness(p: CupParams) -> float:
    return max(1.5 * p.wall_thickness_m, FLOOR_MIN_M)


def build_profile(p: CupParams, segments: int = 48) -> np.ndarray:
    """(n, 2) closed CCW loop in (r, z); first point == last point."""
    h = p.height_m
    floor_z = floor_thickness(p)
    z_out = np.linspace(0.0, h, segments)
    r_out = outer_radius(p, z_out)
    if r_out.min() <= MIN_INNER_RADIUS_M + p.wall_thickness_m:
        raise ValueError(f"{p.cup_id}: bulge collapses the wall (min r_out {r_out.min():.4f})")
    z_in = np.linspace(h, floor_z, segments)  # inner wall, top -> floor
    r_in = np.maximum(outer_radius(p, z_in) - p.wall_thickness_m, MIN_INNER_RADIUS_M)

    pts = [(0.0, 0.0)]
    pts += [(float(r), float(z)) for r, z in zip(r_out, z_out)]  # outer wall up (ends at rim outer)
    pts += [(float(r), float(z)) for r, z in zip(r_in, z_in)]  # rim across + inner wall down
    pts += [(float(r_in[-1]), floor_z), (0.0, floor_z)]  # inner floor
    pts += [(0.0, 0.0)]  # close along the axis
    prof = np.array(pts, dtype=np.float64)

    # counterclockwise (shoelace > 0) => outward normals after revolve
    x, y = prof[:-1, 0], prof[:-1, 1]
    area2 = float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))
    if area2 < 0:
        prof = prof[::-1].copy()
    return prof
