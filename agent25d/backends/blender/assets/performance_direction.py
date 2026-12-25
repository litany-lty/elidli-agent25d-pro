"""Animation-direction polish for reusable Blender Action datablocks.

Performance notes: visible anticipation before acceleration; fast release; held
weapon contact on frames 26–28; asymmetric recoil; delayed hair and cloth settle.
Refinement inserts animator-controlled breakdowns without changing source pose
keys at the established contact frame or altering the armature contract.
"""
from __future__ import annotations

import math

import bpy


# Frame -> deform bone -> XYZ Euler offset, degrees. Deliberately distinct:
# Kaze attacks in a winding spiral; Kurogane braces with mass and absorbs force.
PERFORMANCE_BEATS = {
    "slash": {
        10: {
            "spine": (-4, 0, -8), "chest": (-5, 0, -10),
            "head": (2, 0, 8), "hair_tail": (-8, 7, 0),
            "cloak_back": (-5, 0, 0),
        },
        15: {
            "spine": (4, 0, 9), "chest": (5, 0, 12),
            "head": (2, 0, -6), "upper_arm_r": (-9, 0, 5),
            "cloak_back": (-13, 4, 0), "hair_tail": (-10, 2, 0),
        },
        21: {
            "chest": (-6, 0, -8), "head": (4, 0, -5),
            "cloak_back": (14, -5, 0), "cloak_l": (10, 4, 0),
            "hair_tail": (17, -3, 0), "weapon_grip": (2, 0, 5),
        },
        24: {
            "spine": (2, 0, 2), "chest": (4, 0, 7),
            "head": (-1, 0, -3), "weapon_grip": (-2, 1, -4),
            "hair_tail": (4, -4, 0),
        },
        # Contact at 26 and 28 remains fully authored and constant.
        30: {
            "chest": (-7, 0, -8), "head": (9, 0, 3),
            "cloak_back": (13, -4, 0), "cloak_l": (15, 0, 0),
            "cloak_r": (11, 0, 0), "hair_tail": (17, -5, 0),
        },
        34: {
            "chest": (3, 0, 5), "head": (-4, 0, 1),
            "cloak_back": (18, 5, 0), "cloak_l": (12, 5, 0),
            "hair_tail": (13, 7, 0),
        },
        45: {
            "chest": (-2, 0, -2), "head": (2, 0, 0),
            "cloak_back": (-12, -4, 0), "cloak_r": (-12, 0, 0),
            "hair_tail": (-12, 4, 0),
        },
        53: {
            "cloak_back": (5, 0, 0), "cloak_l": (6, 0, 0),
            "hair_tail": (4, -2, 0),
        },
    },
    "parry": {
        10: {
            "chest": (2, 0, -5), "head": (-3, 0, 1),
            "cloak_back": (-5, 0, 0), "hair_tail": (-5, 3, 0),
        },
        17: {
            "spine": (5, 0, 1), "chest": (8, 0, 4),
            "head": (-5, 0, 4), "upper_arm_r": (-4, 0, -4),
            "cloak_back": (-7, 0, 0),
        },
        23: {
            "chest": (-7, 0, -4), "head": (2, 0, -5),
            "forearm_r": (4, 0, 3), "hair_tail": (5, 0, 0),
        },
        30: {
            "spine": (-8, 0, -6), "chest": (-13, 0, -11),
            "head": (13, 0, 9), "upper_arm_r": (4, 0, 7),
            "cloak_back": (22, 8, 0), "hair_tail": (21, -8, 0),
        },
        34: {
            "spine": (5, 0, 3), "chest": (7, 0, 5),
            "head": (-7, 0, -3), "cloak_back": (18, -6, 0),
            "hair_tail": (16, 7, 0),
        },
        46: {
            "chest": (-4, 0, -3), "head": (3, 0, 1),
            "cloak_back": (-13, 3, 0), "hair_tail": (-11, -5, 0),
        },
        53: {
            "cloak_back": (6, 0, 0), "hair_tail": (6, 0, 0),
        },
    },
}


def refine_actions(arm_obj: bpy.types.Object, actions: dict[str, bpy.types.Action]) -> dict[str, int]:
    """Apply animator breakdowns to the existing Blender layered Actions."""
    report = {}
    animation = arm_obj.animation_data
    if animation is None:
        raise RuntimeError("Armature has no animation data")
    for name, frame_beats in PERFORMANCE_BEATS.items():
        action = actions[name]
        animation.action = action
        slot = animation.action_slot
        if slot is None:
            raise RuntimeError(f"Action {name} missing action slot")
        curves = action.layers[0].strips[0].channelbag(slot).fcurves
        lookup = {(curve.data_path, curve.array_index): curve for curve in curves}
        # Sample original curves before injecting new keys: no dependency on
        # insertion ordering and no drift in authored poses.
        samples = {}
        for frame, bones in frame_beats.items():
            if not (0 < frame < 59) or frame in (26, 27, 28):
                raise ValueError("Unsafe performance frame")
            for bone, xyz in bones.items():
                if bone not in arm_obj.pose.bones:
                    raise KeyError(f"{name} missing bone {bone}")
                path = f'pose.bones["{bone}"].rotation_euler'
                for axis, delta in enumerate(xyz):
                    curve = lookup.get((path, axis))
                    if curve is None:
                        raise KeyError(f"{name} missing action curve {path}[{axis}]")
                    if delta:
                        samples[(frame, bone, axis)] = (curve, float(curve.evaluate(frame)), delta)
        for (frame, bone, axis), (curve, original, delta) in samples.items():
            key = curve.keyframe_points.insert(float(frame), original + math.radians(delta))
            key.interpolation = "BEZIER"
            key.handle_left_type = "AUTO_CLAMPED"
            key.handle_right_type = "AUTO_CLAMPED"
            curve.update()
        # Hold source key 26 constant so there is no additional arm drift or
        # weapon-anchor mismatch during the established 3-frame contact.
        for curve in curves:
            for key in curve.keyframe_points:
                if int(round(key.co.x)) == 26:
                    key.interpolation = "CONSTANT"
        report[name] = len(samples)
        action["agent25d_performance"] = "coiling release / impact / asynchronous settle"
        action["agent25d_extra_rot_keys"] = len(samples)
    return report
