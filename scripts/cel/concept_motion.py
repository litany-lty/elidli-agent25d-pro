"""Full-prop model cels, the S02 reaction and the S04 contact excerpt.

Run from the project root with python3 -m scripts.cel.concept_motion.
The two PNG exports are the full character and prop together, even when opened
without a shot or a compositor. Intermediate body-only drawings live in v1.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import subprocess
import tempfile
import zipfile
from xml.etree import ElementTree as ET
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import actors
from . import concept_stills as art
from . import render as film

ROOT = art.ROOT
RIG_FILE = ROOT / "assets/characters/cel_duel_concept_v2/contact_rig.json"
RIG = json.loads(RIG_FILE.read_text(encoding="utf-8"))
OUT = ROOT / "renders/candidates/cel_duel_concept_v2"
SIZE = (1920, 1080)
CONTACT = RIG["source_key"]
CAST = ("kurogane", "kaze")
FACE_RECTS = ((0, 0, 835, 469), (837, 0, 1672, 469),
              (0, 472, 835, 941), (837, 472, 1672, 941))
cv2.setNumThreads(1)


def cam(shot, f):
    z, cx, cy = film.camera(shot, f, False)
    return z, film.W * .5 - cx * z, film.H * .5 - cy * z


def project(p, camera, size):
    z, ox, oy = camera
    return (np.asarray(p) * z + [ox, oy]) * (size[0] / film.W)


def angle(vector):
    return math.atan2(vector[1], vector[0])


def rotate(points, radians):
    c, s = math.cos(radians), math.sin(radians)
    return points @ np.array([[c, s], [-s, c]])


def turn(a, b):
    return (angle(b) - angle(a) + math.pi) % (2 * math.pi) - math.pi


def source_scale(who):
    cel = art.SOURCES["cels"][who + "_contact"]
    pos = actors.anchors(CONTACT)
    return ((pos[who + "_foot"][1] - pos[who + "_blade"][0][1]) /
            (cel["floor_y"] - cel["guard"][1]))


def blade_layer(size, base, tip, width, who):
    """One transparent prop. Width and both endpoints are already in output pixels."""
    base, tip = np.asarray(base), np.asarray(tip)
    axis = tip - base
    length = np.linalg.norm(axis)
    unit = axis / length
    perp = np.array([-unit[1], unit[0]])
    rim = width + 4
    low = np.maximum(0, np.floor(np.minimum(base, tip) - rim).astype(int))
    high = np.minimum(size, np.ceil(np.maximum(base, tip) + rim).astype(int) + 1)
    result = Image.new("RGBA", size)
    if np.any(high <= low):
        return result
    aa = 3
    # The blade is painted beneath the brass guard, including a short hidden overlap.
    base_local = base - low
    def local(x, y):
        return base_local + x * unit + y * perp
    ts = np.linspace(0., 1., 32)[:, None]
    def curve(a, b, c):
        return (1 - ts)**2 * local(*a) + 2*(1-ts)*ts*local(*b) + ts**2*local(*c)
    def points(a):
        return np.rint(a * aa * 16).astype(np.int32)
    bounds = (high - low) * aa
    tile = np.zeros((bounds[1], bounds[0], 4), dtype=np.uint8)
    metal, light = ((149, 178, 194, 255), (231, 244, 239, 255)) if who == "kaze" else (
        (102, 75, 92, 255), (221, 175, 183, 255))
    back = -width * .8
    top = curve((back, -width), (.56*length, -1.05*width), (length, 0))
    bottom = curve((length, 0), (.66*length, .87*width), (back, width))
    outline = points(np.vstack([top, bottom]))
    cv2.fillPoly(tile, [outline], metal, shift=4)
    cv2.polylines(tile, [outline], True, (30, 43, 55, 255),
                  thickness=max(1, round(width*.22*aa)), shift=4)
    lit = curve((back, -.75*width), (.56*length, -.93*width), (length-.35, 0))
    inside = curve((length-.35, 0), (.63*length, -.15*width), (back, -.20*width))
    cv2.fillPoly(tile, [points(np.vstack([lit, inside]))], light, shift=4)
    # Downsample the transparent prop in premultiplied light to avoid dark matte seams.
    small = Image.fromarray(tile).resize(tuple(high-low), Image.Resampling.LANCZOS)
    result.alpha_composite(small, tuple(low))
    return result


@lru_cache(maxsize=2)
def model(who):
    return art.drawing(who + "_contact")


def model_layers(who):
    cel = art.SOURCES["cels"][who + "_contact"]
    body = model(who)
    guard = np.asarray(cel["guard"], dtype=float)
    start, end = np.array(actors.anchors(CONTACT)[who + "_blade"])
    factor = source_scale(who)
    tip = guard + (end - start) / factor
    left = np.floor(np.minimum([0, 0], tip) - 12).astype(int)
    right = np.ceil(np.maximum(body.size, tip) + 12).astype(int)
    size = tuple(right-left)
    blade = blade_layer(size, guard-left, tip-left, (2.8 if who == "kaze" else 5.8)/factor, who)
    figure = Image.new("RGBA", size)
    figure.alpha_composite(body, tuple(-left))
    composite = Image.alpha_composite(blade, figure)
    bbox = composite.getchannel("A").getbbox()
    extent = (bbox[0]-28,bbox[1]-28,bbox[2]+28,bbox[3]+28)
    offset = -left - np.array(extent[:2])
    return figure.crop(extent), blade.crop(extent), {"guard": list(guard+offset), "tip": list(tip+offset)}


def save_canvas(path, who, body, prop, merged):
    """OpenRaster places the topmost layer first. Both layers are visible on opening."""
    root = ET.Element("image", {"version":"0.0.3", "w":str(merged.width), "h":str(merged.height),
                                "name":who.capitalize(), "xres":"72", "yres":"72"})
    stack = ET.SubElement(root, "stack")
    def png(im):
        with io.BytesIO() as stream:
            im.save(stream, format="PNG")
            return stream.getvalue()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mimetype", "image/openraster", compress_type=zipfile.ZIP_STORED)
        for image, name, src in ((body,"人物、手与刀柄","data/body.png"),(prop,"刀身","data/blade.png")):
            box = image.getchannel("A").getbbox()
            ET.SubElement(stack, "layer", {"name":name,"src":src,"x":str(box[0]),"y":str(box[1]),
                                           "visibility":"visible","opacity":"1.0","composite-op":"svg:src-over"})
            archive.writestr(src, png(image.crop(box)))
        archive.writestr("stack.xml", ET.tostring(root, encoding="utf-8", xml_declaration=True))
        archive.writestr("mergedimage.png", png(merged))
        thumb = merged.copy()
        thumb.thumbnail((256,256),Image.Resampling.LANCZOS)
        archive.writestr("Thumbnails/thumbnail.png", png(thumb))


def stage_pose(who, frame):
    h, s, chin, lift, _, _, _, _ = actors.pose(who, frame, "A")
    base, tip = np.asarray(actors.anchors(frame)[who + "_blade"])
    return np.array(actors.world(who, h)), np.array(actors.world(who, s)), chin, lift, base, tip


def ease(value):
    v = np.clip(value, 0., 1.)
    return v*v*(3.-2.*v)


def twist(vectors, radians):
    c, s = np.cos(radians), np.sin(radians)
    x, y = vectors.T
    return np.column_stack((x*c-y*s, x*s+y*c))


class ContactRig:
    def __init__(self, who):
        self.who = who
        self.profile = RIG["characters"][who]
        self.scale = source_scale(who)
        self.guard = np.asarray(art.SOURCES["cels"][who+"_contact"]["guard"])
        self.base_pose = stage_pose(who, CONTACT)
        self.image = model(who)
        self.premultiplied = np.asarray(self.image.convert("RGBa"))
        # Grid lines pass through the painted guard. The two triangle edges of every cell
        # share their vertices, including the fingers. No separately cut wrist is pasted on.
        w, h = self.image.size
        step = 24
        x = np.arange(self.guard[0] % step-step, w+step, step)
        y = np.arange(self.guard[1] % step-step, h+step, step)
        xx, yy = np.meshgrid(x, y)
        self.vertices = np.column_stack((xx.ravel(), yy.ravel()))
        grid = np.arange(xx.size).reshape(xx.shape)
        a, b, c, d = grid[:-1,:-1], grid[:-1,1:], grid[1:,:-1], grid[1:,1:]
        self.tri = np.vstack((np.column_stack((a.ravel(), b.ravel(), d.ravel())),
                              np.column_stack((a.ravel(), d.ravel(), c.ravel()))))

    def deformed(self, f, p):
        prof = self.profile
        h0,s0,c0,l0,g0,t0 = self.base_pose
        h,s,chin,lift,guard,tip = stage_pose(self.who, f)
        hip, shoulder, hand = (h-h0)/self.scale, (s-s0)/self.scale, (guard-g0)/self.scale
        hip = hip*.63 + hand*.37
        shoulder = shoulder*.33 + hand*.67
        p = np.asarray(p, dtype=float)
        x, y = p.T
        ankle = prof["ankle_y"]
        # Keep the painted upper body rigid down through the lowest gripping finger.
        # The weight transfer runs from the sash through the leg to the planted boot.
        upper_end = 452 if self.who == "kaze" else 391
        t = np.clip((y-upper_end)/(ankle-upper_end), 0., 1.)
        guided_hip = (hip-.5*shoulder)*.38
        movement = (1-ease(t))[:,None]*shoulder + ((4*t*(1-t))**2)[:,None]*guided_hip

        neck = np.asarray(prof["neck"])
        head = (1-ease((y-neck[1]-18)/46))*(1-ease((np.abs(x-neck[0])-180)/125))
        tilt = turn(s0-h0, s-h)*.22
        movement += head[:,None]*(rotate(p-neck, tilt)-(p-neck) + [0,(chin-c0)*.6/self.scale])
        free = ease((x-prof["garment_root_x"])/(prof["garment_free_x"]-prof["garment_root_x"]))
        if self.who == "kaze":
            hem = ease((y-485)/140)*(1-ease((y-767)/72))
        else:
            hem = (1-ease((y-403)/122))
        movement[:,1] += free*hem*(lift-l0)*.55/self.scale

        # Move continuously through the arm's current position; locking a fixed
        # patch of texture while twisting its neighbours would crease the mesh.
        inner, outer = prof["hand_radius"], prof["arm_radius"]
        moving = p + movement - shoulder
        steps = 18
        increment = (hand-shoulder)/steps
        rotation = turn(t0-g0,tip-guard)/steps
        for i in range(steps):
            pivot = self.guard + i*increment
            arm = moving-pivot
            distance = np.linalg.norm(arm, axis=1)
            xx, yy = moving.T
            if self.who == "kaze":
                palm_side = ease((xx-554)/100)
                sleeve = ease((yy-322)/105)*ease((xx-367)/138)
                low = 1-ease((yy-492)/124)
            else:
                palm_side = ease((354-xx)/88)
                sleeve = ease((yy-226)/100)*ease((575-xx)/110)
                low = 1-ease((yy-416)/118)
            region = (1-(1-palm_side)*(1-sleeve))*low
            core = 1-ease((distance-inner)/72)
            falloff = 1-ease((distance-inner)/(outer-inner))
            weight = core+(1-core)*region*falloff
            moving = pivot + twist(arm, rotation*weight) + weight[:,None]*increment
        return moving+shoulder

    def posed(self, f):
        return self.base_pose[4]+(self.deformed(f, self.vertices)-self.guard)*self.scale

    def draw(self, f, camera, size):
        pts = project(self.posed(f), camera, size)
        lo = np.maximum([0,0], np.floor(pts.min(axis=0)-2).astype(int))
        hi = np.minimum(size, np.ceil(pts.max(axis=0)+2).astype(int))
        dst = (pts-lo).astype(np.float32)
        width, height = hi-lo
        labels = np.full((height,width), -1, dtype=np.int32)
        transform = []
        for i, indices in enumerate(self.tri):
            d = dst[indices]
            cv2.fillConvexPoly(labels, np.rint(d*32).astype(np.int32), i, shift=5)
            transform.append(cv2.getAffineTransform(d, self.vertices[indices].astype(np.float32)))
        matrices = np.asarray(transform, dtype=np.float32)
        yy, xx = np.indices(labels.shape, dtype=np.float32)
        # Allocating six full HD maps per actor is unnecessary. Only paint its local bounds.
        coords = []
        for axis in range(2):
            m = matrices[:,axis]
            coord = m[labels,0]*xx + m[labels,1]*yy + m[labels,2]
            coord[labels<0] = -1
            coords.append(coord)
        pixels = cv2.remap(self.premultiplied, *coords, cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_CONSTANT)
        tile = Image.frombytes("RGBa", (width,height), pixels.tobytes()).convert("RGBA")
        layer = Image.new("RGBA", size)
        layer.alpha_composite(tile, tuple(lo))
        base = self.base_pose[4]
        feet = art.SOURCES["cels"][self.who+"_contact"]["feet"]
        soles = project(base+(np.asarray(feet)-self.guard)*self.scale, camera, size)
        return layer, soles.tolist()


@lru_cache(maxsize=2)
def rig(who):
    return ContactRig(who)


def shot_layers(f, size=SIZE):
    camera = cam("s04", f)
    plate = film.camera_plate("s04", f, size, camera)
    layers, positions, feet = {}, {}, []
    anchors = actors.anchors(f)
    for who in CAST:
        body, soles = rig(who).draw(f, camera, size)
        feet.append(soles)
        base, tip = project(anchors[who+"_blade"], camera, size)
        half = (2.8 if who=="kaze" else 5.8) * camera[0] * size[0] / film.W
        blade = blade_layer(size, base, tip, half, who)
        layers[who] = body, blade
        positions[who] = base, tip
    plate = art.ground_shadows(plate, feet, size, camera[0]).convert("RGBA")
    return plate, layers, positions


def contact_frame(f, size=SIZE):
    out, layers, _ = shot_layers(f, size)
    for part in (1, 0):
        for who in CAST:
            out.alpha_composite(layers[who][part])
    return out.convert("RGB")


@lru_cache(maxsize=4)
def face_cel(index):
    # The four original panels have the same framing, with distinct face silhouettes.
    # Flow transfers only the editable outline. Every visible colour comes from its own panel.
    ref = art.drawing("kaze_resolve")
    if index == 3:
        return ref
    im = art.artwork("expressions").crop(FACE_RECTS[index])
    target = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGBA2GRAY)
    target_ref = cv2.cvtColor(np.asarray(ref), cv2.COLOR_RGBA2GRAY)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    delta = flow.calc(target, target_ref, None)
    yy, xx = np.indices(target.shape, dtype=np.float32)
    mask = cv2.remap(np.asarray(ref.getchannel("A")), xx + delta[:,:,0], yy + delta[:,:,1],
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    im.putalpha(Image.fromarray(mask))
    return im


def face_index(f):
    return 0 if f < 6 else 1 if f < 13 else 2 if f < 18 else 3


def reaction_frame(f, size=SIZE):
    camera = cam("s02", f)
    plate = film.camera_plate("s02", f, size, camera).convert("RGBA")
    c = art.SOURCES["cels"]["kaze_resolve"]
    source = face_cel(face_index(f))
    scale = c["layout_units_per_pixel"] * camera[0] * size[0]/film.W
    position = np.rint(project(c["layout_eye"], camera, size) - np.asarray(c["eye"])*scale).astype(int)
    tile = source.resize(tuple(round(v*scale) for v in source.size), Image.Resampling.LANCZOS)
    plate.alpha_composite(tile, tuple(position))
    return plate.convert("RGB")


def sequence(name, first, last, draw, folder):
    frames = folder / name
    frames.mkdir()
    for f in range(first, last+1):
        draw(f).save(frames / f"f{f:03}.png", compress_level=2)
    video = folder / (name + ".mp4")
    subprocess.run(["ffmpeg","-v","error","-y","-framerate","24","-start_number",str(first),
                    "-i",str(frames/"f%03d.png"),"-frames:v",str(last-first+1),"-vf",
                    "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
                    "-c:v","libx264","-preset","slow","-crf","15","-colorspace","bt709",
                    "-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart",
                    str(video)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["cels", "s02", "s04", "all"], default="all")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        staging = Path(tmp)
        if args.only in ("all","cels"):
            crop_info = {}
            for who in CAST:
                body, prop, crop_info[who] = model_layers(who)
                image = Image.alpha_composite(prop,body)
                image.save(staging/(who+"_with_sword.png"))
                save_canvas(staging/(who+"_with_sword.ora"), who, body, prop, image)
            (staging/"full_cel_anchors.json").write_text(json.dumps(crop_info, indent=2)+"\n")
        if args.only in ("all","s02"):
            sequence("s02", 0, film.LENGTH["s02"]-1, reaction_frame, staging)
        if args.only in ("all","s04"):
            sequence("s04", RIG["first"], RIG["last"], contact_frame, staging)
        for p in sorted(staging.rglob("*")):
            if p.is_file():
                dest = OUT/p.relative_to(staging)
                dest.parent.mkdir(parents=True, exist_ok=True)
                p.replace(dest)


if __name__ == "__main__":
    main()
