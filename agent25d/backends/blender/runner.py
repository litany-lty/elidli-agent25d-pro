"""Safe subprocess runner and environment probe for Blender 5.3+ & FFmpeg."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from agent25d.errors import EnvironmentError


def find_blender_executable() -> str:
    """Locate Blender binary from PATH or standard macOS install locations."""
    env_bin = os.environ.get("AGENT25D_BLENDER")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    for candidate in (
        shutil.which("blender"),
        "/opt/homebrew/bin/blender",
        "/Applications/Blender.app/Contents/MacOS/Blender",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    raise EnvironmentError("Blender executable not found on PATH or /Applications/Blender.app")


def find_ffmpeg_executables() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    ffprobe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    if not Path(ffmpeg).is_file() or not Path(ffprobe).is_file():
        raise EnvironmentError(
            "FFmpeg / ffprobe executables are required",
            details={"ffmpeg": ffmpeg, "ffprobe": ffprobe},
        )
    return ffmpeg, ffprobe


def run_blender_script(
    script_path: Path,
    args: list[str] | None = None,
    *,
    blend_file: Path | None = None,
    factory_startup: bool = True,
    timeout: int = 1800,
) -> dict[str, Any]:
    """Run a Python script inside headless Blender and parse JSON marker output if present."""
    blender = find_blender_executable()
    cmd = [blender, "-b"]
    if blend_file is not None:
        cmd.append(str(blend_file))
    elif factory_startup:
        cmd.append("--factory-startup")
    cmd.extend(["--python-exit-code", "2", "-P", str(script_path)])
    if args:
        cmd.append("--")
        cmd.extend(args)

    t0 = time.time()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    elapsed = time.time() - t0
    if proc.returncode != 0:
        raise EnvironmentError(
            f"Blender exited with code {proc.returncode} running {script_path.name}",
            details={
                "returncode": proc.returncode,
                "cmd": cmd,
                "stdout_tail": proc.stdout[-1500:],
                "stderr_tail": proc.stderr[-1500:],
            },
        )

    payload: dict[str, Any] = {}
    for line in proc.stdout.splitlines():
        if line.startswith("AGENT25D_JSON:"):
            payload = json.loads(line[len("AGENT25D_JSON:") :])
    return {
        "elapsed_sec": round(elapsed, 3),
        "payload": payload,
        "stdout_tail": proc.stdout[-800:],
    }


def probe_environment(smoke: bool = False, repo_root: Path | None = None) -> dict[str, Any]:
    """Check Blender, FFmpeg, GPU/Metal, Python deps, and optionally run 540p/1080p smoke render."""
    blender = find_blender_executable()
    ffmpeg, ffprobe = find_ffmpeg_executables()

    ffmpeg_ver = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]
    ffprobe_ver = subprocess.run([ffprobe, "-version"], capture_output=True, text=True, check=True).stdout.splitlines()[0]

    py_mods: dict[str, str] = {}
    for mod in ("PIL", "jsonschema", "numpy", "scipy"):
        try:
            m = __import__(mod)
            py_mods[mod] = getattr(m, "__version__", "installed")
        except Exception as exc:
            raise EnvironmentError(f"Required Python package missing: {mod}") from exc

    smoke_flag = "1" if smoke else "0"
    probe_expr = f"""
import bpy, json, os, sys, tempfile, time, shutil
s = bpy.context.scene
engines = [i.identifier for i in s.render.bl_rna.properties["engine"].enum_items]
prefs = bpy.context.preferences.addons.get("cycles")
devices = []
if prefs:
    cp = prefs.preferences
    cp.get_devices()
    devices = [{{"name": d.name, "type": d.type, "use": bool(d.use)}} for d in cp.devices]
act = bpy.data.actions.new("_probe")
info = {{
    "blender_version": list(bpy.app.version),
    "blender_version_str": bpy.app.version_string,
    "blender_python": sys.version.split()[0],
    "render_engines": engines,
    "has_shader_to_rgb": hasattr(bpy.types, "ShaderNodeShaderToRGB"),
    "has_grease_pencil_v3": hasattr(bpy.data, "grease_pencils"),
    "has_compositor_node_tree": hasattr(s, "compositing_node_group"),
    "slotted_actions": hasattr(act, "layers") and hasattr(act, "slots"),
    "devices": devices,
}}
if "{smoke_flag}" == "1":
    tmp = tempfile.mkdtemp(prefix="agent25d_smoke_")
    try:
        s.render.engine = "BLENDER_EEVEE"
        smoke_results = {{}}
        for label, rx, ry, spp in [("540p", 960, 540, 16), ("1080p", 1920, 1080, 32)]:
            s.render.resolution_x = rx
            s.render.resolution_y = ry
            s.render.resolution_percentage = 100
            s.eevee.taa_render_samples = spp
            out = os.path.join(tmp, f"smoke_{{label}}.png")
            s.render.filepath = out
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            dt = time.time() - t0
            smoke_results[label] = {{
                "resolution": [rx, ry],
                "samples": spp,
                "render_sec": round(dt, 3),
                "bytes": os.path.getsize(out),
            }}
        info["smoke"] = smoke_results
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
print("AGENT25D_PROBE:" + json.dumps(info))
"""
    proc = subprocess.run(
        [blender, "-b", "--factory-startup", "--python-exit-code", "2", "--python-expr", probe_expr],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise EnvironmentError(
            "Blender environment probe failed",
            details={"stderr": proc.stderr[-1200:], "stdout": proc.stdout[-1200:]},
        )

    blender_info: dict[str, Any] = {}
    for line in proc.stdout.splitlines():
        if line.startswith("AGENT25D_PROBE:"):
            blender_info = json.loads(line[len("AGENT25D_PROBE:") :])
            break
    if not blender_info:
        raise EnvironmentError("Blender probe did not emit AGENT25D_PROBE marker")

    ver_tuple = tuple(blender_info["blender_version"])
    if ver_tuple < (5, 3, 0):
        raise EnvironmentError(f"Blender >= 5.3.0 required, found {ver_tuple}")

    report: dict[str, Any] = {
        "ok": True,
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "executables": {
            "blender": blender,
            "ffmpeg": ffmpeg,
            "ffprobe": ffprobe,
        },
        "versions": {
            "blender": blender_info["blender_version_str"],
            "ffmpeg": ffmpeg_ver,
            "ffprobe": ffprobe_ver,
            "python_packages": py_mods,
        },
        "blender_capabilities": blender_info,
        "generative_video_models_used": False,
        "license_notes": {
            "blender": "GPL-3.0",
            "ffmpeg": "GPL/LGPL (local Homebrew build)",
            "assets": "100% original procedural / authored assets under CC0-1.0",
        },
    }

    if repo_root is not None:
        reports_dir = repo_root / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "env_lock.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return report
