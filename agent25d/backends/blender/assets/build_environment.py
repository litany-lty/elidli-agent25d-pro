"""Build modular moonlit bamboo-courtyard environment (moon_forest@1).

Run inside Blender:
  blender -b --factory-startup --python-exit-code 2 -P build_environment.py -- --assets-root /path/to/assets
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.npr_shaders import (
    add_outline_modifier,
    create_alpha_card_material,
    create_cel_material,
    create_outline_material,
)
from agent25d.backends.blender.textures import get_texture_paths


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _link(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _create_box(name: str, col: bpy.types.Collection, size: tuple[float, float, float], loc: tuple[float, float, float], mat: bpy.types.Material, outline_mat: bpy.types.Material | None = None) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new("CraftedEdges", "BEVEL")
    bevel.width = min(0.035, min(size)*0.09)
    bevel.segments = 3
    bevel.limit_method = "ANGLE"
    if outline_mat is not None:
        add_outline_modifier(obj, outline_mat, thickness=0.008)
    _link(obj, col)
    return obj


def _create_stone_lantern(name: str, col: bpy.types.Collection, loc: tuple[float, float, float], stone_mat: bpy.types.Material, glow_mat: bpy.types.Material, outline_mat: bpy.types.Material) -> None:
    """Create carved Japanese stone lantern (toro) with warm amber window & point light."""
    x, y, z = loc
    _create_box(f"{name}_Base", col, (0.72, 0.72, 0.22), (x, y, z + 0.11), stone_mat, outline_mat)
    _create_box(f"{name}_Pillar", col, (0.30, 0.30, 0.95), (x, y, z + 0.69), stone_mat, outline_mat)
    _create_box(f"{name}_Platform", col, (0.64, 0.64, 0.14), (x, y, z + 1.23), stone_mat, outline_mat)
    _create_box(f"{name}_Firebox", col, (0.42, 0.42, 0.40), (x, y, z + 1.50), glow_mat)
    # Lantern corner posts
    for dx in (-0.18, 0.18):
        for dy in (-0.18, 0.18):
            _create_box(f"{name}_Post_{dx}_{dy}", col, (0.07, 0.07, 0.42), (x + dx, y + dy, z + 1.50), stone_mat)
    # Pagoda roof
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=4, radius1=0.68, radius2=0.14, depth=0.34)
    mesh = bpy.data.meshes.new(f"{name}_RoofMesh")
    bm.to_mesh(mesh)
    bm.free()
    roof = bpy.data.objects.new(f"{name}_Roof", mesh)
    roof.location = (x, y, z + 1.87)
    roof.rotation_euler = (0, 0, math.pi / 4)
    roof.data.materials.append(stone_mat)
    add_outline_modifier(roof, outline_mat, thickness=0.008)
    _link(roof, col)

    # Warm amber lantern point light
    ldata = bpy.data.lights.new(name=f"{name}_Light", type="POINT")
    ldata.color = (1.0, 0.62, 0.26)
    ldata.energy = 85.0
    ldata.shadow_soft_size = 0.25
    lobj = bpy.data.objects.new(f"{name}_Light", ldata)
    lobj.location = (x, y, z + 1.52)
    _link(lobj, col)


def _create_bamboo_stalk(
    name: str,
    col: bpy.types.Collection,
    base_loc: tuple[float, float, float],
    height: float,
    radius: float,
    tilt: tuple[float, float],
    bamboo_mat: bpy.types.Material,
    leaf_mat: bpy.types.Material,
    outline_mat: bpy.types.Material,
    rng: random.Random,
    *,
    add_leaves: bool = True,
) -> None:
    """Create multi-node segmented bamboo culm + tilted alpha-dithered leaf cards."""
    bm = bmesh.new()
    segs = 16
    nodes = 14
    prev_ring = None
    bx, by, bz = base_loc
    for ni in range(nodes + 1):
        t = ni / nodes
        z = bz + t * height
        curve_x = bx + tilt[0] * (t ** 1.4) * height
        curve_y = by + tilt[1] * (t ** 1.4) * height
        r = radius * (1.0 - 0.38 * t)
        # Subtle bulge at bamboo node joints
        if 0 < ni < nodes:
            r *= 1.07
        ring = []
        for si in range(segs):
            ang = 2.0 * math.pi * (si / segs)
            ring.append(bm.verts.new((curve_x + math.cos(ang) * r, curve_y + math.sin(ang) * r, z)))
        if prev_ring is not None:
            for si in range(segs):
                ns = (si + 1) % segs
                bm.faces.new((prev_ring[si], prev_ring[ns], ring[ns], ring[si]))
        prev_ring = ring

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    stalk = bpy.data.objects.new(name, mesh)
    stalk.data.materials.append(bamboo_mat)
    add_outline_modifier(stalk, outline_mat, thickness=0.005)
    _link(stalk, col)

    if add_leaves:
        for li in range(5):
            t = 0.27 + li * 0.15 + rng.uniform(-0.025,0.025)
            lx = bx + tilt[0] * (t ** 1.4) * height
            ly = by + tilt[1] * (t ** 1.4) * height
            lz = bz + t * height
            bm_l = bmesh.new()
            bmesh.ops.create_grid(bm_l, x_segments=1, y_segments=1, size=rng.uniform(0.65, 1.05))
            lm = bpy.data.meshes.new(f"{name}_Leaf{li}")
            bm_l.to_mesh(lm)
            bm_l.free()
            uv = lm.uv_layers.new(name="UVMap")
            uv_coords = [(0, 0), (1, 0), (1, 1), (0, 1)]
            for idx_l, loop in enumerate(lm.loops):
                uv.data[loop.index].uv = uv_coords[idx_l % 4]
            lobj = bpy.data.objects.new(f"{name}_Leaf{li}", lm)
            lobj.location = (lx + rng.uniform(-0.25, 0.25), ly + rng.uniform(-0.25, 0.25), lz)
            lobj.rotation_euler = (
                rng.uniform(0.65, 1.35),
                rng.uniform(-0.45, 0.45),
                rng.uniform(0.0, math.pi * 2.0),
            )
            lobj.data.materials.append(leaf_mat)
            _link(lobj, col)


def build_moon_forest(out_blend: Path, textures: dict[str, Path]) -> None:
    _clear_scene()
    scene = bpy.context.scene

    env_col = bpy.data.collections.new("Env_MoonForest")
    fg_col = bpy.data.collections.new("FG_Branches")
    lights_col = bpy.data.collections.new("Env_Lights")
    for c in (env_col, fg_col, lights_col):
        scene.collection.children.link(c)

    outline_mat = create_outline_material()

    # Materials
    ground_mat = create_cel_material(
        "Courtyard_Ground",
        image_path=textures["courtyard_stones"],
        rim_strength=0.0,
        shadow_cutoff=0.35,
        lit_cutoff=0.58,
    )
    # Tile stone UV repeat cleanly via mapping node
    nt_g = ground_mat.node_tree
    for n in nt_g.nodes:
        if n.bl_idname == "ShaderNodeTexImage":
            n.extension = "REPEAT"
            tc = nt_g.nodes.new("ShaderNodeTexCoord")
            mp = nt_g.nodes.new("ShaderNodeMapping")
            mp.inputs["Scale"].default_value = (2.0, 2.0, 1.0)
            nt_g.links.new(tc.outputs["UV"], mp.inputs["Vector"])
            nt_g.links.new(mp.outputs["Vector"], n.inputs["Vector"])
            break

    stone_mat = create_cel_material(
        "Courtyard_StoneStructure",
        lit_color=(0.11, 0.14, 0.21),
        mid_color=(0.07, 0.09, 0.15),
        shadow_color=(0.03, 0.04, 0.08),
        rim_color=(0.45, 0.68, 0.90),
        rim_strength=0.22,
        texture_variation=0.85,
    )
    wood_mat = create_cel_material(
        "Torii_DarkWood",
        lit_color=(0.22, 0.14, 0.16),
        mid_color=(0.12, 0.08, 0.11),
        shadow_color=(0.05, 0.04, 0.07),
        rim_color=(0.58, 0.78, 0.98),
        rim_strength=0.30,
        texture_variation=0.85,
    )
    lantern_glow_mat = create_cel_material(
        "Lantern_WarmPaper",
        lit_color=(1.0, 0.72, 0.32),
        shadow_color=(0.90, 0.48, 0.18),
        rim_strength=0.0,
        emission_strength=3.2,
        emission_color=(1.0, 0.62, 0.24),
    )
    bamboo_mat = create_cel_material(
        "Bamboo_Culm",
        lit_color=(0.16, 0.30, 0.28),
        mid_color=(0.09, 0.18, 0.20),
        shadow_color=(0.03, 0.07, 0.11),
        rim_color=(0.54, 0.86, 0.95),
        rim_strength=0.36,
        texture_variation=0.60,
    )
    leaf_mat = create_alpha_card_material("Bamboo_Leaves", textures["bamboo_leaf_card"], lit_tint=(0.65, 0.88, 0.92), blended=False)
    mist_mat = create_alpha_card_material("Ground_Mist", textures["mist_alpha"], lit_tint=(0.62, 0.84, 1.0), blended=True, opacity_scale=0.32)

    # 1. Courtyard Stone Ground Plane (top face strictly at Z = 0.0!)
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=8, y_segments=8, size=18.0)
    mesh_g = bpy.data.meshes.new("Courtyard_FloorMesh")
    bm_g.to_mesh(mesh_g)
    bm_g.free()
    uv_g = mesh_g.uv_layers.new(name="UVMap")
    for p in mesh_g.polygons:
        for li in p.loop_indices:
            co = mesh_g.vertices[mesh_g.loops[li].vertex_index].co
            uv_g.data[li].uv = ((co.x + 18.0) / 36.0, (co.y + 18.0) / 36.0)
    floor_obj = bpy.data.objects.new("Courtyard_Floor", mesh_g)
    floor_obj.location = (0, 2.0, 0.0)
    floor_obj.data.materials.append(ground_mat)
    _link(floor_obj, env_col)

    # Stepped border curbs & traditional dark-coping courtyard garden walls framing arena
    _create_box("Wall_Left", env_col, (0.45, 14.0, 0.90), (-6.8, 4.5, 0.45), stone_mat, outline_mat)
    _create_box("Wall_LeftCap", env_col, (0.64, 14.2, 0.14), (-6.8, 4.5, 0.96), wood_mat, outline_mat)
    _create_box("Wall_Right", env_col, (0.45, 14.0, 0.90), (6.8, 4.5, 0.45), stone_mat, outline_mat)
    _create_box("Wall_RightCap", env_col, (0.64, 14.2, 0.14), (6.8, 4.5, 0.96), wood_mat, outline_mat)
    _create_box("Wall_BackLeft", env_col, (4.8, 0.45, 0.90), (-4.5, 10.5, 0.45), stone_mat, outline_mat)
    _create_box("Wall_BackLeftCap", env_col, (4.9, 0.64, 0.14), (-4.5, 10.5, 0.96), wood_mat, outline_mat)
    _create_box("Wall_BackRight", env_col, (4.8, 0.45, 0.90), (4.5, 10.5, 0.45), stone_mat, outline_mat)
    _create_box("Wall_BackRightCap", env_col, (4.9, 0.64, 0.14), (4.5, 10.5, 0.96), wood_mat, outline_mat)

    # 2. Wooden Torii / Garden Gate at Y=10.5m framing the full moon
    _create_box("Torii_PillarL", env_col, (0.34, 0.34, 4.4), (-1.75, 10.5, 2.2), wood_mat, outline_mat)
    _create_box("Torii_PillarR", env_col, (0.34, 0.34, 4.4), (1.75, 10.5, 2.2), wood_mat, outline_mat)
    _create_box("Torii_Kasagi", env_col, (5.2, 0.48, 0.34), (0.0, 10.5, 4.35), wood_mat, outline_mat)
    _create_box("Torii_Nuki", env_col, (4.3, 0.24, 0.24), (0.0, 10.5, 3.65), wood_mat, outline_mat)

    # 3. Carved Stone Lanterns (warm amber counterpoint)
    _create_stone_lantern("Lantern_Left", env_col, (-4.2, 3.6, 0.0), stone_mat, lantern_glow_mat, outline_mat)
    _create_stone_lantern("Lantern_Right", env_col, (4.4, 6.2, 0.0), stone_mat, lantern_glow_mat, outline_mat)

    # 4. Bamboo Forest Groves (left, right, distant back — keeping central combat arena clear!)
    rng = random.Random(202611)
    bamboo_spots = [
        # Left grove
        (-5.6, 1.2), (-6.4, 2.8), (-5.8, 4.4), (-7.2, 5.5), (-6.1, 7.2), (-7.6, 8.6), (-5.4, 9.4),
        (-8.2, 2.0), (-8.5, 6.4), (-7.0, 11.4), (-4.2, 12.2),
        # Right grove
        (5.5, 1.5), (6.5, 3.2), (5.9, 5.0), (7.1, 6.8), (6.2, 8.5), (7.8, 9.6), (5.6, 10.6),
        (8.4, 2.4), (8.6, 7.2), (7.2, 11.8), (4.4, 12.5),
        # Distant backdrop bamboo behind walls (leaving torii center moon window open)
        (-2.8, 13.5), (-1.4, 14.5), (1.6, 14.2), (3.1, 13.4), (-5.2, 13.8), (5.3, 13.9),
    ]
    # Dense, staggered background groves: leave all combat staging positions unchanged.
    bamboo_spots.extend((rng.choice((-1,1))*rng.uniform(2.6, 11.0), rng.uniform(15.0, 29.0)) for _ in range(54))
    bamboo_spots.extend((rng.choice((-1, 1))*rng.uniform(7.5, 12.0), rng.uniform(0.0, 15.0)) for _ in range(24))
    for idx, (bx, by) in enumerate(bamboo_spots):
        h = rng.uniform(5.6, 8.8)
        r = rng.uniform(0.045, 0.105)
        tilt = (rng.uniform(-0.075, 0.075), rng.uniform(-0.045, 0.045))
        _create_bamboo_stalk(f"Bamboo_{idx:02d}", env_col, (bx, by, 0.0), h, r, tilt, bamboo_mat, leaf_mat, outline_mat, rng)

    # 5. Foreground Overhanging Branches (FG_Branches for S01 parallax sweep)
    for fi, (fx, fy, fz, rx, ry, rz) in enumerate([
        (-2.8, -4.6, 1.8, 0.9, 0.4, -0.5),
        (2.4, -4.9, 2.1, 0.85, -0.35, 2.7),
        (-0.8, -5.2, 2.6, 1.0, 0.25, -0.2),
    ]):
        bm_fg = bmesh.new()
        bmesh.ops.create_grid(bm_fg, x_segments=1, y_segments=1, size=1.15)
        fm = bpy.data.meshes.new(f"FG_LeafMesh_{fi}")
        bm_fg.to_mesh(fm)
        bm_fg.free()
        uv_f = fm.uv_layers.new(name="UVMap")
        uv_coords = [(0, 0), (1, 0), (1, 1), (0, 1)]
        for idx_l, loop in enumerate(fm.loops):
            uv_f.data[loop.index].uv = uv_coords[idx_l % 4]
        fobj = bpy.data.objects.new(f"FG_Branch_{fi}", fm)
        fobj.location = (fx, fy, fz)
        fobj.rotation_euler = (rx, ry, rz)
        fobj.data.materials.append(leaf_mat)
        _link(fobj, fg_col)

    # 6. Soft Layered Ground Mist Cards (near back wall & bamboo base)
    for mi, (mx, my, mz, sc) in enumerate([
        (-3.2, 8.8, 0.55, 3.6),
        (2.9, 9.2, 0.60, 3.8),
        (0.0, 11.8, 0.85, 5.2),
    ]):
        bm_m = bmesh.new()
        bmesh.ops.create_grid(bm_m, x_segments=1, y_segments=1, size=sc)
        mm = bpy.data.meshes.new(f"MistMesh_{mi}")
        bm_m.to_mesh(mm)
        bm_m.free()
        uv_m = mm.uv_layers.new(name="UVMap")
        uv_coords = [(0, 0), (1, 0), (1, 1), (0, 1)]
        for idx_l, loop in enumerate(mm.loops):
            uv_m.data[loop.index].uv = uv_coords[idx_l % 4]
        mobj = bpy.data.objects.new(f"GroundMist_{mi}", mm)
        mobj.location = (mx, my, mz)
        mobj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
        mobj.data.materials.append(mist_mat)
        _link(mobj, env_col)

    # Atmospheric perspective in separately positioned, translucent 2.5D layers.
    # This is far cheaper than volumetric fog and preserves readable character edges.
    haze_mat = create_alpha_card_material(
        "Moonlit_AtmosphericVeil", textures["mist_alpha"],
        lit_tint=(0.37, 0.63, 0.80), blended=True, opacity_scale=0.11,
    )
    for hi, (hx, hy, hz, extent) in enumerate([
        (-4.5, 8.0, 2.5, 7.0),
        (4.6, 9.5, 2.8, 7.8),
        (0.0, 16.2, 3.6, 15.0),
        (-7.5, 20.0, 4.5, 12.0),
    ]):
        bm_h = bmesh.new()
        bmesh.ops.create_grid(bm_h, x_segments=1, y_segments=1, size=extent)
        haze_mesh = bpy.data.meshes.new(f"Atmosphere_HazeMesh_{hi}")
        bm_h.to_mesh(haze_mesh)
        bm_h.free()
        uv_h = haze_mesh.uv_layers.new(name="UVMap")
        for li, coords in zip(haze_mesh.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            uv_h.data[li.index].uv = coords
        haze_obj = bpy.data.objects.new(f"Atmosphere_Haze_{hi}", haze_mesh)
        haze_obj.location = (hx, hy, hz)
        haze_obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
        haze_obj.data.materials.append(haze_mat)
        _link(haze_obj, env_col)

    # 7. Painted Moonlit Sky Dome + Luminous Full Moon Disc
    sky_mat = bpy.data.materials.new("Moonlit_SkyDome")
    sky_mat.use_nodes = True
    nt_s = sky_mat.node_tree
    nt_s.nodes.clear()
    s_out = nt_s.nodes.new("ShaderNodeOutputMaterial")
    s_emit = nt_s.nodes.new("ShaderNodeEmission")
    s_tex = nt_s.nodes.new("ShaderNodeTexImage")
    s_tex.image = bpy.data.images.load(str(textures["moonlit_sky_dome"]), check_existing=True)
    s_emit.inputs["Strength"].default_value = 1.0
    nt_s.links.new(s_tex.outputs["Color"], s_emit.inputs["Color"])
    nt_s.links.new(s_emit.outputs["Emission"], s_out.inputs["Surface"])

    bm_sky = bmesh.new()
    bmesh.ops.create_uvsphere(bm_sky, u_segments=36, v_segments=18, radius=55.0)
    # Invert normals so sky dome faces inward
    bmesh.ops.reverse_faces(bm_sky, faces=bm_sky.faces)
    mesh_sky = bpy.data.meshes.new("SkyDome_Mesh")
    bm_sky.to_mesh(mesh_sky)
    bm_sky.free()
    uv_sky = mesh_sky.uv_layers.new(name="UVMap")
    for p in mesh_sky.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            co = mesh_sky.vertices[mesh_sky.loops[li].vertex_index].co
            ang = math.atan2(co.y, co.x)
            u = (ang / (2.0 * math.pi)) + 0.5
            v = 0.5 + math.asin(max(-1.0, min(1.0, co.z / 55.0))) / math.pi
            uv_sky.data[li].uv = (u, v)
    sky_obj = bpy.data.objects.new("Moonlit_SkyDome", mesh_sky)
    sky_obj.location = (0, 2.0, -2.0)
    sky_obj.data.materials.append(sky_mat)
    _link(sky_obj, env_col)

    # Physical luminous full moon visible behind Torii & distant mountains
    moon_mat = bpy.data.materials.new("FullMoon_Disc")
    moon_mat.use_nodes = True
    nt_m = moon_mat.node_tree
    nt_m.nodes.clear()
    m_out = nt_m.nodes.new("ShaderNodeOutputMaterial")
    m_emit = nt_m.nodes.new("ShaderNodeEmission")
    m_emit.inputs["Color"].default_value = (0.86, 0.94, 1.0, 1.0)
    m_emit.inputs["Strength"].default_value = 2.6
    nt_m.links.new(m_emit.outputs["Emission"], m_out.inputs["Surface"])

    bm_moon = bmesh.new()
    bmesh.ops.create_circle(bm_moon, cap_ends=True, radius=2.5, segments=48)
    mesh_moon = bpy.data.meshes.new("FullMoon_Mesh")
    bm_moon.to_mesh(mesh_moon)
    bm_moon.free()
    moon_obj = bpy.data.objects.new("FullMoon", mesh_moon)
    moon_obj.location = (0.0, 42.0, 10.2)
    moon_obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    moon_obj.data.materials.append(moon_mat)
    _link(moon_obj, env_col)

    # 8. Primary Moonlight Key Sun + Cool Fill World
    world = bpy.data.worlds.new("MoonNight_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.04, 0.07, 0.14, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    moon_sun = bpy.data.lights.new(name="Moonlight_Key", type="SUN")
    moon_sun.color = (0.76, 0.88, 1.0)
    moon_sun.energy = 2.2
    moon_sun.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("Moonlight_Key", moon_sun)
    # High back-left rim/key angle casting crisp shadows across courtyard
    sun_obj.rotation_euler = (math.radians(52.0), math.radians(18.0), math.radians(-155.0))
    _link(sun_obj, lights_col)

    # Subtle front bounce fill so faces remain cleanly readable without washing shadows
    fill_light = bpy.data.lights.new(name="SkyBounce_Fill", type="AREA")
    fill_light.color = (0.78, 0.78, 0.86)
    fill_light.energy = 240.0
    fill_light.size = 8.0
    fill_obj = bpy.data.objects.new("SkyBounce_Fill", fill_light)
    fill_obj.location = (-2.0, -6.0, 4.2)
    fill_obj.rotation_euler = (math.radians(65.0), 0.0, math.radians(-15.0))
    _link(fill_obj, lights_col)

    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets-root", type=Path, required=True)
    args = parser.parse_args(argv)

    textures = get_texture_paths(args.assets_root)
    build_moon_forest(args.assets_root / "environments" / "moon_forest_v1" / "moon_forest.blend", textures)
    print("AGENT25D_BUILD_ENV_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
