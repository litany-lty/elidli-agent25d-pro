#!/usr/bin/env bash
# Build and inspect a candidate without changing the registered assets or final videos.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
NAME="${1:-lookdev_v3}"
if [[ ! "$NAME" =~ ^lookdev_v[0-9]+(_[a-zA-Z0-9]+)?$ ]]; then
  echo "Candidate name must match lookdev_v<number>[_suffix]" >&2; exit 2
fi
A="$ROOT/build/$NAME/assets"
B="$ROOT/build/$NAME/s04_strike"
R="$ROOT/renders/$NAME"
mkdir -p "$A/motions" "$B" "$R" "$ROOT/reports/$NAME"
cp -p "$ROOT/assets/motions/actions_lib.blend" "$A/motions/actions_lib.blend"
python3 -m agent25d.backends.blender.textures --assets-root "$A"
blender -b --factory-startup --python-exit-code 2 -P agent25d/backends/blender/assets/build_characters.py -- --assets-root "$A"
if [[ "${AGENT25D_REBUILD_MOTIONS:-0}" == "1" ]]; then
  blender -b --factory-startup --python-exit-code 2 -P agent25d/backends/blender/assets/build_motions.py -- --assets-root "$A"
fi
blender -b --factory-startup --python-exit-code 2 -P agent25d/backends/blender/assets/build_environment.py -- --assets-root "$A"
blender -b --factory-startup --python-exit-code 2 -P agent25d/backends/blender/assets/render_m1_lookdev.py -- --assets-root "$A" --out-dir "$R" --hero-only
blender -b --factory-startup --python-exit-code 2 -P agent25d/backends/blender/build_shot.py -- --shot "$ROOT/projects/benchmark/s04_strike.json" --assets-root "$A" --out-dir "$B"
blender -b "$B/s04_strike.blend" --python-exit-code 2 -P agent25d/backends/blender/render_shot.py -- --out-dir "$R/s04_strike" --profile final --frames 0,16,22,26,28,38,59 --force
echo "Candidate renders: $R"
