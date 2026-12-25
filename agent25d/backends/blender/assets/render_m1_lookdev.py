"""Render M1 Lookdev Gate artifacts (1080p close-up, 1080p courtyard medium, 4-angle turntables)."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.npr_shaders import build_shot_compositor, configure_eevee_anime_scene


def _append_collection(blend_path: Path, col_name: str, target_col: bpy.types.Collection) -> list[bpy.types.Object]:
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        if col_name in data_from.collections:
            data_to.collections = [col_name]
    appended: list[bpy.types.Object] = []
    for col in data_to.collections:
        if col is not None:
            target_col.children.link(col)
            appended.extend(list(col.all_objects))
    return appended


def _look_at(cam_obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    direction = Vector(target) - cam_obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()


def _create_camera(name: str, loc: tuple[float, float, float], target: tuple[float, float, float], lens: float = 50.0) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.clip_end = 150.0
    cam_obj = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    cam_obj.location = loc
    _look_at(cam_obj, target)
    return cam_obj


def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--assets-root",type=Path,default=REPO_ROOT/"assets")
    parser.add_argument("--out-dir",type=Path,default=REPO_ROOT/"renders"/"m1_lookdev")
    parser.add_argument("--hero-only",action="store_true")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    assets_root=args.assets_root.resolve()
    out_dir=args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load moon_forest.blend as base scene
    bpy.ops.wm.open_mainfile(filepath=str(assets_root / "environments" / "moon_forest_v1" / "moon_forest.blend"))
    scene = bpy.context.scene
    configure_eevee_anime_scene(scene, width=1920, height=1080, samples=32, fps=24)
    build_shot_compositor(scene, glare_strength=0.45, glare_threshold=1.15)

    actors_col = bpy.data.collections.new("Actors")
    scene.collection.children.link(actors_col)

    sw_objs = _append_collection(assets_root / "characters" / "swordsman_v1" / "swordsman.blend", "Char_swordsman", actors_col)
    op_objs = _append_collection(assets_root / "characters" / "opponent_v1" / "opponent.blend", "Char_opponent", actors_col)

    sw_rig = next(o for o in sw_objs if o.type == "ARMATURE")
    op_rig = next(o for o in op_objs if o.type == "ARMATURE")

    # Stage swordsman on left facing opponent (+X), opponent on right facing swordsman (-X)
    sw_rig.location = (-1.65, 2.2, 0.0)
    sw_rig.rotation_euler = (0.0, 0.0, -math.pi * 0.42)  # looking forward-right toward opponent
    op_rig.location = (1.75, 2.8, 0.0)
    op_rig.rotation_euler = (0.0, 0.0, math.pi * 0.56)

    # Hero ready pose on swordsman
    sw_rig.pose.bones["upper_arm_r"].rotation_euler = (0.4, 0.1, -0.3)
    sw_rig.pose.bones["forearm_r"].rotation_euler = (0.5, 0.0, 0.35)
    sw_rig.pose.bones["head"].rotation_euler = (0.06, 0.0, -0.25)

    # 1080p Medium Courtyard Shot showing environment, lanterns, torii, moon & both characters
    cam_med = _create_camera("Cam_Medium", (0.0, -4.6, 1.35), (0.0, 2.5, 1.15), lens=38.0)
    scene.camera = cam_med
    scene.render.filepath = str(out_dir / "environment_medium_1080p.png")
    bpy.ops.render.render(write_still=True)

    # 1080p Close-up on Swordsman face, eyes, hair, collar, and katana guard
    sw_rig.rotation_euler = (0.0, 0.0, 0.0)  # face directly toward -Y camera for crisp closeup
    sw_rig.location = (0.0, 1.8, 0.0)
    sw_rig.pose.bones["head"].rotation_euler = (0.03, 0.0, 0.08)
    # Keep the blade and sleeve below the face instead of blocking half the frame.
    # A subtle three-quarter camera angle emphasizes facial planes and hair silhouette.
    sw_rig.pose.bones["upper_arm_r"].rotation_euler = (0.23, 0.10, -0.16)
    sw_rig.pose.bones["forearm_r"].rotation_euler = (0.30, 0.0, 0.22)
    sw_rig.pose.bones["weapon_grip"].rotation_euler = (-0.10, 0.22, 0.15)
    cam_cu = _create_camera("Cam_Closeup", (0.24, -0.08, 1.67), (0.0, 1.80, 1.59), lens=76.0)
    scene.camera = cam_cu
    scene.render.filepath = str(out_dir / "swordsman_closeup_1080p.png")
    bpy.ops.render.render(write_still=True)

    # A matching editorial portrait is mandatory for both playable leads.
    # The opponent has a distinct iron collar, face mask and heavy shoulder mass.
    sw_rig.location = (30.0, 30.0, 0.0)
    op_rig.location = (0.0, 1.8, 0.0)
    op_rig.rotation_euler = (0.0, 0.0, -0.045)
    for pb in op_rig.pose.bones:
        pb.rotation_euler = (0.0, 0.0, 0.0)
    op_rig.pose.bones["head"].rotation_euler = (0.04, 0.0, -0.10)
    op_rig.pose.bones["upper_arm_r"].rotation_euler = (0.18, 0.12, -0.15)
    op_rig.pose.bones["forearm_r"].rotation_euler = (0.30, 0.0, 0.20)
    cam_rival = _create_camera("Cam_OpponentPortrait", (-0.24, -0.16, 1.67), (0.0, 1.80, 1.60), lens=76.0)
    scene.camera = cam_rival
    scene.render.filepath = str(out_dir / "opponent_closeup_1080p.png")
    bpy.ops.render.render(write_still=True)

    if args.hero_only:
        print("AGENT25D_M1_LOOKDEV_OK")
        return 0

    # 4-angle full-body turntables (540p each tile, stitched later) for Swordsman and Opponent
    configure_eevee_anime_scene(scene, width=960, height=540, samples=24, fps=24)
    for char_label, active_rig, other_rig in [
        ("swordsman", sw_rig, op_rig),
        ("opponent", op_rig, sw_rig),
    ]:
        for pb in active_rig.pose.bones:
            pb.rotation_euler = (0.0, 0.0, 0.0)
        active_rig.location = (0.0, 2.0, 0.0)
        other_rig.location = (30.0, 30.0, 0.0)
        for idx, deg in enumerate([0, 45, 90, 180]):
            active_rig.rotation_euler = (0.0, 0.0, math.radians(deg))
            cam_tt = _create_camera(f"Cam_TT_{char_label}_{deg}", (0.0, -2.55, 1.05), (0.0, 2.0, 0.92), lens=42.0)
            scene.camera = cam_tt
            scene.render.filepath = str(out_dir / f"{char_label}_tt_{deg:03d}.png")
            bpy.ops.render.render(write_still=True)

    print("AGENT25D_M1_LOOKDEV_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
