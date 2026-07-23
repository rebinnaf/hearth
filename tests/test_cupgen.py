"""Cup-generation fixture tests (assets venv):

~/.venvs/hearth-assets/bin/python -m pytest tests/test_cupgen.py -q
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hearth.assets_gen.meshgen import (
    analytic_shell_volume,
    build_cup_mesh,
    fill_derived,
    quality_check,
)
from hearth.assets_gen.params import RANGES, CupParams, sample_params
from hearth.assets_gen.profile import build_profile


def test_profile_sweep_closed_and_positive():
    rng = np.random.default_rng(7)
    for i in range(200):
        p = sample_params(rng, f"sweep_{i}")
        prof = build_profile(p)
        assert np.allclose(prof[0], prof[-1]), p.cup_id
        assert prof[:, 0].min() >= 0.0, p.cup_id
        assert prof[:, 1].min() >= 0.0 and prof[:, 1].max() <= p.height_m + 1e-9, p.cup_id


def test_sampled_params_in_ranges():
    rng = np.random.default_rng(11)
    handles = 0
    for i in range(300):
        p = sample_params(rng, f"r_{i}")
        for k, (lo, hi) in RANGES.items():
            if k in ("bulge_frac",) and p.profile == "straight":
                continue
            v = getattr(p, k) if hasattr(p, k) else None
            if v is not None:
                assert lo - 1e-9 <= v <= hi + 1e-9, (p.cup_id, k, v)
        handles += p.has_handle
    assert 0.5 < handles / 300 < 0.7  # p=0.6


def test_built_cups_watertight_and_massive():
    rng = np.random.default_rng(3)
    checked = 0
    for i in range(40):
        p = sample_params(rng, f"build_{i}")
        mesh = build_cup_mesh(p)
        q = quality_check(mesh, p)
        assert q["watertight"], p.cup_id
        assert q["body_count"] == 1, p.cup_id
        ratio = q["volume_m3"] / analytic_shell_volume(p)
        assert 0.75 < ratio < 1.25, (p.cup_id, ratio)
        fill_derived(p, mesh)
        assert 0.02 < p.mass_kg < 0.8, (p.cup_id, p.mass_kg)
        checked += 1
        if checked >= 20 and i >= 25:  # 20+ cups incl. late seeds is plenty
            break


def test_cavity_probe_hardcoded():
    # decomposition is slow — cavity coverage across the batch happens in the
    # gauntlet; here one canonical cup proves the probe machinery
    from hearth.assets_gen.meshgen import decompose

    p = CupParams(
        cup_id="probe",
        seed=0,
        height_m=0.10,
        base_radius_m=0.035,
        top_radius_m=0.045,
        profile="straight",
        wall_thickness_m=0.003,
        has_handle=False,
        density_kg_m3=1500.0,
    )
    mesh = build_cup_mesh(p)
    hulls = decompose(mesh)
    probe = np.array([[0.0, 0.0, 0.06], [0.0, 0.0, 0.09]])
    assert not any(h.contains(probe).any() for h in hulls), "cavity sealed"


if __name__ == "__main__":
    test_profile_sweep_closed_and_positive()
    test_sampled_params_in_ranges()
    test_built_cups_watertight_and_massive()
    test_cavity_probe_hardcoded()
    print("CUPGEN_TESTS_OK")
