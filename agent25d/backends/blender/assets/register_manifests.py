"""Register and SHA-256 lock all verified Agent25D Pro assets under assets/ & templates/."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent25d.catalog import sha256_file
from agent25d.paths import find_repo_root


def _write_manifest(root: Path, rel_dir: str, payload: dict[str, Any]) -> Path:
    mpath = root / rel_dir / "manifest.json"
    mpath.parent.mkdir(parents=True, exist_ok=True)
    asset_file = root / payload["path"]
    if not asset_file.is_file():
        raise FileNotFoundError(f"Asset target missing: {asset_file}")
    payload["sha256"] = sha256_file(asset_file)
    mpath.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return mpath


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def register_all(root: Path) -> int:
    count = 0

    # 1. Characters
    for cid, ctitle, deps, meta in [
        (
            "swordsman",
            "Kaze (Wind-School Swordsman)",
            [],
            {"rig": "swordsman_Rig", "weapon": "wind_katana@1", "anchors": ["weapon_hilt", "weapon_mid", "weapon_tip", "foot_l_contact", "foot_r_contact", "head_eye_focus"]},
        ),
        (
            "opponent",
            "Kurogane (Masked Rival)",
            [],
            {"rig": "opponent_Rig", "weapon": "crimson_odachi@1", "anchors": ["weapon_hilt", "weapon_mid", "weapon_tip", "foot_l_contact", "foot_r_contact", "head_eye_focus"]},
        ),
    ]:
        _write_manifest(
            root,
            f"assets/characters/{cid}_v1",
            {
                "schema_version": 2,
                "id": f"{cid}@1",
                "type": "character",
                "version": 1,
                "path": f"assets/characters/{cid}_v1/{cid}.blend",
                "sha256": "",
                "author": "Agent25D Pro Original",
                "source": "procedural_blender_5_3",
                "license": "CC0-1.0",
                "engine_compat": "blender>=5.3,<6.0",
                "thumbnail": f"assets/characters/{cid}_v1/thumbnail.png",
                "status": "approved",
                "dependencies": deps,
                "metadata": {"title": ctitle, **meta},
            },
        )
        count += 1

    # 2. Environment
    _write_manifest(
        root,
        "assets/environments/moon_forest_v1",
        {
            "schema_version": 2,
            "id": "moon_forest@1",
            "type": "environment",
            "version": 1,
            "path": "assets/environments/moon_forest_v1/moon_forest.blend",
            "sha256": "",
            "author": "Agent25D Pro Original",
            "source": "procedural_blender_5_3",
            "license": "CC0-1.0",
            "engine_compat": "blender>=5.3,<6.0",
            "thumbnail": "assets/environments/moon_forest_v1/thumbnail.png",
            "status": "approved",
            "dependencies": [],
            "metadata": {"ground_z": 0.0, "collections": ["Env_MoonForest", "FG_Branches", "Env_Lights"]},
        },
    )
    count += 1

    # 3. Motions (11 actions in actions_lib.blend)
    motion_specs = [
        ("idle_wind", 30, "Standing wind-blown ready stance", []),
        ("closeup_focus", 30, "Close-up focused eye turn & katana guard lift", ["anticipation"]),
        ("sprint_dash", 30, "Lateral courtyard sprint dash", ["foot_plant"]),
        ("guard_ready", 30, "Heavy rival odachi low brace", ["anticipation"]),
        ("slash", 60, "Heroic forward lunge wind slash with 3-frame impact_hold", ["anticipation", "strike", "weapon_contact", "impact_hold", "recovery"]),
        ("parry", 60, "Heavy odachi diagonal parry & knockback", ["weapon_contact", "impact_hold", "recovery"]),
        ("aftermath_stand", 24, "Post-duel silhouetted breathing zanshin", ["recovery"]),
        ("circle_stalk", 96, "Slow circling duel footwork", ["foot_plant"]),
        ("overhead_cleave", 61, "High overhead cleave strike", ["anticipation", "strike", "weapon_contact"]),
        ("evade_step", 84, "Lateral defensive sidestep", ["foot_plant"]),
        ("sheathe_calm", 84, "Calm chiburi & katana sheathing", ["recovery"]),
    ]
    for mid, frames, desc, events in motion_specs:
        cfg_path = root / "assets" / "motions" / f"{mid}_v1" / f"{mid}.json"
        _write_json(cfg_path, {"action_name": mid, "library_blend": "assets/motions/actions_lib.blend", "frames": frames, "events": events})
        _write_manifest(
            root,
            f"assets/motions/{mid}_v1",
            {
                "schema_version": 2,
                "id": f"{mid}@1",
                "type": "motion",
                "version": 1,
                "path": f"assets/motions/{mid}_v1/{mid}.json",
                "sha256": "",
                "author": "Agent25D Pro Original",
                "source": "actions_lib.blend",
                "license": "CC0-1.0",
                "engine_compat": "blender>=5.3,<6.0",
                "thumbnail": "renders/m2_motion/s04_clay_sheet.png",
                "status": "approved",
                "dependencies": ["swordsman@1"],
                "metadata": {"description": desc, "frames": frames, "library_blend": "assets/motions/actions_lib.blend"},
            },
        )
        count += 1

    # 4. VFX (4 templates)
    for vid, desc in [
        ("ink_arc", "Trajectory-swept cyan-jade & sumi-ink blade ribbon + GPv3 strokes"),
        ("impact_flash", "Asymmetric star-flare + shock halo + localized cyan flash light"),
        ("clash_sparks", "Ballistic gold & cyan elongated clash spark streaks"),
        ("wind_debris", "Wind-swept courtyard bamboo leaves"),
    ]:
        cfg_path = root / "assets" / "vfx" / f"{vid}_v1" / f"{vid}.json"
        _write_json(cfg_path, {"vfx_template": vid, "builder": "agent25d.backends.blender.assets.build_vfx"})
        _write_manifest(
            root,
            f"assets/vfx/{vid}_v1",
            {
                "schema_version": 2,
                "id": f"{vid}@1",
                "type": "vfx",
                "version": 1,
                "path": f"assets/vfx/{vid}_v1/{vid}.json",
                "sha256": "",
                "author": "Agent25D Pro Original",
                "source": "build_vfx.py",
                "license": "CC0-1.0",
                "engine_compat": "blender>=5.3,<6.0",
                "thumbnail": "renders/m3_s04/s04_contact_sheet.png",
                "status": "approved",
                "dependencies": [],
                "metadata": {"description": desc},
            },
        )
        count += 1

    # 5. Cameras (7 templates)
    for cam_id, lens, desc in [
        ("establishing_parallax", 34.0, "Wide establishing courtyard dolly with foreground branch parallax"),
        ("closeup_eyes", 62.0, "Tight dramatic close-up push-in on character eyes & blade guard"),
        ("tracking_lateral", 40.0, "Lateral side-tracking sprint follow camera"),
        ("tracking_low_angle", 32.0, "Dynamic low-angle clash camera with contact micro-shake"),
        ("crane_aftermath", 36.0, "Post-duel upward crane reveal toward full moon"),
        ("duel_over_shoulder", 44.0, "Over-the-shoulder duel tension framing"),
        ("orbit_tension", 38.0, "Sweeping semicircular orbit around circling duelists"),
    ]:
        cfg_path = root / "assets" / "cameras" / f"{cam_id}_v1" / f"{cam_id}.json"
        _write_json(cfg_path, {"camera_template": cam_id, "default_focal_length": lens})
        _write_manifest(
            root,
            f"assets/cameras/{cam_id}_v1",
            {
                "schema_version": 2,
                "id": f"{cam_id}@1",
                "type": "camera",
                "version": 1,
                "path": f"assets/cameras/{cam_id}_v1/{cam_id}.json",
                "sha256": "",
                "author": "Agent25D Pro Original",
                "source": "build_shot.py",
                "license": "CC0-1.0",
                "engine_compat": "blender>=5.3,<6.0",
                "thumbnail": "",
                "status": "approved",
                "dependencies": [],
                "metadata": {"description": desc, "default_focal_length": lens},
            },
        )
        count += 1

    # 6. Audio (6 procedural 48kHz stereo WAVs)
    for auid, desc in [
        ("wind_ambience", "10s moonlit bamboo wind ambience bed"),
        ("cloth_rustle", "Crisp haori cloth snap"),
        ("footstep_dash", "Stone courtyard sprint footstep impact"),
        ("sword_whoosh", "Resonant doppler katana air slash"),
        ("metal_clash", "Steel blade clash impact + inharmonic ring"),
        ("moonlight_score", "32s In-sen pentatonic taiko/koto cinematic score"),
    ]:
        _write_manifest(
            root,
            f"assets/audio/{auid}_v1",
            {
                "schema_version": 2,
                "id": f"{auid}@1",
                "type": "audio",
                "version": 1,
                "path": f"assets/audio/{auid}_v1/{auid}.wav",
                "sha256": "",
                "author": "Agent25D Pro Original",
                "source": "audio_synth.py",
                "license": "CC0-1.0",
                "engine_compat": "ffmpeg>=6.0",
                "thumbnail": "",
                "status": "approved",
                "dependencies": [],
                "metadata": {"description": desc, "sample_rate": 48000, "channels": 2},
            },
        )
        count += 1

    # 7. Blender Shot Base Template
    _write_manifest(
        root,
        "templates/blender",
        {
            "schema_version": 2,
            "id": "shot_base@1",
            "type": "template",
            "version": 1,
            "path": "templates/blender/shot_base.blend",
            "sha256": "",
            "author": "Agent25D Pro Original",
            "source": "build_templates.py",
            "license": "CC0-1.0",
            "engine_compat": "blender>=5.3,<6.0",
            "thumbnail": "",
            "status": "approved",
            "dependencies": [],
            "metadata": {"description": "Base Eevee AgX + CompositorNodeTree scene template"},
        },
    )
    count += 1
    return count


if __name__ == "__main__":
    r = find_repo_root()
    n = register_all(r)
    print(f"Registered {n} approved asset manifests under {r}")
