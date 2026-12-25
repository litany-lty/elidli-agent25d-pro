"""Hand-directed procedural character accents for Kaze and Kurogane.

All shapes are offline, deterministic, rig-compatible geometry. These embellishments
are not textures baked from a model or copied from existing anime characters.
The parent character builders supply the same armature bind contract as base meshes.
"""
from __future__ import annotations

from typing import Callable, Sequence

import bpy
from mathutils import Vector

from agent25d.backends.blender.npr_shaders import (
    add_outline_modifier,
    create_cel_material,
)


def _material(name: str, light: Sequence[float], shade: Sequence[float]):
    return create_cel_material(
        name, lit_color=light,
        mid_color=tuple(a * 0.68 + b * 0.32 for a, b in zip(light, shade)),
        shadow_color=shade, rim_strength=0.12,
        shadow_cutoff=0.32, lit_cutoff=0.57,
    )


def _panel(name, points, mat, col, rig, bone, outline, bind, s, depth=0.007):
    """Closed, thin polygonal fabric/metal shape in armature rest coordinates."""
    if len(points) < 3:
        raise ValueError(name)
    front = [tuple(float(c) * s for c in p) for p in points]
    back = [(x, y + depth * s, z) for x, y, z in front]
    n = len(points)
    faces = [tuple(range(n)), tuple(range(2*n - 1, n - 1, -1))]
    faces.extend((i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n))
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(front + back, [], faces)
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    col.objects.link(ob)
    ob.data.materials.append(mat)
    group = ob.vertex_groups.new(name=bone)
    group.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    add_outline_modifier(ob, outline, thickness=(0.0009 if depth < 0.012 else 0.0018) * s)
    bind(ob, rig)
    return ob


