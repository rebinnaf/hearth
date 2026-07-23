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

        _record(
            env,
            "light",
            i,
            {
                "intensity": round(intensity, 1),
                "color_temp_k": round(temp_k, 0),
                "pos": [round(float(p), 3) for p in pos],
            },
        )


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
            _record(
                env,
                f"{name}_pose",
                i,
                {
                    "pos": [round(float(v), 4) for v in rel_pos[k]],
                    "quat_wxyz": [round(float(v), 4) for v in quat[k]],
                },
            )


def randomize_cup_color(
    env,
    env_ids: torch.Tensor,
    r: tuple,
    g: tuple,
    b: tuple,
    prim_name: str = "Object",
    record_key: str = "cup_color_rgb",
):
    """Give a prim's subtree an explicitly sampled (recorded) solid color.

    Replaces mdp.randomize_visual_color (samples inside Replicator, never reports
    the value). We bind our own UsdPreviewSurface material per env and set its
    diffuseColor — the rendered color IS the recorded color. (Tinting the YCB
    albedo instead multiplies a strongly red texture: every result stays red and
    the recorded value lies about the pixels.)

    Generalized 2026-07-15: `prim_name`/`record_key` let the same term color the
    distractor props (each gets its own per-env material).
    """
    from pxr import Gf, Sdf, UsdShade

    stage = env.scene.stage

    if not hasattr(env, "hearth_color_materials"):
        env.hearth_color_materials = {}
    cache = env.hearth_color_materials.setdefault(prim_name, {})

    for i in env_ids.tolist():
        color = (
            float(torch.empty(1).uniform_(*r)),
            float(torch.empty(1).uniform_(*g)),
            float(torch.empty(1).uniform_(*b)),
        )
        if i not in cache:
            mtl_path = f"/World/Looks/HearthColor_{prim_name}_env{i}"
            material = UsdShade.Material.Define(stage, mtl_path)
            shader = UsdShade.Shader.Define(stage, mtl_path + "/Shader")
            shader.CreateIdAttr("UsdPreviewSurface")
            shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f)
            shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.35)
            material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
            prim = stage.GetPrimAtPath(f"/World/envs/env_{i}/{prim_name}")
            if not prim.IsValid():
                continue
            UsdShade.MaterialBindingAPI.Apply(prim).Bind(
                material, bindingStrength=UsdShade.Tokens.strongerThanDescendants
            )
            cache[i] = shader
        cache[i].GetInput("diffuseColor").Set(Gf.Vec3f(*color))
        _record(env, record_key, i, [round(c, 3) for c in color])


