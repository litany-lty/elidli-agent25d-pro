"""Build templates/blender/shot_base.blend template scene."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent25d.backends.blender.npr_shaders import build_shot_compositor, configure_eevee_anime_scene


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_eevee_anime_scene(scene, width=1920, height=1080, samples=32, fps=24)
    build_shot_compositor(scene, glare_strength=0.45, glare_threshold=1.15)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out))
    print("AGENT25D_TEMPLATE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
