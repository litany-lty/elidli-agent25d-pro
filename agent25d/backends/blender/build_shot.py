"""Compile a v2 shot JSON into an editable standalone .blend + 3D anchor telemetry.json.

Run inside Blender:
  blender -b templates/blender/shot_base.blend --python-exit-code 2 -P build_shot.py -- \
    --shot projects/benchmark/s04_strike.json --assets-root assets --out-dir build/benchmark/s04_strike [--clay]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.assets.build_vfx import (
    build_clash_sparks_vfx,
    build_impact_flash_vfx,
    build_ink_arc_vfx,
    build_wind_debris_vfx,
)
from agent25d.backends.blender.npr_shaders import build_shot_compositor, configure_eevee_anime_scene, create_cel_material
from agent25d.backends.blender.textures import get_texture_paths


def _append_collection(blend_path: Path, col_name: str, target_col: bpy.types.Collection) -> list[bpy.types.Object]:
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        if col_name in data_from.collections:
            data_to.collections = [col_name]
    out: list[bpy.types.Object] = []
    for col in data_to.collections:
        if col is not None:
            target_col.children.link(col)
            out.extend(list(col.all_objects))
    return out


def _append_action(lib_blend: Path, action_name: str) -> bpy.types.Action:
    with bpy.data.libraries.load(str(lib_blend), link=False) as (data_from, data_to):
        if action_name in data_from.actions:
            data_to.actions = [action_name]
    act = next((a for a in data_to.actions if a is not None), None)
    if act is None:
        raise RuntimeError(f"Action '{action_name}' not found in {lib_blend}")
    return act


def _assign_action_and_cadence(
    rig: bpy.types.Object,
    action: bpy.types.Action,
    cadence_spec: dict[str, Any] | None,
    total_frames: int,
) -> None:
    """Assign slotted action to rig and apply Blender 5.3 STEPPED modifiers for on-twos/on-threes beats."""
    if rig.animation_data is None:
        rig.animation_data_create()
    # Duplicate action so each actor has isolated editable f-curves
    local_act = action.copy()
    local_act.name = f"{rig.name}_{action.name}"
    rig.animation_data.action = local_act
    if not rig.animation_data.action_slot and local_act.slots:
        rig.animation_data.action_slot = local_act.slots[0]

    if not cadence_spec:
        return
    slot = rig.animation_data.action_slot
    if not slot or not local_act.layers:
        return
    cb = local_act.layers[0].strips[0].channelbag(slot)
    default_step = int(cadence_spec.get("default_step", 1))
    ranges = cadence_spec.get("ranges", [])

    # Build step segments covering [0, total_frames)
    segments: list[tuple[int, int, int]] = []
    if ranges:
        for r in ranges:
            segments.append((int(r["start"]), int(r["end_exclusive"]), int(r["step"])))
    elif default_step > 1:
        segments.append((0, total_frames, default_step))

    for fc in cb.fcurves:
        for s_start, s_end, step in segments:
            if step <= 1:
                continue
            mod = fc.modifiers.new(type="STEPPED")
            mod.frame_step = float(step)
            mod.frame_offset = float(s_start % step)
            mod.use_restricted_range = True
            mod.frame_start = float(s_start)
            mod.frame_end = float(s_end - 1)


def _apply_expression(actor_objs: list[bpy.types.Object], expression: str, textures: dict[str, Path]) -> None:
    head_obj = next((o for o in actor_objs if o.name.endswith("_Head")), None)
    if head_obj is None:
        return
    if head_obj.data.shape_keys:
        for kb in head_obj.data.shape_keys.key_blocks:
            kb.value = 1.0 if kb.name == expression else 0.0
    if expression == "Fierce" and "swordsman" in head_obj.name.lower():
        for mat in head_obj.data.materials:
            if mat and mat.use_nodes:
                for n in mat.node_tree.nodes:
                    if n.bl_idname == "ShaderNodeTexImage" and n.image and "swordsman_face" in n.image.name:
                        n.image = bpy.data.images.load(str(textures["swordsman_face_fierce"]), check_existing=True)


def _apply_clay_override(actor_objs: list[bpy.types.Object]) -> None:
    clay_mat = create_cel_material("Agent25D_ClayOverride", clay_override=True)
    for obj in actor_objs:
        if obj.type != "MESH":
            continue
        for idx in range(len(obj.data.materials)):
            mat = obj.data.materials[idx]
            if mat and "InkOutline" in mat.name:
                continue
            obj.data.materials[idx] = clay_mat


def _build_camera_rig(
    scene: bpy.types.Scene,
    cam_col: bpy.types.Collection,
    template_id: str,
    actors_by_id: dict[str, dict[str, Any]],
    total_frames: int,
    *,
    focal_length: float | None = None,
    target_actor: str | None = None,
    contact_frame: int | None = None,
    shake_on_contact: bool = False,
) -> bpy.types.Object:
    """Create camera & look-at target animated smoothly on-ones per registered camera template."""
    tmpl = template_id.split("@")[0]
    cam_data = bpy.data.cameras.new(f"Cam_{tmpl}")
    cam_data.clip_end = 150.0
    cam_obj = bpy.data.objects.new(f"Cam_{tmpl}", cam_data)
    cam_col.objects.link(cam_obj)

    tgt_obj = bpy.data.objects.new(f"CamTarget_{tmpl}", None)
    tgt_obj.empty_display_type = "PLAIN_AXES"
    cam_col.objects.link(tgt_obj)

    trk = cam_obj.constraints.new(type="TRACK_TO")
    trk.target = tgt_obj
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"

    # Resolve key actor anchors
    sw = actors_by_id.get("swordsman") or next(iter(actors_by_id.values()))
    op = actors_by_id.get("opponent")
    t_actor = actors_by_id.get(target_actor) if target_actor else sw

    lens_default = 38.0
    end_f = max(1, total_frames - 1)

    if tmpl == "establishing_parallax":
        lens_default = 34.0
        cam_keys = [(0, (-0.75, -5.8, 1.35)), (end_f, (0.75, -5.2, 1.38))]
        tgt_keys = [(0, (0.0, 3.2, 1.30)), (end_f, (0.0, 3.2, 1.35))]
    elif tmpl == "closeup_eyes":
        lens_default = 62.0
        base = t_actor["rig"].location.copy()
        eye_z = 1.56
        # Position camera directly along actor's facing vector (-Y rotated by rot_z)
        ang = t_actor["rig"].rotation_euler.z
        fwd = Vector((math.sin(ang), -math.cos(ang), 0.0))
        right = Vector((math.cos(ang), math.sin(ang), 0.0))
        p0 = base + fwd * 1.15 - right * 0.14 + Vector((0, 0, eye_z))
        p1 = base + fwd * 0.88 - right * 0.08 + Vector((0, 0, eye_z + 0.02))
        t0 = base + Vector((0, 0, eye_z - 0.02))
        cam_keys = [(0, tuple(p0)), (end_f, tuple(p1))]
        tgt_keys = [(0, tuple(t0)), (end_f, tuple(t0))]
    elif tmpl == "tracking_lateral":
        lens_default = 40.0
        base = sw["rig"].location.copy()
        cam_keys = [(0, (base.x - 0.8, base.y - 3.6, 1.05)), (end_f, (base.x + 2.1, base.y - 3.2, 1.02))]
        tgt_keys = [(0, (base.x - 0.2, base.y + 0.1, 1.05)), (end_f, (base.x + 2.3, base.y + 0.1, 1.02))]
    elif tmpl == "tracking_low_angle":
        lens_default = 32.0
        cf = contact_frame if contact_frame is not None else total_frames // 2
        # Frame cleanly around the actual midpoint of both fighters at contact!
        scene.frame_set(cf)
        bpy.context.view_layer.update()
        sw_pos = sw["anchors"]["weapon_mid"].matrix_world.translation if "weapon_mid" in sw["anchors"] else sw["rig"].location
        op_pos = op["anchors"]["weapon_mid"].matrix_world.translation if (op and "weapon_mid" in op["anchors"]) else sw_pos
        mid = (sw_pos + op_pos) * 0.5
        mid_x = mid.x
        mid_y = mid.y
        cam_keys = [
            (0, (mid_x - 1.35, mid_y - 4.4, 0.95)),
            (max(1, cf - 6), (mid_x - 0.35, mid_y - 3.9, 0.78)),
            (cf, (mid_x + 0.05, mid_y - 3.55, 0.72)),
            (min(end_f, cf + 8), (mid_x + 0.25, mid_y - 3.75, 0.84)),
            (end_f, (mid_x + 0.45, mid_y - 4.1, 0.96)),
        ]
        tgt_keys = [
            (0, (mid_x - 0.35, mid_y + 0.2, 1.05)),
            (cf, (mid_x, mid_y + 0.2, 1.12)),
            (end_f, (mid_x + 0.15, mid_y + 0.2, 1.08)),
        ]
    elif tmpl == "crane_aftermath":
        lens_default = 36.0
        cam_keys = [(0, (0.0, -3.4, 0.95)), (end_f, (0.0, -5.2, 2.05))]
        tgt_keys = [(0, (0.0, 2.2, 1.15)), (end_f, (0.0, 4.0, 2.15))]
    elif tmpl == "duel_over_shoulder":
        lens_default = 44.0
        cam_keys = [(0, (-2.3, 0.6, 1.52)), (end_f, (-2.0, 0.9, 1.48))]
        tgt_keys = [(0, (1.2, 2.4, 1.25)), (end_f, (1.1, 2.4, 1.28))]
    elif tmpl == "orbit_tension":
        lens_default = 38.0
        cam_keys = [
            (0, (-2.8, -2.6, 1.25)),
            (total_frames // 2, (0.0, -3.6, 1.15)),
            (end_f, (2.8, -2.5, 1.25)),
        ]
        tgt_keys = [(0, (0.0, 2.2, 1.08)), (end_f, (0.0, 2.2, 1.08))]
    else:
        raise ValueError(f"Unsupported camera template: {template_id}")

    cam_data.lens = float(focal_length if focal_length is not None else lens_default)

    for f, loc in cam_keys:
        cam_obj.location = loc
        cam_obj.keyframe_insert(data_path="location", frame=f)
    for f, loc in tgt_keys:
        tgt_obj.location = loc
        tgt_obj.keyframe_insert(data_path="location", frame=f)

    # Action-camera performance: speed-aware focal pull into the weapon clash.
    # No actor retiming, contact-point changes or JSON schema changes.
    if tmpl == "tracking_low_angle":
        zoom = [
            (0, 32.0), (12, 32.0), (18, 35.0),
            (24, 39.0), (26, 40.0), (28, 40.0),
            (34, 34.0), (44, 32.0), (end_f, 32.0),
        ]
        for f, lens in zoom:
            cam_data.lens = lens
            cam_data.keyframe_insert(data_path="lens", frame=f)

    # Damped micro-shake right on contact_frame (while characters hold!)
    if shake_on_contact and contact_frame is not None:
        base_loc = None
        scene.frame_set(contact_frame)
        bpy.context.view_layer.update()
        base_loc = cam_obj.location.copy()
        for df, dx, dz in [(0, 0.04, -0.04), (1, -0.05, 0.04), (2, 0.03, -0.02), (3, -0.02, 0.01), (5, 0.0, 0.0)]:
            f = contact_frame + df
            if f <= end_f:
                cam_obj.location = base_loc + Vector((dx, 0.0, dz))
                cam_obj.keyframe_insert(data_path="location", frame=f)

    scene.camera = cam_obj
    return cam_obj


def _calibrate_weapon_contact(
    scene: bpy.types.Scene,
    actors_by_id: dict[str, dict[str, Any]],
    contact_frame: int,
    actor_a_id: str,
    actor_b_id: str,
    hold_end_exclusive: int | None = None,
) -> dict[str, Any]:
    """Align actor_b's blade mid-point to actor_a's at contact_frame while keeping feet on Z=0."""
    a = actors_by_id.get(actor_a_id)
    b = actors_by_id.get(actor_b_id)
    if not a or not b:
        return {"calibrated": False}

    scene.frame_set(contact_frame)
    bpy.context.view_layer.update()
    a_mid = a["anchors"]["weapon_mid"].matrix_world.translation.copy()
    b_mid = b["anchors"]["weapon_mid"].matrix_world.translation.copy()
    pre_dist = (a_mid - b_mid).length

    # 1. Rotate opponent upper_arm_r toward a_mid height (vertical match with zero foot lift)
    b_rig = b["rig"]
    b_arm = b_rig.pose.bones.get("upper_arm_r")
    if b_arm is not None:
        shoulder_w = (b_rig.matrix_world @ b_arm.head).copy()
        v_cur = (b_mid - shoulder_w)
        # Desired vector matches a_mid.z while preserving horizontal reach direction
        v_tgt = Vector((b_mid.x - shoulder_w.x, b_mid.y - shoulder_w.y, a_mid.z - shoulder_w.z))
        if v_cur.length > 1e-4 and v_tgt.length > 1e-4:
            q_world = v_cur.normalized().rotation_difference(v_tgt.normalized()).to_matrix()
            m_bone_w = (b_rig.matrix_world @ b_arm.matrix).to_3x3()
            q_local = m_bone_w.inverted() @ q_world @ m_bone_w
            new_euler = (b_arm.rotation_euler.to_matrix() @ q_local).to_euler("XYZ")
            end_hold = hold_end_exclusive if hold_end_exclusive else (contact_frame + 1)
            for hf in range(contact_frame, end_hold):
                b_arm.rotation_euler = new_euler
                b_arm.keyframe_insert(data_path="rotation_euler", frame=hf)

    bpy.context.view_layer.update()
    b_mid2 = b["anchors"]["weapon_mid"].matrix_world.translation.copy()
    # 2. Shift opponent rig horizontally (XY only) so blade middles intersect cleanly!
    b_rig.location.x += (a_mid.x - b_mid2.x)
    b_rig.location.y += (a_mid.y - b_mid2.y)
    bpy.context.view_layer.update()

    new_a_mid = a["anchors"]["weapon_mid"].matrix_world.translation.copy()
    new_b_mid = b["anchors"]["weapon_mid"].matrix_world.translation.copy()
    return {
        "calibrated": True,
        "pre_distance_m": round(pre_dist, 4),
        "post_distance_m": round((new_a_mid - new_b_mid).length, 4),
        "contact_point": [round(v, 4) for v in ((new_a_mid + new_b_mid) * 0.5)],
    }


def _collect_telemetry(
    scene: bpy.types.Scene,
    cam_obj: bpy.types.Object,
    actors_by_id: dict[str, dict[str, Any]],
    total_frames: int,
) -> dict[str, Any]:
    """Record per-frame 3D anchor world coordinates and camera NDC visibility."""
    from bpy_extras.object_utils import world_to_camera_view

    frames_data: list[dict[str, Any]] = []
    for f in range(total_frames):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        frame_rec: dict[str, Any] = {"frame": f, "actors": {}}
        for aid, info in actors_by_id.items():
            anchors_out = {}
            for aname, emp in info["anchors"].items():
                pos = emp.matrix_world.translation
                ndc = world_to_camera_view(scene, cam_obj, pos)
                anchors_out[aname] = {
                    "world": [round(pos.x, 4), round(pos.y, 4), round(pos.z, 4)],
                    "ndc": [round(ndc.x, 4), round(ndc.y, 4), round(ndc.z, 4)],
                }
            frame_rec["actors"][aid] = anchors_out
        frames_data.append(frame_rec)
    return {"total_frames": total_frames, "frames": frames_data}


def build_shot_blend(
    shot_json_path: Path,
    assets_root: Path,
    out_dir: Path,
    *,
    clay: bool = False,
) -> dict[str, Any]:
    data = json.loads(shot_json_path.read_text(encoding="utf-8"))
    shot = data["shot"]
    fps = int(data["fps"])
    res_w, res_h = int(data["resolution"][0]), int(data["resolution"][1])
    total_frames = int(shot["frames"])
    shot_id = shot["id"]

    textures = get_texture_paths(assets_root)

    # Start from moon_forest environment blend (which sits in assets/environments/...)
    env_id = shot["environment"].split("@")[0]
    env_blend = assets_root / "environments" / f"{env_id}_v1" / f"{env_id}.blend"
    bpy.ops.wm.open_mainfile(filepath=str(env_blend))
    scene = bpy.context.scene
    scene.frame_start = 0
    scene.frame_end = total_frames - 1
    configure_eevee_anime_scene(scene, width=res_w, height=res_h, samples=32, fps=fps)
    build_shot_compositor(scene, glare_strength=0.45, glare_threshold=1.15)

    # Apply shot lighting mood overrides
    lighting = shot.get("lighting", {})
    moon_key = bpy.data.objects.get("Moonlight_Key")
    if moon_key and moon_key.data and "moon_energy" in lighting:
        moon_key.data.energy = float(lighting["moon_energy"])
    if "lantern_energy" in lighting:
        for obj in bpy.data.objects:
            if obj.type == "LIGHT" and "Lantern" in obj.name:
                obj.data.energy = float(lighting["lantern_energy"])
    if "mist_opacity" in lighting:
        mist_mat = bpy.data.materials.get("Ground_Mist")
        if mist_mat and mist_mat.use_nodes:
            for n in mist_mat.node_tree.nodes:
                if n.bl_idname == "ShaderNodeMath" and n.operation == "MULTIPLY":
                    n.inputs[1].default_value = float(lighting["mist_opacity"])
    fg_col = bpy.data.collections.get("FG_Branches")
    if fg_col:
        sweep = bool(lighting.get("fg_branches_sweep", False))
        for idx, obj in enumerate(fg_col.objects):
            obj.hide_render = not sweep
            if sweep:
                x0 = obj.location.x
                obj.location.x = x0 - 1.2
                obj.keyframe_insert(data_path="location", frame=0)
                obj.location.x = x0 + 1.4
                obj.keyframe_insert(data_path="location", frame=max(1, total_frames - 1))

    actors_col = bpy.data.collections.new("Actors")
    vfx_col = bpy.data.collections.new("VFX")
    cam_col = bpy.data.collections.new("Cameras")
    for c in (actors_col, vfx_col, cam_col):
        scene.collection.children.link(c)

    lib_blend = assets_root / "motions" / "actions_lib.blend"
    actors_by_id: dict[str, dict[str, Any]] = {}

    for actor_spec in shot["actors"]:
        aid = actor_spec["id"]
        asset_base = actor_spec["asset"].split("@")[0]
        char_blend = assets_root / "characters" / f"{asset_base}_v1" / f"{asset_base}.blend"
        appended = _append_collection(char_blend, f"Char_{asset_base}", actors_col)
        rig = next(o for o in appended if o.type == "ARMATURE")

        # Stage placement
        tr = actor_spec.get("transform", {})
        loc = tr.get("location", [0.0, 2.2, 0.0])
        rot_z = float(tr.get("rotation_z_deg", 0.0))
        scale_v = float(tr.get("scale", 1.0))
        rig.location = Vector(loc)
        rig.rotation_euler = (0.0, 0.0, math.radians(rot_z))
        rig.scale = (scale_v, scale_v, scale_v)

        # Weapon visibility
        if actor_spec.get("weapon_drawn", True) is False:
            for obj in appended:
                if "katana" in obj.name.lower() or "odachi" in obj.name.lower():
                    obj.hide_render = True

        # Expression
        if "expression" in actor_spec:
            _apply_expression(appended, actor_spec["expression"], textures)

        # Action + cadence
        action_name = actor_spec["action"].split("@")[0]
        act = _append_action(lib_blend, action_name)
        _assign_action_and_cadence(rig, act, actor_spec.get("cadence"), total_frames)

        if clay:
            _apply_clay_override(appended)

        anchors: dict[str, bpy.types.Object] = {}
        for aname in ("weapon_hilt", "weapon_mid", "weapon_tip", "foot_l_contact", "foot_r_contact", "head_eye_focus"):
            emp = next((o for o in appended if o.name.endswith(f"_{aname}")), None)
            if emp is not None:
                anchors[aname] = emp

        actors_by_id[aid] = {"rig": rig, "objects": appended, "anchors": anchors}

    # Check for weapon_contact event to calibrate blades & drive impact VFX/camera shake
    events = shot.get("events", [])
    contact_ev = next((ev for ev in events if ev["type"] in ("weapon_contact", "contact")), None)
    contact_frame = int(contact_ev["frame"]) if contact_ev else None
    calibration_info: dict[str, Any] = {}
    if contact_ev and contact_ev.get("actor") and contact_ev.get("target"):
        hold_ev = next((ev for ev in events if ev["type"] == "impact_hold"), None)
        hold_end = int(hold_ev["end_exclusive"]) if hold_ev and "end_exclusive" in hold_ev else (contact_frame + 3)
        calibration_info = _calibrate_weapon_contact(
            scene, actors_by_id, contact_frame, contact_ev["actor"], contact_ev["target"], hold_end_exclusive=hold_end
        )

    # Camera
    cam_spec = shot["camera"]
    cam_obj = _build_camera_rig(
        scene,
        cam_col,
        cam_spec["template"],
        actors_by_id,
        total_frames,
        focal_length=cam_spec.get("focal_length"),
        target_actor=cam_spec.get("target_actor"),
        contact_frame=contact_frame,
        shake_on_contact=bool(cam_spec.get("shake_on_contact", False)),
    )

    # VFX (skipped in clay motion mode so silhouettes & contacts remain crystal clear)
    if not clay:
        for v_idx, vfx_spec in enumerate(shot.get("vfx", [])):
            tmpl = vfx_spec["template"].split("@")[0]
            s_f = int(vfx_spec["start"])
            e_f = int(vfx_spec["end_exclusive"])
            anchor_ref = vfx_spec.get("anchor", "swordsman.weapon_tip")
            a_id, a_name = anchor_ref.split(".", 1) if "." in anchor_ref else ("swordsman", "weapon_tip")
            actor_info = actors_by_id.get(a_id) or next(iter(actors_by_id.values()))
            if tmpl == "ink_arc":
                hilt = actor_info["anchors"].get("weapon_hilt")
                tip = actor_info["anchors"].get("weapon_tip")
                if hilt and tip:
                    build_ink_arc_vfx(
                        scene, vfx_col, f"VFX_InkArc_{v_idx}", hilt, tip, s_f, e_f,
                        color_hex=vfx_spec.get("color", "#3CE8DF"),
                        intensity=float(vfx_spec.get("intensity", 1.0)),
                    )
            elif tmpl == "impact_flash":
                c_anchor = actor_info["anchors"].get(a_name) or actor_info["anchors"].get("weapon_mid")
                if c_anchor:
                    cf = contact_frame if contact_frame is not None else s_f
                    build_impact_flash_vfx(
                        scene, vfx_col, f"VFX_ImpactFlash_{v_idx}", c_anchor, cf, e_f,
                        intensity=float(vfx_spec.get("intensity", 1.0)),
                    )
            elif tmpl == "clash_sparks":
                c_anchor = actor_info["anchors"].get(a_name) or actor_info["anchors"].get("weapon_mid")
                if c_anchor:
                    build_clash_sparks_vfx(
                        scene, vfx_col, f"VFX_ClashSparks_{v_idx}", c_anchor, s_f, e_f,
                        seed=int(data.get("seed", 42)) + v_idx,
                    )
            elif tmpl == "wind_debris":
                c_anchor = actor_info["anchors"].get("foot_l_contact") or actor_info["rig"]
                scene.frame_set(s_f)
                bpy.context.view_layer.update()
                origin = c_anchor.matrix_world.translation.copy()
                build_wind_debris_vfx(
                    scene, vfx_col, f"VFX_WindDebris_{v_idx}", origin, s_f, e_f,
                    seed=int(data.get("seed", 99)) + v_idx,
                )

    out_dir.mkdir(parents=True, exist_ok=True)
    blend_out = out_dir / f"{shot_id}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))

    telemetry = _collect_telemetry(scene, cam_obj, actors_by_id, total_frames)
    telemetry["calibration"] = calibration_info
    tel_out = out_dir / "telemetry.json"
    tel_out.write_text(json.dumps(telemetry, indent=2) + "\n", encoding="utf-8")

    summary = {
        "shot_id": shot_id,
        "blend_path": str(blend_out),
        "telemetry_path": str(tel_out),
        "frames": total_frames,
        "clay": clay,
        "calibration": calibration_info,
    }
    print("AGENT25D_JSON:" + json.dumps(summary))
    return summary


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--shot", type=Path, required=True)
    parser.add_argument("--assets-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--clay", action="store_true")
    args = parser.parse_args(argv)

    build_shot_blend(args.shot, args.assets_root, args.out_dir, clay=args.clay)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
