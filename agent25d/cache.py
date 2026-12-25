"""Deterministic content-addressed build & render cache helpers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from agent25d.catalog import lookup_asset_map


def compute_backend_source_hash(root: Path) -> str:
    """Invalidate the cache when the actual Blender pipeline implementation changes."""
    h=hashlib.sha256()
    backend=root/"agent25d"/"backends"/"blender"
    for src in sorted(backend.rglob("*.py")):
        h.update(src.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(src.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def compute_shot_cache_key(
    root: Path,
    shot_path: Path,
    *,
    blender_version: str,
    clay: bool = False,
) -> dict[str, Any]:
    """Compute SHA-256 build key from shot JSON, referenced asset hashes, template hash, and Blender version."""
    shot_data = json.loads(shot_path.read_text(encoding="utf-8"))
    shot = shot_data["shot"]
    amap = lookup_asset_map(root)

    ref_ids: set[str] = {shot["environment"]}
    if "shot_base@1" in amap:
        ref_ids.add("shot_base@1")
    for a in shot["actors"]:
        ref_ids.add(a["asset"])
        ref_ids.add(a["action"])
    ref_ids.add(shot["camera"]["template"])
    for v in shot.get("vfx", []):
        ref_ids.add(v["template"])
    for c in shot.get("audio_cues", []):
        ref_ids.add(c["asset"])

    asset_hashes = {aid: amap[aid]["sha256"] for aid in sorted(ref_ids) if aid in amap}
    # Include actions_lib.blend hash if present so motion library edits invalidate shot cache
    lib_blend = root / "assets" / "motions" / "actions_lib.blend"
    lib_hash = ""
    if lib_blend.is_file():
        h = hashlib.sha256()
        h.update(lib_blend.read_bytes())
        lib_hash = h.hexdigest()

    payload = {
        "shot": shot_data,
        "asset_hashes": asset_hashes,
        "actions_lib_sha256": lib_hash,
        "backend_source_sha256": compute_backend_source_hash(root),
        "blender_version": blender_version,
        "clay": bool(clay),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    cache_key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "cache_key": cache_key,
        "asset_hashes": asset_hashes,
        "blender_version": blender_version,
        "clay": bool(clay),
    }


def is_build_cache_valid(build_dir: Path, shot_id: str, cache_key: str) -> bool:
    manifest = build_dir / "build_manifest.json"
    blend_path = build_dir / f"{shot_id}.blend"
    tel_path = build_dir / "telemetry.json"
    if not (manifest.is_file() and blend_path.is_file() and tel_path.is_file()):
        return False
    data = json.loads(manifest.read_text(encoding="utf-8"))
    return data.get("cache_key") == cache_key


def write_build_manifest(build_dir: Path, payload: dict[str, Any]) -> Path:
    build_dir.mkdir(parents=True, exist_ok=True)
    out = build_dir / "build_manifest.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out
