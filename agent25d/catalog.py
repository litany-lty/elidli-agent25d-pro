"""Asset manifest discovery, SHA-256 verification, and catalog queries."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import jsonschema

from agent25d.errors import ValidationError
from agent25d.paths import resolve_within


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_asset_schema(root: Path) -> dict[str, Any]:
    schema_path = root / "schemas" / "asset.schema.json"
    return json.loads(schema_path.read_text(encoding="utf-8"))


def discover_manifests(root: Path) -> list[dict[str, Any]]:
    """Load and schema-validate all manifest.json files under assets/ and templates/."""
    schema = _load_asset_schema(root)
    validator = jsonschema.Draft202012Validator(schema)
    roots = [root / "assets", root / "templates"]
    manifests: list[dict[str, Any]] = []
    seen_ids: dict[str, Path] = {}

    for base in roots:
        if not base.is_dir():
            continue
        for mpath in sorted(base.rglob("manifest.json")):
            data = json.loads(mpath.read_text(encoding="utf-8"))
            errs = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
            if errs:
                raise ValidationError(
                    f"Invalid asset manifest {mpath.relative_to(root)}: {errs[0].message}",
                    details={"manifest": str(mpath), "error": errs[0].message},
                )
            aid = data["id"]
            if aid in seen_ids:
                raise ValidationError(
                    f"Duplicate asset ID '{aid}' in {mpath} and {seen_ids[aid]}",
                    details={"id": aid},
                )
            seen_ids[aid] = mpath
            # Enforce path containment inside repo root
            asset_file = resolve_within(root, data["path"], must_exist=True)
            entry = dict(data)
            entry["_manifest_path"] = str(mpath.relative_to(root))
            entry["_resolved_path"] = str(asset_file)
            manifests.append(entry)

    return manifests


def get_catalog_index(
    root: Path,
    *,
    asset_type: str | None = None,
    status: str | None = None,
    verify_hashes: bool = False,
) -> dict[str, Any]:
    """Return filtered catalog dict + per-asset hash check results."""
    all_entries = discover_manifests(root)
    hash_mismatches: list[dict[str, str]] = []
    filtered: list[dict[str, Any]] = []

    for entry in all_entries:
        if verify_hashes:
            actual = sha256_file(Path(entry["_resolved_path"]))
            if actual != entry["sha256"]:
                hash_mismatches.append(
                    {"id": entry["id"], "expected": entry["sha256"], "actual": actual}
                )
        if asset_type and entry["type"] != asset_type:
            continue
        if status and entry["status"] != status:
            continue
        clean = {k: v for k, v in entry.items() if not k.startswith("_")}
        clean["manifest_path"] = entry["_manifest_path"]
        filtered.append(clean)

    if verify_hashes and hash_mismatches:
        raise ValidationError(
            f"Asset SHA-256 verification failed for {len(hash_mismatches)} asset(s)",
            details={"mismatches": hash_mismatches},
        )

    return {
        "ok": True,
        "count": len(filtered),
        "hashes_verified": verify_hashes,
        "assets": filtered,
    }


def lookup_asset_map(root: Path) -> dict[str, dict[str, Any]]:
    return {e["id"]: e for e in discover_manifests(root)}
