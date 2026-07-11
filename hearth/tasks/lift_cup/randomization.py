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
    # upper bound capped: at 0.9 the mug body (~7.4 cm) nearly fills the 8 cm gripper
    # opening — fingers collide during descent (measured: 60% success, 11 DESCEND stalls)
    cup_scale: tuple[float, float] = (0.65, 0.82)  # absolute scale (base asset = 1.0)
    cup_mass_kg: tuple[float, float] = (0.2, 0.5)

    # --- contact physics (mode: startup) ---
    static_friction: tuple[float, float] = (0.7, 1.3)
    dynamic_friction: tuple[float, float] = (0.5, 1.1)
    restitution: tuple[float, float] = (0.0, 0.2)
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
