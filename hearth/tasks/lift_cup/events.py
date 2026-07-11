"""Custom event terms for Hearth tasks.

Isaac Lab ships no light-randomization term, so we provide one — as an event-manager
term (repo convention: randomization never bypasses the manager). The dome light is a
single global prim, so per-env variation comes from a per-env "key light"
(`{ENV_REGEX_NS}/KeyLight`, spawned in the scene cfg) whose intensity, color
temperature, and position this term re-rolls on each reset.
"""

from __future__ import annotations

import math

import torch


def _kelvin_to_rgb(temp_k: float) -> tuple[float, float, float]:
    """Approximate blackbody color (Tanner Helland fit), normalized to [0, 1]."""
    t = temp_k / 100.0
    if t <= 66.0:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19.0 else 138.5177312231 * math.log(t - 10.0) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60.0) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60.0) ** -0.0755148492)
        b = 255.0
    clamp = lambda v: max(0.0, min(255.0, v)) / 255.0
    return (clamp(r), clamp(g), clamp(b))


def randomize_key_light(
    env,
    env_ids: torch.Tensor,
    intensity_range: tuple[float, float],
    color_temp_range_k: tuple[float, float],
    pos_jitter_m: float,
    base_pos: tuple[float, float, float] = (0.3, 0.5, 1.0),
):
    """Re-roll each env's key light: intensity, blackbody color, jittered position."""
    from pxr import Gf, UsdLux

    stage = env.scene.stage
    for i in env_ids.tolist():
        prim = stage.GetPrimAtPath(f"/World/envs/env_{i}/KeyLight")
        if not prim.IsValid():
            continue
        light = UsdLux.SphereLight(prim)

        intensity = float(torch.empty(1).uniform_(*intensity_range))
        temp_k = float(torch.empty(1).uniform_(*color_temp_range_k))
        light.CreateIntensityAttr().Set(intensity)
        light.CreateColorAttr().Set(Gf.Vec3f(*_kelvin_to_rgb(temp_k)))

        jitter = torch.empty(3).uniform_(-pos_jitter_m, pos_jitter_m)
        pos = Gf.Vec3d(
            base_pos[0] + float(jitter[0]),
            base_pos[1] + float(jitter[1]),
            base_pos[2] + float(jitter[2]),
        )
        translate_attr = prim.GetAttribute("xformOp:translate")
        if translate_attr.IsValid():
            translate_attr.Set(pos)
