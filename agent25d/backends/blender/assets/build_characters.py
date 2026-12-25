"""Build original articulated 2.5D anime characters (swordsman@1 & opponent@1).

Run inside Blender:
  blender -b --factory-startup --python-exit-code 2 -P build_characters.py -- --assets-root /path/to/assets
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.npr_shaders import (
    add_outline_modifier,
    create_cel_material,
    create_outline_material,
)
from agent25d.backends.blender.textures import get_texture_paths


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _link_to_collection(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _assign_vertex_group(obj: bpy.types.Object, vg_name: str, weight: float = 1.0, indices: list[int] | None = None) -> None:
    vg = obj.vertex_groups.get(vg_name) or obj.vertex_groups.new(name=vg_name)
    verts = indices if indices is not None else [v.index for v in obj.data.vertices]
    if verts:
        vg.add(verts, weight, "REPLACE")


def _create_bone(edit_bones: bpy.types.ArmatureEditBones, name: str, head: tuple[float, float, float], tail: tuple[float, float, float], parent_name: str | None = None, connected: bool = False) -> bpy.types.EditBone:
    eb = edit_bones.new(name)
    eb.head = Vector(head)
    eb.tail = Vector(tail)
    if parent_name:
        eb.parent = edit_bones[parent_name]
        eb.use_connect = connected
    return eb


def _build_unified_armature(name: str, col: bpy.types.Collection, *, scale: float = 1.0) -> bpy.types.Object:
    """Create unified humanoid + cloak + hair + weapon-grip armature with feet at Z=0."""
    arm_data = bpy.data.armatures.new(f"{name}_ArmatureData")
    arm_obj = bpy.data.objects.new(f"{name}_Rig", arm_data)
    _link_to_collection(arm_obj, col)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    s = scale

    # Core spine (rest height ~1.72m * scale)
    _create_bone(eb, "root", (0, 0, 0), (0, 0, 0.25 * s))
    _create_bone(eb, "pelvis", (0, 0, 0.90 * s), (0, 0, 1.02 * s), "root")
    _create_bone(eb, "spine", (0, 0, 1.02 * s), (0, 0, 1.24 * s), "pelvis", True)
    _create_bone(eb, "chest", (0, 0, 1.24 * s), (0, 0, 1.44 * s), "spine", True)
    _create_bone(eb, "neck", (0, 0, 1.44 * s), (0, 0, 1.52 * s), "chest", True)
    _create_bone(eb, "head", (0, 0, 1.52 * s), (0, 0, 1.74 * s), "neck", True)
    _create_bone(eb, "hair_tail", (0, 0.11 * s, 1.62 * s), (0, 0.36 * s, 1.38 * s), "head")

    # Cloak / haori tail bones for expressive motion lag
    _create_bone(eb, "cloak_back", (0, 0.10 * s, 1.15 * s), (0, 0.20 * s, 0.56 * s), "pelvis")
    _create_bone(eb, "cloak_l", (0.14 * s, 0.05 * s, 1.10 * s), (0.20 * s, 0.12 * s, 0.58 * s), "pelvis")
    _create_bone(eb, "cloak_r", (-0.14 * s, 0.05 * s, 1.10 * s), (-0.20 * s, 0.12 * s, 0.58 * s), "pelvis")

    # Left & right arms (slight relaxed A-pose)
    for side, sx in (("l", 1.0), ("r", -1.0)):
        _create_bone(eb, f"shoulder_{side}", (sx * 0.04 * s, 0, 1.40 * s), (sx * 0.17 * s, 0, 1.40 * s), "chest")
        _create_bone(eb, f"upper_arm_{side}", (sx * 0.17 * s, 0, 1.40 * s), (sx * 0.36 * s, 0.02 * s, 1.22 * s), f"shoulder_{side}", True)
        _create_bone(eb, f"forearm_{side}", (sx * 0.36 * s, 0.02 * s, 1.22 * s), (sx * 0.52 * s, -0.04 * s, 1.04 * s), f"upper_arm_{side}", True)
        _create_bone(eb, f"hand_{side}", (sx * 0.52 * s, -0.04 * s, 1.04 * s), (sx * 0.60 * s, -0.07 * s, 0.96 * s), f"forearm_{side}", True)

    # Weapon grip bone attached to right hand, pointing forward (-Y)
    _create_bone(eb, "weapon_grip", (-0.56 * s, -0.06 * s, 0.99 * s), (-0.56 * s, -0.26 * s, 0.99 * s), "hand_r")

    # Left & right legs (ankles -> feet flush on Z=0)
    for side, sx in (("l", 1.0), ("r", -1.0)):
        _create_bone(eb, f"thigh_{side}", (sx * 0.10 * s, 0, 0.90 * s), (sx * 0.11 * s, 0, 0.48 * s), "pelvis")
        _create_bone(eb, f"shin_{side}", (sx * 0.11 * s, 0, 0.48 * s), (sx * 0.11 * s, 0.02 * s, 0.08 * s), f"thigh_{side}", True)
        _create_bone(eb, f"foot_{side}", (sx * 0.11 * s, 0.02 * s, 0.08 * s), (sx * 0.11 * s, -0.14 * s, 0.02 * s), f"shin_{side}", True)
        _create_bone(eb, f"toe_{side}", (sx * 0.11 * s, -0.14 * s, 0.02 * s), (sx * 0.11 * s, -0.22 * s, 0.0), f"foot_{side}", True)

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"
    return arm_obj


def _bind_to_armature(mesh_obj: bpy.types.Object, arm_obj: bpy.types.Object) -> None:
    # Blend adjacent joints in rest space, keeping rigid weapons, head and loose cloth independent.
    # Preserve the outline vertex group and the action/anchor skeleton contract.
    if mesh_obj.type == "MESH":
        bone_names = {b.name for b in arm_obj.data.bones}
        deform_names = {"upper_arm", "forearm", "hand", "thigh", "shin", "foot"}
        for v in mesh_obj.data.vertices:
            influences = [(mesh_obj.vertex_groups[g.group].name, g.weight) for g in v.groups
                          if mesh_obj.vertex_groups[g.group].name in bone_names and g.weight > 0.0]
            if len(influences) != 1:
                continue
            name, weight = influences[0]
            if name.rsplit("_", 1)[0] not in deform_names:
                continue
            b = arm_obj.data.bones[name]
            axis = b.tail_local - b.head_local
            length = axis.length
            if length < 1e-5:
                continue
            t = (v.co - b.head_local).dot(axis) / (length * length)
            neighbor, distance = None, 1.0
            if b.parent and b.parent.name.rsplit("_", 1)[0] in deform_names and t < 0.18:
                neighbor, distance = b.parent, max(0.0, t) / 0.18
            elif t > 0.82:
                candidates = [c for c in b.children if c.name.rsplit("_", 1)[0] in deform_names]
                if candidates:
                    neighbor, distance = candidates[0], max(0.0, 1.0 - t) / 0.18
            if neighbor:
                d = min(1.0, distance)
                blend = 0.45 * (1.0 - d*d*(3.0-2.0*d))
                vg = mesh_obj.vertex_groups.get(neighbor.name) or mesh_obj.vertex_groups.new(name=neighbor.name)
                mesh_obj.vertex_groups[name].add([v.index], weight*(1.0-blend), "REPLACE")
                vg.add([v.index], weight*blend, "REPLACE")
    mesh_obj.parent = arm_obj
    mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj
    mod.use_vertex_groups = True


def _make_anime_head(
    name: str,
    col: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    face_mat: bpy.types.Material,
    outline_mat: bpy.types.Material,
    *,
    scale: float = 1.0,
) -> bpy.types.Object:
    """Create a sculpted anime head (broad cranium, tapered jaw & chin) with clean front UVs."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=40, radius=0.115 * scale)
    head_cz = 1.62 * scale
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        # Elongate vertically for anime head ratio
        z_scaled = z * 1.26
        # Sharpen the adult anime jaw while keeping cheeks full at eye level.
        if z < 0:
            t = min(1.0, abs(z) / (0.115 * scale))
            x *= 1.0 - 0.54 * (t ** 1.48)
            y *= 1.0 - 0.39 * (t ** 1.40)
            # Push chin slightly forward (-Y) and sharpen
            if y < 0:
                y -= 0.015 * scale * t * (1.0 - min(1.0, abs(x) / (0.06 * scale)))
        # Flatten front face slightly for clean cel shading without weird nose artifacts
        if y < -0.04 * scale:
            y = -0.04 * scale + (y + 0.04 * scale) * 0.72
        v.co = Vector((x, y, z_scaled + head_cz))

    mesh = bpy.data.meshes.new(f"{name}_HeadMesh")
    bm.to_mesh(mesh)
    bm.free()

    # Smooth shade + front-projection UV map matching our 1024x1024 face texture
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if co.y < -0.005 * scale:
                u = 0.5 + (co.x / (0.21 * scale))
                v = 0.5 + ((co.z - head_cz) / (0.25 * scale))
                u = max(0.02, min(0.98, u))
                v = max(0.02, min(0.98, v))
            else:
                # Back of skull uses uniform skin corner pixel
                u, v = 0.04, 0.94
            uv_layer.data[li].uv = (u, v)

    obj = bpy.data.objects.new(f"{name}_Head", mesh)
    _link_to_collection(obj, col)
    obj.data.materials.append(face_mat)

    # Shape keys for facial acting (Basis, Fierce, Blink, Shout)
    obj.shape_key_add(name="Basis", from_mix=False)
    for sk_name, z_drop, y_push in [
        ("Fierce", -0.006 * scale, -0.004 * scale),
        ("Blink", -0.010 * scale, -0.002 * scale),
        ("Shout", -0.018 * scale, 0.006 * scale),
    ]:
        sk = obj.shape_key_add(name=sk_name, from_mix=False)
        for idx, v in enumerate(mesh.vertices):
            co = v.co.copy()
            if sk_name in ("Fierce", "Blink") and co.y < -0.04 * scale and abs(co.z - head_cz) < 0.03 * scale:
                co.z += z_drop
                co.y += y_push
            elif sk_name == "Shout" and co.y < -0.03 * scale and co.z < head_cz - 0.03 * scale:
                co.z += z_drop
                co.y += y_push
            sk.data[idx].co = co

    _assign_vertex_group(obj, "head", 1.0)
    _assign_vertex_group(obj, "outline_weight", 0.35)
    add_outline_modifier(obj, outline_mat, thickness=0.0024 * scale)
    _bind_to_armature(obj, arm_obj)
    return obj


