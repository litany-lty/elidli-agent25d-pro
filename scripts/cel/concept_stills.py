"""Render the three shot-registered character-art proofs for Moon Courtyard.

Run from the project root: python3 -m scripts.cel.concept_stills
Registration uses the existing 1280 by 720 stage and the film's shot cameras.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageDraw, ImageFilter

from . import actors
from . import render as film

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "assets/characters/cel_duel_concept_v1"
OUTPUT = ROOT / "renders/candidates/cel_duel_concept_v1"
SIZE = (1920, 1080)
KEYS = {"s02_f018": ("s02", 18), "s03_f012": ("s03", 12), "s04_f026": ("s04", 26)}
SOURCES = json.loads((ART / "art_sources.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def artwork(image_id: str) -> Image.Image:
    record = SOURCES["images"][image_id]
    source = ART / record["file"]
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != record["sha256"]:
            raise ValueError(f"Source bytes differ from the registered art: {source}")
        stream.seek(0)
        with Image.open(stream) as image:
            return image.convert("RGBA")


def drawing(name: str) -> Image.Image:
    cel = SOURCES["cels"][name]
    tile = artwork(cel["image"]).crop(cel["rect"])
    if "matte" not in cel:
        # Suppress near-invisible speckles in the transparent gutters of the new sheets.
        tile.putalpha(tile.getchannel("A").point([0 if n <= 3 else n for n in range(256)]))
        return tile
    svg = ElementTree.parse(ART / cel["matte"]).getroot()
    # Preserve the original coordinate system while supersampling only the matte.
    width, height = tile.size
    if svg.get("viewBox") != f"0 0 {width} {height}":
        raise ValueError(f"Matte and source panel disagree: {name}")
    large = (width * 3, height * 3)
    svg.set("width", str(large[0]))
    svg.set("height", str(large[1]))
    mask = film.raster(ElementTree.tostring(svg, encoding="unicode"), large).getchannel("A")
    tile.putalpha(mask.resize(tile.size, Image.Resampling.LANCZOS))
    return tile


def register(name, factor, anchor, target, camera, size):
    """Uniform scale and translation only. Return the cel and its projected soles."""
    zoom, ox, oy = camera
    screen = size[0] / film.W
    scale = factor * zoom * screen
    x = round((target[0] * zoom + ox) * screen - anchor[0] * scale)
    y = round((target[1] * zoom + oy) * screen - anchor[1] * scale)
    source = drawing(name)
    source = source.resize((round(source.width * scale), round(source.height * scale)),
                           Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", size)
    layer.alpha_composite(source, (x, y))
    feet = [(x + px * scale, y + py * scale) for px, py in SOURCES["cels"][name].get("feet", [])]
    return layer, feet


def blade_pass(frame, size, camera):
    """The original guard and tip positions control both photographed blade centerlines."""
    positions = actors.anchors(frame)
    pieces = []
    for who, width, metal, edge in (("kurogane", 5.8, "#594252", "#bd8994"),
                                    ("kaze", 2.8, "#96b3c2", "#e5f1ec")):
        base, tip = positions[who + "_blade"]
        dx, dy = tip[0] - base[0], tip[1] - base[1]
        length, angle = math.hypot(dx, dy), math.degrees(math.atan2(dy, dx))
        shape = actors.path(f"M-1 {-width:.2f} Q{length*.56:.2f} {-width*1.05:.2f} "
                            f"{length:.2f} 0 Q{length*.66:.2f} {width*.87:.2f} -1 {width:.2f}Z",
                            metal, "#1b2836", .85)
        light = actors.path(f"M0 {-width*.78:.2f} Q{length*.56:.2f} {-width*.94:.2f} "
                            f"{length:.2f} 0 Q{length*.61:.2f} {-width*.25:.2f} 0 {-width*.24:.2f}Z",
                            edge)
        pieces.append(actors.at(*base, [shape, light], f"rotate({angle:.6f})"))
    # The final layout adds its spark strokes after the two actors.
    clean = actors.duel(frame, "A", fx=False)
    lit = actors.duel(frame, "A", fx=True)
    if not lit.startswith(clean):
        raise ValueError("The shot's effect layer has changed")
    pieces.append(lit[len(clean):])
    zoom, ox, oy = camera
    content = film.header(size) + film.group("".join(pieces), ox, oy, zoom) + "</svg>"
    return film.raster(content, size)


def ground_shadows(plate, actors_feet, size, zoom):
    mask = Image.new("L", size)
    brush = ImageDraw.Draw(mask)
    unit = size[0] / film.W * zoom
    for feet in actors_feet:
        if not feet:
            continue
        center = sum(x for x, _ in feet) / len(feet)
        floor = max(y for _, y in feet)
        brush.ellipse((center-86*unit, floor, center+82*unit, floor+5*unit), fill=48)
        for x, y in feet:
            brush.ellipse((x-31*unit, y-2*unit, x+31*unit, y+3*unit), fill=119)
    shade = mask.filter(ImageFilter.GaussianBlur(2.2*unit))
    return Image.composite(Image.new("RGB", size, "#04131e"), plate, shade)


def frame_image(key, size=SIZE):
    shot, frame = KEYS[key]
    zoom, cx, cy = film.camera(shot, frame, False)
    camera = (zoom, film.W / 2 - cx * zoom, film.H / 2 - cy * zoom)
    background = film.camera_plate(shot, frame, size, camera)
    cels = SOURCES["cels"]
    subjects = []
    if shot == "s02":
        cel = cels["kaze_resolve"]
        subjects.append(register("kaze_resolve", cel["layout_units_per_pixel"],
                                 cel["eye"], cel["layout_eye"], camera, size))
    elif shot == "s03":
        cel = cels["kaze_passing"]
        hip = actors.pose("kaze", frame, "dash")[0]
        planted = actors.anchors(frame, "dash")["kaze_rear_foot"]
        target = (hip[0] + film.run_travel()[frame], planted[1])
        subjects.append(register("kaze_passing", cel["layout_units_per_pixel"],
                                 (cel["hip_x"], cel["floor_y"]), target, camera, size))
    else:
        positions = actors.anchors(frame)
        for who in ("kurogane", "kaze"):
            name = who + "_contact"
            cel = cels[name]
            target = positions[who + "_blade"][0]
            floor = positions[who + "_foot"][1]
            scale = (floor - target[1]) / (cel["floor_y"] - cel["guard"][1])
            subjects.append(register(name, scale, cel["guard"], target, camera, size))
    background = ground_shadows(background, [feet for _, feet in subjects], size, zoom)
    picture = background.convert("RGBA")
    if shot == "s04":
        picture.alpha_composite(blade_pass(frame, size, camera))
    for layer, _ in subjects:
        picture.alpha_composite(layer)
    return picture.convert("RGB")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", nargs="+", choices=KEYS, default=list(KEYS))
    parser.add_argument("--export-cels", action="store_true",
                        help="Also save the four isolated RGBA drawings used in these proofs")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Stage all requested stills before publishing any of them.
    with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
        staging = Path(tmp)
        for key in dict.fromkeys(args.keys):
            frame_image(key).save(staging / f"{key}.png")
        if args.export_cels:
            (staging / "cels").mkdir()
            for name in SOURCES["cels"]:
                drawing(name).save(staging / "cels" / f"{name}.png")
        for source in sorted(staging.rglob("*.png")):
            destination = OUTPUT / source.relative_to(staging)
            destination.parent.mkdir(exist_ok=True)
            os.replace(source, destination)
            print(destination)


if __name__ == "__main__":
    main()
