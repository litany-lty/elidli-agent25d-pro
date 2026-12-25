"""CPU Pillow layered compositor for v0.1.0 animatic projects (schema_version = 1)."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageColor, ImageDraw

from agent25d.backends.blender.runner import find_ffmpeg_executables
from agent25d.backends.cpu_animatic.lip_tracks import sample_mouth_state


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _eval_keyframes(kf_dict: dict[str, Any], frame: int, defaults: dict[str, float]) -> dict[str, float]:
    out = dict(defaults)
    for prop, pts in kf_dict.items():
        if not pts:
            continue
        pts_sorted = sorted(pts, key=lambda p: int(p["frame"]))
        if frame <= int(pts_sorted[0]["frame"]):
            out[prop] = float(pts_sorted[0]["value"])
            continue
        if frame >= int(pts_sorted[-1]["frame"]):
            out[prop] = float(pts_sorted[-1]["value"])
            continue
        for i in range(len(pts_sorted) - 1):
            f0, v0 = int(pts_sorted[i]["frame"]), float(pts_sorted[i]["value"])
            f1, v1 = int(pts_sorted[i + 1]["frame"]), float(pts_sorted[i + 1]["value"])
            if f0 <= frame <= f1:
                t = (frame - f0) / max(1, f1 - f0)
                out[prop] = _lerp(v0, v1, t)
                break
    return out


def _compose_transform(parent_tf: dict[str, float], local_tf: dict[str, float]) -> dict[str, float]:
    ang = math.radians(parent_tf["rotation"])
    ca, sa = math.cos(ang), math.sin(ang)
    lx = local_tf["x"] * parent_tf["scale"]
    ly = local_tf["y"] * parent_tf["scale"]
    wx = parent_tf["x"] + lx * ca - ly * sa
    wy = parent_tf["y"] + lx * sa + ly * ca
    return {
        "x": wx,
        "y": wy,
        "rotation": parent_tf["rotation"] + local_tf["rotation"],
        "scale": parent_tf["scale"] * local_tf["scale"],
        "opacity": parent_tf["opacity"] * local_tf["opacity"],
    }


def _expand_clips(data: dict[str, Any]) -> list[dict[str, Any]]:
    clips = data.get("clips", {})
    expanded: list[dict[str, Any]] = []
    for layer in data["layers"]:
        if layer["kind"] != "clip_ref":
            expanded.append(layer)
            continue
        clip_layers = clips.get(layer["clip"], [])
        offset = int(layer.get("start", 0))
        parent_override = layer.get("parent")
        for idx, cl in enumerate(clip_layers):
            c_copy = json.loads(json.dumps(cl))
            c_copy["id"] = f"{layer['id']}__{cl['id']}_{idx}"
            if cl.get("parent"):
                c_copy["parent"] = f"{layer['id']}__{cl['parent']}_{idx}"
            elif parent_override:
                c_copy["parent"] = parent_override
            if "keyframes" in c_copy:
                shifted = {}
                for prop, pts in c_copy["keyframes"].items():
                    shifted[prop] = [{"frame": int(p["frame"]) + offset, "value": p["value"]} for p in pts]
                c_copy["keyframes"] = shifted
            if "start" in layer:
                c_copy.setdefault("start", layer["start"])
            if "end_exclusive" in layer:
                c_copy.setdefault("end_exclusive", layer["end_exclusive"])
            expanded.append(c_copy)
    return expanded


def _parse_rgba(col_str: str, opacity: float) -> tuple[int, int, int, int]:
    rgb = ImageColor.getrgb(col_str)
    return (rgb[0], rgb[1], rgb[2], max(0, min(255, int(round(255 * opacity)))))


def _transform_points(pts: list[tuple[float, float]], tf: dict[str, float], cam: dict[str, float], parallax: float, sx: float, sy: float) -> list[tuple[float, float]]:
    ang = math.radians(tf["rotation"])
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for px, py in pts:
        rx = (px * tf["scale"]) * ca - (py * tf["scale"]) * sa + tf["x"] - cam["x"] * parallax
        ry = (px * tf["scale"]) * sa + (py * tf["scale"]) * ca + tf["y"] - cam["y"] * parallax
        out.append((rx * sx, ry * sy))
    return out


def render_animatic_frame(
    data: dict[str, Any],
    frame: int,
    *,
    resolution: tuple[int, int] | None = None,
) -> Image.Image:
    """Render a single v1 animatic frame onto a Pillow RGBA/RGB canvas."""
    base_w, base_h = int(data["resolution"][0]), int(data["resolution"][1])
    out_w, out_h = resolution if resolution else (base_w, base_h)
    sx, sy = out_w / float(base_w), out_h / float(base_h)

    bg_col = ImageColor.getrgb(data.get("background_color", "#0D1526"))
    canvas = Image.new("RGBA", (out_w, out_h), (*bg_col[:3], 255))

    cam = _eval_keyframes(data.get("camera_keyframes", {}), frame, {"x": 0.0, "y": 0.0, "zoom": 1.0})
    layers = _expand_clips(data)
    layer_by_id = {l["id"]: l for l in layers}
    lip_tracks = data.get("lip_tracks", {})

    tf_cache: dict[str, dict[str, float]] = {}

    def get_world_tf(lid: str) -> dict[str, float]:
        if lid in tf_cache:
            return tf_cache[lid]
        layer = layer_by_id[lid]
        local = _eval_keyframes(
            layer.get("keyframes", {}),
            frame,
            {"x": 0.0, "y": 0.0, "rotation": 0.0, "scale": 1.0, "opacity": 1.0},
        )
        pid = layer.get("parent")
        if pid and pid in layer_by_id:
            world = _compose_transform(get_world_tf(pid), local)
        else:
            world = local
        tf_cache[lid] = world
        return world

    ordered = sorted(layers, key=lambda l: int(l.get("z_index", 0)))
    for layer in ordered:
        s_f = int(layer.get("start", 0))
        e_f = int(layer.get("end_exclusive", int(data["frames"])))
        if not (s_f <= frame < e_f):
            continue
        kind = layer["kind"]
        if kind == "group":
            continue
        tf = get_world_tf(layer["id"])
        if tf["opacity"] <= 0.01:
            continue
        parallax = float(layer.get("parallax", 1.0))
        rgba = _parse_rgba(layer.get("color", "#D8E8FF"), tf["opacity"])

        overlay = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        if kind == "rect":
            w, h = layer.get("size", [80, 40])
            hw, hh = w * 0.5, h * 0.5
            pts = _transform_points([(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)], tf, cam, parallax, sx, sy)
            draw.polygon(pts, fill=rgba)
        elif kind == "circle":
            w, h = layer.get("size", [40, 40])
            cx, cy = _transform_points([(0, 0)], tf, cam, parallax, sx, sy)[0]
            rx = w * 0.5 * tf["scale"] * sx
            ry = h * 0.5 * tf["scale"] * sy
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba)
        elif kind == "polygon":
            raw_pts = [(float(p[0]), float(p[1])) for p in layer.get("points", [])]
            if len(raw_pts) >= 3:
                pts = _transform_points(raw_pts, tf, cam, parallax, sx, sy)
                draw.polygon(pts, fill=rgba)
        elif kind == "line":
            raw_pts = [(float(p[0]), float(p[1])) for p in layer.get("points", [])]
            if len(raw_pts) >= 2:
                pts = _transform_points(raw_pts, tf, cam, parallax, sx, sy)
                draw.line(pts, fill=rgba, width=max(1, int(round(3 * tf["scale"] * sx))))
        elif kind == "text":
            cx, cy = _transform_points([(0, 0)], tf, cam, parallax, sx, sy)[0]
            draw.text((cx, cy), str(layer.get("text", "")), fill=rgba)

        # Optional lip-sync mouth overlay
        mtrack = layer.get("mouth_track")
        if mtrack and mtrack in lip_tracks:
            state = sample_mouth_state(lip_tracks[mtrack], frame)
            cx, cy = _transform_points([(0, 0)], tf, cam, parallax, sx, sy)[0]
            mh_map = {"closed": (10, 2), "narrow": (6, 6), "wide": (14, 5), "open": (12, 10)}
            mw, mh = mh_map[state]
            draw.ellipse(
                [cx - mw * sx, cy - mh * sy, cx + mw * sx, cy + mh * sy],
                fill=(220, 95, 105, rgba[3]),
                outline=(20, 15, 22, rgba[3]),
            )

        canvas = Image.alpha_composite(canvas, overlay)

    return canvas.convert("RGB")


def render_animatic_preview_frame(
    data: dict[str, Any],
    frame: int,
    out_path: Path,
    *,
    resolution: tuple[int, int] = (960, 540),
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = render_animatic_frame(data, frame, resolution=resolution)
    img.save(out_path, "PNG")
    return out_path


def render_animatic_video(
    data: dict[str, Any],
    out_dir: Path,
    *,
    resolution: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Render all frames of a v1 animatic project and encode MP4 via FFmpeg."""
    total_frames = int(data["frames"])
    fps = int(data["fps"])
    res = resolution if resolution else (int(data["resolution"][0]), int(data["resolution"][1]))
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    for f in range(total_frames):
        img = render_animatic_frame(data, f, resolution=res)
        img.save(frames_dir / f"frame_{f:04d}.png", "PNG")

    ffmpeg, _ = find_ffmpeg_executables()
    mp4_path = out_dir / f"{data['project_id']}.mp4"
    subprocess.run(
        [
            ffmpeg, "-y", "-framerate", str(fps),
            "-i", str(frames_dir / "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
            str(mp4_path),
        ],
        check=True,
        capture_output=True,
    )
    return {
        "ok": True,
        "project_id": data["project_id"],
        "frames": total_frames,
        "fps": fps,
        "resolution": list(res),
        "frames_dir": str(frames_dir),
        "video_path": str(mp4_path),
    }