def _make_anime_hair(
    name: str,
    col: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    hair_mat: bpy.types.Material,
    outline_mat: bpy.types.Material,
    *,
    scale: float = 1.0,
    ponytail: bool = True,
) -> list[bpy.types.Object]:
    """Create sculpted hair cap dome covering cranium + swept anime bangs & dynamic tail."""
    s = scale
    head_cz = 1.62 * s

    # 1. Sculpted Hair Cap Dome covering top, sides & back of cranium (zero bald forehead!)
    bm_cap = bmesh.new()
    bmesh.ops.create_uvsphere(bm_cap, u_segments=48, v_segments=32, radius=0.123 * s)
    for v in bm_cap.verts:
        x, y, z = v.co.x, v.co.y, v.co.z * 1.15
        # Keep top and back full; carve front face opening below brow line
        if y < -0.015 * s and z < 0.045 * s:
            y = max(y, -0.015 * s)
            z = max(z, 0.030 * s)
        v.co = Vector((x, y, z + head_cz + 0.008 * s))
    cap_mesh = bpy.data.meshes.new(f"{name}_HairCapMesh")
    bm_cap.to_mesh(cap_mesh)
    bm_cap.free()
    for p in cap_mesh.polygons:
        p.use_smooth = True
    cap_obj = bpy.data.objects.new(f"{name}_HairCap", cap_mesh)
    _link_to_collection(cap_obj, col)
    cap_obj.data.materials.append(hair_mat)
    _assign_vertex_group(cap_obj, "head", 1.0)
    _assign_vertex_group(cap_obj, "outline_weight", 0.45)
    add_outline_modifier(cap_obj, outline_mat, thickness=0.0022 * s)
    _bind_to_armature(cap_obj, arm_obj)

    # 2. Layered swept anime bangs, temple locks, and dynamic ponytail
    curve_data = bpy.data.curves.new(f"{name}_HairCurve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 24
    curve_data.bevel_depth = 0.025 * s
    curve_data.bevel_resolution = 4
    curve_data.use_fill_caps = True

    def add_strand(pts: list[tuple[float, float, float]], radii: list[float]) -> None:
        sp = curve_data.splines.new("NURBS")
        sp.points.add(len(pts) - 1)
        for i, (pt, rad) in enumerate(zip(pts, radii)):
            sp.points[i].co = (pt[0] * s, pt[1] * s, pt[2] * s, 1.0)
            sp.points[i].radius = rad
        sp.use_endpoint_u = True
        sp.order_u = min(4, len(pts))

    bang_specs = [
        # Overlapping dense front bangs sweeping down just above eyebrows
        ([(0.0, -0.02, 1.77), (-0.006, -0.105, 1.71), (-0.014, -0.118, 1.638)], [1.25, 0.95, 0.10]),
        ([(0.028, -0.01, 1.76), (0.042, -0.102, 1.70), (0.046, -0.114, 1.632)], [1.20, 0.92, 0.10]),
        ([(-0.028, -0.01, 1.76), (-0.044, -0.102, 1.70), (-0.050, -0.112, 1.630)], [1.20, 0.92, 0.10]),
        ([(0.055, 0.00, 1.74), (0.088, -0.082, 1.67), (0.086, -0.100, 1.56)], [1.25, 0.90, 0.12]),
        ([(-0.055, 0.00, 1.74), (-0.088, -0.082, 1.67), (-0.086, -0.100, 1.56)], [1.25, 0.90, 0.12]),
        # Cheek/temple framing locks
        ([(0.085, 0.02, 1.70), (0.116, -0.035, 1.61), (0.095, -0.068, 1.50)], [1.15, 0.85, 0.12]),
        ([(-0.085, 0.02, 1.70), (-0.116, -0.035, 1.61), (-0.095, -0.068, 1.50)], [1.15, 0.85, 0.12]),
    ]
    # Curved asymmetric secondary locks break the repetitive triangular silhouette.
    bang_specs.extend([
        ([(-0.052, -0.034, 1.762), (-0.026, -0.111, 1.706), (0.006, -0.123, 1.672)], [0.65, 0.48, 0.04]),
        ([(0.051, -0.026, 1.754), (0.074, -0.106, 1.694), (0.065, -0.115, 1.649)], [0.68, 0.50, 0.04]),
        ([(-0.085, 0.018, 1.716), (-0.105, -0.065, 1.660), (-0.097, -0.082, 1.589)], [0.65, 0.48, 0.05]),
    ])
    # Draw the face-framing fringe as angular, tapered hair planes rather than
    # cylindrical NURBS tubes. The broad roots overlap the hair cap while the
    # narrow tips silhouette crisply; every clump remains head-bone skinnable.
    clump_vertices: list[tuple[float, float, float]] = []
    clump_faces: list[tuple[int, ...]] = []
    clump_material_indices: list[int] = []
    for strand_id, (pts, rads) in enumerate(bang_specs):
        strips: list[list[int]] = []
        for j, (pt, rad) in enumerate(zip(pts, rads)):
            before = Vector(pts[max(0, j - 1)])
            after = Vector(pts[min(len(pts) - 1, j + 1)])
            direction = after - before
            transverse = Vector((-direction.z, 0.0, direction.x))
            if transverse.length < 1e-5:
                transverse = Vector((1.0, 0.0, 0.0))
            transverse.normalize()
            width = (0.022 + (strand_id % 3) * 0.0025) * s * max(0.055, rad / max(0.1, rads[0]))
            pos = Vector(pt) * s
            front = pos + Vector((0.0, -0.008 * s, 0.0))
            left = pos - transverse * width
            right = pos + transverse * width
            section = [
                left + Vector((0.0, 0.004 * s, 0.0)),
                front,
                right + Vector((0.0, 0.004 * s, 0.0)),
                left + Vector((0.0, 0.016 * s, 0.0)),
                right + Vector((0.0, 0.016 * s, 0.0)),
            ]
            base = len(clump_vertices)
            clump_vertices.extend(tuple(v) for v in section)
            strips.append(list(range(base, base + 5)))
        for a, b in zip(strips, strips[1:]):
            sections = [
                ((a[0], a[1], b[1], b[0]), 1 if strand_id % 3 == 0 else 0),
                ((a[1], a[2], b[2], b[1]), 1 if strand_id % 3 == 2 else 0),
                ((a[0], b[0], b[3], a[3]), 0),
                ((a[2], a[4], b[4], b[2]), 0),
                ((a[3], b[3], b[4], a[4]), 0),
            ]
            for face, material in sections:
                clump_faces.append(face)
                clump_material_indices.append(material)
        clump_faces.extend([
            (strips[0][0], strips[0][3], strips[0][4], strips[0][2], strips[0][1]),
            (strips[-1][0], strips[-1][1], strips[-1][2], strips[-1][4], strips[-1][3]),
        ])
        clump_material_indices.extend((0, 0))

    clump_mesh = bpy.data.meshes.new(f"{name}_AngularFringeMesh")
    clump_mesh.from_pydata(clump_vertices, [], clump_faces)
    clump_mesh.update()
    clump_obj = bpy.data.objects.new(f"{name}_AngularFringe", clump_mesh)
    _link_to_collection(clump_obj, col)
    clump_obj.data.materials.append(hair_mat)
    facet_mat = create_cel_material(
        f"{name}_HairFacet",
        lit_color=(0.18, 0.29, 0.42) if ponytail else (0.24, 0.23, 0.30),
        mid_color=(0.11, 0.20, 0.31) if ponytail else (0.13, 0.12, 0.18),
        shadow_color=(0.045, 0.075, 0.14) if ponytail else (0.045, 0.045, 0.09),
        rim_strength=0.12,
        shadow_cutoff=0.33,
        lit_cutoff=0.55,
    )
    clump_obj.data.materials.append(facet_mat)
    for poly, material in zip(clump_mesh.polygons, clump_material_indices):
        poly.material_index = material
        poly.use_smooth = False
    _assign_vertex_group(clump_obj, "head", 1.0)
    _assign_vertex_group(clump_obj, "outline_weight", 0.6)
    add_outline_modifier(clump_obj, outline_mat, thickness=0.0012 * s)
    _bind_to_armature(clump_obj, arm_obj)

    if ponytail:
        add_strand([(0.0, 0.11, 1.62), (0.01, 0.25, 1.56), (0.03, 0.38, 1.38)], [1.35, 1.05, 0.16])
        add_strand([(0.02, 0.11, 1.61), (0.06, 0.23, 1.52), (0.08, 0.35, 1.35)], [0.95, 0.72, 0.12])
        add_strand([(-0.02, 0.11, 1.61), (-0.05, 0.22, 1.53), (-0.07, 0.33, 1.36)], [0.95, 0.72, 0.12])
    else:
        add_strand([(0.0, 0.10, 1.67), (0.02, 0.24, 1.66), (0.03, 0.34, 1.55)], [1.35, 1.0, 0.16])
        add_strand([(0.06, 0.08, 1.64), (0.12, 0.20, 1.59), (0.15, 0.29, 1.48)], [1.15, 0.85, 0.14])
        add_strand([(-0.06, 0.08, 1.64), (-0.12, 0.20, 1.59), (-0.15, 0.29, 1.48)], [1.15, 0.85, 0.14])

    curve_obj = bpy.data.objects.new(f"{name}_HairTmp", curve_data)
    _link_to_collection(curve_obj, col)
    bpy.context.view_layer.objects.active = curve_obj
    curve_obj.select_set(True)
    bpy.ops.object.convert(target="MESH")
    curve_obj.select_set(False)
    hair_obj = bpy.context.view_layer.objects.active
    hair_obj.name = f"{name}_Hair"
    for p in hair_obj.data.polygons:
        p.use_smooth = True
    hair_obj.data.materials.append(hair_mat)

    head_verts = []
    tail_verts = []
    for v in hair_obj.data.vertices:
        if v.co.y > 0.13 * s:
            tail_verts.append(v.index)
        else:
            head_verts.append(v.index)
    _assign_vertex_group(hair_obj, "head", 1.0, head_verts)
    _assign_vertex_group(hair_obj, "hair_tail", 1.0, tail_verts)
    _assign_vertex_group(hair_obj, "outline_weight", 0.45)
    add_outline_modifier(hair_obj, outline_mat, thickness=0.0022 * s)
    _bind_to_armature(hair_obj, arm_obj)
    return [cap_obj, clump_obj, hair_obj]


def _add_tapered_limb_mesh(
    bm: bmesh.types.BMesh,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    segs: int = 14,
    rings: int = 5,
    rx_scale: float = 1.0,
    ry_scale: float = 1.0,
) -> list[int]:
    """Build an organic multi-ring tapered capsule/tube between p0 and p1 in bmesh."""
    axis = p1 - p0
    length = axis.length
    if length < 1e-5:
        return []
    z_dir = axis.normalized()
    up = Vector((0, 0, 1)) if abs(z_dir.z) < 0.95 else Vector((0, 1, 0))
    x_dir = z_dir.cross(up).normalized()
    y_dir = z_dir.cross(x_dir).normalized()

    segs = max(segs, 24)
    created: list[int] = []
    ring_verts: list[list[bmesh.types.BMVert]] = []
    for ri in range(rings + 1):
        t = ri / rings
        c = p0.lerp(p1, t)
        rad = r0 * (1.0 - t) + r1 * t
        ring = []
        for si in range(segs):
            ang = 2.0 * math.pi * (si / segs)
            offset = x_dir * (math.cos(ang) * rad * rx_scale) + y_dir * (math.sin(ang) * rad * ry_scale)
            v = bm.verts.new(c + offset)
            ring.append(v)
        ring_verts.append(ring)

    for ri in range(rings):
        for si in range(segs):
            ns = (si + 1) % segs
            bm.faces.new((ring_verts[ri][si], ring_verts[ri][ns], ring_verts[ri + 1][ns], ring_verts[ri + 1][si]))

    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    for ring in ring_verts:
        created.extend([v.index for v in ring])
    return created


def _make_body_garments(
    name: str,
    col: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    outline_mat: bpy.types.Material,
    *,
    scale: float = 1.0,
    is_opponent: bool = False,
) -> list[bpy.types.Object]:
    """Create stylized anime body, kimono collar, haori coat-tails/sleeves, hakama, and sandals."""
    s = scale
    objs: list[bpy.types.Object] = []

    # 1. Core Body + Neck + Kimono Inner Shirt + Arms + Hands
    bm_body = bmesh.new()
    groups_body: dict[str, list[int]] = {}
    groups_body["neck"] = _add_tapered_limb_mesh(bm_body, Vector((0, 0, 1.41 * s)), Vector((0, 0, 1.55 * s)), 0.045 * s, 0.039 * s, segs=24, rings=6)
    # Kimono chest & waist overlapping obi smoothly
    groups_body["chest"] = _add_tapered_limb_mesh(bm_body, Vector((0, 0, 1.22 * s)), Vector((0, 0, 1.45 * s)), 0.132 * s, 0.098 * s, segs=24, rings=5, rx_scale=1.22, ry_scale=0.72)
    groups_body["spine"] = _add_tapered_limb_mesh(bm_body, Vector((0, 0, 0.92 * s)), Vector((0, 0, 1.24 * s)), 0.130 * s, 0.135 * s, segs=18, rings=4, rx_scale=1.20, ry_scale=0.74)

    # Raised sleek kimono V-collar framing neck & shoulders cleanly
    for side, sx in (("l", 1.0), ("r", -1.0)):
        groups_body["chest"].extend(
            _add_tapered_limb_mesh(
                bm_body,
                Vector((0.0, -0.102 * s, 1.31 * s)),
                Vector((sx * 0.068 * s, 0.005 * s, 1.47 * s)),
                0.010 * s,
                0.013 * s,
                segs=12,
                rings=6,
            )
        )
    groups_body["chest"].extend(
        _add_tapered_limb_mesh(
            bm_body,
            Vector((-0.050 * s, 0.041 * s, 1.47 * s)),
            Vector((0.050 * s, 0.041 * s, 1.47 * s)),
            0.006 * s,
            0.006 * s,
            segs=12,
            rings=4,
        )
    )

    for side, sx in (("l", 1.0), ("r", -1.0)):
        groups_body[f"forearm_{side}"] = _add_tapered_limb_mesh(
            bm_body,
            Vector((sx * 0.36 * s, 0.02 * s, 1.22 * s)),
            Vector((sx * 0.52 * s, -0.04 * s, 1.04 * s)),
            0.044 * s,
            0.036 * s,
            segs=12,
            rings=4,
        )
        groups_body[f"hand_{side}"] = _add_tapered_limb_mesh(
            bm_body,
            Vector((sx * 0.52 * s, -0.04 * s, 1.04 * s)),
            Vector((sx * 0.59 * s, -0.07 * s, 0.96 * s)),
            0.036 * s,
            0.028 * s,
            segs=10,
            rings=3,
            rx_scale=0.85,
            ry_scale=1.1,
        )

    mesh_body = bpy.data.meshes.new(f"{name}_BodyMesh")
    bm_body.to_mesh(mesh_body)
    bm_body.free()
    for p in mesh_body.polygons:
        p.use_smooth = True
    obj_body = bpy.data.objects.new(f"{name}_Body", mesh_body)
    _link_to_collection(obj_body, col)
    obj_body.data.materials.append(mats["inner"])
    if not is_opponent:
        # The exposed neck and hands must be skin, not the undershirt texture.
        skin = create_cel_material(
            f"{name}_Skin", lit_color=(0.84,0.63,0.53), mid_color=(0.58,0.40,0.36),
            shadow_color=(0.30,0.22,0.24), rim_strength=0.06, shadow_cutoff=0.31, lit_cutoff=0.53,
        )
        obj_body.data.materials.append(skin)
        exposed=set(groups_body["neck"]) | set(groups_body["hand_l"]) | set(groups_body["hand_r"])
        for poly in mesh_body.polygons:
            if all(i in exposed for i in poly.vertices):
                poly.material_index=1
    for vg, idxs in groups_body.items():
        _assign_vertex_group(obj_body, vg, 1.0, idxs)
    _assign_vertex_group(obj_body, "outline_weight", 0.55)
    add_outline_modifier(obj_body, outline_mat, thickness=0.0032 * s)
    _bind_to_armature(obj_body, arm_obj)
    objs.append(obj_body)

    # 2. Flowing Haori Coat / Armor Cloak & Wide Sleeves
    bm_coat = bmesh.new()
    groups_coat: dict[str, list[int]] = {}
    # Upper jacket mantle with natural sloped shoulders (tapers inward at top collar)
    groups_coat["chest"] = _add_tapered_limb_mesh(
        bm_coat,
        Vector((0, 0.01 * s, 1.02 * s)),
        Vector((0, 0.0, 1.42 * s)),
        0.150 * s,
        0.165 * s,
        segs=18,
        rings=5,
        rx_scale=1.22,
        ry_scale=0.76,
    )
    groups_coat["chest"].extend(
        _add_tapered_limb_mesh(
            bm_coat,
            Vector((0, 0.0, 1.42 * s)),
            Vector((0, 0.0, 1.46 * s)),
            0.165 * s,
            0.105 * s,
            segs=18,
            rings=2,
            rx_scale=1.18,
            ry_scale=0.76,
        )
    )
    # Flared sleeves
    for side, sx in (("l", 1.0), ("r", -1.0)):
        groups_coat[f"upper_arm_{side}"] = _add_tapered_limb_mesh(
            bm_coat,
            Vector((sx * 0.16 * s, 0.0, 1.40 * s)),
            Vector((sx * 0.39 * s, 0.02 * s, 1.18 * s)),
            0.075 * s,
            0.105 * s,
            segs=14,
            rings=4,
            rx_scale=1.0,
            ry_scale=1.25,
        )

    # Opponent shoulder pauldrons (sode)
    if is_opponent:
        for side, sx in (("l", 1.0), ("r", -1.0)):
            groups_coat[f"upper_arm_{side}"].extend(
                _add_tapered_limb_mesh(
                    bm_coat,
                    Vector((sx * 0.18 * s, 0.0, 1.47 * s)),
                    Vector((sx * 0.34 * s, 0.01 * s, 1.28 * s)),
                    0.09 * s,
                    0.12 * s,
                    segs=10,
                    rings=3,
                    rx_scale=1.2,
                    ry_scale=1.45,
                )
            )

    # Split coat tails (back, left, right) for sweeping silhouette without protruding bottom cap
    groups_coat["cloak_back"] = _add_tapered_limb_mesh(
        bm_coat,
        Vector((0, 0.07 * s, 1.18 * s)),
        Vector((0, 0.14 * s, 0.46 * s)),
        0.15 * s,
        0.22 * s,
        segs=14,
        rings=6,
        rx_scale=1.35,
        ry_scale=0.14,
    )
    for side, sx in (("l", 1.0), ("r", -1.0)):
        groups_coat[f"cloak_{side}"] = _add_tapered_limb_mesh(
            bm_coat,
            Vector((sx * 0.14 * s, 0.02 * s, 1.15 * s)),
            Vector((sx * 0.21 * s, 0.07 * s, 0.50 * s)),
            0.095 * s,
            0.14 * s,
            segs=12,
            rings=5,
            rx_scale=0.22,
            ry_scale=1.20,
        )

    mesh_coat = bpy.data.meshes.new(f"{name}_CoatMesh")
    bm_coat.to_mesh(mesh_coat)
    bm_coat.free()
    # Deterministic fold relief: break the perfectly cylindrical garment silhouette
    # while keeping the existing rig vertex groups and skinning contract untouched.
    for vertex in mesh_coat.vertices:
        z = vertex.co.z / s
        if z < 1.20:
            flow = min(1.0, max(0.0, (1.20 - z) / 0.70))
            phase = math.atan2(vertex.co.y, vertex.co.x) * 5.5 + z * 11.0
            vertex.co.y += s * (0.005 + 0.018 * flow) * math.sin(phase) * flow
    # Cylindrical/planar UV mapping so haori wind-wave pattern aligns cleanly along hem
    uv_layer = mesh_coat.uv_layers.new(name="UVMap")
    for p in mesh_coat.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            co = mesh_coat.vertices[mesh_coat.loops[li].vertex_index].co
            u = 0.5 + co.x / (0.65 * s)
            v = (co.z - 0.40 * s) / (1.05 * s)
            uv_layer.data[li].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))

    obj_coat = bpy.data.objects.new(f"{name}_Coat", mesh_coat)
    _link_to_collection(obj_coat, col)
    obj_coat.data.materials.append(mats["coat"])
    for vg, idxs in groups_coat.items():
        _assign_vertex_group(obj_coat, vg, 1.0, idxs)
    _assign_vertex_group(obj_coat, "outline_weight", 0.95)
    add_outline_modifier(obj_coat, outline_mat, thickness=0.0046 * s)
    _bind_to_armature(obj_coat, arm_obj)
    objs.append(obj_coat)

    # Contrasting open-haori lapels: create an explicit V-shaped clothing read
    # over the cylindrical torso. One lightweight skinned mesh, not a texture decal.
    bm_lapel = bmesh.new()
    for sx in (-1.0, 1.0):
        _add_tapered_limb_mesh(
            bm_lapel,
            Vector((sx * 0.015 * s, -0.175 * s, 1.19 * s)),
            Vector((sx * 0.118 * s, -0.148 * s, 1.43 * s)),
            0.012 * s,
            0.015 * s,
            segs=10,
            rings=8,
            rx_scale=0.92,
            ry_scale=0.65,
        )
    lapel_mesh = bpy.data.meshes.new(f"{name}_HaoriLapelMesh")
    bm_lapel.to_mesh(lapel_mesh)
    bm_lapel.free()
    lapel_obj = bpy.data.objects.new(f"{name}_HaoriLapels", lapel_mesh)
    _link_to_collection(lapel_obj, col)
    lapel_obj.data.materials.append(mats["accent"] if is_opponent else mats["inner"])
    _assign_vertex_group(lapel_obj, "chest", 1.0)
    _assign_vertex_group(lapel_obj, "outline_weight", 0.5)
    add_outline_modifier(lapel_obj, outline_mat, thickness=0.0018 * s)
    _bind_to_armature(lapel_obj, arm_obj)
    objs.append(lapel_obj)

    # 3. Flowing Sash / Scarf Accent (obi / crimson scarf)
    bm_acc = bmesh.new()
    groups_acc: dict[str, list[int]] = {}
    groups_acc["pelvis"] = _add_tapered_limb_mesh(
        bm_acc,
        Vector((0, 0, 0.96 * s)),
        Vector((0, 0, 1.06 * s)),
        0.135 * s,
        0.135 * s,
        segs=16,
        rings=2,
        rx_scale=1.22,
        ry_scale=0.78,
    )
    if is_opponent:
        # Dramatic crimson neck scarf + fluttering tail
        groups_acc["neck"] = _add_tapered_limb_mesh(
            bm_acc,
            Vector((0, -0.01 * s, 1.41 * s)),
            Vector((0, 0.0, 1.50 * s)),
            0.095 * s,
            0.090 * s,
            segs=14,
            rings=2,
        )
        groups_acc["hair_tail"] = _add_tapered_limb_mesh(
            bm_acc,
            Vector((0.02 * s, 0.08 * s, 1.44 * s)),
            Vector((0.14 * s, 0.30 * s, 1.12 * s)),
            0.055 * s,
            0.022 * s,
            segs=10,
            rings=5,
            rx_scale=1.4,
            ry_scale=0.35,
        )
    mesh_acc = bpy.data.meshes.new(f"{name}_AccentMesh")
    bm_acc.to_mesh(mesh_acc)
    bm_acc.free()
    for p in mesh_acc.polygons:
        p.use_smooth = True
    obj_acc = bpy.data.objects.new(f"{name}_Accent", mesh_acc)
    _link_to_collection(obj_acc, col)
    obj_acc.data.materials.append(mats["accent"])
    for vg, idxs in groups_acc.items():
        _assign_vertex_group(obj_acc, vg, 1.0, idxs)
    _assign_vertex_group(obj_acc, "outline_weight", 0.75)
    add_outline_modifier(obj_acc, outline_mat, thickness=0.0038 * s)
    _bind_to_armature(obj_acc, arm_obj)
    objs.append(obj_acc)

    # 4. Pleated Hakama Legs + Sandals (bottom strictly at Z=0.0!)
    bm_legs = bmesh.new()
    groups_legs: dict[str, list[int]] = {}
    groups_legs["pelvis"] = _add_tapered_limb_mesh(
        bm_legs,
        Vector((0, 0, 0.85 * s)),
        Vector((0, 0, 0.99 * s)),
        0.15 * s,
        0.138 * s,
        segs=16,
        rings=3,
        rx_scale=1.22,
        ry_scale=0.80,
    )
    for side, sx in (("l", 1.0), ("r", -1.0)):
        groups_legs[f"thigh_{side}"] = _add_tapered_limb_mesh(
            bm_legs,
            Vector((sx * 0.10 * s, 0, 0.88 * s)),
            Vector((sx * 0.11 * s, 0, 0.48 * s)),
            0.105 * s,
            0.095 * s,
            segs=12,
            rings=4,
            rx_scale=0.95,
            ry_scale=1.15,
        )
        groups_legs[f"shin_{side}"] = _add_tapered_limb_mesh(
            bm_legs,
            Vector((sx * 0.11 * s, 0, 0.48 * s)),
            Vector((sx * 0.11 * s, 0.01 * s, 0.07 * s)),
            0.072 * s,
            0.045 * s,
            segs=12,
            rings=4,
        )
        # Foot/sandal sole flat on Z=0.0
        groups_legs[f"foot_{side}"] = _add_tapered_limb_mesh(
            bm_legs,
            Vector((sx * 0.11 * s, 0.03 * s, 0.035 * s)),
            Vector((sx * 0.11 * s, -0.21 * s, 0.035 * s)),
            0.044 * s,
            0.038 * s,
            segs=10,
            rings=3,
            rx_scale=1.05,
            ry_scale=0.78,
        )

    mesh_legs = bpy.data.meshes.new(f"{name}_LegsMesh")
    bm_legs.to_mesh(mesh_legs)
    bm_legs.free()
    for p in mesh_legs.polygons:
        p.use_smooth = True
    obj_legs = bpy.data.objects.new(f"{name}_Legs", mesh_legs)
    _link_to_collection(obj_legs, col)
    obj_legs.data.materials.append(mats["hakama"])
    for vg, idxs in groups_legs.items():
        _assign_vertex_group(obj_legs, vg, 1.0, idxs)
    _assign_vertex_group(obj_legs, "outline_weight", 0.80)
    add_outline_modifier(obj_legs, outline_mat, thickness=0.0040 * s)
    _bind_to_armature(obj_legs, arm_obj)
    objs.append(obj_legs)

    return objs


