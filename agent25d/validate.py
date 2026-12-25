"""Strict validation for v1 animatic projects, v2 shots, and v2 multi-shot projects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from agent25d.catalog import lookup_asset_map, sha256_file
from agent25d.errors import ManualRequiredError, ValidationError
from agent25d.paths import resolve_project_ref, resolve_within

SUPPORTED_BACKENDS = {"blender", "cpu_animatic"}


def _load_schema(root: Path, filename: str) -> dict[str, Any]:
    return json.loads((root / "schemas" / filename).read_text(encoding="utf-8"))


def _validate_schema(data: dict[str, Any], schema: dict[str, Any], label: str) -> None:
    validator = jsonschema.Draft202012Validator(schema)
    errs = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
    if errs:
        e0 = errs[0]
        loc = ".".join(str(x) for x in e0.path) or "<root>"
        raise ValidationError(
            f"Schema validation failed for {label} at '{loc}': {e0.message}",
            details={"label": label, "path": loc, "error": e0.message},
        )


def _check_asset_ref(
    root: Path,
    asset_map: dict[str, dict[str, Any]],
    asset_id: str,
    expected_type: str,
    *,
    profile: str,
    verify_hashes: bool = True,
) -> dict[str, Any]:
    entry = asset_map.get(asset_id)
    if entry is None:
        raise ManualRequiredError(
            f"Unknown or unregistered {expected_type} asset '{asset_id}'",
            details={"asset_id": asset_id, "expected_type": expected_type},
        )
    if entry["type"] != expected_type:
        raise ValidationError(
            f"Asset '{asset_id}' has type '{entry['type']}', expected '{expected_type}'",
            details={"asset_id": asset_id, "actual_type": entry["type"], "expected_type": expected_type},
        )
    if not entry.get("license"):
        raise ManualRequiredError(
            f"Asset '{asset_id}' lacks a valid license declaration",
            details={"asset_id": asset_id},
        )
    if entry["status"] == "deprecated":
        raise ManualRequiredError(
            f"Asset '{asset_id}' is deprecated and cannot be used",
            details={"asset_id": asset_id, "status": entry["status"]},
        )
    if profile == "final" and entry["status"] != "approved":
        raise ManualRequiredError(
            f"Asset '{asset_id}' has status '{entry['status']}'; 'approved' required for final render",
            details={"asset_id": asset_id, "status": entry["status"]},
        )
    if verify_hashes:
        actual = sha256_file(Path(entry["_resolved_path"]))
        if actual != entry["sha256"]:
            raise ValidationError(
                f"SHA-256 hash mismatch for asset '{asset_id}'",
                details={"asset_id": asset_id, "expected": entry["sha256"], "actual": actual},
            )
    return entry


def validate_v2_shot(
    root: Path,
    shot_path: Path,
    *,
    profile: str = "preview",
    asset_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    shot_file = resolve_within(root, shot_path, must_exist=True)
    data = json.loads(shot_file.read_text(encoding="utf-8"))
    _validate_schema(data, _load_schema(root, "shot.schema.json"), shot_file.name)

    shot = data["shot"]
    backend = shot["backend"]
    if backend not in SUPPORTED_BACKENDS:
        raise ManualRequiredError(
            f"Unsupported backend '{backend}' in shot '{shot['id']}'",
            details={"shot_id": shot["id"], "backend": backend},
        )
    if backend != "blender":
        raise ManualRequiredError(
            f"v2 shot '{shot['id']}' uses non-blender backend '{backend}' without silent downgrade",
            details={"shot_id": shot["id"], "backend": backend},
        )

    amap = asset_map if asset_map is not None else lookup_asset_map(root)
    total_frames = int(shot["frames"])
    referenced: dict[str, dict[str, Any]] = {}

    # Environment & base template
    referenced[shot["environment"]] = _check_asset_ref(root, amap, shot["environment"], "environment", profile=profile)
    if "shot_base@1" in amap:
        referenced["shot_base@1"] = _check_asset_ref(root, amap, "shot_base@1", "template", profile=profile)

    # Actors & motions
    actor_ids: set[str] = set()
    for actor in shot["actors"]:
        aid = actor["id"]
        if aid in actor_ids:
            raise ValidationError(f"Duplicate actor id '{aid}' in shot '{shot['id']}'")
        actor_ids.add(aid)
        referenced[actor["asset"]] = _check_asset_ref(root, amap, actor["asset"], "character", profile=profile)
        referenced[actor["action"]] = _check_asset_ref(root, amap, actor["action"], "motion", profile=profile)

        cadence = actor.get("cadence")
        if cadence:
            for rng in cadence.get("ranges", []):
                s, e = int(rng["start"]), int(rng["end_exclusive"])
                if not (0 <= s < e <= total_frames):
                    raise ValidationError(
                        f"Invalid cadence interval [{s}, {e}) for actor '{aid}' (shot frames={total_frames})",
                        details={"shot_id": shot["id"], "actor": aid},
                    )

    # Camera
    cam_tmpl = shot["camera"]["template"]
    referenced[cam_tmpl] = _check_asset_ref(root, amap, cam_tmpl, "camera", profile=profile)
    tgt_actor = shot["camera"].get("target_actor")
    if tgt_actor and tgt_actor not in actor_ids:
        raise ValidationError(f"Camera target_actor '{tgt_actor}' not present in shot actors")

    # Events
    event_types_present: set[str] = set()
    for ev in shot.get("events", []):
        f = int(ev["frame"])
        if not (0 <= f < total_frames):
            raise ValidationError(f"Event frame {f} out of bounds [0, {total_frames})")
        if "end_exclusive" in ev:
            e = int(ev["end_exclusive"])
            if not (f < e <= total_frames):
                raise ValidationError(f"Event interval [{f}, {e}) out of bounds [0, {total_frames})")
        if "actor" in ev and ev["actor"] not in actor_ids:
            raise ValidationError(f"Event references unknown actor '{ev['actor']}'")
        if "target" in ev and ev["target"] not in actor_ids:
            raise ValidationError(f"Event references unknown target '{ev['target']}'")
        event_types_present.add(ev["type"])

    # VFX
    for vfx in shot.get("vfx", []):
        s, e = int(vfx["start"]), int(vfx["end_exclusive"])
        if not (0 <= s < e <= total_frames):
            raise ValidationError(f"VFX interval [{s}, {e}) out of bounds [0, {total_frames})")
        referenced[vfx["template"]] = _check_asset_ref(root, amap, vfx["template"], "vfx", profile=profile)
        anchor = vfx.get("anchor", "")
        if "." in anchor:
            a_id, _ = anchor.split(".", 1)
            if a_id not in actor_ids:
                raise ValidationError(f"VFX anchor '{anchor}' references unknown actor '{a_id}'")

    # Audio cues
    for cue in shot.get("audio_cues", []):
        referenced[cue["asset"]] = _check_asset_ref(root, amap, cue["asset"], "audio", profile=profile)
        if "frame" in cue and not (0 <= int(cue["frame"]) < total_frames):
            raise ValidationError(f"Audio cue frame {cue['frame']} out of bounds [0, {total_frames})")
        if "event" in cue and cue["event"] not in event_types_present and "frame" not in cue:
            raise ValidationError(f"Audio cue references missing event '{cue['event']}' with no fallback frame")

    return {
        "ok": True,
        "schema_version": 2,
        "kind": "shot",
        "shot_id": shot["id"],
        "path": str(shot_file.relative_to(root)),
        "frames": total_frames,
        "referenced_assets": sorted(referenced.keys()),
    }


def validate_v2_project(
    root: Path,
    project_path: Path,
    *,
    profile: str = "preview",
) -> dict[str, Any]:
    proj_file = resolve_within(root, project_path, must_exist=True)
    data = json.loads(proj_file.read_text(encoding="utf-8"))
    _validate_schema(data, _load_schema(root, "project.schema.json"), proj_file.name)

    amap = lookup_asset_map(root)
    if "music_bed" in data:
        _check_asset_ref(root, amap, data["music_bed"]["asset"], "audio", profile=profile)
    if "ambience_bed" in data:
        _check_asset_ref(root, amap, data["ambience_bed"]["asset"], "audio", profile=profile)

    expected_cursor = 0
    total_frames = int(data["total_frames"])
    shot_summaries: list[dict[str, Any]] = []
    seen_shot_ids: set[str] = set()

    for s_entry in data["shots"]:
        sid = s_entry["id"]
        if sid in seen_shot_ids:
            raise ValidationError(f"Duplicate shot id '{sid}' in project")
        seen_shot_ids.add(sid)

        start = int(s_entry["start"])
        end_ex = int(s_entry["end_exclusive"])
        if start != expected_cursor or end_ex <= start:
            raise ValidationError(
                f"Project timeline discontinuity at shot '{sid}': got [{start}, {end_ex}), expected start={expected_cursor}",
                details={"shot_id": sid, "start": start, "end_exclusive": end_ex, "expected_start": expected_cursor},
            )
        expected_cursor = end_ex

        shot_file = resolve_project_ref(root, proj_file.parent, s_entry["path"], must_exist=True)
        shot_data = json.loads(shot_file.read_text(encoding="utf-8"))
        shot_res = validate_v2_shot(root, shot_file, profile=profile, asset_map=amap)
        if shot_data["shot"]["id"] != sid:
            raise ValidationError(f"Shot file ID '{shot_data['shot']['id']}' != project entry '{sid}'")
        if int(shot_data["shot"]["frames"]) != (end_ex - start):
            raise ValidationError(
                f"Shot '{sid}' frame count {shot_data['shot']['frames']} != timeline span {end_ex - start}"
            )
        if tuple(shot_data["resolution"]) != tuple(data["resolution"]):
            raise ValidationError(f"Shot '{sid}' resolution {shot_data['resolution']} != project {data['resolution']}")
        if int(shot_data["fps"]) != int(data["fps"]):
            raise ValidationError(f"Shot '{sid}' fps {shot_data['fps']} != project {data['fps']}")
        shot_summaries.append(shot_res)

    if expected_cursor != total_frames:
        raise ValidationError(
            f"Project shots sum to {expected_cursor} frames, expected total_frames={total_frames}"
        )

    return {
        "ok": True,
        "schema_version": 2,
        "kind": "project",
        "project_id": data["project_id"],
        "path": str(proj_file.relative_to(root)),
        "total_frames": total_frames,
        "fps": data["fps"],
        "resolution": data["resolution"],
        "shots": shot_summaries,
    }


def validate_v1_animatic(root: Path, project_path: Path) -> dict[str, Any]:
    proj_file = resolve_within(root, project_path, must_exist=True)
    data = json.loads(proj_file.read_text(encoding="utf-8"))
    _validate_schema(data, _load_schema(root, "animatic_v1.schema.json"), proj_file.name)

    layer_ids = {l["id"] for l in data["layers"]}
    clips = data.get("clips", {})
    lip_tracks = data.get("lip_tracks", {})

    for layer in data["layers"]:
        parent = layer.get("parent")
        if parent and parent not in layer_ids:
            raise ValidationError(f"v1 layer '{layer['id']}' references missing parent '{parent}'")
        if layer["kind"] == "clip_ref":
            clip_name = layer.get("clip")
            if not clip_name or clip_name not in clips:
                raise ValidationError(f"v1 layer '{layer['id']}' references missing clip '{clip_name}'")
        mtrack = layer.get("mouth_track")
        if mtrack and mtrack not in lip_tracks:
            raise ValidationError(f"v1 layer '{layer['id']}' references missing lip_track '{mtrack}'")

    return {
        "ok": True,
        "schema_version": 1,
        "kind": "animatic_v1",
        "project_id": data["project_id"],
        "path": str(proj_file.relative_to(root)),
        "frames": int(data["frames"]),
        "fps": int(data["fps"]),
        "resolution": data["resolution"],
    }


def validate_target(root: Path, target_path: Path, *, profile: str = "preview") -> dict[str, Any]:
    """Auto-dispatch validation for v1 animatic, v2 shot, or v2 project JSON."""
    resolved = resolve_within(root, target_path, must_exist=True)
    data = json.loads(resolved.read_text(encoding="utf-8"))
    sv = data.get("schema_version")
    if sv == 1:
        return validate_v1_animatic(root, resolved)
    if sv == 2:
        if "shot" in data:
            return validate_v2_shot(root, resolved, profile=profile)
        if "shots" in data:
            return validate_v2_project(root, resolved, profile=profile)
    raise ValidationError(f"Unsupported schema_version '{sv}' or structure in {resolved}")
