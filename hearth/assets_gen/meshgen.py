"""Cup mesh construction: revolve the profile, attach the handle, decompose.

Deviation from plan-1's "headless Blender": trimesh + manifold3d (watertight
booleans) + CoACD — same USD output, no Blender dependency, unit-testable.

Handle geometry: a torus ring in the XZ plane whose near side is clipped by a
plane buried INSIDE the wall (x = r_outer - 0.6*wall). The clip keeps the
outer C-shape with two flat faces embedded in wall material — nothing pokes
into the cavity (checked by the gauntlet's cavity probe), and the union with
the body is a clean watertight solid.
"""

import numpy as np
import trimesh

from hearth.assets_gen.params import CupParams
from hearth.assets_gen.profile import build_profile, floor_thickness, outer_radius

try:  # quiet CoACD's very chatty logger
    import coacd

    coacd.set_log_level("error")
except ImportError:  # allow importing meshgen without coacd (e.g. docs tooling)
    coacd = None


def revolve_cup(p: CupParams, segments: int = 48, sections: int = 64) -> trimesh.Trimesh:
    m = trimesh.creation.revolve(build_profile(p, segments), sections=sections)
    if m.volume < 0:
        m.invert()
    return m


def make_handle(p: CupParams) -> trimesh.Trimesh:
    handle_z = p.handle_z_frac * p.height_m
    r_at = float(outer_radius(p, np.array([handle_z]))[0])
    wall_x = r_at - 0.6 * p.wall_thickness_m  # clip plane, buried in the wall
    center_x = wall_x + 0.3 * p.handle_major_m  # ring crosses the wall at two arcs

    ring = trimesh.creation.torus(
        major_radius=p.handle_major_m,
        minor_radius=p.handle_tube_radius_m,
        major_sections=48,
        minor_sections=24,
    )
    ring.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, (1, 0, 0)))
    ring.apply_translation((center_x, 0.0, handle_z))
    c = trimesh.intersections.slice_mesh_plane(
        ring, plane_normal=(1, 0, 0), plane_origin=(wall_x, 0.0, 0.0), cap=True
    )
    if c.volume < 0:
        c.invert()
    return c


def build_cup_mesh(p: CupParams) -> trimesh.Trimesh:
    body = revolve_cup(p)
    if p.has_handle:
        mesh = trimesh.boolean.union([body, make_handle(p)], engine="manifold")
    else:
        mesh = body
    mesh.merge_vertices()
    if mesh.volume < 0:
        mesh.invert()
    return mesh


def quality_check(mesh: trimesh.Trimesh, p: CupParams) -> dict:
    """Cheap mesh-level facts; gauntlet turns these into verdicts."""
    return {
        "watertight": bool(mesh.is_watertight),
        "winding_consistent": bool(mesh.is_winding_consistent),
        "body_count": int(mesh.body_count),
        "volume_m3": float(mesh.volume),
        "faces": int(len(mesh.faces)),
        "bbox_m": [[float(v) for v in b] for b in mesh.bounds],
    }


def analytic_shell_volume(p: CupParams, segments: int = 200) -> float:
    """Integral estimate of the material volume, for the G2 cross-check."""
    floor_z = floor_thickness(p)
    z = np.linspace(0.0, p.height_m, segments)
    r_out = outer_radius(p, z)
    r_in = np.clip(r_out - p.wall_thickness_m, 0.0, None)
    ring = np.pi * (r_out**2 - np.where(z >= floor_z, r_in**2, 0.0))
    vol = float(np.trapezoid(ring, z))
    if p.has_handle:  # half the full torus tube survives the clip, roughly
        vol += 0.5 * (2 * np.pi**2 * p.handle_major_m * p.handle_tube_radius_m**2)
    return vol


def decompose(
    mesh: trimesh.Trimesh, threshold: float = 0.12, max_hulls: int = 24
) -> list[trimesh.Trimesh]:
    """CoACD convex decomposition; the cavity must survive (gauntlet G3).

    Speed settings from the 2026-07-18 sweep: default MCTS took 31 s/cup;
    threshold 0.12 + light MCTS = ~10 s with cavity open, hull/mesh volume
    1.63, full flat base — registry-scale friendly (~50 min / 300 cups).
    """
    parts = coacd.run_coacd(
        coacd.Mesh(mesh.vertices, mesh.faces),
        threshold=threshold,
        max_convex_hull=max_hulls,
        mcts_iterations=60,
        mcts_nodes=10,
        mcts_max_depth=2,
        seed=0,
    )
    hulls = []
    for verts, faces in parts:
        h = trimesh.Trimesh(vertices=verts, faces=faces)
        if h.volume < 0:
            h.invert()
        hulls.append(h.convex_hull)  # guarantee convexity for the convexHull collider
    return hulls


def decompose_adaptive(mesh: trimesh.Trimesh, target_ratio: float = 1.9) -> list[trimesh.Trimesh]:
    """Decompose, retrying finer if the hulls over-inflate the volume.

    Concave (hourglass) profiles make hulls bridge the waist — pilot batch
    showed ratios 1.9-2.25 at the default threshold, dropping below the cap
    with a finer pass. Straight/convex cups never need the retry.
    """
    hulls = decompose(mesh)
    if sum(h.volume for h in hulls) / mesh.volume > target_ratio:
        hulls = decompose(mesh, threshold=0.07, max_hulls=32)
    return hulls


def fill_derived(p: CupParams, mesh: trimesh.Trimesh) -> None:
    p.material_volume_m3 = float(mesh.volume)
    p.mass_kg = round(float(mesh.volume) * p.density_kg_m3, 4)
    p.com_m = [round(float(v), 5) for v in mesh.center_mass]
    p.bbox_m = [[round(float(v), 5) for v in b] for b in mesh.bounds]
