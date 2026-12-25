"""Build reusable Blender 5.3 Action library for the unified Agent25D rig.

Uses exact armature-space vector aiming for arms and weapons (`aim_bone`) plus
automatic foot-grounding (`_ground_pelvis_to_lowest_foot`) so every stance and
strike has grounded feet (Z=0) and crisp forward blade silhouettes.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Euler, Vector

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _reset_pose(arm_obj: bpy.types.Object) -> None:
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)


def _aim_bone_armature(arm_obj: bpy.types.Object, bone_name: str, tgt_dir: tuple[float, float, float]) -> None:
    """Rotate `bone_name` so its tail-head direction aligns with `tgt_dir` in armature space."""
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is None:
        return
    bpy.context.view_layer.update()
    cur_dir = (pb.tail - pb.head).normalized()
    v_tgt = Vector(tgt_dir).normalized()
    q_arm = cur_dir.rotation_difference(v_tgt).to_matrix()
    m_pose = pb.matrix.to_3x3()
    q_local = m_pose.inverted() @ q_arm @ m_pose
    pb.rotation_euler = (pb.rotation_euler.to_matrix() @ q_local).to_euler("XYZ")
    bpy.context.view_layer.update()


def _ground_pelvis_to_lowest_foot(arm_obj: bpy.types.Object) -> None:
    """Shift pelvis bone so the lowest foot anchor sits strictly at world Z = 0.0."""
    bpy.context.view_layer.update()
    foot_anchors = [
        o for o in bpy.data.objects
        if o.parent == arm_obj and ("foot_l_contact" in o.name or "foot_r_contact" in o.name)
    ]
    if foot_anchors:
        min_z = min(o.matrix_world.translation.z for o in foot_anchors)
    else:
        foot_l = arm_obj.pose.bones.get("foot_l")
        foot_r = arm_obj.pose.bones.get("foot_r")
        if not foot_l or not foot_r:
            return
        z_l = (arm_obj.matrix_world @ foot_l.tail).z - 0.02
        z_r = (arm_obj.matrix_world @ foot_r.tail).z - 0.02
        min_z = min(z_l, z_r)

    pelvis_pb = arm_obj.pose.bones["pelvis"]
    pelvis_rot_inv = arm_obj.data.bones["pelvis"].matrix_local.to_3x3().inverted()
    pelvis_pb.location = pelvis_pb.location + (pelvis_rot_inv @ Vector((0.0, 0.0, -min_z)))
    bpy.context.view_layer.update()


def _key_all_bones(arm_obj: bpy.types.Object, frame: int, *, key_pelvis_loc: bool = True, interpolation: str = "BEZIER") -> None:
    for pb in arm_obj.pose.bones:
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
        if pb.name == "pelvis" and key_pelvis_loc:
            pb.keyframe_insert(data_path="location", frame=frame)

    act = arm_obj.animation_data.action
    slot = arm_obj.animation_data.action_slot
    cb = act.layers[0].strips[0].channelbag(slot)
    for fc in cb.fcurves:
        for kp in fc.keyframe_points:
            if int(round(kp.co.x)) == frame:
                kp.interpolation = interpolation


def _set_pose(
    arm_obj: bpy.types.Object,
    bone_rot_deg: dict[str, tuple[float, float, float]],
    pelvis_loc: tuple[float, float, float] = (0.0, 0.0, 0.0),
    aim_spec: dict[str, tuple[float, float, float]] | None = None,
    *,
    ground_foot: bool = True,
) -> None:
    _reset_pose(arm_obj)
    pelvis_rot_inv = arm_obj.data.bones["pelvis"].matrix_local.to_3x3().inverted()
    arm_obj.pose.bones["pelvis"].location = pelvis_rot_inv @ Vector(pelvis_loc)
    for bname, degs in bone_rot_deg.items():
        pb = arm_obj.pose.bones.get(bname)
        if pb is not None:
            pb.rotation_euler = Euler(tuple(math.radians(a) for a in degs), "XYZ")
    if aim_spec:
        # Aim in hierarchical parent-to-child order
        for key in ("upper_arm_l", "forearm_l", "upper_arm_r", "forearm_r", "blade"):
            if key not in aim_spec:
                continue
            if key == "blade":
                # Katana blade extends along -Y of weapon_grip
                vx, vy, vz = aim_spec[key]
                _aim_bone_armature(arm_obj, "weapon_grip", (-vx, -vy, -vz))
            else:
                _aim_bone_armature(arm_obj, key, aim_spec[key])
    if ground_foot:
        _ground_pelvis_to_lowest_foot(arm_obj)


def _author_action(arm_obj: bpy.types.Object, name: str, keyframes: list[tuple[int, dict[str, Any]]]) -> bpy.types.Action:
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    arm_obj.animation_data.action = None

    computed: list[tuple[int, str, Vector, dict[str, Euler]]] = []
    for frame, spec in keyframes:
        _set_pose(
            arm_obj,
            spec.get("bones", {}),
            spec.get("pelvis_loc", (0.0, 0.0, 0.0)),
            spec.get("aim"),
            ground_foot=spec.get("ground_foot", True),
        )
        p_loc = arm_obj.pose.bones["pelvis"].location.copy()
        rots = {pb.name: pb.rotation_euler.copy() for pb in arm_obj.pose.bones}
        computed.append((frame, spec.get("interp", "BEZIER"), p_loc, rots))

    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm_obj.animation_data.action = act
    for frame, interp, p_loc, rots in computed:
        arm_obj.pose.bones["pelvis"].location = p_loc
        for bname, rot in rots.items():
            arm_obj.pose.bones[bname].rotation_euler = rot
        _key_all_bones(arm_obj, frame, interpolation=interp)
    return act


def build_all_actions(arm_obj: bpy.types.Object) -> dict[str, bpy.types.Action]:
    """Author all benchmark & Act-2 reusable actions on the unified rig."""
    actions: dict[str, bpy.types.Action] = {}

    # 1. idle_wind (30 frames)
    actions["idle_wind"] = _author_action(
        arm_obj,
        "idle_wind",
        [
            (0, {
                "bones": {
                    "pelvis": (4, 0, -14), "spine": (6, 0, 8), "chest": (6, 0, 8), "head": (-8, 0, 0),
                    "thigh_l": (-18, -4, 6), "shin_l": (26, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (16, 4, -8), "shin_r": (16, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (14, 0, 0), "cloak_l": (8, 6, 4), "cloak_r": (8, -6, -4), "hair_tail": (14, 6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.65, -0.55), "forearm_r": (0.20, -0.88, -0.15), "blade": (0.15, -0.88, 0.32),
                    "upper_arm_l": (0.35, -0.45, -0.65), "forearm_l": (-0.20, -0.85, 0.10),
                },
            }),
            (15, {
                "bones": {
                    "pelvis": (4, 0, -14), "spine": (8, 0, 8), "chest": (8, 0, 8), "head": (-10, 0, 0),
                    "thigh_l": (-20, -4, 6), "shin_l": (28, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (18, 4, -8), "shin_r": (16, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (26, 4, 2), "cloak_l": (16, 10, 6), "cloak_r": (16, -10, -6), "hair_tail": (24, -8, 4),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.68, -0.52), "forearm_r": (0.22, -0.88, -0.12), "blade": (0.14, -0.86, 0.36),
                    "upper_arm_l": (0.35, -0.48, -0.62), "forearm_l": (-0.18, -0.85, 0.12),
                },
            }),
            (29, {
                "bones": {
                    "pelvis": (4, 0, -14), "spine": (6, 0, 8), "chest": (6, 0, 8), "head": (-8, 0, 0),
                    "thigh_l": (-18, -4, 6), "shin_l": (26, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (16, 4, -8), "shin_r": (16, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (14, 0, 0), "cloak_l": (8, 6, 4), "cloak_r": (8, -6, -4), "hair_tail": (14, 6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.65, -0.55), "forearm_r": (0.20, -0.88, -0.15), "blade": (0.15, -0.88, 0.32),
                    "upper_arm_l": (0.35, -0.45, -0.65), "forearm_l": (-0.20, -0.85, 0.10),
                },
            }),
        ],
    )

    # 2. closeup_focus (30 frames) — S02 intense gaze & katana framed cleanly beside cheek (not blocking eye!)
    actions["closeup_focus"] = _author_action(
        arm_obj,
        "closeup_focus",
        [
            (0, {
                "bones": {
                    "spine": (4, 0, -4), "chest": (4, 0, 6), "head": (6, 0, 10),
                    "cloak_back": (12, 2, 0), "hair_tail": (10, 6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.35, -0.60, -0.45), "forearm_r": (-0.10, -0.75, 0.35), "blade": (-0.42, -0.45, 0.78),
                    "upper_arm_l": (0.35, -0.45, -0.60), "forearm_l": (-0.15, -0.80, 0.20),
                },
            }),
            (15, {
                "bones": {
                    "spine": (6, 0, -2), "chest": (6, 0, 8), "head": (3, -2, 3),
                    "cloak_back": (22, 6, 3), "hair_tail": (20, -8, 4),
                },
                "aim": {
                    "upper_arm_r": (-0.32, -0.68, -0.35), "forearm_r": (-0.08, -0.72, 0.42), "blade": (-0.48, -0.42, 0.76),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.82, 0.22),
                },
            }),
            (29, {
                "bones": {
                    "spine": (7, 0, 0), "chest": (6, 0, 8), "head": (2, 0, 0),
                    "cloak_back": (18, 3, 2), "hair_tail": (16, 5, 2),
                },
                "aim": {
                    "upper_arm_r": (-0.30, -0.72, -0.30), "forearm_r": (-0.06, -0.70, 0.46), "blade": (-0.50, -0.40, 0.76),
                    "upper_arm_l": (0.28, -0.58, -0.52), "forearm_l": (-0.15, -0.82, 0.24),
                },
            }),
        ],
    )

    # 3. sprint_dash (30 frames) — S03 high-speed lateral courtyard sprint (-Y forward)
    actions["sprint_dash"] = _author_action(
        arm_obj,
        "sprint_dash",
        [
            (0, {
                "pelvis_loc": (0.0, 0.90, 0.0),
                "bones": {
                    "pelvis": (14, 0, -10), "spine": (18, 0, 8), "chest": (14, 0, 8), "head": (-28, 0, 0),
                    "thigh_l": (-46, 0, 0), "shin_l": (28, 0, 0), "foot_l": (12, 0, 0),
                    "thigh_r": (38, 0, 0), "shin_r": (58, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (46, 0, 0), "cloak_l": (32, 12, 0), "cloak_r": (32, -12, 0), "hair_tail": (44, 4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, 0.55, -0.55), "forearm_r": (-0.15, 0.75, -0.25), "blade": (-0.20, 0.92, -0.15),
                    "upper_arm_l": (0.25, -0.75, -0.35), "forearm_l": (0.05, -0.85, 0.35),
                },
            }),
            (8, {
                "pelvis_loc": (0.0, 0.30, 0.0),
                "bones": {
                    "pelvis": (14, 0, 6), "spine": (18, 0, -6), "chest": (14, 0, -8), "head": (-28, 0, 0),
                    "thigh_l": (24, 0, 0), "shin_l": (48, 0, 0), "foot_l": (-14, 0, 0),
                    "thigh_r": (-34, 0, 0), "shin_r": (22, 0, 0), "foot_r": (10, 0, 0),
                    "cloak_back": (52, 4, 0), "cloak_l": (38, 16, 0), "cloak_r": (38, -14, 0), "hair_tail": (48, -6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, 0.60, -0.50), "forearm_r": (-0.15, 0.78, -0.20), "blade": (-0.18, 0.94, -0.10),
                    "upper_arm_l": (0.25, -0.70, -0.38), "forearm_l": (0.05, -0.85, 0.30),
                },
            }),
            (16, {
                "pelvis_loc": (0.0, -0.35, 0.0),
                "bones": {
                    "pelvis": (14, 0, -10), "spine": (18, 0, 8), "chest": (14, 0, 8), "head": (-28, 0, 0),
                    "thigh_l": (-44, 0, 0), "shin_l": (26, 0, 0), "foot_l": (12, 0, 0),
                    "thigh_r": (36, 0, 0), "shin_r": (56, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (50, -4, 0), "cloak_l": (34, 14, 0), "cloak_r": (34, -14, 0), "hair_tail": (46, 6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, 0.55, -0.55), "forearm_r": (-0.15, 0.75, -0.25), "blade": (-0.20, 0.92, -0.15),
                    "upper_arm_l": (0.25, -0.75, -0.35), "forearm_l": (0.05, -0.85, 0.35),
                },
            }),
            (24, {
                "pelvis_loc": (0.0, -0.95, 0.0),
                "bones": {
                    "pelvis": (14, 0, 6), "spine": (18, 0, -6), "chest": (14, 0, -8), "head": (-28, 0, 0),
                    "thigh_l": (26, 0, 0), "shin_l": (50, 0, 0), "foot_l": (-14, 0, 0),
                    "thigh_r": (-36, 0, 0), "shin_r": (24, 0, 0), "foot_r": (10, 0, 0),
                    "cloak_back": (54, 4, 0), "cloak_l": (38, 14, 0), "cloak_r": (38, -14, 0), "hair_tail": (48, -5, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, 0.50, -0.55), "forearm_r": (-0.15, 0.70, -0.25), "blade": (-0.22, 0.90, -0.18),
                    "upper_arm_l": (0.25, -0.75, -0.35), "forearm_l": (0.05, -0.85, 0.35),
                },
            }),
            (29, {
                "pelvis_loc": (0.0, -1.25, 0.0),
                "bones": {
                    "pelvis": (10, 0, -14), "spine": (12, 0, 10), "chest": (10, 0, 10), "head": (-18, 0, 0),
                    "thigh_l": (-34, 0, 0), "shin_l": (42, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (24, 0, 0), "shin_r": (34, 0, 0), "foot_r": (-18, 0, 0),
                    "cloak_back": (40, 0, 0), "cloak_l": (26, 12, 0), "cloak_r": (26, -12, 0), "hair_tail": (36, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.30, 0.25, -0.60), "forearm_r": (-0.10, -0.60, -0.30), "blade": (-0.30, -0.75, -0.35),
                    "upper_arm_l": (0.30, -0.65, -0.45), "forearm_l": (-0.10, -0.85, 0.25),
                },
            }),
        ],
    )

    # 4. guard_ready (30 frames) — Rival heavy defensive crouch-brace
    actions["guard_ready"] = _author_action(
        arm_obj,
        "guard_ready",
        [
            (0, {
                "bones": {
                    "pelvis": (6, 0, 18), "spine": (10, 0, -10), "chest": (8, 0, -10), "head": (-16, 0, 6),
                    "thigh_l": (-28, -8, 12), "shin_l": (40, 0, 0), "foot_l": (-12, 0, 0),
                    "thigh_r": (22, 8, -10), "shin_r": (24, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (14, 0, 0), "hair_tail": (10, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.15, -0.75, -0.35), "forearm_r": (0.45, -0.75, 0.35), "blade": (0.52, -0.45, 0.72),
                    "upper_arm_l": (0.20, -0.80, -0.25), "forearm_l": (-0.25, -0.85, 0.25),
                },
            }),
            (29, {
                "bones": {
                    "pelvis": (8, 0, 20), "spine": (14, 0, -12), "chest": (10, 0, -12), "head": (-18, 0, 8),
                    "thigh_l": (-32, -8, 12), "shin_l": (46, 0, 0), "foot_l": (-14, 0, 0),
                    "thigh_r": (24, 8, -10), "shin_r": (28, 0, 0), "foot_r": (-18, 0, 0),
                    "cloak_back": (22, 4, 0), "hair_tail": (16, -6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.10, -0.80, -0.30), "forearm_r": (0.45, -0.72, 0.40), "blade": (0.50, -0.45, 0.74),
                    "upper_arm_l": (0.20, -0.82, -0.20), "forearm_l": (-0.25, -0.85, 0.25),
                },
            }),
        ],
    )

    # 5. slash (60 frames) — S04 Heroic Forward Wind Slash [0..59], impact_hold [26..28]
    actions["slash"] = _author_action(
        arm_obj,
        "slash",
        [
            # Coiled anticipation draw [0..13]
            (0, {
                "pelvis_loc": (0.0, 0.12, 0.0),
                "bones": {
                    "pelvis": (8, 0, -24), "spine": (14, 0, -14), "chest": (10, 0, -14), "head": (-18, 0, 28),
                    "thigh_l": (-34, -8, 10), "shin_l": (48, 0, 0), "foot_l": (-14, 0, 0),
                    "thigh_r": (28, 8, -10), "shin_r": (28, 0, 0), "foot_r": (-18, 0, 0),
                    "cloak_back": (22, 6, 0), "cloak_l": (16, 12, 0), "cloak_r": (16, -12, 0), "hair_tail": (18, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.55, 0.45, -0.55), "forearm_r": (-0.30, 0.35, -0.30), "blade": (-0.55, 0.80, -0.15),
                    "upper_arm_l": (0.25, -0.78, -0.25), "forearm_l": (-0.15, -0.85, 0.25),
                },
            }),
            (13, {
                "pelvis_loc": (0.0, 0.22, 0.0),
                "bones": {
                    "pelvis": (12, 0, -34), "spine": (18, 0, -18), "chest": (14, 0, -18), "head": (-22, 0, 36),
                    "thigh_l": (-40, -10, 12), "shin_l": (56, 0, 0), "foot_l": (-16, 0, 0),
                    "thigh_r": (32, 10, -12), "shin_r": (32, 0, 0), "foot_r": (-20, 0, 0),
                    "cloak_back": (14, 12, 0), "cloak_l": (12, 16, 0), "cloak_r": (12, -16, 0), "hair_tail": (14, 16, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.60, 0.55, -0.45), "forearm_r": (-0.35, 0.45, -0.25), "blade": (-0.65, 0.72, -0.20),
                    "upper_arm_l": (0.20, -0.82, -0.20), "forearm_l": (-0.20, -0.85, 0.30),
                },
            }),
            # Explosive mid-swing [19] — blade whipping diagonally from low-right across center
            (19, {
                "pelvis_loc": (0.0, -0.35, 0.0),
                "bones": {
                    "pelvis": (14, 0, -4), "spine": (18, 0, 6), "chest": (16, 0, 8), "head": (-24, 0, -8),
                    "thigh_l": (-46, -6, 6), "shin_l": (52, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (36, 8, -8), "shin_r": (24, 0, 0), "foot_r": (-18, 0, 0),
                    "cloak_back": (52, -16, 0), "cloak_l": (40, 22, 0), "cloak_r": (38, -22, 0), "hair_tail": (48, -18, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.15, -0.82, -0.52), "forearm_r": (0.05, -0.92, -0.35), "blade": (0.22, -0.88, -0.42),
                    "upper_arm_l": (0.45, -0.60, -0.40), "forearm_l": (0.10, -0.85, 0.30),
                },
            }),
            # Clash contact APEX [26..28] (3-frame impact_hold!) — blade forward-diagonal crossing opponent
            (26, {
                "interp": "CONSTANT",
                "pelvis_loc": (0.0, -0.68, 0.0),
                "bones": {
                    "pelvis": (10, 0, 8), "spine": (14, 0, 10), "chest": (12, 0, 12), "head": (-18, 0, -24),
                    "thigh_l": (-44, -6, 8), "shin_l": (50, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (34, 8, -8), "shin_r": (22, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (58, -10, 0), "cloak_l": (42, 24, 0), "cloak_r": (42, -24, 0), "hair_tail": (52, -12, 0),
                },
                "aim": {
                    "upper_arm_r": (0.08, -0.96, -0.08), "forearm_r": (0.18, -0.95, 0.12), "blade": (0.36, -0.84, 0.42),
                    "upper_arm_l": (0.40, -0.60, -0.45), "forearm_l": (0.10, -0.80, 0.35),
                },
            }),
            (28, {
                "pelvis_loc": (0.0, -0.68, 0.0),
                "bones": {
                    "pelvis": (10, 0, 8), "spine": (14, 0, 10), "chest": (12, 0, 12), "head": (-18, 0, -24),
                    "thigh_l": (-44, -6, 8), "shin_l": (50, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (34, 8, -8), "shin_r": (22, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (58, -10, 0), "cloak_l": (42, 24, 0), "cloak_r": (42, -24, 0), "hair_tail": (52, -12, 0),
                },
                "aim": {
                    "upper_arm_r": (0.08, -0.96, -0.08), "forearm_r": (0.18, -0.95, 0.12), "blade": (0.36, -0.84, 0.42),
                    "upper_arm_l": (0.40, -0.60, -0.45), "forearm_l": (0.10, -0.80, 0.35),
                },
            }),
            # Recoil & follow-through [38]
            (38, {
                "pelvis_loc": (0.0, -0.45, 0.0),
                "bones": {
                    "pelvis": (6, 0, 20), "spine": (8, 0, 14), "chest": (8, 0, 14), "head": (-12, 0, -28),
                    "thigh_l": (-36, -8, 10), "shin_l": (46, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (28, 8, -10), "shin_r": (24, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (36, 8, 0), "cloak_l": (26, 16, 0), "cloak_r": (26, -16, 0), "hair_tail": (34, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (0.35, -0.80, 0.20), "forearm_r": (0.40, -0.78, 0.15), "blade": (0.55, -0.65, 0.45),
                    "upper_arm_l": (0.35, -0.55, -0.50), "forearm_l": (-0.10, -0.85, 0.20),
                },
            }),
            # Heroic zanshin recovery settle [59]
            (59, {
                "pelvis_loc": (0.0, -0.40, 0.0),
                "bones": {
                    "pelvis": (6, 0, 14), "spine": (8, 0, 10), "chest": (8, 0, 10), "head": (-12, 0, -20),
                    "thigh_l": (-30, -8, 10), "shin_l": (40, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (22, 8, -8), "shin_r": (22, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (16, 0, 0), "cloak_l": (10, 8, 0), "cloak_r": (10, -8, 0), "hair_tail": (14, 4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.70, -0.50), "forearm_r": (0.15, -0.88, -0.15), "blade": (0.15, -0.88, -0.22),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.85, 0.15),
                },
            }),
        ],
    )

    # 6. parry (60 frames) — S04 Rival Heavy Odachi Forward Block & Knockback [0..59]
    actions["parry"] = _author_action(
        arm_obj,
        "parry",
        [
            (0, {
                "pelvis_loc": (0.0, 0.10, 0.0),
                "bones": {
                    "pelvis": (6, 0, 18), "spine": (10, 0, -10), "chest": (8, 0, -10), "head": (-14, 0, 6),
                    "thigh_l": (-26, -8, 10), "shin_l": (38, 0, 0), "foot_l": (-12, 0, 0),
                    "thigh_r": (22, 8, -10), "shin_r": (22, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (14, 0, 0), "hair_tail": (10, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.15, -0.75, -0.35), "forearm_r": (0.45, -0.75, 0.35), "blade": (0.50, -0.45, 0.72),
                    "upper_arm_l": (0.20, -0.80, -0.25), "forearm_l": (-0.25, -0.85, 0.25),
                },
            }),
            (13, {
                "pelvis_loc": (0.0, 0.0, 0.0),
                "bones": {
                    "pelvis": (8, 0, 22), "spine": (12, 0, -12), "chest": (10, 0, -12), "head": (-18, 0, 8),
                    "thigh_l": (-32, -8, 12), "shin_l": (46, 0, 0), "foot_l": (-14, 0, 0),
                    "thigh_r": (24, 8, -12), "shin_r": (26, 0, 0), "foot_r": (-18, 0, 0),
                    "cloak_back": (20, 4, 0), "hair_tail": (14, -4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.10, -0.82, -0.28), "forearm_r": (0.42, -0.76, 0.36), "blade": (0.48, -0.48, 0.72),
                    "upper_arm_l": (0.20, -0.82, -0.20), "forearm_l": (-0.25, -0.85, 0.25),
                },
            }),
            # Braced clash parry [26..28] — odachi angled steeply across-downward to form crisp X-clash!
            (26, {
                "interp": "CONSTANT",
                "pelvis_loc": (0.0, -0.26, 0.0),
                "bones": {
                    "pelvis": (10, 0, 14), "spine": (10, 0, -12), "chest": (8, 0, -14), "head": (-16, 0, 12),
                    "thigh_l": (-38, -8, 10), "shin_l": (48, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (28, 8, -10), "shin_r": (24, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (46, 12, 0), "cloak_l": (32, 18, 0), "cloak_r": (32, -18, 0), "hair_tail": (42, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.05, -0.94, 0.12), "forearm_r": (0.30, -0.80, 0.45), "blade": (0.35, -0.35, -0.86),
                    "upper_arm_l": (0.18, -0.88, 0.08), "forearm_l": (-0.20, -0.85, 0.35),
                },
            }),
            (28, {
                "pelvis_loc": (0.0, -0.26, 0.0),
                "bones": {
                    "pelvis": (10, 0, 14), "spine": (10, 0, -12), "chest": (8, 0, -14), "head": (-16, 0, 12),
                    "thigh_l": (-38, -8, 10), "shin_l": (48, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (28, 8, -10), "shin_r": (24, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (46, 12, 0), "cloak_l": (32, 18, 0), "cloak_r": (32, -18, 0), "hair_tail": (42, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.05, -0.94, 0.12), "forearm_r": (0.30, -0.80, 0.45), "blade": (0.35, -0.35, -0.86),
                    "upper_arm_l": (0.18, -0.88, 0.08), "forearm_l": (-0.20, -0.85, 0.35),
                },
            }),
            # Knockback slide [39]
            (39, {
                "pelvis_loc": (0.0, 0.24, 0.0),
                "bones": {
                    "pelvis": (4, 0, 22), "spine": (6, 0, -10), "chest": (6, 0, -10), "head": (-10, 0, 10),
                    "thigh_l": (-32, -8, 10), "shin_l": (42, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (26, 8, -10), "shin_r": (28, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (28, -8, 0), "cloak_l": (18, 10, 0), "cloak_r": (18, -10, 0), "hair_tail": (24, -8, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.78, -0.25), "forearm_r": (0.35, -0.80, 0.30), "blade": (0.45, -0.55, 0.65),
                    "upper_arm_l": (0.25, -0.75, -0.30), "forearm_l": (-0.20, -0.85, 0.25),
                },
            }),
            (59, {
                "pelvis_loc": (0.0, 0.28, 0.0),
                "bones": {
                    "pelvis": (4, 0, 18), "spine": (8, 0, -8), "chest": (6, 0, -8), "head": (-12, 0, 8),
                    "thigh_l": (-26, -8, 10), "shin_l": (36, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (20, 8, -8), "shin_r": (22, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (14, 0, 0), "hair_tail": (10, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.76, -0.30), "forearm_r": (0.38, -0.78, 0.30), "blade": (0.48, -0.52, 0.68),
                    "upper_arm_l": (0.22, -0.78, -0.30), "forearm_l": (-0.20, -0.85, 0.25),
                },
            }),
        ],
    )

    # 7. aftermath_stand (24 frames) — S05 dramatic silhouette pose
    actions["aftermath_stand"] = _author_action(
        arm_obj,
        "aftermath_stand",
        [
            (0, {
                "bones": {
                    "pelvis": (2, 0, 12), "spine": (6, 0, 6), "chest": (4, 0, 6), "head": (-8, 0, -10),
                    "thigh_l": (-18, -6, 8), "shin_l": (26, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (16, 6, -8), "shin_r": (16, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (24, 6, 0), "cloak_l": (16, 12, 0), "cloak_r": (16, -12, 0), "hair_tail": (22, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.35, -0.75), "forearm_r": (-0.15, -0.60, -0.60), "blade": (-0.20, -0.75, -0.60),
                    "upper_arm_l": (0.30, -0.30, -0.80), "forearm_l": (0.05, -0.60, -0.65),
                },
            }),
            (23, {
                "bones": {
                    "pelvis": (2, 0, 12), "spine": (4, 0, 6), "chest": (3, 0, 6), "head": (-6, 0, -8),
                    "thigh_l": (-18, -6, 8), "shin_l": (26, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (16, 6, -8), "shin_r": (16, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (36, -8, 0), "cloak_l": (22, 16, 0), "cloak_r": (22, -16, 0), "hair_tail": (32, -10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.35, -0.75), "forearm_r": (-0.15, -0.60, -0.60), "blade": (-0.20, -0.75, -0.60),
                    "upper_arm_l": (0.30, -0.30, -0.80), "forearm_l": (0.05, -0.60, -0.65),
                },
            }),
        ],
    )

    # 8. M6 extra actions
    actions["circle_stalk"] = _author_action(
        arm_obj,
        "circle_stalk",
        [
            (0, {
                "pelvis_loc": (-0.25, 0.0, 0.0),
                "bones": {
                    "pelvis": (6, 0, -14), "spine": (10, 0, 10), "chest": (8, 0, 10), "head": (-14, 0, -8),
                    "thigh_l": (-22, -8, 10), "shin_l": (32, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (18, 8, -10), "shin_r": (20, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (18, 6, 0), "hair_tail": (14, 6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.75, -0.40), "forearm_r": (0.20, -0.88, -0.10), "blade": (0.20, -0.88, 0.35),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.85, 0.20),
                },
            }),
            (48, {
                "pelvis_loc": (0.25, -0.15, 0.0),
                "bones": {
                    "pelvis": (8, 0, -10), "spine": (12, 0, 10), "chest": (10, 0, 10), "head": (-16, 0, -6),
                    "thigh_l": (-26, -8, 10), "shin_l": (36, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (20, 8, -10), "shin_r": (22, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (22, -6, 0), "hair_tail": (18, -6, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.18, -0.78, -0.36), "forearm_r": (0.22, -0.88, -0.08), "blade": (0.22, -0.88, 0.38),
                    "upper_arm_l": (0.30, -0.58, -0.52), "forearm_l": (-0.15, -0.85, 0.20),
                },
            }),
            (95, {
                "pelvis_loc": (0.45, -0.25, 0.0),
                "bones": {
                    "pelvis": (8, 0, -14), "spine": (12, 0, 10), "chest": (10, 0, 10), "head": (-16, 0, -6),
                    "thigh_l": (-24, -8, 10), "shin_l": (34, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (18, 8, -10), "shin_r": (20, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (18, 4, 0), "hair_tail": (14, 4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.75, -0.40), "forearm_r": (0.20, -0.88, -0.10), "blade": (0.20, -0.88, 0.35),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.85, 0.20),
                },
            }),
        ],
    )

    actions["overhead_cleave"] = _author_action(
        arm_obj,
        "overhead_cleave",
        [
            (0, {
                "pelvis_loc": (0.0, 0.1, 0.0),
                "bones": {
                    "pelvis": (6, 0, -12), "spine": (8, 0, 8), "chest": (6, 0, 8), "head": (-12, 0, -6),
                    "thigh_l": (-22, -6, 8), "shin_l": (32, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (18, 6, -8), "shin_r": (20, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (20, 0, 0), "hair_tail": (16, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.10, -0.45, 0.85), "forearm_r": (0.10, -0.25, 0.92), "blade": (0.10, 0.55, 0.82),
                    "upper_arm_l": (0.20, -0.55, 0.70), "forearm_l": (-0.15, -0.45, 0.82),
                },
            }),
            (18, {
                "pelvis_loc": (0.0, 0.2, 0.0),
                "bones": {
                    "pelvis": (4, 0, -16), "spine": (-8, 0, 6), "chest": (-8, 0, 8), "head": (6, 0, -6),
                    "thigh_l": (-26, -6, 8), "shin_l": (38, 0, 0), "foot_l": (-12, 0, 0),
                    "thigh_r": (22, 6, -8), "shin_r": (22, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (14, 0, 0), "hair_tail": (12, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.10, -0.25, 0.94), "forearm_r": (0.10, 0.15, 0.95), "blade": (0.05, 0.80, 0.58),
                    "upper_arm_l": (0.20, -0.35, 0.85), "forearm_l": (-0.15, -0.20, 0.92),
                },
            }),
            (30, {
                "interp": "CONSTANT",
                "pelvis_loc": (0.0, -0.68, 0.0),
                "bones": {
                    "pelvis": (14, 0, 12), "spine": (18, 0, 10), "chest": (16, 0, 10), "head": (-26, 0, -16),
                    "thigh_l": (-46, -6, 8), "shin_l": (52, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (36, 8, -8), "shin_r": (24, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (58, -12, 0), "hair_tail": (52, -12, 0),
                },
                "aim": {
                    "upper_arm_r": (0.08, -0.96, -0.05), "forearm_r": (0.16, -0.95, 0.10), "blade": (0.28, -0.88, 0.35),
                    "upper_arm_l": (0.35, -0.65, -0.45), "forearm_l": (0.10, -0.85, 0.25),
                },
            }),
            (33, {
                "pelvis_loc": (0.0, -0.68, 0.0),
                "bones": {
                    "pelvis": (14, 0, 12), "spine": (18, 0, 10), "chest": (16, 0, 10), "head": (-26, 0, -16),
                    "thigh_l": (-46, -6, 8), "shin_l": (52, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (36, 8, -8), "shin_r": (24, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (58, -12, 0), "hair_tail": (52, -12, 0),
                },
                "aim": {
                    "upper_arm_r": (0.08, -0.96, -0.05), "forearm_r": (0.16, -0.95, 0.10), "blade": (0.28, -0.88, 0.35),
                    "upper_arm_l": (0.35, -0.65, -0.45), "forearm_l": (0.10, -0.85, 0.25),
                },
            }),
            (60, {
                "pelvis_loc": (0.0, -0.45, 0.0),
                "bones": {
                    "pelvis": (8, 0, 14), "spine": (10, 0, 10), "chest": (8, 0, 10), "head": (-14, 0, -14),
                    "thigh_l": (-30, -6, 8), "shin_l": (40, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (22, 6, -8), "shin_r": (22, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (20, 0, 0), "hair_tail": (16, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.70, -0.45), "forearm_r": (0.15, -0.88, -0.15), "blade": (0.15, -0.88, -0.18),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.85, 0.15),
                },
            }),
        ],
    )

    actions["evade_step"] = _author_action(
        arm_obj,
        "evade_step",
        [
            (0, {
                "bones": {
                    "pelvis": (6, 0, 12), "spine": (8, 0, -8), "chest": (6, 0, -8), "head": (-12, 0, 6),
                    "thigh_l": (-22, -6, 8), "shin_l": (32, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (18, 6, -8), "shin_r": (20, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (14, 0, 0), "hair_tail": (10, 0, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.72, -0.35), "forearm_r": (0.35, -0.78, 0.25), "blade": (0.45, -0.55, 0.65),
                    "upper_arm_l": (0.25, -0.75, -0.35), "forearm_l": (-0.20, -0.85, 0.25),
                },
            }),
            (30, {
                "pelvis_loc": (0.35, 0.40, 0.0),
                "bones": {
                    "pelvis": (10, 0, 22), "spine": (14, 0, -12), "chest": (10, 0, -12), "head": (-18, 0, 10),
                    "thigh_l": (-32, -8, 12), "shin_l": (44, 0, 0), "foot_l": (-12, 0, 0),
                    "thigh_r": (24, 8, -10), "shin_r": (26, 0, 0), "foot_r": (-16, 0, 0),
                    "cloak_back": (36, 12, 0), "hair_tail": (32, 10, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.15, -0.80, -0.25), "forearm_r": (0.38, -0.75, 0.35), "blade": (0.40, -0.50, 0.72),
                    "upper_arm_l": (0.20, -0.80, -0.25), "forearm_l": (-0.20, -0.85, 0.30),
                },
            }),
            (83, {
                "pelvis_loc": (0.45, 0.55, 0.0),
                "bones": {
                    "pelvis": (6, 0, 16), "spine": (10, 0, -10), "chest": (8, 0, -10), "head": (-14, 0, 8),
                    "thigh_l": (-26, -6, 10), "shin_l": (36, 0, 0), "foot_l": (-10, 0, 0),
                    "thigh_r": (20, 6, -8), "shin_r": (22, 0, 0), "foot_r": (-14, 0, 0),
                    "cloak_back": (20, 4, 0), "hair_tail": (16, 4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.18, -0.75, -0.32), "forearm_r": (0.36, -0.78, 0.28), "blade": (0.45, -0.52, 0.68),
                    "upper_arm_l": (0.25, -0.75, -0.30), "forearm_l": (-0.20, -0.85, 0.25),
                },
            }),
        ],
    )

    actions["sheathe_calm"] = _author_action(
        arm_obj,
        "sheathe_calm",
        [
            (0, {
                "bones": {
                    "pelvis": (4, 0, -14), "spine": (6, 0, 8), "chest": (6, 0, 8), "head": (-8, 0, -6),
                    "thigh_l": (-18, -4, 6), "shin_l": (26, 0, 0), "foot_l": (-8, 0, 0),
                    "thigh_r": (14, 4, -6), "shin_r": (16, 0, 0), "foot_r": (-12, 0, 0),
                    "cloak_back": (14, 2, 0), "hair_tail": (10, 4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.25, -0.70, -0.45), "forearm_r": (0.20, -0.88, -0.15), "blade": (0.20, -0.88, 0.30),
                    "upper_arm_l": (0.30, -0.55, -0.55), "forearm_l": (-0.15, -0.85, 0.15),
                },
            }),
            (45, {
                "bones": {
                    "pelvis": (0, 0, -8), "spine": (4, 0, 4), "chest": (2, 0, 4), "head": (-4, 0, 0),
                    "thigh_l": (-12, -4, 4), "shin_l": (18, 0, 0), "foot_l": (-6, 0, 0),
                    "thigh_r": (10, 4, -4), "shin_r": (12, 0, 0), "foot_r": (-10, 0, 0),
                    "cloak_back": (18, -4, 0), "hair_tail": (14, -4, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.15, -0.55, -0.65), "forearm_r": (0.55, -0.55, 0.15), "blade": (0.75, 0.50, -0.25),
                    "upper_arm_l": (0.25, -0.55, -0.55), "forearm_l": (-0.10, -0.80, -0.25),
                },
            }),
            (83, {
                "bones": {
                    "pelvis": (0, 0, -4), "spine": (2, 0, 2), "chest": (2, 0, 2), "head": (-2, 0, 0),
                    "thigh_l": (-10, -4, 4), "shin_l": (14, 0, 0), "foot_l": (-4, 0, 0),
                    "thigh_r": (8, 4, -4), "shin_r": (10, 0, 0), "foot_r": (-8, 0, 0),
                    "cloak_back": (12, 2, 0), "hair_tail": (10, 2, 0),
                },
                "aim": {
                    "upper_arm_r": (-0.20, -0.25, -0.85), "forearm_r": (-0.10, -0.45, -0.75), "blade": (-0.15, 0.85, -0.35),
                    "upper_arm_l": (0.25, -0.35, -0.80), "forearm_l": (0.05, -0.55, -0.65),
                },
            }),
        ],
    )

    # Add directed inbetweens without changing the critical contact poses.
    from agent25d.backends.blender.assets.performance_direction import refine_actions
    report = refine_actions(arm_obj, actions)
    print(f"AGENT25D_PERFORMANCE_REFINEMENT: {report}")
    return actions


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets-root", type=Path, required=True)
    args = parser.parse_args(argv)

    char_blend = args.assets_root / "characters" / "swordsman_v1" / "swordsman.blend"
    bpy.ops.wm.open_mainfile(filepath=str(char_blend))
    arm_obj = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    actions = build_all_actions(arm_obj)

    out_dir = args.assets_root / "motions"
    out_dir.mkdir(parents=True, exist_ok=True)
    lib_blend = out_dir / "actions_lib.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(lib_blend))
    print(f"AGENT25D_MOTIONS_OK count={len(actions)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
