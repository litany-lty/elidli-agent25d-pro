"""6-dimension weighted /100 visual review rubric & schema-validated logger."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import jsonschema

from agent25d.errors import ValidationError

RUBRIC_WEIGHTS: dict[str, int] = {
    "drawing_line": 20,
    "motion_acting": 25,
    "camera_space": 20,
    "vfx_lighting": 20,
    "continuity": 10,
    "sound_rhythm": 5,
}


def compute_weighted_score(scores: dict[str, float]) -> float:
    total = 0.0
    for key, weight in RUBRIC_WEIGHTS.items():
        val = float(scores[key])
        if not (0.0 <= val <= 5.0):
            raise ValidationError(f"Review score '{key}'={val} out of [0, 5]")
        total += (val / 5.0) * weight
    return round(total, 2)


def evaluate_review_gate(
    scores: dict[str, float], blockers: list[str], *,
    human_confirmation: str = "pending",
    issues: list[dict[str, Any]] | None = None,
) -> tuple[float, str]:
    weighted = compute_weighted_score(scores)
    min_dim = min(float(scores[k]) for k in RUBRIC_WEIGHTS)
    major = any(i.get("severity") in {"blocker", "major"} for i in (issues or []))
    core = min(float(scores[k]) for k in ("drawing_line", "motion_acting", "camera_space", "vfx_lighting"))
    if weighted < 85.0 or min_dim < 3.0 or core < 4.0 or blockers or major or human_confirmation == "rejected":
        return weighted, "rejected"
    # A good self-assessment is only a candidate, never art-director approval.
    if human_confirmation == "confirmed":
        return weighted, "approved"
    return weighted, "pending"


def record_review(
    root: Path,
    *,
    shot_id: str,
    project_id: str,
    frame_range: list[int],
    evidence_images: list[str],
    scores: dict[str, float],
    blockers: list[str],
    reviewer: str,
    issues: list[dict[str, Any]] | None = None,
    notes: str = "",
    human_confirmation: str = "pending",
    out_path: Path | None = None,
) -> dict[str, Any]:
    weighted, status = evaluate_review_gate(scores, blockers, human_confirmation=human_confirmation, issues=issues)
    record: dict[str, Any] = {
        "schema_version": 2,
        "shot_id": shot_id,
        "project_id": project_id,
        "frame_range": frame_range,
        "evidence_images": evidence_images,
        "scores": {k: float(scores[k]) for k in RUBRIC_WEIGHTS},
        "weighted_score": weighted,
        "blockers": list(blockers),
        "status": status,
        "human_confirmation": human_confirmation,
        "reviewer": reviewer,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "notes": notes,
        "issues": issues or [],
    }

    schema = json.loads((root / "schemas" / "review.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    errs = sorted(validator.iter_errors(record), key=lambda e: list(e.path))
    if errs:
        raise ValidationError(f"Review record schema validation failed: {errs[0].message}")

    dest = out_path or (root / "reports" / project_id / "reviews" / f"review_{shot_id}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**record, "review_path": str(dest)}
