"""Unified CLI for Agent25D Pro (vNext Blender NPR + v0.1.0 CPU animatic compat)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from agent25d.audio_synth import mix_timeline_audio
from agent25d.backends.blender.runner import find_ffmpeg_executables, probe_environment, run_blender_script
from agent25d.backends.cpu_animatic.lip_tracks import generate_lip_track_from_text, generate_lip_track_from_wav
from agent25d.backends.cpu_animatic.renderer import render_animatic_preview_frame, render_animatic_video
from agent25d.cache import compute_shot_cache_key, is_build_cache_valid, write_build_manifest
from agent25d.catalog import get_catalog_index
from agent25d.errors import Agent25DError, EXIT_OK, ValidationError
from agent25d.paths import find_repo_root, resolve_project_ref, resolve_within
from agent25d.quality.contact_sheet import make_contact_sheet
from agent25d.quality.qc import inspect_shot_outputs, verify_video_ffprobe
from agent25d.quality.review import record_review
from agent25d.validate import validate_target, validate_v2_project, validate_v2_shot


def _emit(data: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _resolve_shot_ref(root: Path, shot_arg: str | None, project_arg: str | None) -> tuple[Path, str, Path | None]:
    """Return (shot_json_path, project_id, project_json_path_or_none)."""
    if project_arg:
        proj_path = resolve_within(root, project_arg, must_exist=True)
        proj_data = json.loads(proj_path.read_text(encoding="utf-8"))
        if proj_data.get("schema_version") == 1:
            return proj_path, proj_data["project_id"], proj_path
        if not shot_arg:
            raise ValidationError("--shot <id> is required when --project is a v2 project")
        entry = next((s for s in proj_data["shots"] if s["id"] == shot_arg), None)
        if entry is None:
            raise ValidationError(f"Shot '{shot_arg}' not found in project {proj_path}")
        shot_path = resolve_project_ref(root, proj_path.parent, entry["path"], must_exist=True)
        return shot_path, proj_data["project_id"], proj_path

    if not shot_arg:
        raise ValidationError("Either --shot or --project must be provided")
    candidate = Path(shot_arg)
    if candidate.suffix == ".json" or "/" in shot_arg:
        shot_path = resolve_within(root, shot_arg, must_exist=True)
        proj_id = shot_path.parent.name if shot_path.parent.name else "standalone"
        return shot_path, proj_id, None

    # Search projects/*/project.json or projects/*/<shot>.json
    for proj_json in sorted((root / "projects").glob("*/project.json")):
        pdata = json.loads(proj_json.read_text(encoding="utf-8"))
        if pdata.get("schema_version") == 2:
            for s in pdata.get("shots", []):
                if s["id"] == shot_arg:
                    sp = resolve_project_ref(root, proj_json.parent, s["path"], must_exist=True)
                    return sp, pdata["project_id"], proj_json
    raise ValidationError(f"Unable to locate shot '{shot_arg}'")


def _get_blender_version_cached(root: Path) -> str:
    lock_file = root / "reports" / "env_lock.json"
    if lock_file.is_file():
        return str(json.loads(lock_file.read_text(encoding="utf-8"))["versions"]["blender"])
    return str(probe_environment(smoke=False)["versions"]["blender"])


def _build_shot(
    root: Path,
    shot_path: Path,
    project_id: str,
    *,
    clay: bool = False,
    force: bool = False,
    profile: str = "preview",
) -> dict[str, Any]:
    val = validate_v2_shot(root, shot_path, profile=profile)
    shot_id = val["shot_id"]
    bver = _get_blender_version_cached(root)
    ck = compute_shot_cache_key(root, shot_path, blender_version=bver, clay=clay)
    sub_proj = f"{project_id}_clay" if clay else project_id
    build_dir = root / "build" / sub_proj / shot_id

    if not force and is_build_cache_valid(build_dir, shot_id, ck["cache_key"]):
        return {
            "ok": True,
            "shot_id": shot_id,
            "project_id": project_id,
            "cached": True,
            "cache_key": ck["cache_key"],
            "build_dir": str(build_dir),
            "blend_path": str(build_dir / f"{shot_id}.blend"),
            "telemetry_path": str(build_dir / "telemetry.json"),
        }

    res = run_blender_script(
        root / "agent25d" / "backends" / "blender" / "build_shot.py",
        ["--shot", str(shot_path), "--assets-root", str(root / "assets"), "--out-dir", str(build_dir)]
        + (["--clay"] if clay else []),
        blend_file=root / "templates" / "blender" / "shot_base.blend",
    )
    manifest_payload = {
        "shot_id": shot_id,
        "project_id": project_id,
        "shot_path": str(shot_path.relative_to(root)),
        "cache_key": ck["cache_key"],
        "asset_hashes": ck["asset_hashes"],
        "blender_version": bver,
        "clay": clay,
        "elapsed_sec": res["elapsed_sec"],
        "calibration": res["payload"].get("calibration", {}),
    }
    write_build_manifest(build_dir, manifest_payload)
    return {
        "ok": True,
        "shot_id": shot_id,
        "project_id": project_id,
        "cached": False,
        "cache_key": ck["cache_key"],
        "build_dir": str(build_dir),
        "blend_path": str(build_dir / f"{shot_id}.blend"),
        "telemetry_path": str(build_dir / "telemetry.json"),
        "elapsed_sec": res["elapsed_sec"],
        "calibration": res["payload"].get("calibration", {}),
    }


def _cmd_doctor(args: argparse.Namespace, root: Path) -> int:
    report = probe_environment(smoke=args.smoke, repo_root=root if args.write_lock else None)
    _emit(report)
    return EXIT_OK


def _cmd_catalog(args: argparse.Namespace, root: Path) -> int:
    res = get_catalog_index(
        root,
        asset_type=args.type,
        status=args.status,
        verify_hashes=args.verify_hashes,
    )
    _emit(res)
    return EXIT_OK


def _cmd_validate(args: argparse.Namespace, root: Path) -> int:
    res = validate_target(root, Path(args.target), profile=args.profile)
    _emit(res)
    return EXIT_OK


def _cmd_build(args: argparse.Namespace, root: Path) -> int:
    shot_path, proj_id, _ = _resolve_shot_ref(root, args.shot, args.project)
    res = _build_shot(root, shot_path, proj_id, clay=args.clay, force=args.force, profile=args.profile)
    _emit(res)
    return EXIT_OK


def _cmd_preview(args: argparse.Namespace, root: Path) -> int:
    if args.animatic:
        proj_path = resolve_within(root, args.project or args.shot, must_exist=True)
        validate_target(root, proj_path)
        pdata = json.loads(proj_path.read_text(encoding="utf-8"))
        out_dir = root / "renders" / pdata["project_id"] / "preview"
        if args.frames:
            frame_idx = int(args.frames.split(",")[0])
            out_png = out_dir / f"preview_f{frame_idx:04d}.png"
            render_animatic_preview_frame(pdata, frame_idx, out_png, resolution=(960, 540))
            _emit({"ok": True, "backend": "cpu_animatic", "preview_png": str(out_png), "resolution": [960, 540]})
        else:
            res = render_animatic_video(pdata, out_dir, resolution=(480, 270))
            _emit(res)
        return EXIT_OK

    shot_path, proj_id, _ = _resolve_shot_ref(root, args.shot, args.project)
    build_res = _build_shot(root, shot_path, proj_id, clay=args.clay, force=False, profile="preview")
    shot_data = json.loads(shot_path.read_text(encoding="utf-8"))
    total_f = int(shot_data["shot"]["frames"])
    shot_id = shot_data["shot"]["id"]

    if args.frames:
        frames_list = sorted({int(x.strip()) for x in args.frames.split(",") if x.strip()})
    else:
        frames_list = sorted({min(total_f - 1, int(round(i * (total_f - 1) / 3))) for i in range(min(4, total_f))})

    out_dir = root / "renders" / proj_id / "preview" / f"{shot_id}_sample"
    preview_manifest=out_dir/"preview_manifest.json"
    cached_key=None
    if preview_manifest.is_file():
        try:
            cached_key=json.loads(preview_manifest.read_text(encoding="utf-8")).get("build_cache_key")
        except (ValueError,OSError):
            pass
    if cached_key != build_res["cache_key"] and (out_dir/"frames").is_dir():
        # Clear stale samples too, so sampling a different subset cannot reuse old frames later.
        for frame in (out_dir/"frames").glob("frame_*.png"):
            frame.unlink()
    res = run_blender_script(
        root / "agent25d" / "backends" / "blender" / "render_shot.py",
        ["--out-dir", str(out_dir), "--profile", "preview", "--frames", ",".join(str(f) for f in frames_list)],
        blend_file=Path(build_res["blend_path"]),
    )
    preview_manifest.write_text(json.dumps({"build_cache_key":build_res["cache_key"]})+"\n",encoding="utf-8")
    sheet_path = out_dir / f"{shot_id}_preview_sheet.png"
    make_contact_sheet(
        [out_dir / "frames" / f"frame_{f:04d}.png" for f in frames_list],
        [f"f{f:02d}" for f in frames_list],
        sheet_path,
        cols=min(4, len(frames_list)),
        tile_size=(480, 270),
        title=f"Preview: {shot_id}",
    )
    _emit({
        "ok": True,
        "shot_id": shot_id,
        "frames_sampled": frames_list,
        "contact_sheet": str(sheet_path),
        **res["payload"],
    })
    return EXIT_OK


def _cmd_render(args: argparse.Namespace, root: Path) -> int:
    shot_path, proj_id, _ = _resolve_shot_ref(root, args.shot, args.project)
    build_res = _build_shot(root, shot_path, proj_id, clay=False, force=False, profile=args.profile)
    shot_id = build_res["shot_id"]
    out_dir = root / "renders" / proj_id / args.profile / shot_id

    # Invalidate partial frame cache if build cache_key changed
    rm_path = out_dir / "render_manifest.json"
    force_render = args.force
    if rm_path.is_file():
        try:
            old_rm = json.loads(rm_path.read_text(encoding="utf-8"))
        except (ValueError,OSError):
            old_rm = {}
        if old_rm.get("build_cache_key") != build_res["cache_key"]:
            force_render = True
    elif (out_dir/"frames").is_dir():
        # Untracked frames may belong to an obsolete build.
        force_render = True

    r_args = ["--out-dir", str(out_dir), "--profile", args.profile]
    if force_render:
        r_args.append("--force")
    if args.exr:
        r_args.append("--exr")
    res = run_blender_script(
        root / "agent25d" / "backends" / "blender" / "render_shot.py",
        r_args,
        blend_file=Path(build_res["blend_path"]),
    )
    rm_payload = {
        "shot_id": shot_id,
        "project_id": proj_id,
        "profile": args.profile,
        "build_cache_key": build_res["cache_key"],
        **res["payload"],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    rm_path.write_text(json.dumps(rm_payload, indent=2) + "\n", encoding="utf-8")

    # Encode per-shot preview MP4 for quick playback
    if not args.exr:
        ffmpeg, _ = find_ffmpeg_executables()
        mp4_path = out_dir / f"{shot_id}.mp4"
        subprocess.run(
            [
                ffmpeg, "-y", "-framerate", "24",
                "-i", str(out_dir / "frames" / "frame_%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                str(mp4_path),
            ],
            check=True,
            capture_output=True,
        )
        rm_payload["video_path"] = str(mp4_path)

    _emit({"ok": True, **rm_payload})
    return EXIT_OK


def _cmd_inspect(args: argparse.Namespace, root: Path) -> int:
    shot_path, proj_id, _ = _resolve_shot_ref(root, args.shot, args.project)
    shot_data = json.loads(shot_path.read_text(encoding="utf-8"))
    shot_id = shot_data["shot"]["id"]
    build_dir = root / "build" / proj_id / shot_id
    render_dir = root / "renders" / proj_id / args.profile / shot_id
    report_dir = root / "reports" / proj_id / "inspect" / args.profile
    report = inspect_shot_outputs(root, shot_path, build_dir, render_dir, report_dir, profile=args.profile)
    _emit(report)
    return EXIT_OK


def _cmd_assemble(args: argparse.Namespace, root: Path) -> int:
    proj_path = resolve_within(root, args.project, must_exist=True)
    val = validate_v2_project(root, proj_path, profile=args.profile)
    pdata = json.loads(proj_path.read_text(encoding="utf-8"))
    proj_id = pdata["project_id"]
    fps = int(pdata["fps"])
    total_frames = int(pdata["total_frames"])
    exp_w, exp_h = (960, 540) if args.profile == "preview" else (int(pdata["resolution"][0]), int(pdata["resolution"][1]))

    assemble_dir = root / "renders" / proj_id / args.profile / "_assembled"
    seq_dir = assemble_dir / "frames"
    if seq_dir.exists():
        shutil.rmtree(seq_dir)
    seq_dir.mkdir(parents=True, exist_ok=True)

    # Concatenate all shot frames in exact timeline order & collect global audio cues
    global_idx = 0
    all_cues: list[dict[str, Any]] = []
    for s_entry in pdata["shots"]:
        sid = s_entry["id"]
        s_start = int(s_entry["start"])
        s_end = int(s_entry["end_exclusive"])
        s_frames_dir = root / "renders" / proj_id / args.profile / sid / "frames"
        shot_file = resolve_project_ref(root, proj_path.parent, s_entry["path"], must_exist=True)
        shot_json = json.loads(shot_file.read_text(encoding="utf-8"))["shot"]
        events_by_type = {ev["type"]: int(ev["frame"]) for ev in shot_json.get("events", [])}

        for lf in range(s_end - s_start):
            src = s_frames_dir / f"frame_{lf:04d}.png"
            if not src.is_file():
                raise ValidationError(f"Missing rendered frame {src} for shot '{sid}'; run render first")
            dst = seq_dir / f"frame_{global_idx:04d}.png"
            shutil.copy2(src, dst)
            global_idx += 1

        for cue in shot_json.get("audio_cues", []):
            local_f = int(cue["frame"]) if "frame" in cue else events_by_type[cue["event"]]
            all_cues.append({
                "global_frame": s_start + local_f,
                "asset": cue["asset"],
                "gain_db": cue.get("gain_db", 0.0),
            })

    # Mix audio
    amb = pdata.get("ambience_bed", {})
    mus = pdata.get("music_bed", {})
    wav_path = assemble_dir / f"{proj_id}_{args.profile}.wav"
    mix_timeline_audio(
        assets_root=root / "assets",
        total_frames=total_frames,
        fps=fps,
        cues=all_cues,
        out_wav=wav_path,
        ambience_asset=amb.get("asset", "wind_ambience@1"),
        ambience_gain_db=float(amb.get("gain_db", -8.0)),
        music_asset=mus.get("asset", "moonlight_score@1"),
        music_gain_db=float(mus.get("gain_db", -6.0)),
    )

    out_mp4 = (
        resolve_within(root, args.output)
        if args.output
        else (root / "renders" / proj_id / args.profile / f"{proj_id}_{args.profile}.mp4")
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg, _ = find_ffmpeg_executables()
    t0 = time.time()
    subprocess.run(
        [
            ffmpeg, "-y",
            "-framerate", str(fps),
            "-i", str(seq_dir / "frame_%04d.png"),
            "-i", str(wav_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16" if args.profile == "final" else "19",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-shortest",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
    )
    probe_res = verify_video_ffprobe(
        out_mp4,
        expected_width=exp_w,
        expected_height=exp_h,
        expected_fps=fps,
        expected_frames=total_frames,
        require_audio=True,
    )

    _emit({
        "ok": True,
        "project_id": proj_id,
        "profile": args.profile,
        "total_frames": total_frames,
        "resolution": [exp_w, exp_h],
        "fps": fps,
        "audio_cues_count": len(all_cues),
        "audio_wav": str(wav_path),
        "video_path": str(out_mp4),
        "assemble_sec": round(time.time() - t0, 3),
        "ffprobe": probe_res["ffprobe"],
    })
    return EXIT_OK


def _cmd_review(args: argparse.Namespace, root: Path) -> int:
    shot_path, proj_id, _ = _resolve_shot_ref(root, args.shot, args.project)
    sdata = json.loads(shot_path.read_text(encoding="utf-8"))["shot"]
    scores = {
        "drawing_line": args.drawing_line,
        "motion_acting": args.motion_acting,
        "camera_space": args.camera_space,
        "vfx_lighting": args.vfx_lighting,
        "continuity": args.continuity,
        "sound_rhythm": args.sound_rhythm,
    }
    rec = record_review(
        root,
        shot_id=sdata["id"],
        project_id=proj_id,
        frame_range=[0, int(sdata["frames"])],
        evidence_images=args.evidence or [f"reports/{proj_id}/inspect/final/{sdata['id']}_sheet.png"],
        scores=scores,
        blockers=args.blocker or [],
        reviewer=args.reviewer,
        notes=args.notes or "",
        human_confirmation=args.human_confirmation,
    )
    _emit({"ok": True, **rec})
    return EXIT_OK


def _cmd_lip_tracks(args: argparse.Namespace, root: Path) -> int:
    if args.wav:
        wav_path = resolve_within(root, args.wav, must_exist=True)
        track = generate_lip_track_from_wav(wav_path, fps=args.fps)
    else:
        track = generate_lip_track_from_text(args.text or "", fps=args.fps, start_frame=args.start, end_frame=args.end)
    payload = {"ok": True, "fps": args.fps, "track": track}
    if args.out:
        out_p = resolve_within(root, args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        payload["out_path"] = str(out_p)
    _emit(payload)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agent25d", description="Agent25D Pro CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Check Blender, FFmpeg, GPU, and Python dependencies")
    p_doc.add_argument("--smoke", action="store_true")
    p_doc.add_argument("--write-lock", action="store_true")

    p_cat = sub.add_parser("catalog", help="Query approved assets, motions, VFX, cameras, and templates")
    p_cat.add_argument("--type", default=None)
    p_cat.add_argument("--status", default=None)
    p_cat.add_argument("--verify-hashes", action="store_true")

    p_val = sub.add_parser("validate", help="Validate v1 animatic or v2 shot/project JSON")
    p_val.add_argument("target")
    p_val.add_argument("--profile", choices=["preview", "final"], default="preview")

    p_bld = sub.add_parser("build", help="Compile controlled shot scene into standalone .blend")
    p_bld.add_argument("--shot", required=True)
    p_bld.add_argument("--project", default=None)
    p_bld.add_argument("--clay", action="store_true")
    p_bld.add_argument("--force", action="store_true")
    p_bld.add_argument("--profile", choices=["preview", "final"], default="preview")

    p_prv = sub.add_parser("preview", help="Render sampled frames, contact sheet, or v1 CPU animatic")
    p_prv.add_argument("--shot", default=None)
    p_prv.add_argument("--project", default=None)
    p_prv.add_argument("--frames", default="")
    p_prv.add_argument("--clay", action="store_true")
    p_prv.add_argument("--animatic", action="store_true")

    p_rnd = sub.add_parser("render", help="Render resumable frame sequence for shot")
    p_rnd.add_argument("--shot", required=True)
    p_rnd.add_argument("--project", default=None)
    p_rnd.add_argument("--profile", choices=["preview", "final"], default="preview")
    p_rnd.add_argument("--force", action="store_true")
    p_rnd.add_argument("--exr", action="store_true")

    p_ins = sub.add_parser("inspect", help="Run Section 9 engineering QC and generate contact sheet")
    p_ins.add_argument("--shot", required=True)
    p_ins.add_argument("--project", default=None)
    p_ins.add_argument("--profile", choices=["preview", "final"], default="preview")

    p_asm = sub.add_parser("assemble", help="Assemble timeline shots and event audio into verified MP4")
    p_asm.add_argument("--project", required=True)
    p_asm.add_argument("--profile", choices=["preview", "final"], default="preview")
    p_asm.add_argument("--output", default=None)

    p_rev = sub.add_parser("review", help="Record 6-dimension visual review against review schema")
    p_rev.add_argument("--shot", required=True)
    p_rev.add_argument("--project", default=None)
    p_rev.add_argument("--drawing-line", type=float, required=True)
    p_rev.add_argument("--motion-acting", type=float, required=True)
    p_rev.add_argument("--camera-space", type=float, required=True)
    p_rev.add_argument("--vfx-lighting", type=float, required=True)
    p_rev.add_argument("--continuity", type=float, required=True)
    p_rev.add_argument("--sound-rhythm", type=float, required=True)
    p_rev.add_argument("--blocker", action="append", default=[])
    p_rev.add_argument("--evidence", action="append", default=[])
    p_rev.add_argument("--reviewer", default="agent-reviewer")
    p_rev.add_argument("--notes", default="")
    p_rev.add_argument("--human-confirmation", choices=["pending", "confirmed", "rejected"], default="pending")

    p_lip = sub.add_parser("lip-tracks", help="Generate lip-sync track from text or WAV (v1 compat)")
    p_lip.add_argument("--text", default=None)
    p_lip.add_argument("--wav", default=None)
    p_lip.add_argument("--fps", type=int, default=24)
    p_lip.add_argument("--start", type=int, default=0)
    p_lip.add_argument("--end", type=int, default=None)
    p_lip.add_argument("--out", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    root = find_repo_root()
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "doctor": _cmd_doctor,
        "catalog": _cmd_catalog,
        "validate": _cmd_validate,
        "build": _cmd_build,
        "preview": _cmd_preview,
        "render": _cmd_render,
        "inspect": _cmd_inspect,
        "assemble": _cmd_assemble,
        "review": _cmd_review,
        "lip-tracks": _cmd_lip_tracks,
    }
    try:
        return handlers[args.command](args, root)
    except Agent25DError as exc:
        sys.stderr.write(f"[agent25d] ERROR ({exc.error_code}): {exc.message}\n")
        _emit(exc.to_dict())
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
