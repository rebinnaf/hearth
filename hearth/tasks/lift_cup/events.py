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

# ---------------------------------------------------------------------------
# per-env parameter store: every hearth event term records what it sampled here;
# the episode recorder (run_grasp / week-3 pipeline) reads it back per episode.
# layout: env.hearth_params[param_name] = {env_id: value}
# ---------------------------------------------------------------------------


def param_store(env) -> dict:
    if not hasattr(env, "hearth_params"):
        env.hearth_params = {}
    return env.hearth_params


def _record(env, name: str, env_id: int, value):
    param_store(env).setdefault(name, {})[env_id] = value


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

        _record(env, "light", i, {
            "intensity": round(intensity, 1),
            "color_temp_k": round(temp_k, 0),
            "pos": [round(float(p), 3) for p in pos],
        })


def randomize_camera_pose(
    env,
    env_ids: torch.Tensor,
    sensor_names: list[str],
    pos_jitter_m: float,
    rot_jitter_deg: float,
):
    """Jitter each camera around its configured mount pose (per env, per reset).

    Real rigs are never perfectly repeatable; the jitter is also one more
    recordable randomization parameter.
    """
    from isaaclab.utils.math import quat_from_angle_axis, quat_mul

    n = len(env_ids)
    for name in sensor_names:
        cam = env.scene[name]
        offset = cam.cfg.offset
        base_pos = (
            torch.tensor(offset.pos, device=env.device).repeat(n, 1)
            + env.scene.env_origins[env_ids]
        )
        base_quat = torch.tensor(offset.rot, device=env.device).repeat(n, 1)

        pos = base_pos + (torch.rand_like(base_pos) * 2.0 - 1.0) * pos_jitter_m
        angle = (torch.rand(n, device=env.device) * 2.0 - 1.0) * math.radians(rot_jitter_deg)
        axis = torch.randn(n, 3, device=env.device)
        axis = axis / axis.norm(dim=-1, keepdim=True)
        quat = quat_mul(quat_from_angle_axis(angle, axis), base_quat)

        cam.set_world_poses(pos, quat, env_ids=env_ids, convention="world")

        rel_pos = pos - env.scene.env_origins[env_ids]
        for k, i in enumerate(env_ids.tolist()):
            _record(env, f"{name}_pose", i, {
                "pos": [round(float(v), 4) for v in rel_pos[k]],
                "quat_wxyz": [round(float(v), 4) for v in quat[k]],
            })


def randomize_cup_color(env, env_ids: torch.Tensor, r: tuple, g: tuple, b: tuple):
    """Give the mug an explicitly sampled (recorded) solid color.

    Replaces mdp.randomize_visual_color (samples inside Replicator, never reports
    the value). We bind our own UsdPreviewSurface material per env and set its
    diffuseColor — the rendered color IS the recorded color. (Tinting the YCB
    albedo instead multiplies a strongly red texture: every result stays red and
    the recorded value lies about the pixels.)
    """
    from pxr import Gf, Sdf, UsdShade

    stage = env.scene.stage

    if not hasattr(env, "hearth_cup_materials"):
        env.hearth_cup_materials = {}

    for i in env_ids.tolist():
        color = (
            float(torch.empty(1).uniform_(*r)),
            float(torch.empty(1).uniform_(*g)),
            float(torch.empty(1).uniform_(*b)),
        )
        if i not in env.hearth_cup_materials:
            mtl_path = f"/World/Looks/HearthCupColor_env{i}"
            material = UsdShade.Material.Define(stage, mtl_path)
            shader = UsdShade.Shader.Define(stage, mtl_path + "/Shader")
            shader.CreateIdAttr("UsdPreviewSurface")
            shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f)
            shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.35)
            material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
            cup_prim = stage.GetPrimAtPath(f"/World/envs/env_{i}/Object")
            if not cup_prim.IsValid():
                continue
            UsdShade.MaterialBindingAPI.Apply(cup_prim).Bind(
                material, bindingStrength=UsdShade.Tokens.strongerThanDescendants
            )
            env.hearth_cup_materials[i] = shader
        env.hearth_cup_materials[i].GetInput("diffuseColor").Set(Gf.Vec3f(*color))
        _record(env, "cup_color_rgb", i, [round(c, 3) for c in color])


def randomize_table_texture(env, env_ids: torch.Tensor, texture_paths: list[str]):
    """Bind an explicitly chosen (recorded) textured material to each env's table.

    Replaces mdp.randomize_visual_texture_material for the same reason as the cup
    color. One OmniPBR material per texture is created lazily on first call
    (world-space projected UVs, so the plain cuboid needs no UV coordinates).
    """
    from pxr import Sdf, UsdShade

    stage = env.scene.stage

    if not hasattr(env, "hearth_table_materials"):
        materials = []
        for idx, tex in enumerate(texture_paths):
            mtl_path = f"/World/Looks/HearthTableTex{idx}"
            material = UsdShade.Material.Define(stage, mtl_path)
            shader = UsdShade.Shader.Define(stage, mtl_path + "/Shader")
            shader.CreateImplementationSourceAttr(UsdShade.Tokens.sourceAsset)
            shader.SetSourceAsset("OmniPBR.mdl", "mdl")
            shader.SetSourceAssetSubIdentifier("OmniPBR", "mdl")
            shader.CreateInput("diffuse_texture", Sdf.ValueTypeNames.Asset).Set(tex)
            shader.CreateInput("project_uvw", Sdf.ValueTypeNames.Bool).Set(True)
            shader.CreateInput("world_or_object", Sdf.ValueTypeNames.Bool).Set(True)
            material.CreateSurfaceOutput("mdl").ConnectToSource(shader.ConnectableAPI(), "out")
            materials.append(material)
        env.hearth_table_materials = materials

    materials = env.hearth_table_materials
    for i in env_ids.tolist():
        idx = int(torch.randint(len(materials), (1,)))
        table_prim = stage.GetPrimAtPath(f"/World/envs/env_{i}/Table")
        if not table_prim.IsValid():
            continue
        UsdShade.MaterialBindingAPI.Apply(table_prim).Bind(
            materials[idx], bindingStrength=UsdShade.Tokens.strongerThanDescendants
        )
        _record(env, "table_texture", i, texture_paths[idx].rsplit("/", 1)[-1])
