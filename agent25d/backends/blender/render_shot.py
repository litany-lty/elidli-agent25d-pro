"""Batch resumable frame renderer for compiled Agent25D .blend shots.

Run inside Blender:
  blender -b <shot>.blend --python-exit-code 2 -P render_shot.py -- \
    --out-dir renders/benchmark/preview/s04_strike --profile preview [--frames 0,14,26,42] [--force] [--exr]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import bpy

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.npr_shaders import configure_eevee_anime_scene


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--profile", choices=["preview", "final"], default="preview")
    parser.add_argument("--frames", type=str, default="")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--exr", action="store_true")
    args = parser.parse_args(argv)

    scene = bpy.context.scene
    if args.profile == "preview":
        w, h, spp = 960, 540, 12
    else:
        w, h, spp = 1920, 1080, 24

    configure_eevee_anime_scene(scene, width=w, height=h, samples=spp, fps=24)
    if args.exr:
        scene.render.image_settings.file_format = "OPEN_EXR"
        ext = "exr"
    else:
        scene.render.image_settings.file_format = "PNG"
        ext = "png"

    start_f = int(scene.frame_start)
    end_f = int(scene.frame_end)
    if args.frames.strip():
        target_frames = sorted({int(x.strip()) for x in args.frames.split(",") if x.strip()})
    else:
        target_frames = list(range(start_f, end_f + 1))

    frames_dir = args.out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    rendered: list[int] = []
    skipped: list[int] = []
    t0 = time.time()
    for f in target_frames:
        out_file = frames_dir / f"frame_{f:04d}.{ext}"
        if out_file.is_file() and out_file.stat().st_size > 1024 and not args.force:
            skipped.append(f)
            continue
        scene.frame_set(f)
        scene.render.filepath = str(out_file)
        bpy.ops.render.render(write_still=True)
        rendered.append(f)

    elapsed = round(time.time() - t0, 3)
    sec_per_frame = round(elapsed / len(rendered), 3) if rendered else 0.0
    summary = {
        "profile": args.profile,
        "resolution": [w, h],
        "samples": spp,
        "total_requested": len(target_frames),
        "rendered_count": len(rendered),
        "skipped_cached_count": len(skipped),
        "rendered_frames": rendered,
        "elapsed_sec": elapsed,
        "sec_per_frame": sec_per_frame,
        "frames_dir": str(frames_dir),
    }
    print("AGENT25D_JSON:" + json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