def _ribbon(name, centers, widths, mat, col, rig, bone, outline, bind, s):
    """Blade-of-grass cloth strip: continuous width tapered at each end."""
    if len(centers) < 2 or len(widths) != len(centers):
        raise ValueError(name)
    verts = []
    for i, (cx, cy, cz) in enumerate(centers):
        p0 = Vector(centers[max(0, i - 1)])
        p1 = Vector(centers[min(len(centers) - 1, i + 1)])
        path = p1 - p0
        side = Vector((-path.z, 0, path.x))
        if side.length < 1e-5:
            side = Vector((1.0, 0, 0))
        side.normalize()
        pt = Vector((cx, cy, cz))
        verts.extend([tuple((pt - side * widths[i] / 2) * s),
                      tuple((pt + side * widths[i] / 2) * s)])
    faces = [(2*i, 2*i+1, 2*i+3, 2*i+2) for i in range(len(centers)-1)]
    mesh = bpy.data.meshes.new(name + "_Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    col.objects.link(ob)
    ob.data.materials.append(mat)
    group = ob.vertex_groups.new(name=bone)
    group.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
    # Cloth is double-sided and intentionally has no thick inverted-hull outline;
    # the contrasting cloth panel carries the silhouette instead.
    bind(ob, rig)
    return ob


def _weapon_guard(name, mat, col, rig, outline, s, *, heavy=False):
    """A separate hand-bone-constrained tsuba replaces the toy-looking simple disc."""
    reach = 0.115 if heavy else 0.087
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts = [
        (-reach, -0.004, -0.014), (-0.042, -0.007, -0.033),
        (0.042, -0.007, -0.033), (reach, -0.004, -0.014),
        (reach * 0.83, -0.004, 0.020), (0.0, -0.004, 0.013),
        (-reach * 0.83, -0.004, 0.020),
    ]
    if heavy:
        verts[0] = (-reach, -0.008, -0.036)
        verts[3] = (reach, -0.008, -0.036)
    mesh.from_pydata([tuple(s*v for v in p) for p in verts], [],
                     [(0, 1, 2, 3, 4, 5, 6)])
    mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    col.objects.link(ob)
    ob.data.materials.append(mat)
    mod = ob.modifiers.new("GuardThickness", "SOLIDIFY")
    mod.thickness = 0.006 * s
    ob.constraints.new(type="COPY_TRANSFORMS").target = rig
    ob.constraints[-1].subtarget = "weapon_grip"
    return ob


def add_character_art(
    name: str,
    col: bpy.types.Collection,
    rig: bpy.types.Object,
    outline,
    bind: Callable,
    *,
    scale: float = 1.0,
    is_opponent: bool = False,
) -> list[bpy.types.Object]:
    """Create hero/rival-specific silhouette, symbolic costume and sword accents."""
    s = scale
    out = []
    def panel(tag, pts, mat, bone, depth=0.007):
        out.append(_panel(name + "_" + tag, pts, mat, col, rig, bone, outline, bind, s, depth))
    def ribbon(tag, pts, widths, mat, bone):
        out.append(_ribbon(name + "_" + tag, pts, widths, mat, col, rig, bone, outline, bind, s))
    if not is_opponent:
        silver = _material(name + "_BrushedSilver", (0.76, 0.84, 0.83), (0.22, 0.36, 0.42))
        jade = _material(name + "_Celadon", (0.30, 0.74, 0.68), (0.045, 0.24, 0.28))
        midnight = _material(name + "_MidnightInk", (0.11, 0.25, 0.34), (0.025, 0.07, 0.13))
        ivory = _material(name + "_IvoryBinding", (0.83, 0.82, 0.72), (0.27, 0.30, 0.34))
        # The wind-school hero reads as a slender, wind-swept vertical silhouette.
        # Asymmetric polished braid clasp and tapered jade forehead crescent.
        panel("WindForeheadCrest", [
            (-0.035, -0.132, 1.721), (0.006, -0.137, 1.746),
            (0.040, -0.131, 1.725), (0.010, -0.139, 1.713),
        ], jade, "head")
        panel("ForeheadCrestInset", [
            (0.000, -0.141, 1.737), (0.027, -0.140, 1.723),
            (0.001, -0.145, 1.719),
        ], silver, "head", 0.003)
        for i in range(3):
            z = 1.60 - i * 0.025
            panel(f"BraidClasp_{i}", [
                (-0.021, 0.143 + i*0.006, z), (0.021, 0.143 + i*0.006, z),
                (0.028, 0.145 + i*0.006, z-0.008), (-0.028, 0.145 + i*0.006, z-0.008),
            ], silver if i % 2 == 0 else jade, "head", 0.005)
        # Open dark-blue haori wings narrow at the waist, strong at shoulder.
        for side, sx in (("L", 1.0), ("R", -1.0)):
            panel("ShoulderWing_" + side, [
                (sx*0.14, -0.085, 1.443), (sx*0.30, -0.075, 1.422),
                (sx*0.43, -0.020, 1.323), (sx*0.31, -0.127, 1.260),
                (sx*0.19, -0.155, 1.334),
            ], midnight, "upper_arm_" + side.lower(), 0.014)
            ribbon("ShoulderWingEdge_" + side, [
                (sx*0.20, -0.168, 1.364), (sx*0.30, -0.139, 1.300),
                (sx*0.42, -0.028, 1.326),
            ], [0.009, 0.014, 0.006], jade, "upper_arm_" + side.lower())
        # Character-specific wind-knot crest, deep front-of-torso to avoid occlusion.
        panel("WindCrest", [
            (-0.074, -0.182, 1.32), (0.014, -0.193, 1.388),
            (0.056, -0.192, 1.351), (-0.013, -0.202, 1.285),
        ], silver, "chest")
        panel("WindCrestCore", [
            (-0.026, -0.202, 1.327), (0.009, -0.208, 1.359),
            (0.024, -0.207, 1.338), (0.003, -0.211, 1.315),
        ], jade, "chest")
        # Waist ribbon and light trailing triangular hem are deformable.
        ribbon("WaistKnot", [
            (0.09, -0.160, 1.046), (0.12, -0.177, 0.95),
            (0.17, -0.183, 0.835), (0.21, -0.14, 0.71),
        ], [0.045, 0.036, 0.023, 0.002], ivory, "cloak_l")
        ribbon("WaistKnotShadow", [
            (0.064, -0.174, 1.027), (0.075, -0.180, 0.94),
            (0.082, -0.153, 0.84),
        ], [0.025, 0.021, 0.002], jade, "cloak_l")
        out.append(_weapon_guard(name+"_WindGuard", silver, col, rig, outline, s))
    else:
        obsidian = _material(name + "_Obsidian", (0.17, 0.19, 0.23), (0.035, 0.045, 0.08))
        gunmetal = _material(name + "_ColdIron", (0.27, 0.30, 0.37), (0.07, 0.09, 0.14))
        crimson = _material(name + "_Vermilion", (0.71, 0.14, 0.19), (0.18, 0.035, 0.075))
        brass = _material(name + "_BurnishedBrass", (0.70, 0.51, 0.28), (0.22, 0.15, 0.10))
        # Rival reads wide and top-heavy: stepped iron pauldrons instead of round pads.
        for side, sx in (("L", 1.0), ("R", -1.0)):
            bone = "upper_arm_" + side.lower()
            for layer in range(3):
                dz = layer * 0.060
                panel(f"IronPauldron_{side}_{layer}", [
                    (sx*0.153, -0.092, 1.474-dz), (sx*(0.345+0.019*layer), -0.09, 1.475-dz),
                    (sx*(0.430+0.021*layer), 0.012, 1.345-dz),
                    (sx*0.285, -0.140, 1.286-dz),
                    (sx*0.162, -0.163, 1.348-dz),
                ], obsidian if layer != 1 else gunmetal, bone, 0.02)
                ribbon(f"PauldronLace_{side}_{layer}", [
                    (sx*0.29, -0.158, 1.296-dz),
                    (sx*0.38, -0.090, 1.323-dz),
                    (sx*0.425, -0.015, 1.348-dz),
                ], [0.010, 0.010, 0.006], crimson, bone)
        # Kabuto-style iron brow crown with a restrained red mon.
        panel("KabutoBrow", [
            (-0.110, -0.137, 1.736), (0.105, -0.133, 1.739),
            (0.125, -0.114, 1.705), (0.0, -0.154, 1.700),
            (-0.123, -0.114, 1.705),
        ], obsidian, "head", 0.018)
        panel("KabutoMon", [
            (-0.024, -0.158, 1.724), (0.0, -0.16, 1.755),
            (0.024, -0.158, 1.724), (0.0, -0.165, 1.707),
        ], crimson, "head")
        # Angular jaw guard: exposed amber eyes sit clear above the mask.
        panel("IronHalfMask", [
            (-0.105, -0.127, 1.593), (0.106, -0.127, 1.593),
            (0.079, -0.138, 1.531), (0.043, -0.147, 1.482),
            (-0.043, -0.147, 1.482), (-0.082, -0.138, 1.533),
        ], obsidian, "head", 0.016)
        panel("MaskEdge", [
            (-0.078, -0.150, 1.533), (0.0, -0.157, 1.514),
            (0.078, -0.150, 1.533), (0.0, -0.165, 1.502),
        ], gunmetal, "head", 0.004)
        for idx, z in enumerate((1.370, 1.302, 1.234)):
            panel(f"LamellarChest_{idx}", [
                (-0.125, -0.170, z+0.04), (0.125, -0.170, z+0.04),
                (0.152, -0.173, z-0.022), (-0.152, -0.173, z-0.022),
            ], gunmetal if idx == 1 else obsidian, "chest", 0.017)
            ribbon(f"ChestLacing_{idx}", [
                (-0.112, -0.194, z-0.012), (0.0, -0.201, z-0.020),
                (0.112, -0.194, z-0.012),
            ], [0.008, 0.009, 0.008], crimson, "chest")
        # Recoil-reactive shredded crimson scarf tails.
        ribbon("ScarfBannerLeft", [
            (-0.025, 0.099, 1.473), (-0.115, 0.19, 1.39),
            (-0.20, 0.36, 1.19), (-0.28, 0.46, 1.09),
        ], [0.064, 0.080, 0.063, 0.001], crimson, "hair_tail")
        ribbon("ScarfBannerRight", [
            (0.03, 0.094, 1.464), (0.09, 0.20, 1.37),
            (0.145, 0.29, 1.23),
        ], [0.048, 0.052, 0.003], crimson, "hair_tail")
        out.append(_weapon_guard(name+"_IronGuard", brass, col, rig, outline, s, heavy=True))
    return out
