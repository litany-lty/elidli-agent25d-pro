"""Blender 5.3 Eevee NPR shader builders, outlines, and CompositorNodeTree setup."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import bpy


def _rgba(rgb: Sequence[float], alpha: float = 1.0) -> tuple[float, float, float, float]:
    return (float(rgb[0]), float(rgb[1]), float(rgb[2]), float(alpha))


def create_cel_material(
    name: str,
    *,
    lit_color: Sequence[float] = (0.75, 0.80, 0.88),
    mid_color: Sequence[float] | None = None,
    shadow_color: Sequence[float] = (0.12, 0.17, 0.28),
    rim_color: Sequence[float] = (0.68, 0.86, 1.0),
    rim_strength: float = 0.42,
    rim_power: float = 0.68,
    image_path: str | Path | None = None,
    emission_strength: float = 0.0,
    emission_color: Sequence[float] | None = None,
    shadow_cutoff: float = 0.36,
    lit_cutoff: float = 0.56,
    hair_specular: bool = False,
    clay_override: bool = False,
    texture_variation: float = 0.0,
) -> bpy.types.Material:
    """Create a 3-band anime cel-shaded Eevee material using ShaderToRGB + Fresnel rim."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)

    if clay_override:
        lit_color = (0.78, 0.80, 0.84)
        mid_color = (0.52, 0.55, 0.62)
        shadow_color = (0.20, 0.23, 0.30)
        image_path = None
        emission_strength = 0.0

    if mid_color is None:
        mid_color = (
            lit_color[0] * 0.64 + shadow_color[0] * 0.36,
            lit_color[1] * 0.64 + shadow_color[1] * 0.36,
            lit_color[2] * 0.64 + shadow_color[2] * 0.36,
        )

    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.location = (-500, 150)
    diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    diffuse.inputs["Roughness"].default_value = 0.85

    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    s2rgb.location = (-280, 150)
    nt.links.new(diffuse.outputs["BSDF"], s2rgb.inputs["Shader"])

    # Convert shaded illumination luminance into crisp 3-band anime ramp
    rgb2bw = nt.nodes.new("ShaderNodeRGBToBW")
    rgb2bw.location = (-80, 150)
    nt.links.new(s2rgb.outputs["Color"], rgb2bw.inputs["Color"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (100, 150)
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    # Five short transitions preserve stable bands instead of one broad gradient.
    transition = 0.025
    # Stop 0: shadow
    cr.elements[0].position = max(0.0, shadow_cutoff - transition)
    cr.elements[0].color = _rgba(shadow_color)
    cr.elements[1].position = min(1.0, lit_cutoff + transition)
    cr.elements[1].color = _rgba(lit_color)
    cr.elements.new(shadow_cutoff + transition).color = _rgba(mid_color)
    cr.elements.new(lit_cutoff - transition).color = _rgba(mid_color)
    nt.links.new(rgb2bw.outputs["Val"], ramp.inputs["Fac"])

    current_color_socket = ramp.outputs["Color"]

    # Optional textured base modulation (for anime face, haori motifs, stones)
    if image_path is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.location = (-260, -180)
        tex.image = bpy.data.images.load(str(image_path), check_existing=True)
        tex.extension = "EXTEND"

        # Separate lighting luminance factor so cel shadow stays cool-tinted rather than muddy
        light_ramp = nt.nodes.new("ShaderNodeValToRGB")
        light_ramp.location = (100, -120)
        lcr = light_ramp.color_ramp
        lcr.elements[0].position = max(0.0, shadow_cutoff - transition)
        lcr.elements[0].color = (0.49, 0.53, 0.69, 1.0)
        lcr.elements[1].position = min(1.0, lit_cutoff + transition)
        lcr.elements[1].color = (1.0, 0.97, 0.93, 1.0)
        lcr.elements.new(shadow_cutoff + transition).color = (0.78, 0.79, 0.88, 1.0)
        lcr.elements.new(lit_cutoff - transition).color = (0.78, 0.79, 0.88, 1.0)
        nt.links.new(rgb2bw.outputs["Val"], light_ramp.inputs["Fac"])

        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.location = (340, -60)
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mul.inputs["A"])
        nt.links.new(light_ramp.outputs["Color"], mul.inputs["B"])
        current_color_socket = mul.outputs["Result"]

    # Reusable object-space mineral/wood variation; only opt-in environment materials.
    if texture_variation > 0.0 and not clay_override:
        tc=nt.nodes.new("ShaderNodeTexCoord")
        noise=nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value=9.5
        noise.inputs["Detail"].default_value=4.0
        noise.inputs["Roughness"].default_value=0.72
        nt.links.new(tc.outputs["Generated"],noise.inputs["Vector"])
        detail=nt.nodes.new("ShaderNodeValToRGB")
        detail.color_ramp.elements[0].position=0.20
        detail.color_ramp.elements[0].color=(0.55,0.53,0.49,1.0)
        detail.color_ramp.elements[1].position=0.80
        detail.color_ramp.elements[1].color=(1.0,0.98,0.93,1.0)
        nt.links.new(noise.outputs["Fac"],detail.inputs["Fac"])
        mult=nt.nodes.new("ShaderNodeMixRGB")
        mult.blend_type="MULTIPLY"
        mult.inputs[0].default_value=min(1.0,texture_variation)
        nt.links.new(current_color_socket,mult.inputs[1])
        nt.links.new(detail.outputs["Color"],mult.inputs[2])
        current_color_socket=mult.outputs[0]

    # Optional anime hair specular ribbon (subtle cel glint, no noisy tube stripes)
    if hair_specular and not clay_override:
        lw_h = nt.nodes.new("ShaderNodeLayerWeight")
        lw_h.location = (100, -340)
        lw_h.inputs["Blend"].default_value = 0.22
        h_ramp = nt.nodes.new("ShaderNodeValToRGB")
        h_ramp.location = (280, -340)
        hcr = h_ramp.color_ramp
        hcr.elements[0].position = 0.42
        hcr.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        hcr.elements[1].position = 0.50
        hcr.elements[1].color = (0.28, 0.28, 0.28, 1.0)
        el_end = hcr.elements.new(0.58)
        el_end.color = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(lw_h.outputs["Facing"], h_ramp.inputs["Fac"])

        h_mix = nt.nodes.new("ShaderNodeMix")
        h_mix.data_type = "RGBA"
        h_mix.blend_type = "SCREEN"
        h_mix.location = (480, -60)
        nt.links.new(h_ramp.outputs["Color"], h_mix.inputs["Factor"])
        nt.links.new(current_color_socket, h_mix.inputs["A"])
        h_mix.inputs["B"].default_value = (0.28, 0.46, 0.62, 1.0)
        current_color_socket = h_mix.outputs["Result"]

    # Moonlight Fresnel rim highlight
    if rim_strength > 0.0:
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (260, 360)
        lw.inputs["Blend"].default_value = 0.35

        rim_ramp = nt.nodes.new("ShaderNodeValToRGB")
        rim_ramp.location = (440, 360)
        rcr = rim_ramp.color_ramp
        rcr.elements[0].position = max(0.05, rim_power - 0.05)
        rcr.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        rcr.elements[1].position = min(0.98, rim_power + 0.06)
        # Keep edge lighting subordinate to ink contours; weapons retain stronger accents.
        rim_gain = rim_strength * (0.65 if rim_strength >= 0.65 else 0.38)
        rcr.elements[1].color = (rim_gain, rim_gain, rim_gain, 1.0)
        nt.links.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])

        rim_mix = nt.nodes.new("ShaderNodeMix")
        rim_mix.data_type = "RGBA"
        rim_mix.blend_type = "ADD"
        rim_mix.location = (640, 100)
        nt.links.new(rim_ramp.outputs["Color"], rim_mix.inputs["Factor"])
        nt.links.new(current_color_socket, rim_mix.inputs["A"])
        rim_mix.inputs["B"].default_value = _rgba(rim_color)
        current_color_socket = rim_mix.outputs["Result"]

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (760, 40)
    nt.links.new(current_color_socket, emit.inputs["Color"])
    emit.inputs["Strength"].default_value = 1.0

    if emission_strength > 0.0 and not clay_override:
        glow_emit = nt.nodes.new("ShaderNodeEmission")
        glow_emit.location = (760, -140)
        glow_emit.inputs["Color"].default_value = _rgba(emission_color or lit_color)
        glow_emit.inputs["Strength"].default_value = emission_strength
        add_sh = nt.nodes.new("ShaderNodeAddShader")
        add_sh.location = (840, -20)
        nt.links.new(emit.outputs["Emission"], add_sh.inputs[0])
        nt.links.new(glow_emit.outputs["Emission"], add_sh.inputs[1])
        nt.links.new(add_sh.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    return mat


def create_outline_material(name: str = "Agent25D_InkOutline", color: Sequence[float] = (0.03, 0.04, 0.06)) -> bpy.types.Material:
    """Backface-culled dark sumi-ink material for inverted-hull Solidify outlines."""
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = _rgba(color)
    emit.inputs["Strength"].default_value = 1.0
    nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_outline_modifier(
    obj: bpy.types.Object,
    outline_mat: bpy.types.Material,
    *,
    thickness: float = 0.0045,
    vertex_group: str = "outline_weight",
) -> bpy.types.Modifier:
    """Attach inverted-hull Solidify modifier with optional per-vertex thickness weighting."""
    if len(obj.data.materials) == 0:
        raise ValueError(f"Object {obj.name} needs a base material before adding outline material")
    if outline_mat.name not in [m.name for m in obj.data.materials if m]:
        obj.data.materials.append(outline_mat)
    mat_idx = len(obj.data.materials) - 1

    mod = obj.modifiers.new(name="InkOutline", type="SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = mat_idx
    mod.material_offset_rim = mat_idx
    mod.use_rim = False
    if vertex_group in obj.vertex_groups:
        mod.vertex_group = vertex_group
        mod.thickness_vertex_group = 0.40
    return mod


def create_alpha_card_material(
    name: str,
    image_path: str | Path,
    *,
    lit_tint: Sequence[float] = (0.85, 0.95, 1.0),
    shadow_tint: Sequence[float] = (0.20, 0.28, 0.42),
    blended: bool = False,
    opacity_scale: float = 1.0,
) -> bpy.types.Material:
    """Create a cel-lit alpha-cutout or soft-blended card material (leaves, mist)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.surface_render_method = "BLENDED" if blended else "DITHERED"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-350, 0)
    tex.image = bpy.data.images.load(str(image_path), check_existing=True)
    tex.extension = "CLIP"

    # Subtle moonlight tint
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.location = (-60, 120)
    tint.inputs["Factor"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], tint.inputs["A"])
    tint.inputs["B"].default_value = _rgba(lit_tint)

    emit = nt.nodes.new("ShaderNodeEmission")
    emit.location = (180, 120)
    nt.links.new(tint.outputs["Result"], emit.inputs["Color"])
    emit.inputs["Strength"].default_value = 0.85 if blended else 0.72

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (180, -80)

    alpha_mul = nt.nodes.new("ShaderNodeMath")
    alpha_mul.operation = "MULTIPLY"
    alpha_mul.location = (-60, -140)
    nt.links.new(tex.outputs["Alpha"], alpha_mul.inputs[0])
    alpha_mul.inputs[1].default_value = opacity_scale

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.location = (400, 0)
    nt.links.new(alpha_mul.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(emit.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat


def build_shot_compositor(
    scene: bpy.types.Scene,
    *,
    glare_strength: float = 0.48,
    glare_threshold: float = 1.15,
    lift_rgb: Sequence[float] = (0.98, 0.99, 1.02),
    gain_rgb: Sequence[float] = (1.02, 1.03, 1.05),
) -> bpy.types.NodeTree:
    """Build Blender 5.3 CompositorNodeTree with Fog Glow glare and anime color grading."""
    nt = bpy.data.node_groups.new("Agent25D_ShotComp", "CompositorNodeTree")
    scene.use_nodes = True
    scene.compositing_node_group = nt
    nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    rl = nt.nodes.new("CompositorNodeRLayers")
    rl.location = (-400, 0)

    glare = nt.nodes.new("CompositorNodeGlare")
    glare.location = (-100, 0)
    glare.inputs["Type"].default_value = "Fog Glow"
    glare.inputs["Threshold"].default_value = glare_threshold
    glare.inputs["Strength"].default_value = glare_strength
    glare.inputs["Size"].default_value = 7

    cb = nt.nodes.new("CompositorNodeColorBalance")
    cb.location = (180, 0)
    for inp in cb.inputs:
        if inp.name == "Type":
            inp.default_value = "Lift/Gamma/Gain"
        elif inp.name == "Lift" and inp.type == "RGBA":
            inp.default_value = _rgba(lift_rgb)
        elif inp.name == "Gain" and inp.type == "RGBA":
            inp.default_value = _rgba(gain_rgb)

    out = nt.nodes.new("NodeGroupOutput")
    out.location = (460, 0)

    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], cb.inputs["Image"])
    nt.links.new(cb.outputs["Image"], out.inputs["Image"])
    return nt


def configure_eevee_anime_scene(
    scene: bpy.types.Scene,
    *,
    width: int = 1920,
    height: int = 1080,
    samples: int = 32,
    fps: int = 24,
) -> None:
    """Apply deterministic AgX + Eevee anime rendering settings."""
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.eevee.taa_render_samples = samples
    scene.eevee.use_shadows = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.15