def _make_katana(
    name: str,
    col: bpy.types.Collection,
    arm_obj: bpy.types.Object,
    blade_mat: bpy.types.Material,
    hilt_mat: bpy.types.Material,
    outline_mat: bpy.types.Material,
    *,
    blade_length: float = 0.96,
    blade_width: float = 0.024,
) -> tuple[bpy.types.Object, dict[str, bpy.types.Object]]:
    """Build curved katana/odachi constrained to weapon_grip bone + explicit blade anchor empties."""
    bm = bmesh.new()
    # Hilt (Y from +0.18 back to 0.0 guard)
    hilt_verts = _add_tapered_limb_mesh(bm, Vector((0, 0.18, 0)), Vector((0, 0.0, 0)), 0.016, 0.017, segs=10, rings=3, rx_scale=0.8, ry_scale=1.15)
    # Tsuba guard disc
    tsuba_verts = _add_tapered_limb_mesh(bm, Vector((0, 0.008, 0)), Vector((0, -0.008, 0)), 0.044, 0.044, segs=14, rings=1, rx_scale=0.95, ry_scale=1.15)

    # Curved single-edged blade (Y from -0.008 out to -blade_length, gentle sori curve in +Z)
    segs_y = 14
    blade_rings: list[list[bmesh.types.BMVert]] = []
    for i in range(segs_y + 1):
        t = i / segs_y
        y = -0.008 - t * blade_length
        sori_z = 0.028 * (t ** 1.8)
        w = blade_width * (1.0 - 0.35 * (t ** 2.2))
        thick = 0.0045 * (1.0 - 0.55 * t)
        # Diamond-wedge katana cross-section (spine top +Z, sharp cutting edge bottom -Z)
        v_top = bm.verts.new((0, y, sori_z + w * 0.55))
        v_r = bm.verts.new((thick, y, sori_z + w * 0.12))
        v_edge = bm.verts.new((0, y, sori_z - w * 0.45))
        v_l = bm.verts.new((-thick, y, sori_z + w * 0.12))
        blade_rings.append([v_top, v_r, v_edge, v_l])

    blade_faces = []
    for i in range(segs_y):
        for j in range(4):
            nj = (j + 1) % 4
            f = bm.faces.new((blade_rings[i][j], blade_rings[i][nj], blade_rings[i + 1][nj], blade_rings[i + 1][j]))
            f.material_index = 0
            blade_faces.append(f)
    # Kissaki tip cap
    tip_v = bm.verts.new((0, -0.008 - blade_length - 0.035, 0.032))
    for j in range(4):
        nj = (j + 1) % 4
        f = bm.faces.new((blade_rings[-1][j], blade_rings[-1][nj], tip_v))
        f.material_index = 0
        blade_faces.append(f)

    # Assign hilt/tsuba material slot 1
    bm.verts.ensure_lookup_table()
    hilt_set = set(hilt_verts) | set(tsuba_verts)
    for f in bm.faces:
        if all(v.index in hilt_set for v in f.verts):
            f.material_index = 1

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    _link_to_collection(obj, col)
    obj.data.materials.append(blade_mat)
    obj.data.materials.append(hilt_mat)

    # Solidify outline on material slot 2
    obj.data.materials.append(outline_mat)
    mod = obj.modifiers.new(name="InkOutline", type="SOLIDIFY")
    mod.thickness = 0.0022
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = 2
    mod.material_offset_rim = 2
    mod.use_rim = False

    # Constrain to weapon_grip bone
    c = obj.constraints.new(type="COPY_TRANSFORMS")
    c.target = arm_obj
    c.subtarget = "weapon_grip"

    anchors: dict[str, bpy.types.Object] = {}
    for aname, local_pos in [
        ("weapon_hilt", (0.0, 0.0, 0.0)),
        ("weapon_mid", (0.0, -blade_length * 0.55, 0.012)),
        ("weapon_tip", (0.0, -blade_length - 0.035, 0.032)),
    ]:
        emp = bpy.data.objects.new(f"{name}_{aname}", None)
        emp.empty_display_type = "PLAIN_AXES"
        emp.empty_display_size = 0.05
        emp.parent = obj
        emp.location = local_pos
        _link_to_collection(emp, col)
        anchors[aname] = emp

    return obj, anchors


