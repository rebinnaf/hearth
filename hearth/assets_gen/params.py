"""Cup parameter vector — "the params ARE the cup" (plan-1 Part A2).

Every cup in the registry is fully described by a CupParams sampled from the
plan-1 ranges; the mesh, mass, and USD are deterministic functions of it.
The vector ships in the cup's params.json and flows into episode metadata.

torch-free; runs in the ~/.venvs/hearth-assets venv.
"""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

# sampling ranges (plan-1 Part A2) — also the G6 gauntlet bounds
RANGES = {
    "height_m": (0.06, 0.14),
    "base_radius_m": (0.025, 0.045),
    "top_radius_m": (0.030, 0.055),
    "wall_thickness_m": (0.002, 0.005),
    "bulge_frac": (0.05, 0.25),  # of mean radius, when profile != straight
    "handle_tube_radius_m": (0.003, 0.005),
    "handle_z_frac": (0.40, 0.60),
    "density_kg_m3": (800.0, 2500.0),
}
PROFILES = ("straight", "convex", "concave")
HANDLE_PROB = 0.6
MIN_INNER_RADIUS_M = 0.003  # cavity must not pinch shut
FLOOR_MIN_M = 0.003  # bottom slab minimum thickness


@dataclass
class CupParams:
    cup_id: str
    seed: int
    # geometry
    height_m: float = 0.10
    base_radius_m: float = 0.035
    top_radius_m: float = 0.045
    profile: str = "straight"
    bulge_frac: float = 0.0
    wall_thickness_m: float = 0.003
    # handle
    has_handle: bool = True
    handle_major_m: float = 0.025  # ring radius
    handle_tube_radius_m: float = 0.004
    handle_z_frac: float = 0.5
    # material
    density_kg_m3: float = 1200.0
    # derived (filled after meshing; None until then)
    mass_kg: float | None = None
    material_volume_m3: float | None = None
    com_m: list | None = None  # [x, y, z] — handle pulls it off-axis slightly
    bbox_m: list | None = None  # [[min],[max]]

    def to_json(self, path: Path | None = None) -> str:
        s = json.dumps(asdict(self), indent=1)
        if path is not None:
            Path(path).write_text(s)
        return s

    @classmethod
    def from_json(cls, path: Path) -> "CupParams":
        return cls(**json.loads(Path(path).read_text()))


def sample_params(rng: np.random.Generator, cup_id: str) -> CupParams:
    """One cup from the plan-1 distribution. Deterministic given the rng state;
    the per-cup seed recorded is for provenance, not re-seeding."""
    u = lambda k: float(rng.uniform(*RANGES[k]))
    height = u("height_m")
    profile = PROFILES[int(rng.integers(len(PROFILES)))]
    has_handle = bool(rng.random() < HANDLE_PROB)
    tube = u("handle_tube_radius_m")
    z_frac = u("handle_z_frac")
    # ring must fit on the body with margins, and leave a finger-sized opening
    max_major = min(z_frac, 1.0 - z_frac) * height - 0.005 - tube
    lo_major = tube + 0.010  # opening 2*(major - tube) >= 2 cm
    major = float(rng.uniform(lo_major, max(max_major, lo_major + 1e-4)))
    # handleless cups must be graspable at the rim (the only guaranteed site):
    # rim width 2*top_r <= 0.0748 m. Handled cups always offer the handle.
    top_lo, top_hi = RANGES["top_radius_m"]
    top_r = float(rng.uniform(top_lo, top_hi if has_handle else min(top_hi, 0.0374)))
    return CupParams(
        cup_id=cup_id,
        seed=int(rng.integers(2**31)),
        height_m=height,
        base_radius_m=u("base_radius_m"),
        top_radius_m=top_r,
        profile=profile,
        bulge_frac=u("bulge_frac") if profile != "straight" else 0.0,
        wall_thickness_m=u("wall_thickness_m"),
        has_handle=has_handle,
        handle_major_m=major,
        handle_tube_radius_m=tube,
        handle_z_frac=z_frac,
        density_kg_m3=u("density_kg_m3"),
    )
