"""Build trajectory-swept anime VFX (ink_arc@1, impact_flash@1, clash_sparks@1, wind_debris@1)."""

from __future__ import annotations

import math
import random
from typing import Sequence

import bmesh
import bpy
from mathutils import Vector


def _link(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _create_arc_material(name: str, core_rgb: Sequence[float], edge_rgb: Sequence[float], start_f: int, end_f: int) -> bpy.types.Material:
    """Create animated calligraphic wipe: razor white core -> cyan-jade body -> sumi-ink brush trail."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)

    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-800, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-600, 0)
    nt.links.new(uv.outputs["UV"], sep.inputs["Vector"])

    # Subtle procedural noise along U to give V brush-stroke breakup (sumi-ink calligraphy edge)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-600, 260)
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(uv.outputs["UV"], noise.inputs["Vector"])

    noise_scale = nt.nodes.new("ShaderNodeMath")
    noise_scale.operation = "MULTIPLY_ADD"
    noise_scale.location = (-400, 260)
    noise_scale.inputs[1].default_value = 0.16
    noise_scale.inputs[2].default_value = -0.06
    nt.links.new(noise.outputs["Fac"], noise_scale.inputs[0])

    v_mod = nt.nodes.new("ShaderNodeMath")
    v_mod.operation = "ADD"
    v_mod.use_clamp = True
    v_mod.location = (-240, 200)
    nt.links.new(sep.outputs["Y"], v_mod.inputs[0])
    nt.links.new(noise_scale.outputs["Value"], v_mod.inputs[1])

    # V (across blade width 0..1): 0 = inner trailing ink edge, 1 = outer cutting edge
    v_ramp = nt.nodes.new("ShaderNodeValToRGB")
    v_ramp.location = (-60, 200)
    cr = v_ramp.color_ramp
    cr.elements[0].position = 0.05
    cr.elements[0].color = (0.02, 0.04, 0.08, 0.0)
    cr.elements[1].position = 0.94
    cr.elements[1].color = (core_rgb[0], core_rgb[1], core_rgb[2], 1.0)
    e1 = cr.elements.new(0.24)
    e1.color = (0.03, 0.07, 0.12, 0.90)  # dark sumi-ink brush streak
    e2 = cr.elements.new(0.56)
    e2.color = (edge_rgb[0], edge_rgb[1], edge_rgb[2], 0.96)  # electric cyan-jade body
    e3 = cr.elements.new(0.84)
    e3.color = (0.85, 1.0, 1.0, 1.0)  # bright highlight near blade spine
    nt.links.new(v_mod.outputs["Value"], v_ramp.inputs["Fac"])

    # U (along swing progress 0..1): sleek trailing ribbon chasing head closely
    head_val = nt.nodes.new("ShaderNodeValue")
    head_val.location = (-520, -200)
    tail_val = nt.nodes.new("ShaderNodeValue")
    tail_val.location = (-520, -340)

    mid_f = start_f + max(2, int((end_f - start_f) * 0.58))
    for f, hv, tv in [
        (start_f - 1, 0.0, -0.25),
        (start_f, 0.14, -0.20),
        (mid_f, 1.04, 0.45),
        (end_f - 1, 1.15, 0.92),
        (end_f, 1.15, 1.18),
    ]:
        head_val.outputs["Value"].default_value = hv
        head_val.outputs["Value"].keyframe_insert(data_path="default_value", frame=f)
        tail_val.outputs["Value"].default_value = tv
        tail_val.outputs["Value"].keyframe_insert(data_path="default_value", frame=f)

    sub_head = nt.nodes.new("ShaderNodeMath")
    sub_head.operation = "SUBTRACT"
    sub_head.location = (-280, -140)
    nt.links.new(head_val.outputs["Value"], sub_head.inputs[0])
    nt.links.new(sep.outputs["X"], sub_head.inputs[1])

    clamp_h = nt.nodes.new("ShaderNodeMapRange")
    clamp_h.location = (-100, -140)
    clamp_h.inputs["From Min"].default_value = 0.0
    clamp_h.inputs["From Max"].default_value = 0.06
    nt.links.new(sub_head.outputs["Value"], clamp_h.inputs["Value"])

    sub_tail = nt.nodes.new("ShaderNodeMath")
    sub_tail.operation = "SUBTRACT"
    sub_tail.location = (-280, -320)
    nt.links.new(sep.outputs["X"], sub_tail.inputs[0])
    nt.links.new(tail_val.outputs["Value"], sub_tail.inputs[1])

    clamp_t = nt.nodes.new("ShaderNodeMapRange")
    clamp_t.location = (-100, -320)
    clamp_t.inputs["From Min"].default_value = 0.0
    clamp_t.inputs["From Max"].default_value = 0.22
    nt.links.new(sub_tail.outputs["Value"], clamp_t.inputs["Value"])

    mul_u = nt.nodes.new("ShaderNodeMath")
    mul_u.operation = "MULTIPLY"
    mul_u.location = (120, -220)
    nt.links.new(clamp_h.outputs["Result"], mul_u.inputs[0])
    nt.links.new(clamp_t.outputs["Result"], mul_u.inputs[1])

    mul_alpha = nt.nodes.new("ShaderNodeMath")
    mul_alpha.operation = "MULTIPLY"
    mul_alpha.location = (320, -140)
    nt.links.new(v_ramp.outputs["Alpha"], mul_alpha.inputs[0])
    nt.links.new(mul_u.outputs["Value"], mul_alpha.inputs[1])

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (340, 120)
    nt.links.new(v_ramp.outputs["Color"], emit.inputs["Color"])
    emit.inputs["Strength"].default_value = 1.6

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (340, -20)

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (600, 40)
    nt.links.new(mul_alpha.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def _create_ink_gp_strokes(
    name: str,
    col: bpy.types.Collection,
    samples: list[tuple[Vector, Vector]],
    start_f: int,
    end_f: int,
) -> bpy.types.Object:
    """Create Grease Pencil v3 calligraphic brush & accent strokes along blade arc."""
    gp = bpy.data.grease_pencils.new(f"{name}_GP")
    mat_ink = bpy.data.materials.new(f"{name}_GPInk")
    bpy.data.materials.create_gpencil_data(mat_ink)
    mat_ink.grease_pencil.color = (0.03, 0.06, 0.10, 1.0)

    mat_cyan = bpy.data.materials.new(f"{name}_GPCyan")
    bpy.data.materials.create_gpencil_data(mat_cyan)
    mat_cyan.grease_pencil.color = (0.35, 0.96, 0.94, 1.0)

    gp.materials.append(mat_ink)
    gp.materials.append(mat_cyan)

    layer = gp.layers.new("BrushLines", set_active=True)
    layer.frames.new(max(0, start_f - 1))

    n = len(samples)
    peak_start = start_f + 2
    peak_end = max(peak_start + 2, end_f - 3)
    for f in range(peak_start, peak_end):
        frac = (f - start_f) / max(1, (end_f - start_f))
        upto = max(4, min(n, int(frac * n * 1.18)))
        tail_idx = max(0, upto - int(n * 0.55))
        seg_len = upto - tail_idx
        if seg_len < 3:
            continue
        frame = layer.frames.new(f)
        d = frame.drawing
        d.add_strokes([seg_len, seg_len])
        for s_idx, (blend_t, mat_idx, rad_base) in enumerate([(0.32, 0, 0.018), (0.95, 1, 0.012)]):
            st = d.strokes[s_idx]
            st.material_index = mat_idx
            for i in range(seg_len):
                hilt, tip = samples[tail_idx + i]
                pos = hilt.lerp(tip, blend_t)
                st.points[i].position = (pos.x, pos.y, pos.z)
                st.points[i].radius = rad_base * math.sin((i / max(1, seg_len - 1)) * math.pi + 0.1)
                st.points[i].opacity = 0.88
    layer.frames.new(end_f)

    gp_obj = bpy.data.objects.new(f"{name}_GP", gp)
    _link(gp_obj, col)
    return gp_obj


def _smooth_points(pts: list[Vector], passes: int = 2) -> list[Vector]:
    out = list(pts)
    for _ in range(passes):
        nxt = [out[0]]
        for i in range(1, len(out) - 1):
            nxt.append(out[i - 1] * 0.25 + out[i] * 0.50 + out[i + 1] * 0.25)
        nxt.append(out[-1])
        out = nxt
    return out


def build_ink_arc_vfx(
    scene: bpy.types.Scene,
    col: bpy.types.Collection,
    name: str,
    hilt_anchor: bpy.types.Object,
    tip_anchor: bpy.types.Object,
    start_f: int,
    end_f: int,
    *,
    color_hex: str = "#3CE8DF",
    intensity: float = 1.0,
) -> list[bpy.types.Object]:
    """Sample actual animated blade trajectory and construct sleek curved calligraphic ribbon + GPv3 strokes."""
    raw_h: list[Vector] = []
    raw_t: list[Vector] = []
    orig_frame = scene.frame_current
    sample_end = min(end_f, start_f + max(4, int((end_f - start_f) * 0.65)))
    for f in range(start_f, sample_end + 1):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        h = hilt_anchor.matrix_world.translation.copy()
        t = tip_anchor.matrix_world.translation.copy()
        # Sleek crescent along outer 55% of blade (hugs actual sword without poking through enemy)
        t_ext = h + (t - h) * 1.04
        h_in = h + (t - h) * 0.45
        raw_h.append(h_in)
        raw_t.append(t_ext)
    scene.frame_set(orig_frame)

    if len(raw_h) < 2:
        return []

    # Subdivide + smooth for silky curved arc
    sub_h: list[Vector] = []
    sub_t: list[Vector] = []
    for i in range(len(raw_h) - 1):
        for s in range(6):
            a = s / 6.0
            sub_h.append(raw_h[i].lerp(raw_h[i + 1], a))
            sub_t.append(raw_t[i].lerp(raw_t[i + 1], a))
    sub_h.append(raw_h[-1])
    sub_t.append(raw_t[-1])
    sub_h = _smooth_points(sub_h, passes=3)
    sub_t = _smooth_points(sub_t, passes=3)
    dense = list(zip(sub_h, sub_t))

    bm = bmesh.new()
    rings: list[list[bmesh.types.BMVert]] = []
    n_dense = len(dense)
    for i, (h, t) in enumerate(dense):
        u = i / max(1, n_dense - 1)
        # Calligraphic taper at entry & tip
        width_mult = math.sin(u * math.pi) ** 0.55 * (0.91 + 0.06*math.sin(u*57.0) + 0.03*math.sin(u*109.0))
        h_adj = t.lerp(h, 0.25 + 0.75 * width_mult)
        v0 = bm.verts.new(h_adj)
        v1 = bm.verts.new(h_adj.lerp(t, 0.55))
        v2 = bm.verts.new(t)
        rings.append([v0, v1, v2])

    for i in range(n_dense - 1):
        for j in range(2):
            bm.faces.new((rings[i][j], rings[i][j + 1], rings[i + 1][j + 1], rings[i + 1][j]))

    mesh = bpy.data.meshes.new(f"{name}_ArcMesh")
    bm.to_mesh(mesh)
    bm.free()

    uv = mesh.uv_layers.new(name="UVMap")
    for p in mesh.polygons:
        p.use_smooth = True
        for li in p.loop_indices:
            vi = mesh.loops[li].vertex_index
            ring_idx = vi // 3
            col_idx = vi % 3
            uv.data[li].uv = (ring_idx / max(1, n_dense - 1), col_idx / 2.0)

    edge_rgb = (0.24, 0.91, 0.87)
    if color_hex.startswith("#") and len(color_hex) == 7:
        edge_rgb = (
            int(color_hex[1:3], 16) / 255.0,
            int(color_hex[3:5], 16) / 255.0,
            int(color_hex[5:7], 16) / 255.0,
        )

    arc_mat = _create_arc_material(f"{name}_Mat", (0.95, 1.0, 1.0), edge_rgb, start_f, end_f)
    arc_obj = bpy.data.objects.new(name, mesh)
    arc_obj.data.materials.append(arc_mat)
    _link(arc_obj, col)

    for f, hide in [(max(0, start_f - 1), True), (start_f, False), (end_f, True)]:
        arc_obj.hide_render = hide
        arc_obj.keyframe_insert(data_path="hide_render", frame=f)

    gp_obj = _create_ink_gp_strokes(name, col, dense, start_f, end_f)
    return [arc_obj, gp_obj]


def build_impact_flash_vfx(
    scene: bpy.types.Scene,
    col: bpy.types.Collection,
    name: str,
    contact_anchor: bpy.types.Object,
    contact_frame: int,
    end_f: int,
    *,
    intensity: float = 1.0,
) -> list[bpy.types.Object]:
    """Create sharp asymmetric anime clash star-flare + subtle shock ring + localized flash light."""
    orig = scene.frame_current
    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    pos = contact_anchor.matrix_world.translation.copy()
    scene.frame_set(orig)

    created: list[bpy.types.Object] = []

    # 1. Razor-sharp tapered star-flare needles (compact so blades & faces remain clearly visible!)
    bm = bmesh.new()
    for ang_deg, length, width in [
        (22, 0.68, 0.019),
        (-63, 0.52, 0.015),
        (133, 0.34, 0.012),
        (-15, 0.26, 0.009),
        (75, 0.23, 0.009),
    ]:
        rad = math.radians(ang_deg)
        dx, dz = math.cos(rad), math.sin(rad)
        px, pz = -dz, dx
        v0 = bm.verts.new((-dx * length*0.58, 0.0, -dz * length*0.58))
        v1 = bm.verts.new((px * width, 0.0, pz * width))
        v2 = bm.verts.new((dx * length, 0.0, dz * length))
        v3 = bm.verts.new((-px * width, 0.0, -pz * width))
        bm.faces.new((v0, v1, v2, v3))

    # Crisp thin shockwave halo around clash point (r=0.14..0.175)
    segs = 28
    r_in, r_out = 0.14, 0.175
    ring_in = [bm.verts.new((math.cos(2 * math.pi * i / segs) * r_in, 0.0, math.sin(2 * math.pi * i / segs) * r_in)) for i in range(segs)]
    ring_out = [bm.verts.new((math.cos(2 * math.pi * i / segs) * r_out, 0.0, math.sin(2 * math.pi * i / segs) * r_out)) for i in range(segs)]
    for i in range(segs):
        # Broken sweep fragments instead of a geometric target-like circle.
        if i in {1,2,3,9,10,17,18,19,25,26}:
            continue
        ni = (i + 1) % segs
        bm.faces.new((ring_in[i], ring_out[i], ring_out[ni], ring_in[ni]))

    mesh = bpy.data.meshes.new(f"{name}_FlashMesh")
    bm.to_mesh(mesh)
    bm.free()

    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (0.78, 0.98, 1.0, 1.0)
    emit.inputs["Strength"].default_value = 4.2 * intensity
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    flash_obj = bpy.data.objects.new(name, mesh)
    flash_obj.location = pos
    flash_obj.data.materials.append(mat)
    _link(flash_obj, col)

    flash_end = min(end_f, contact_frame + 5)
    for f, sc, hide in [
        (max(0, contact_frame - 1), 0.05, True),
        (contact_frame, 1.0, False),
        (contact_frame + 2, 0.77, False),
        (flash_end, 0.05, True),
    ]:
        flash_obj.scale = (sc, sc, sc)
        flash_obj.keyframe_insert(data_path="scale", frame=f)
        flash_obj.hide_render = hide
        flash_obj.keyframe_insert(data_path="hide_render", frame=f)
    created.append(flash_obj)

    # 2. Localized dynamic clash POINT light illuminating both duelists & courtyard stones
    ldata = bpy.data.lights.new(name=f"{name}_Light", type="POINT")
    ldata.color = (0.52, 0.95, 1.0)
    ldata.shadow_soft_size = 0.18
    lobj = bpy.data.objects.new(f"{name}_Light", ldata)
    lobj.location = pos + Vector((0.0, -0.25, 0.05))
    _link(lobj, col)
    for f, energy in [
        (max(0, contact_frame - 2), 0.0),
        (contact_frame, 460.0 * intensity),
        (contact_frame + 3, 150.0 * intensity),
        (contact_frame + 10, 0.0),
    ]:
        ldata.energy = energy
        ldata.keyframe_insert(data_path="energy", frame=f)
    created.append(lobj)

    return created


def build_clash_sparks_vfx(
    scene: bpy.types.Scene,
    col: bpy.types.Collection,
    name: str,
    contact_anchor: bpy.types.Object,
    start_f: int,
    end_f: int,
    *,
    seed: int = 42,
) -> list[bpy.types.Object]:
    """Create directional elongated anime spark streaks flying from exact clash point."""
    orig = scene.frame_current
    scene.frame_set(start_f)
    bpy.context.view_layer.update()
    origin = contact_anchor.matrix_world.translation.copy()
    scene.frame_set(orig)

    rng = random.Random(seed)
    mat_gold = bpy.data.materials.new(f"{name}_GoldMat")
    mat_gold.use_nodes = True
    nt = mat_gold.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (1.0, 0.80, 0.34, 1.0)
    emit.inputs["Strength"].default_value = 6.5
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    mat_cyan = bpy.data.materials.new(f"{name}_CyanMat")
    mat_cyan.use_nodes = True
    nt2 = mat_cyan.node_tree
    nt2.nodes.clear()
    out2 = nt2.nodes.new("ShaderNodeOutputMaterial")
    emit2 = nt2.nodes.new("ShaderNodeEmission")
    emit2.inputs["Color"].default_value = (0.45, 0.96, 1.0, 1.0)
    emit2.inputs["Strength"].default_value = 6.0
    nt2.links.new(emit2.outputs["Emission"], out2.inputs["Surface"])

    sparks: list[bpy.types.Object] = []
    n_sparks = 18
    for idx in range(n_sparks):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= 0.010
            v.co.y *= 0.010
            v.co.z *= 0.16
        mesh = bpy.data.meshes.new(f"{name}_SparkMesh_{idx}")
        bm.to_mesh(mesh)
        bm.free()

        sp = bpy.data.objects.new(f"{name}_Spark_{idx}", mesh)
        sp.data.materials.append(mat_gold if idx % 2 == 0 else mat_cyan)
        _link(sp, col)

        ang = rng.uniform(0, math.pi * 2.0)
        speed = rng.uniform(2.8, 6.8)
        vz0 = rng.uniform(-1.2, 4.0)
        vx = math.cos(ang) * speed
        vy = math.sin(ang) * speed * 0.40 - 0.6
        dur = rng.randint(10, max(12, end_f - start_f))

        sp.hide_render = True
        sp.keyframe_insert(data_path="hide_render", frame=max(0, start_f - 1))
        for step in range(dur + 1):
            f = start_f + step
            if f >= end_f:
                break
            dt = step / 24.0
            px = origin.x + vx * dt
            py = origin.y + vy * dt
            pz = max(0.02, origin.z + vz0 * dt - 4.8 * dt * dt)
            sp.location = (px, py, pz)
            vel = Vector((vx, vy, vz0 - 9.6 * dt))
            if vel.length > 1e-4:
                sp.rotation_euler = vel.to_track_quat("Z", "Y").to_euler()
            sp.hide_render = False
            sp.keyframe_insert(data_path="location", frame=f)
            sp.keyframe_insert(data_path="rotation_euler", frame=f)
            sp.keyframe_insert(data_path="hide_render", frame=f)
        sp.hide_render = True
        sp.keyframe_insert(data_path="hide_render", frame=min(end_f, start_f + dur + 1))
        sparks.append(sp)

    return sparks


def build_wind_debris_vfx(
    scene: bpy.types.Scene,
    col: bpy.types.Collection,
    name: str,
    origin: Vector,
    start_f: int,
    end_f: int,
    *,
    seed: int = 99,
) -> list[bpy.types.Object]:
    """Create sleek wind-swept bamboo leaves drifting across the courtyard."""
    rng = random.Random(seed)
    mat_leaf = bpy.data.materials.new(f"{name}_LeafMat")
    mat_leaf.use_nodes = True
    nt = mat_leaf.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (0.12, 0.32, 0.34, 1.0)
    emit.inputs["Strength"].default_value = 0.65
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    debris: list[bpy.types.Object] = []
    for idx in range(12):
        bm = bmesh.new()
        v0 = bm.verts.new((-0.055, 0.0, 0.0))
        v1 = bm.verts.new((-0.01, 0.011, 0.004))
        v2 = bm.verts.new((0.055, 0.0, 0.0))
        v3 = bm.verts.new((-0.01, -0.011, 0.004))
        bm.faces.new((v0, v1, v2, v3))
        mesh = bpy.data.meshes.new(f"{name}_LeafMesh_{idx}")
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(f"{name}_Debris_{idx}", mesh)
        obj.data.materials.append(mat_leaf)
        _link(obj, col)

        p0 = origin + Vector((rng.uniform(-1.8, 1.8), rng.uniform(-0.8, 1.2), rng.uniform(0.15, 1.65)))
        vx = rng.uniform(1.4, 3.0)
        vy = rng.uniform(-0.5, 0.5)
        vz = rng.uniform(-0.4, 0.35)
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=max(0, start_f - 1))
        for f in range(start_f, end_f):
            dt = (f - start_f) / 24.0
            obj.location = (
                p0.x + vx * dt + 0.14 * math.sin(dt * 8.0 + idx),
                p0.y + vy * dt,
                max(0.04, p0.z + vz * dt + 0.10 * math.cos(dt * 6.0 + idx)),
            )
            obj.rotation_euler = (dt * 4.5 + idx, dt * 6.0, dt * 3.0)
            obj.hide_render = False
            obj.keyframe_insert(data_path="location", frame=f)
            obj.keyframe_insert(data_path="rotation_euler", frame=f)
            obj.keyframe_insert(data_path="hide_render", frame=f)
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=end_f)
        debris.append(obj)

    return debris
