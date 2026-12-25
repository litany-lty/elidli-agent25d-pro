"""Strict project-root path resolution and containment checks."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .errors import PathSecurityError


def find_repo_root(start: Path | None = None) -> Path:
    """Locate the Agent25D workspace root containing pyproject.toml and schemas/."""
    cur = (start or Path.cwd()).resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / "schemas").is_dir():
            return candidate
    pkg_root = Path(__file__).resolve().parent.parent
    if (pkg_root / "pyproject.toml").is_file():
        return pkg_root
    return cur


def resolve_within(root: Path, rel_or_abs: str | Path, *, must_exist: bool = False) -> Path:
    """Resolve a path and enforce that it stays strictly inside `root`."""
    root_resolved = root.resolve()
    raw = str(rel_or_abs)
    if "\x00" in raw:
        raise PathSecurityError("Path contains NUL byte", details={"path": raw})

    candidate = Path(raw)
    if not candidate.is_absolute():
        resolved = (root_resolved / candidate).resolve()
    else:
        resolved = candidate.resolve()

    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PathSecurityError(
            f"Path escapes project root: {raw}",
            details={"path": raw, "root": str(root_resolved)},
        ) from exc

    if must_exist and not resolved.exists():
        raise PathSecurityError(
            f"Required path does not exist: {raw}",
            details={"path": str(resolved)},
        )
    return resolved


def resolve_project_ref(root: Path, project_dir: Path, ref_path: str, *, must_exist: bool = True) -> Path:
    """Resolve a path referenced inside a project/asset JSON relative to `project_dir` or `root`."""
    raw = str(ref_path)
    if Path(raw).is_absolute():
        raise PathSecurityError(
            f"Absolute paths are forbidden inside project manifests: {raw}",
            details={"path": raw},
        )
    # Try relative to project_dir first, then repo root.
    rel_proj = (project_dir / raw).resolve()
    root_resolved = root.resolve()
    for candidate in (rel_proj, (root_resolved / raw).resolve()):
        try:
            candidate.relative_to(root_resolved)
        except ValueError:
            continue
        if candidate.exists() or not must_exist:
            return candidate
    raise PathSecurityError(
        f"Referenced path invalid or missing inside root: {raw}",
        details={"path": raw, "project_dir": str(project_dir)},
    )


def ensure_dirs(paths: Iterable[Path]) -> None:
    for p in paths:
        p.mkdir(parents=True, exist_ok=True)
