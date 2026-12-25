"""Hard engineering QC checks (Section 9) for rendered shots and assembled videos."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from agent25d.backends.blender.runner import find_ffmpeg_executables
from agent25d.catalog import lookup_asset_map
from agent25d.errors import RenderQCError
from agent25d.quality.contact_sheet import make_contact_sheet


def _allowed_hold_frames(shot: dict[str, Any]) -> set[int]:
    """Identify frames where identical/near-identical pixels are expected (on-twos/on-threes/impact_hold)."""
    allowed: set[int] = set()
    total = int(shot["frames"])
    for actor in shot.get("actors", []):
        cad = actor.get("cadence")
        if not cad:
            continue
        step = int(cad.get("default_step", 1))
        if step > 1 and not cad.get("ranges"):
            for f in range(total):
                if f % step != 0:
                    allowed.add(f)
        for r in cad.get("ranges", []):
            r_step = int(r["step"])
            if r_step > 1:
                for f in range(int(r["start"]), int(r["end_exclusive"])):
                    if (f - int(r["start"])) % r_step != 0:
                        allowed.add(f)
    for ev in shot.get("events", []):
        if ev["type"] == "impact_hold":
            s = int(ev["frame"])
            e = int(ev.get("end_exclusive", s + 3))
            for f in range(s + 1, e):
                allowed.add(f)
    return allowed


def inspect_shot_outputs(
    root: Path,
    shot_path: Path,
    build_dir: Path,
    render_dir: Path,
    report_dir: Path,
    *,
    profile: str = "preview",
) -> dict[str, Any]:
    """Run all Section 9 hard engineering gates for one shot and generate contact sheet."""
    shot_data = json.loads(shot_path.read_text(encoding="utf-8"))
    shot = shot_data["shot"]
    shot_id = shot["id"]
    total_frames = int(shot["frames"])
    expected_res = (960, 540) if profile == "preview" else (int(shot_data["resolution"][0]), int(shot_data["resolution"][1]))

    frames_dir = render_dir / "frames"
    failures: list[str] = []
    warnings: list[str] = []

    # 1. Provenance & build manifest check
    build_manifest_path = build_dir / "build_manifest.json"
    if not build_manifest_path.is_file():
        failures.append(f"Missing build_manifest.json at {build_manifest_path}")
    else:
        bm = json.loads(build_manifest_path.read_text(encoding="utf-8"))
        amap = lookup_asset_map(root)
        for aid, recorded_hash in bm.get("asset_hashes", {}).items():
            entry = amap.get(aid)
            if entry is None:
                failures.append(f"Provenance check failed: asset '{aid}' missing from catalog")
            elif entry["sha256"] != recorded_hash:
                failures.append(f"Provenance check failed: asset '{aid}' hash modified since build")
            elif profile == "final" and entry["status"] != "approved":
                failures.append(f"Provenance check failed: asset '{aid}' not approved for final render")

    # 2. Frame completeness, resolution, black/corrupt frame & cadence-aware duplicate check
    frame_paths = [frames_dir / f"frame_{f:04d}.png" for f in range(total_frames)]
    missing = [f for f, p in enumerate(frame_paths) if not p.is_file() or p.stat().st_size < 512]
    if missing:
        failures.append(f"Missing or empty frames ({len(missing)}): {missing[:10]}")

    prev_arr: np.ndarray | None = None
    black_frames: list[int] = []
    wrong_res_frames: list[int] = []
    unexpected_static_runs: list[tuple[int, int]] = []
    static_run_start: int | None = None
    allowed_holds = _allowed_hold_frames(shot)

    if not missing:
        for f, fp in enumerate(frame_paths):
            try:
                with Image.open(fp) as im:
                    if im.size != expected_res:
                        wrong_res_frames.append(f)
                    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
            except Exception as exc:
                failures.append(f"Corrupt PNG at frame {f}: {exc}")
                continue

            mean_luma = float(arr.mean())
            if mean_luma < 3.0:
                black_frames.append(f)

            if prev_arr is not None:
                mad = float(np.mean(np.abs(arr - prev_arr)))
                if mad < 0.08 and f not in allowed_holds:
                    if static_run_start is None:
                        static_run_start = f - 1
                else:
                    if static_run_start is not None and (f - static_run_start) >= 8:
                        unexpected_static_runs.append((static_run_start, f - 1))
                    static_run_start = None
            prev_arr = arr
        if static_run_start is not None and (total_frames - static_run_start) >= 8:
            unexpected_static_runs.append((static_run_start, total_frames - 1))

    if wrong_res_frames:
        failures.append(f"Resolution mismatch (expected {expected_res}) on frames: {wrong_res_frames[:8]}")
    if black_frames:
        failures.append(f"Unexpected black frames (mean luma < 3.0): {black_frames[:8]}")
    if unexpected_static_runs:
        warnings.append(f"Long unexpected static segments (>=8 frames outside hold/on-twos): {unexpected_static_runs}")

    # 3. 3D Telemetry checks: weapon_contact distance & foot_plant Z & actor visibility
    tel_path = build_dir / "telemetry.json"
    contact_checks: list[dict[str, Any]] = []
    foot_checks: list[dict[str, Any]] = []
    review_cfg = shot.get("review", {})
    contact_thresh = float(review_cfg.get("contact_threshold_m", 0.12))
    foot_thresh = float(review_cfg.get("foot_threshold_m", 0.03))

    if not tel_path.is_file():
        failures.append(f"Missing telemetry.json at {tel_path}")
    else:
        tel = json.loads(tel_path.read_text(encoding="utf-8"))
        tel_frames = tel.get("frames", [])
        if len(tel_frames) != total_frames:
            failures.append(f"Telemetry frame count {len(tel_frames)} != shot frames {total_frames}")
        else:
            for ev in shot.get("events", []):
                f = int(ev["frame"])
                rec = tel_frames[f]["actors"]
                if ev["type"] in ("weapon_contact", "contact") and ev.get("actor") and ev.get("target"):
                    a_id, t_id = ev["actor"], ev["target"]
                    anchor = ev.get("anchor", "weapon_mid")
                    p_a = rec[a_id][anchor]["world"]
                    p_b = rec[t_id][anchor]["world"]
                    dist = math.dist(p_a, p_b)
                    passed = dist <= contact_thresh
                    contact_checks.append({"frame": f, "distance_m": round(dist, 4), "threshold_m": contact_thresh, "passed": passed})
                    if not passed:
                        failures.append(f"Weapon contact at f{f} failed: {dist:.4f}m > {contact_thresh}m")
                elif ev["type"] == "foot_plant" and ev.get("actor"):
                    a_id = ev["actor"]
                    z_l = abs(rec[a_id]["foot_l_contact"]["world"][2])
                    z_r = abs(rec[a_id]["foot_r_contact"]["world"][2])
                    min_z = min(z_l, z_r)
                    passed = min_z <= foot_thresh
                    foot_checks.append({"frame": f, "actor": a_id, "min_foot_z_m": round(min_z, 4), "threshold_m": foot_thresh, "passed": passed})
                    if not passed:
                        failures.append(f"Foot plant at f{f} for '{a_id}' failed: z={min_z:.4f}m > {foot_thresh}m")

    # 4. Generate 8-frame labeled contact sheet
    report_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = report_dir / f"{shot_id}_sheet.png"
    if not missing:
        sample_indices = sorted({min(total_frames - 1, int(round(i * (total_frames - 1) / 7))) for i in range(min(8, total_frames))})
        # Ensure contact frames are included in contact sheet
        for ev in shot.get("events", []):
            if ev["type"] in ("weapon_contact", "contact"):
                sample_indices = sorted(set(sample_indices) | {int(ev["frame"])})[:8]
        make_contact_sheet(
            [frame_paths[i] for i in sample_indices],
            [f"f{i:02d}" for i in sample_indices],
            sheet_path,
            cols=4,
            tile_size=(480, 270),
            title=f"QC Sheet: {shot_id} ({profile} {expected_res[0]}x{expected_res[1]})",
        )

    ok = len(failures) == 0
    report = {
        "ok": ok,
        "shot_id": shot_id,
        "profile": profile,
        "expected_resolution": list(expected_res),
        "total_frames": total_frames,
        "missing_frames": missing,
        "black_frames": black_frames,
        "wrong_res_frames": wrong_res_frames,
        "unexpected_static_runs": unexpected_static_runs,
        "contact_checks": contact_checks,
        "foot_checks": foot_checks,
        "warnings": warnings,
        "failures": failures,
        "contact_sheet": str(sheet_path) if sheet_path.is_file() else None,
        "review_task": {
            "shot_id": shot_id,
            "must_check": review_cfg.get("must_check", ["silhouette", "lighting"]),
            "evidence_image": str(sheet_path) if sheet_path.is_file() else None,
        },
    }
    report_file = report_dir / f"inspect_{shot_id}.json"
    report_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report["report_path"] = str(report_file)

    if not ok:
        raise RenderQCError(f"Engineering QC failed for shot '{shot_id}'", details=report)
    return report


def verify_video_ffprobe(
    video_path: Path,
    *,
    expected_width: int,
    expected_height: int,
    expected_fps: int,
    expected_frames: int,
    require_audio: bool = True,
) -> dict[str, Any]:
    """Run ffprobe verification on assembled MP4 (Section 9 hard requirement)."""
    _, ffprobe = find_ffmpeg_executables()
    proc = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration,nb_streams",
            "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,duration",
            "-of", "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(proc.stdout)
    streams = info.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    failures: list[str] = []
    if v_stream is None:
        failures.append("No video stream found")
    else:
        if int(v_stream.get("width", 0)) != expected_width or int(v_stream.get("height", 0)) != expected_height:
            failures.append(f"Resolution {v_stream.get('width')}x{v_stream.get('height')} != {expected_width}x{expected_height}")
        if v_stream.get("r_frame_rate") != f"{expected_fps}/1":
            failures.append(f"r_frame_rate {v_stream.get('r_frame_rate')} != {expected_fps}/1")
        if int(v_stream.get("nb_frames", 0)) != expected_frames:
            failures.append(f"nb_frames {v_stream.get('nb_frames')} != {expected_frames}")

    if require_audio:
        if a_stream is None:
            failures.append("Required audio stream missing")
        elif v_stream is not None:
            v_dur = float(v_stream.get("duration") or info["format"]["duration"])
            a_dur = float(a_stream.get("duration") or info["format"]["duration"])
            if abs(v_dur - a_dur) > 0.15:
                failures.append(f"A/V duration mismatch: video={v_dur:.3f}s vs audio={a_dur:.3f}s")

    result = {
        "ok": len(failures) == 0,
        "video_path": str(video_path),
        "ffprobe": info,
        "failures": failures,
    }
    if failures:
        raise RenderQCError("ffprobe verification failed", details=result)
    return result
