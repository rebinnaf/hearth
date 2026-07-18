"""Single source of truth for every randomization range (week-2 spec §1.4).

All event terms in the env cfg wire their ranges FROM this dataclass — never
inline. Week 3 records the sampled values per episode; customers filter on them.
Fields for days 2-3 (appearance, cameras) are declared now, wired later.
"""

import math
from dataclasses import dataclass


@dataclass
class RandomizationCfg:
    # --- cup spawn pose (mode: reset) ---
    cup_x: tuple[float, float] = (-0.10, 0.10)
    cup_y: tuple[float, float] = (-0.25, 0.25)
    cup_yaw: tuple[float, float] = (-math.pi, math.pi)

    # --- cup body (mode: prestartup / startup; needs replicate_physics=False) ---
    # calibrated to SM_Mug_A2 (body ≈ 9.2 cm at scale 1): keep the scaled body
    # ≤ ~6.6 cm so the 8 cm gripper clears it during descent (see week-2 day-1 log)
    cup_scale: tuple[float, float] = (0.55, 0.72)
    cup_mass_kg: tuple[float, float] = (0.2, 0.5)

    # --- contact physics (mode: startup) ---
    static_friction: tuple[float, float] = (0.7, 1.3)
    dynamic_friction: tuple[float, float] = (0.5, 1.1)
    restitution: tuple[float, float] = (0.0, 0.05)  # ceramic doesn't bounce; >0.1 tips landings
    friction_buckets: int = 64  # distinct sampled materials (PhysX caps total at 64k)

    # --- appearance (day 2) ---
    # RGB ranges (floor 0.15 avoids near-black cups vanishing against shadows)
    cup_color_r: tuple[float, float] = (0.15, 1.0)
    cup_color_g: tuple[float, float] = (0.15, 1.0)
    cup_color_b: tuple[float, float] = (0.15, 1.0)
    light_intensity: tuple[float, float] = (5_000.0, 80_000.0)  # sphere-light units
    light_color_temp_k: tuple[float, float] = (3000.0, 7500.0)  # warm ↔ cool
    light_pos_jitter_m: float = 0.35
    # textures dir (populated on the instance; env cfg globs *.jpg at build time)
    texture_dir: str = "/lambda/nfs/hearth/assets/textures"

    # --- cameras (day 3, not wired yet) ---
    cam_pos_jitter_m: float = 0.03
    cam_rot_jitter_deg: float = 3.0

    # --- realism sprint (2026-07-15; wired when asset dirs are populated) ---
    # kitchen HDRI dome: per-RUN axis (global prim!) — batches vary it
    hdri_dir: str = "/lambda/nfs/hearth/assets/hdris"
    hdri_intensity: float = 1000.0  # Isaac dome units (~1500 was the old flat dome); sweep via HEARTH_HDRI_INTENSITY
    # PBR material sets (fetch_pbr_materials.py); falls back to texture_dir JPGs
    pbr_dir: str = "/lambda/nfs/hearth/assets/pbr"
    # floor-ish sets that read wrong on a TABLE (checker tiles echo the old
    # synthetic grid; wood-floor planks are for dress_floor)
    table_material_exclude: tuple[str, ...] = ("Tiles074", "Tiles101", "WoodFloor043")
    # distractor props on the table (physics-ready USDs built like the cup)
    distractor_dir: str = "/lambda/nfs/hearth/assets/props"
    # disjoint y-bands keep props out of the cup spawn region (cup_y = ±0.25)
    distractor_y_bands: tuple[tuple[float, float], ...] = ((0.30, 0.55), (-0.55, -0.30))
    distractor_x: tuple[float, float] = (-0.20, 0.20)
    # per-env size + per-episode color (user QA: fixed-size same-color props
    # read as "not much randomization")
    distractor_scale: tuple[float, float] = (0.65, 1.15)

    # --- plan-1A step 8: tablecloth axis ---
    # with this probability the table gets a fabric material instead of a hard
    # surface (recorded as `tablecloth`); fabric sets are recognized by prefix
    tablecloth_prob: float = 0.4
    fabric_prefixes: tuple[str, ...] = ("Fabric",)

    # --- plan-1A step 10 (declared, NOT wired — camera realism is deferred) ---
    cam_noise_std: float = 0.0  # additive sensor noise, 8-bit units
    cam_exposure_ev: tuple[float, float] = (0.0, 0.0)  # per-episode exposure shift