def randomize_table_texture(
    env,
    env_ids: torch.Tensor,
    texture_paths: list[str],
    tablecloth_prob: float = 0.0,
    fabric_prefixes: tuple[str, ...] = ("Fabric",),
):
    """Bind an explicitly chosen (recorded) textured material to each env's table.

    Replaces mdp.randomize_visual_texture_material for the same reason as the cup
    color. One OmniPBR material per texture is created lazily on first call
    (world-space projected UVs, so the plain cuboid needs no UV coordinates).

    PBR upgrade (realism sprint): if a `<name>_NormalGL.jpg` / `<name>_Roughness.jpg`
    sits next to a `<name>_Color.jpg` entry (ambientCG naming, fetch_pbr_materials.py),
    the normal and roughness maps are wired into the same OmniPBR shader.

    Tablecloth axis (plan-1A step 8): with `tablecloth_prob` the material is
    drawn from the fabric subset (basename starts with a fabric prefix) instead
    of the hard-surface subset; the choice is recorded as `tablecloth`.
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
            if "_Color." in tex:
                normal = tex.replace("_Color.", "_NormalGL.")
                rough = tex.replace("_Color.", "_Roughness.")
                import os

                if os.path.exists(normal):
                    shader.CreateInput("normalmap_texture", Sdf.ValueTypeNames.Asset).Set(normal)
                if os.path.exists(rough):
                    shader.CreateInput("reflectionroughness_texture", Sdf.ValueTypeNames.Asset).Set(
                        rough
                    )
                    shader.CreateInput(
                        "reflection_roughness_texture_influence", Sdf.ValueTypeNames.Float
                    ).Set(1.0)
            material.CreateSurfaceOutput("mdl").ConnectToSource(shader.ConnectableAPI(), "out")
            materials.append(material)
        env.hearth_table_materials = materials

    materials = env.hearth_table_materials
    fabric = [
        k
        for k, t in enumerate(texture_paths)
        if t.rsplit("/", 1)[-1].startswith(tuple(fabric_prefixes))
    ]
    plain = [k for k in range(len(texture_paths)) if k not in set(fabric)]
    for i in env_ids.tolist():
        cloth = bool(fabric) and (not plain or float(torch.rand(1)) < tablecloth_prob)
        pool = fabric if cloth else (plain or fabric)
        idx = pool[int(torch.randint(len(pool), (1,)))]
        table_prim = stage.GetPrimAtPath(f"/World/envs/env_{i}/Table")
        if not table_prim.IsValid():
            continue
        UsdShade.MaterialBindingAPI.Apply(table_prim).Bind(
            materials[idx], bindingStrength=UsdShade.Tokens.strongerThanDescendants
        )
        _record(env, "table_texture", i, texture_paths[idx].rsplit("/", 1)[-1])
        _record(env, "tablecloth", i, cloth)


def set_dome_hdri(env, env_ids: torch.Tensor, hdri_dir: str, intensity: float = 1.0):
    """Give the global dome light a kitchen/interior HDRI (background + light).

    Mode must be "startup": the dome is ONE global prim, so this is a per-RUN
    axis, not per-episode — swapping it at an env's reset would change the
    background mid-episode for every other env still recording. Per-run variety
    comes from batch-restart generation (run_batched_generation.py), which also
    fixes the startup-axis quantization (NOTES 2026-07-15).

    Selection: $HEARTH_HDRI (filename) if set, else seeded-random from the dir.
    """
    import glob as _glob
    import os

    from pxr import Sdf, UsdLux

    hdri_dir = os.environ.get("HEARTH_HDRI_DIR", hdri_dir)  # curated-subset runs
    files = sorted(_glob.glob(f"{hdri_dir}/*.hdr")) + sorted(_glob.glob(f"{hdri_dir}/*.exr"))
    if not files:
        return
    chosen = os.environ.get("HEARTH_HDRI", "")
    match = [f for f in files if f.endswith(chosen)] if chosen else []
    path = match[0] if match else files[int(torch.randint(len(files), (1,)))]

    stage = env.scene.stage
    # the lift task's dome light lives at the scene-level light prim
    for prim_path in ("/World/light", "/World/Light", "/World/defaultDomeLight"):
        prim = stage.GetPrimAtPath(prim_path)
        if prim.IsValid():
            break
    if not prim.IsValid():
        print(f"WARNING set_dome_hdri: no dome light prim found — skipped ({path})", flush=True)
        return

    dome = UsdLux.DomeLight(prim)
    dome.CreateTextureFileAttr().Set(Sdf.AssetPath(path))
    intensity = float(os.environ.get("HEARTH_HDRI_INTENSITY", intensity))  # fast sweep knob
    dome.CreateIntensityAttr().Set(intensity)
    name = path.rsplit("/", 1)[-1]
    # startup-mode terms receive env_ids=None (= all envs)
    ids = range(env.num_envs) if env_ids is None else env_ids.tolist()
    for i in ids:
        _record(env, "hdri", i, name)
    print(f"HDRI: {name} (intensity {intensity})", flush=True)


def dress_floor(env, env_ids, texture_path: str, size_m: float = 30.0, z: float = -1.045):
    """Replace the synthetic grid floor with a textured visual floor (startup).

    The physics ground plane keeps doing collision; we hide its grid VISUAL and
    lay a big textured quad just above it. Purely cosmetic — cameras stop
    seeing the void-grid and see a wooden room floor instead.
    """
    from pxr import Sdf, UsdGeom, UsdShade

    stage = env.scene.stage

    # hide the grid visual on whatever the ground-plane prim is called
    for gp in ("/World/GroundPlane", "/World/defaultGroundPlane", "/World/ground"):
        prim = stage.GetPrimAtPath(gp)
        if prim.IsValid():
            UsdGeom.Imageable(prim).MakeInvisible()
            break

    # z default -1.045: the lift task's physics ground plane sits at -1.05 —
    # the visual floor lies just above it, a meter BELOW the table top (z≈0).
    # (First attempt used z=0.001 and paved over the table. Memorable.)
    floor = UsdGeom.Mesh.Define(stage, "/World/HearthFloor")
    half = size_m / 2
    floor.CreatePointsAttr([(-half, -half, z), (half, -half, z), (half, half, z), (-half, half, z)])
    floor.CreateFaceVertexCountsAttr([4])
    floor.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    floor.CreateExtentAttr([(-half, -half, z - 0.001), (half, half, z + 0.001)])

    mtl_path = "/World/Looks/HearthFloorMat"
    material = UsdShade.Material.Define(stage, mtl_path)
    shader = UsdShade.Shader.Define(stage, mtl_path + "/Shader")
    shader.CreateImplementationSourceAttr(UsdShade.Tokens.sourceAsset)
    shader.SetSourceAsset("OmniPBR.mdl", "mdl")
    shader.SetSourceAssetSubIdentifier("OmniPBR", "mdl")
    shader.CreateInput("diffuse_texture", Sdf.ValueTypeNames.Asset).Set(texture_path)
    shader.CreateInput("project_uvw", Sdf.ValueTypeNames.Bool).Set(True)
    shader.CreateInput("world_or_object", Sdf.ValueTypeNames.Bool).Set(True)
    shader.CreateInput("texture_scale", Sdf.ValueTypeNames.Float2).Set((0.5, 0.5))
    material.CreateSurfaceOutput("mdl").ConnectToSource(shader.ConnectableAPI(), "out")
    UsdShade.MaterialBindingAPI.Apply(floor.GetPrim()).Bind(material)
    print(f"FLOOR: {texture_path.rsplit('/', 1)[-1]}", flush=True)


def randomize_distractors(
    env,
    env_ids: torch.Tensor,
    asset_names: list[str],
    y_bands: list[tuple[float, float]],
    x_range: tuple[float, float],
    base_pos: tuple[float, float, float] = (0.5, 0.0, 0.10),
):
    # z=0.10: a 1.15-scale mug (~11 cm) centered lower INTERSECTS the tabletop —
    # PhysX depenetration launches it across the scene (2026-07-15 QA: cameras
    # full of flying ceramic). Bigger drop = tip-overs, which are fine clutter.
    """Re-place each env's distractor props on the table (recorded).

    Each distractor gets its own y-band (disjoint from the cup's spawn region)
    so props never spawn inside the cup or each other.
    """
    from isaaclab.utils.math import quat_from_angle_axis

    for name, (y_lo, y_hi) in zip(asset_names, y_bands):
        if name not in env.scene.rigid_objects:
            continue
        obj = env.scene[name]
        n = len(env_ids)
        x = torch.empty(n, device=env.device).uniform_(*x_range) + base_pos[0]
        y = torch.empty(n, device=env.device).uniform_(y_lo, y_hi) + base_pos[1]
        z = torch.full((n,), base_pos[2], device=env.device)
        yaw = torch.empty(n, device=env.device).uniform_(-torch.pi, torch.pi)
        quat = quat_from_angle_axis(
            yaw, torch.tensor([0.0, 0.0, 1.0], device=env.device).expand(n, 3)
        )

        pos = torch.stack([x, y, z], dim=-1) + env.scene.env_origins[env_ids]
        pose = torch.cat([pos, quat], dim=-1)
        obj.write_root_pose_to_sim(pose, env_ids=env_ids)
        obj.write_root_velocity_to_sim(torch.zeros(n, 6, device=env.device), env_ids=env_ids)

        for k, i in enumerate(env_ids.tolist()):
            # x/y are env-local (origins are added only for the sim write above)
            _record(
                env,
                f"{name}_pose",
                i,
                {
                    "pos_xy": [round(float(x[k]), 4), round(float(y[k]), 4)],
                    "yaw_rad": round(float(yaw[k]), 4),
                },
            )

    # explicit count/name record — per-prop poses hide inside params_json, and
    # the coverage charts need a filterable distractor count column
    present = [n for n in asset_names if n in env.scene.rigid_objects]
    for i in env_ids.tolist():
        _record(env, "distractors", i, {"count": len(present), "names": present})