def _add_rig_anchors(name: str, col: bpy.types.Collection, arm_obj: bpy.types.Object, scale: float) -> None:
    """Create explicit foot_l_contact, foot_r_contact, and head_eye_focus empties parented to rig bones."""
    specs = [
        ("foot_l_contact", "foot_l", "ground"),
        ("foot_r_contact", "foot_r", "ground"),
        ("head_eye_focus", "head", "eye"),
    ]
    for aname, bone_name, mode in specs:
        emp = bpy.data.objects.new(f"{name}_{aname}", None)
        emp.empty_display_type = "PLAIN_AXES"
        emp.empty_display_size = 0.06
        emp.parent = arm_obj
        emp.parent_type = "BONE"
        emp.parent_bone = bone_name
        bone = arm_obj.data.bones[bone_name]
        rot_inv = bone.matrix_local.to_3x3().inverted()
        if mode == "ground":
            # Parented to bone tail -> shift down by tail_local.z so world Z = 0.0 in rest pose
            emp.location = rot_inv @ Vector((0.0, 0.0, -bone.tail_local.z))
        else:
            emp.location = rot_inv @ Vector((0.0, -0.10 * scale, -0.09 * scale))
        _link_to_collection(emp, col)


def build_character_blend(
    *,
    char_id: str,
    out_blend: Path,
    textures: dict[str, Path],
    is_opponent: bool = False,
) -> None:
    _clear_scene()
    col = bpy.data.collections.new(f"Char_{char_id}")
    bpy.context.scene.collection.children.link(col)

    scale = 1.06 if is_opponent else 1.0
    outline_mat = create_outline_material()

    if not is_opponent:
        mats = {
            "face": create_cel_material(
                "Swordsman_Face",
                image_path=textures["swordsman_face"],
                rim_color=(0.68, 0.88, 1.0),
                rim_strength=0.25,
                shadow_cutoff=0.34,
                lit_cutoff=0.52,
            ),
            "hair": create_cel_material(
                "Swordsman_Hair",
                lit_color=(0.14, 0.22, 0.34),
                mid_color=(0.08, 0.13, 0.22),
                shadow_color=(0.03, 0.05, 0.10),
                rim_color=(0.56, 0.90, 1.0),
                rim_strength=0.22,
                hair_specular=True,
            ),
            "inner": create_cel_material(
                "Swordsman_Inner",
                lit_color=(0.76, 0.80, 0.84),
                mid_color=(0.45, 0.50, 0.58),
                shadow_color=(0.14, 0.18, 0.28),
                rim_strength=0.30,
            ),
            "coat": create_cel_material(
                "Swordsman_Haori",
                image_path=textures["haori_wind_pattern"],
                rim_color=(0.48, 0.92, 0.96),
                rim_strength=0.50,
            ),
            "accent": create_cel_material(
                "Swordsman_Obi",
                lit_color=(0.30, 0.68, 0.72),
                mid_color=(0.16, 0.42, 0.48),
                shadow_color=(0.06, 0.16, 0.22),
                rim_strength=0.35,
            ),
            "hakama": create_cel_material(
                "Swordsman_Hakama",
                lit_color=(0.10, 0.14, 0.22),
                mid_color=(0.06, 0.09, 0.16),
                shadow_color=(0.02, 0.04, 0.08),
                rim_color=(0.56, 0.80, 1.0),
                rim_strength=0.35,
            ),
            "blade": create_cel_material(
                "WindKatana_Blade",
                lit_color=(0.90, 0.96, 1.0),
                mid_color=(0.50, 0.68, 0.78),
                shadow_color=(0.16, 0.24, 0.36),
                rim_color=(0.78, 0.98, 1.0),
                rim_strength=0.75,
                emission_strength=0.14,
                emission_color=(0.35, 0.88, 0.92),
            ),
            "hilt": create_cel_material(
                "WindKatana_Hilt",
                lit_color=(0.16, 0.28, 0.32),
                shadow_color=(0.04, 0.08, 0.12),
                rim_color=(0.82, 0.75, 0.45),
                rim_strength=0.35,
            ),
        }
    else:
        mats = {
            "face": create_cel_material(
                "Opponent_Face",
                image_path=textures["opponent_face"],
                rim_color=(0.85, 0.55, 0.65),
                rim_strength=0.25,
                emission_strength=0.06,
                emission_color=(0.95, 0.35, 0.22),
            ),
            "hair": create_cel_material(
                "Opponent_Hair",
                lit_color=(0.18, 0.18, 0.24),
                mid_color=(0.09, 0.09, 0.14),
                shadow_color=(0.03, 0.03, 0.06),
                rim_color=(0.85, 0.68, 0.82),
                rim_strength=0.22,
                hair_specular=True,
            ),
            "inner": create_cel_material(
                "Opponent_Inner",
                lit_color=(0.18, 0.18, 0.24),
                shadow_color=(0.05, 0.05, 0.09),
                rim_strength=0.25,
            ),
            "coat": create_cel_material(
                "Opponent_ArmorCloak",
                image_path=textures["opponent_armor_cloth"],
                rim_color=(0.95, 0.48, 0.52),
                rim_strength=0.48,
            ),
            "accent": create_cel_material(
                "Opponent_CrimsonScarf",
                lit_color=(0.74, 0.16, 0.22),
                mid_color=(0.45, 0.08, 0.14),
                shadow_color=(0.16, 0.03, 0.06),
                rim_color=(1.0, 0.55, 0.52),
                rim_strength=0.45,
            ),
            "hakama": create_cel_material(
                "Opponent_Hakama",
                lit_color=(0.11, 0.10, 0.15),
                shadow_color=(0.03, 0.03, 0.06),
                rim_strength=0.30,
            ),
            "blade": create_cel_material(
                "CrimsonOdachi_Blade",
                lit_color=(0.88, 0.82, 0.86),
                mid_color=(0.45, 0.26, 0.32),
                shadow_color=(0.14, 0.06, 0.10),
                rim_color=(1.0, 0.52, 0.45),
                rim_strength=0.72,
                emission_strength=0.14,
                emission_color=(0.95, 0.22, 0.24),
            ),
            "hilt": create_cel_material(
                "CrimsonOdachi_Hilt",
                lit_color=(0.24, 0.08, 0.10),
                shadow_color=(0.06, 0.02, 0.03),
                rim_strength=0.30,
            ),
        }

    arm_obj = _build_unified_armature(char_id, col, scale=scale)
    _make_anime_head(char_id, col, arm_obj, mats["face"], outline_mat, scale=scale)
    _make_anime_hair(char_id, col, arm_obj, mats["hair"], outline_mat, scale=scale, ponytail=not is_opponent)
    _make_body_garments(char_id, col, arm_obj, mats, outline_mat, scale=scale, is_opponent=is_opponent)
    weapon_name = "crimson_odachi" if is_opponent else "wind_katana"
    _make_katana(
        f"{char_id}_{weapon_name}",
        col,
        arm_obj,
        mats["blade"],
        mats["hilt"],
        outline_mat,
        blade_length=1.12 if is_opponent else 0.96,
        blade_width=0.028 if is_opponent else 0.024,
    )
    # Per-character design pass; keep base rig and bone names stable.
    from agent25d.backends.blender.assets.art_direction import add_character_art
    add_character_art(
        char_id, col, arm_obj, outline_mat, _bind_to_armature,
        scale=scale, is_opponent=is_opponent,
    )
    _add_rig_anchors(char_id, col, arm_obj, scale)

    # Also save fierce texture inside blend directory for runtime shot expression switching
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets-root", type=Path, required=True)
    args = parser.parse_args(argv)

    textures = get_texture_paths(args.assets_root)
    build_character_blend(
        char_id="swordsman",
        out_blend=args.assets_root / "characters" / "swordsman_v1" / "swordsman.blend",
        textures=textures,
        is_opponent=False,
    )
    build_character_blend(
        char_id="opponent",
        out_blend=args.assets_root / "characters" / "opponent_v1" / "opponent.blend",
        textures=textures,
        is_opponent=True,
    )
    print("AGENT25D_BUILD_CHARS_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
