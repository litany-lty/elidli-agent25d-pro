"""Procedural high-resolution stylized 2D anime textures (CC0-1.0 original).

All textures are generated deterministically via Pillow (2x supersampled with
LANCZOS anti-aliasing) and NumPy so they remain editable, offline-reproducible,
and free of third-party copyright encumbrances.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageDraw
except ImportError:
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]


def get_texture_paths(assets_root: Path) -> dict[str, Path]:
    """Return canonical paths to all generated character & environment textures."""
    char_sw = assets_root / "characters" / "swordsman_v1" / "textures"
    char_op = assets_root / "characters" / "opponent_v1" / "textures"
    env_mf = assets_root / "environments" / "moon_forest_v1" / "textures"
    return {
        "swordsman_face": char_sw / "swordsman_face.png",
        "swordsman_face_fierce": char_sw / "swordsman_face_fierce.png",
        "haori_wind_pattern": char_sw / "haori_wind_pattern.png",
        "opponent_face": char_op / "opponent_face.png",
        "opponent_armor_cloth": char_op / "opponent_armor_cloth.png",
        "courtyard_stones": env_mf / "courtyard_stones.png",
        "bamboo_leaf_card": env_mf / "bamboo_leaf_card.png",
        "moonlit_sky_dome": env_mf / "moonlit_sky_dome.png",
        "mist_alpha": env_mf / "mist_alpha.png",
    }


def _ensure_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def generate_swordsman_face(out_path: Path, *, fierce: bool = False) -> Path:
    """1024x1024 anime cel-shaded face texture mapped cleanly to front-UV head."""
    _ensure_dir(out_path)
    S = 2048  # 2x supersample
    img = Image.new("RGBA", (S, S), (242, 221, 209, 255))
    draw = ImageDraw.Draw(img)

    # Subtle warm cel forehead/temple gradient & cheek blush shadow
    arr = np.array(img, dtype=np.float32)
    yy, xx = np.mgrid[0:S, 0:S]
    # Soft upper-forehead hair-cast cel shadow band
    forehead_mask = yy < int(S * 0.34)
    arr[forehead_mask, :3] *= np.array([0.91, 0.88, 0.93])
    # Local face planes, temple shade and subtle warm cheeks, rather than a uniform skin sticker.
    xn, yn = xx/S, yy/S
    shade = np.clip((abs(xn-0.5)-0.19)/0.27, 0, 1) * (0.09 + 0.035*yn)
    arr[:, :, :3] *= (1.0-shade[:, :, None]*np.array([0.65,1.0,0.90]))
    cheek = (np.exp(-((xn-0.31)**2/0.012+(yn-0.62)**2/0.006)) +
             np.exp(-((xn-0.69)**2/0.012+(yn-0.62)**2/0.006)))
    arr[:, :, :3] += cheek[:, :, None]*np.array([4.0,-7.0,-9.0])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    draw = ImageDraw.Draw(img)

    cx = S // 2
    # Mature hand-drawn action-anime proportions: low-profile, sharply tilted eyes.
    eye_y = int(S * 0.485)
    eye_dx = int(S * 0.151)
    eye_w = int(S * 0.113)
    eye_h = int(S * (0.035 if fierce else 0.041))

    # Draw left and right anime eyes symmetrically (sharp heroic shonen almond shape)
    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        # Sclera
        sclera_box = [ex - eye_w, eye_y - eye_h, ex + eye_w, eye_y + eye_h]
        # A restrained almond contour (not the original round eye).
        draw.polygon([(ex-sign*eye_w, eye_y), (ex-sign*int(0.57*eye_w), eye_y-int(0.65*eye_h)),
                      (ex+sign*int(0.15*eye_w), eye_y-eye_h), (ex+sign*eye_w, eye_y-int(0.36*eye_h)),
                      (ex+sign*int(0.62*eye_w), eye_y+int(0.63*eye_h)),
                      (ex-sign*int(0.36*eye_w), eye_y+int(0.68*eye_h))], fill=(246,249,255,255))
        # Upper eyelid cast shadow inside sclera
        draw.pieslice(
            [ex - eye_w, eye_y - eye_h, ex + eye_w, eye_y + int(eye_h * 0.35)],
            180,
            360,
            fill=(188, 198, 218, 255),
        )

        # Iris (layered deep teal-indigo -> luminous cyan lower crescent)
        ir_r = int(eye_h * 0.71)
        ix = ex - sign * int(eye_w * 0.05)
        iy = eye_y + int(eye_h * 0.06)
        draw.ellipse([ix - ir_r, iy - ir_r, ix + ir_r, iy + ir_r], fill=(18, 58, 84, 255))
        ir_inner = int(ir_r * 0.82)
        draw.pieslice(
            [ix - ir_inner, iy - int(ir_inner * 0.35), ix + ir_inner, iy + ir_inner],
            15,
            165,
            fill=(68, 218, 212, 255),
        )
        pr = int(ir_r * 0.42)
        draw.ellipse([ix - pr, iy - pr, ix + pr, iy + pr], fill=(8, 16, 28, 255))
        # Twin crisp anime catchlights
        c1 = int(ir_r * 0.28)
        draw.ellipse(
            [ix - int(ir_r * 0.55), iy - int(ir_r * 0.56), ix - int(ir_r * 0.55) + c1, iy - int(ir_r * 0.56) + c1],
            fill=(250, 255, 255, 255),
        )
        c2 = int(ir_r * 0.16)
        draw.ellipse(
            [ix + int(ir_r * 0.28), iy + int(ir_r * 0.25), ix + int(ir_r * 0.28) + c2, iy + int(ir_r * 0.25) + c2],
            fill=(235, 255, 252, 255),
        )

        # Sleek curved heroic upper eyelash (angles UPWARD toward outer corner, never droopy)
        inner_x = ex - sign * int(eye_w * 0.98)
        mid_x = ex + sign * int(eye_w * 0.10)
        outer_x = ex + sign * int(eye_w * 1.12)
        inner_y = eye_y - int(eye_h * (0.15 if fierce else 0.25))
        mid_y = eye_y - int(eye_h * 0.98)
        outer_y = eye_y - int(eye_h * (0.72 if fierce else 0.55))
        draw.line([(inner_x, inner_y), (mid_x, mid_y), (outer_x, outer_y)], fill=(12, 15, 24, 255), width=int(S * 0.013), joint="curve")
        # Sharp outer wing flick
        draw.line(
            [(outer_x, outer_y), (outer_x + sign * int(eye_w * 0.20), outer_y - int(eye_h * 0.22))],
            fill=(12, 15, 24, 255),
            width=int(S * 0.008),
        )

        # Lower lash accent
        draw.arc(
            [ex - int(eye_w * 0.68), eye_y + int(eye_h * 0.42), ex + int(eye_w * 0.68), eye_y + int(eye_h * 0.98)],
            start=25,
            end=155,
            fill=(42, 34, 42, 255),
            width=int(S * 0.004),
        )
        # A delicate lower-lid crease and a sharper outside corner avoid a doll-like eye.
        draw.line(
            [(ex - int(eye_w * 0.38), eye_y + int(eye_h * 1.20)),
             (ex + int(eye_w * 0.52), eye_y + int(eye_h * 1.05))],
            fill=(178, 141, 139, 255), width=max(2, int(S * 0.0025)),
        )
        # Double eyelid fold
        draw.arc(
            [ex - int(eye_w * 0.78), eye_y - int(eye_h * 1.32), ex + int(eye_w * 0.78), eye_y - int(eye_h * 0.28)],
            start=210,
            end=330,
            fill=(162, 128, 120, 255),
            width=int(S * 0.003),
        )

        # Sharp determined shonen eyebrows: inner brow low & fierce, outer brow swept high!
        brow_y_inner = eye_y - int(eye_h * (1.28 if fierce else 1.48))
        brow_y_outer = eye_y - int(eye_h * (2.25 if fierce else 2.02))
        brow_pts = [
            (ex - sign * int(eye_w * 0.98), brow_y_inner),
            (ex + sign * int(eye_w * 0.15), int(brow_y_inner * 0.42 + brow_y_outer * 0.58)),
            (ex + sign * int(eye_w * 1.18), brow_y_outer),
        ]
        draw.line(brow_pts, fill=(18, 26, 42, 255), width=int(S * 0.0095), joint="curve")

    # Crisp anime nose wedge shadow + highlight dot
    nose_y = int(S * 0.61)
    draw.polygon(
        [
            (cx - int(S * 0.008), nose_y - int(S * 0.025)),
            (cx + int(S * 0.015), nose_y + int(S * 0.008)),
            (cx - int(S * 0.006), nose_y + int(S * 0.015)),
        ],
        fill=(206, 173, 162, 255),
    )
    draw.line(
        [(cx + int(S * 0.004), nose_y - int(S * 0.012)), (cx + int(S * 0.014), nose_y + int(S * 0.008))],
        fill=(68, 48, 46, 255),
        width=int(S * 0.0035),
    )

    # Mouth (determined line or slight battle grit)
    mouth_y = int(S * 0.71)
    if fierce:
        draw.polygon(
            [
                (cx - int(S * 0.055), mouth_y),
                (cx + int(S * 0.055), mouth_y - int(S * 0.006)),
                (cx + int(S * 0.042), mouth_y + int(S * 0.018)),
                (cx - int(S * 0.042), mouth_y + int(S * 0.018)),
            ],
            fill=(242, 240, 245, 255),
            outline=(38, 24, 28, 255),
            width=int(S * 0.004),
        )
    else:
        draw.line(
            [
                (cx - int(S * 0.052), mouth_y),
                (cx, mouth_y + int(S * 0.004)),
                (cx + int(S * 0.054), mouth_y - int(S * 0.004)),
            ],
            fill=(52, 34, 36, 255),
            width=int(S * 0.0045),
        )
        # Subtle lower lip shadow
        draw.line(
            [(cx - int(S * 0.022), mouth_y + int(S * 0.015)), (cx + int(S * 0.022), mouth_y + int(S * 0.015))],
            fill=(208, 174, 166, 255),
            width=int(S * 0.004),
        )

    out_img = img.resize((1024, 1024), Image.Resampling.LANCZOS)
    out_img.save(out_path, "PNG")
    return out_path


def generate_opponent_face(out_path: Path) -> Path:
    """1024x1024 masked rival face with intense crimson-amber eyes and obsidian half-mask."""
    _ensure_dir(out_path)
    S = 2048
    img = Image.new("RGBA", (S, S), (218, 198, 188, 255))
    draw = ImageDraw.Draw(img)

    cx = S // 2
    eye_y = int(S * 0.47)
    eye_dx = int(S * 0.145)
    eye_w = int(S * 0.105)
    eye_h = int(S * 0.062)

    # Dark lower half-mask across nose & jaw
    mask_poly = [
        (0, int(S * 0.54)),
        (cx, int(S * 0.51)),
        (S, int(S * 0.54)),
        (S, S),
        (0, S),
    ]
    draw.polygon(mask_poly, fill=(22, 22, 32, 255))
    # Metallic mask rim trim & crimson seam
    draw.line([(0, int(S * 0.54)), (cx, int(S * 0.51)), (S, int(S * 0.54))], fill=(92, 98, 114, 255), width=int(S * 0.010))
    draw.line([(0, int(S * 0.555)), (cx, int(S * 0.525)), (S, int(S * 0.555))], fill=(166, 36, 50, 255), width=int(S * 0.006))

    # Subtle vertical battle scar across left brow
    draw.line(
        [(cx - eye_dx - int(S * 0.04), int(S * 0.28)), (cx - eye_dx + int(S * 0.02), int(S * 0.53))],
        fill=(152, 98, 95, 255),
        width=int(S * 0.006),
    )

    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        draw.ellipse([ex - eye_w, eye_y - eye_h, ex + eye_w, eye_y + eye_h], fill=(235, 232, 238, 255))
        ir_r = int(eye_h * 0.80)
        ix = ex - sign * int(eye_w * 0.05)
        iy = eye_y + int(eye_h * 0.05)
        draw.ellipse([ix - ir_r, iy - ir_r, ix + ir_r, iy + ir_r], fill=(165, 24, 34, 255))
        draw.ellipse([ix - int(ir_r * 0.7), iy - int(ir_r * 0.7), ix + int(ir_r * 0.7), iy + int(ir_r * 0.7)], fill=(255, 118, 48, 255))
        pr = int(ir_r * 0.36)
        draw.ellipse([ix - pr, iy - pr, ix + pr, iy + pr], fill=(16, 10, 14, 255))
        c1 = int(ir_r * 0.24)
        draw.ellipse([ix - int(ir_r * 0.48), iy - int(ir_r * 0.52), ix - int(ir_r * 0.48) + c1, iy - int(ir_r * 0.52) + c1], fill=(255, 245, 225, 255))

        # Sharp aggressive brow & lash
        draw.line(
            [
                (ex - sign * int(eye_w * 1.1), eye_y - int(eye_h * 0.55)),
                (ex, eye_y - int(eye_h * 0.95)),
                (ex + sign * int(eye_w * 1.0), eye_y - int(eye_h * 0.05)),
            ],
            fill=(12, 12, 18, 255),
            width=int(S * 0.013),
        )
        draw.line(
            [
                (ex - sign * int(eye_w * 1.0), eye_y - int(eye_h * 1.15)),
                (ex + sign * int(eye_w * 1.05), eye_y - int(eye_h * 1.75)),
            ],
            fill=(26, 26, 36, 255),
            width=int(S * 0.010),
        )

    img.resize((1024, 1024), Image.Resampling.LANCZOS).save(out_path, "PNG")
    return out_path


def generate_haori_wind_pattern(out_path: Path) -> Path:
    """1024x1024 stylized Japanese wind-wave pattern on deep teal-indigo haori cloth."""
    _ensure_dir(out_path)
    S = 1024
    # Base teal-indigo cloth with subtle vertical/diagonal weave
    y, x = np.mgrid[0:S, 0:S]
    u = x / S
    v = y / S
    base_r = 22.0 + 6.0 * np.sin(u * 200.0) * 0.3
    base_g = 56.0 + 8.0 * np.sin(v * 200.0) * 0.3
    base_b = 76.0 + 10.0 * (1.0 - v)

    arr = np.stack([base_r, base_g, base_b, np.full_like(base_r, 255.0)], axis=-1)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    draw = ImageDraw.Draw(img)

    # Stylized Japanese seigaiha / wind-spiral hem motifs in lower 35%
    hem_y = int(S * 0.68)
    for row in range(4):
        ry = hem_y + row * 72
        offset = (row % 2) * 64
        for col in range(-1, 10):
            cx = col * 128 + offset
            for rad, col_rgba, w in [
                (62, (14, 34, 46, 255), 5),
                (48, (72, 184, 186, 255), 4),
                (34, (148, 238, 232, 255), 3),
                (18, (28, 72, 92, 255), 4),
            ]:
                draw.arc([cx - rad, ry - rad, cx + rad, ry + rad], start=180, end=360, fill=col_rgba, width=w)

    # Flowing white-cyan wind ribbon streaks across cloth
    for idx in range(5):
        y0 = int(S * (0.20 + idx * 0.14))
        pts = [(int(S * (t / 24.0)), int(y0 + 26 * math.sin(t * 0.55 + idx))) for t in range(25)]
        draw.line(pts, fill=(96, 218, 214, 255), width=3)

    img.save(out_path, "PNG")
    return out_path


def generate_opponent_armor_cloth(out_path: Path) -> Path:
    """1024x1024 obsidian lacquer plates with crimson samurai lacing."""
    _ensure_dir(out_path)
    S = 1024
    img = Image.new("RGBA", (S, S), (22, 21, 30, 255))
    draw = ImageDraw.Draw(img)

    # Horizontal overlapping armor lamellae
    band_h = 96
    for row in range(S // band_h + 1):
        y0 = row * band_h
        shade = 20 + (row % 2) * 8
        draw.rectangle([0, y0, S, y0 + band_h - 6], fill=(shade, shade, shade + 10, 255))
        draw.line([(0, y0 + band_h - 6), (S, y0 + band_h - 6)], fill=(8, 8, 14, 255), width=6)
        # Crimson lacing ties
        for cx in range(64, S, 128):
            draw.rectangle([cx - 10, y0 + 18, cx + 10, y0 + band_h - 22], fill=(166, 36, 50, 255))
            draw.line([(cx - 10, y0 + 18), (cx + 10, y0 + 18)], fill=(224, 92, 98, 255), width=3)

    img.save(out_path, "PNG")
    return out_path


def generate_courtyard_stones_legacy(out_path: Path) -> Path:
    """Original staggered rectangular paving retained for backwards comparisons."""
    _ensure_dir(out_path)
    S = 1024
    rng = np.random.default_rng(2026)
    img = Image.new("RGBA", (S, S), (25, 31, 42, 255))
    draw = ImageDraw.Draw(img)

    rows, cols = 7, 6
    cell_w = S // cols
    cell_h = S // rows
    for r in range(rows):
        offset = (r % 2) * (cell_w // 2)
        for c in range(-1, cols + 1):
            x0 = c * cell_w + offset + 5
            y0 = r * cell_h + 5
            x1 = x0 + cell_w - 10
            y1 = y0 + cell_h - 10
            base = int(rng.integers(53, 82))
            blue_tint = int(rng.integers(4, 13))
            # Hand-hewn eight-point flagstones with broken corners and softer grout.
            k = [int(rng.integers(5, 16)) for _ in range(4)]
            corners = [
                (x0 + k[0], y0 + 2), (x1 - k[1], y0),
                (x1, y0 + k[1]), (x1 - 2, y1 - k[2]),
                (x1 - k[2], y1), (x0 + k[3], y1 - 2),
                (x0, y1 - k[3]), (x0 + 2, y0 + k[0]),
            ]
            draw.polygon(corners, fill=(base, base + 5, base + blue_tint, 255))
            draw.line(corners + [corners[0]], fill=(32, 37, 48, 255), width=3)
            # Restrained painterly ridge highlights, never a bright game-style grid.
            draw.line(
                [(x0 + k[0] + 9, y0 + 7), (x1 - k[1] - 12, y0 + 9)],
                fill=(base + 12, base + 18, base + blue_tint + 17, 255),
                width=2,
            )
            # Hand-cut chips, cracks, mineral streaks; seeded and contained within each paver.
            for _ in range(4):
                px=int(rng.integers(x0+7,x1-12)); py=int(rng.integers(y0+9,y1-8))
                length=int(rng.integers(3,12))
                draw.line([(px,py),(min(x1-4,px+length),py+2)], fill=(max(15,base-11),max(20,base-5),base+blue_tint-4,255),width=1)
            # Occasional moss accent in corners
            if rng.random() < 0.24:
                mx = int(rng.integers(x0 + 10, x1 - 24))
                my = int(rng.integers(y0 + 10, y1 - 24))
                draw.ellipse([mx, my, mx + 22, my + 14], fill=(24, 54, 48, 255))

    # Low-frequency, repeatable weathering + fine grain, without hard tile-grid noise.
    arr=np.array(img,dtype=np.float32)
    grain=rng.normal(0,2.0,(S,S,1))
    yy,xx=np.mgrid[0:S,0:S]
    weather=(3.0*np.sin(2*np.pi*(xx/S*5+yy/S*3)) + 2.0*np.cos(2*np.pi*(xx/S*9-yy/S*7)))[:,:,None]
    arr[:,:,:3]+=grain+weather
    Image.fromarray(np.clip(arr,0,255).astype(np.uint8),"RGBA").save(out_path,"PNG")
    return out_path


def generate_courtyard_stones(out_path: Path) -> Path:
    """Periodic irregular-stone ink painting, avoiding mechanically repeated grids.

    A seeded toroidal Voronoi field provides nonrectangular slabs. Low-frequency
    pigment and edge attenuation emulate painted flagstones without PBR noise.
    It is deterministic and tiles seamlessly in UV space.
    """
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    from scipy.spatial import cKDTree

    _ensure_dir(out_path)
    S = 1024
    cells = 19
    rng = np.random.default_rng(20261130)
    period = S / cells
    seeds = []
    for gy in range(cells):
        for gx in range(cells):
            jx, jy = rng.uniform(-0.35, 0.35, size=2)
            seeds.append(((gx + 0.5 + jx) * period, (gy + 0.5 + jy) * period))
    base_seeds = np.asarray(seeds, dtype=np.float32)
    tiled = []
    tiled_ids = []
    for dy in (-S, 0, S):
        for dx in (-S, 0, S):
            tiled.append(base_seeds + np.array([dx, dy], dtype=np.float32))
            tiled_ids.extend(range(len(base_seeds)))
    tree = cKDTree(np.concatenate(tiled, axis=0))
    tiled_ids = np.asarray(tiled_ids, dtype=np.int32)
    yy, xx = np.mgrid[:S, :S]
    sample_points = np.column_stack((xx.ravel(), yy.ravel()))
    labels = tiled_ids[tree.query(sample_points, workers=2)[1]].reshape(S, S)
    edges = (
        (labels != np.roll(labels, 1, axis=0))
        | (labels != np.roll(labels, 1, axis=1))
    )
    distance = distance_transform_edt(~edges).astype(np.float32)
    # Slate flagstones share a common key but vary in hue and lightness.
    value = rng.uniform(52.0, 79.0, len(base_seeds)).astype(np.float32)
    slate = np.stack((value * 0.87, value * 0.99, value * 1.15), axis=1)
    pigment = slate[labels]
    fine = rng.normal(0.0, 1.9, (S, S)).astype(np.float32)
    blotches = gaussian_filter(rng.normal(size=(S, S)).astype(np.float32), sigma=23.0)
    blotches *= 240.0
    pigment += (fine + blotches)[:, :, None]
    # A broad, soft joint shadow avoids the hard black checkerboard pattern.
    joint = (1.0 - np.clip(distance / 5.2, 0.0, 1.0)) * 0.25
    grout = np.array([29.0, 38.0, 47.0], dtype=np.float32)
    pigment = pigment * (1.0 - joint[:, :, None]) + grout * joint[:, :, None]
    # Sparse low-saturation moss patches unify the floor with the bamboo grove.
    moss = gaussian_filter(rng.normal(size=(S, S)).astype(np.float32), sigma=16.0)
    moss = np.clip((moss - 0.019) * 11.0, 0.0, 0.13)
    pigment = pigment * (1.0 - moss[:, :, None]) + np.array([24.0, 54.0, 49.0]) * moss[:, :, None]
    img = Image.fromarray(
        np.dstack((np.clip(pigment, 0, 255).astype(np.uint8), np.full((S, S), 255, dtype=np.uint8))),
        "RGBA",
    )
    brush = ImageDraw.Draw(img)
    for _ in range(420):
        x = int(rng.integers(0, S))
        y = int(rng.integers(0, S))
        length = int(rng.integers(3, 15))
        col = (33, 57, 55, 255) if rng.random() < 0.18 else (77, 98, 107, 255)
        brush.line((x, y, min(S - 1, x + length), y - 1), fill=col, width=1)
    img.save(out_path, "PNG")
    return out_path


def generate_bamboo_leaf_card(out_path: Path) -> Path:
    """1024x1024 RGBA bamboo leaf spray silhouette with zero hard edge artifacts."""
    _ensure_dir(out_path)
    S = 2048
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Main slender stem curving diagonally
    stem_pts = [(int(S * 0.18), int(S * 0.88)), (int(S * 0.45), int(S * 0.56)), (int(S * 0.78), int(S * 0.24))]
    draw.line(stem_pts, fill=(22, 46, 38, 255), width=14, joint="curve")

    leaf_specs = [
        (0.32, 0.70, -0.75, 0.34, 0.055),
        (0.36, 0.66, -0.25, 0.38, 0.058),
        (0.42, 0.60, 0.35, 0.35, 0.052),
        (0.50, 0.50, -0.90, 0.36, 0.055),
        (0.54, 0.46, -0.35, 0.42, 0.062),
        (0.58, 0.43, 0.22, 0.38, 0.055),
        (0.66, 0.35, -0.65, 0.35, 0.052),
        (0.70, 0.31, -0.10, 0.36, 0.052),
        (0.75, 0.27, 0.45, 0.30, 0.046),
    ]
    for fx, fy, angle, length, width in leaf_specs:
        ox, oy = fx * S, fy * S
        L, W = length * S, width * S
        ca, sa = math.cos(angle), math.sin(angle)
        pts = []
        steps = 20
        for i in range(steps + 1):
            t = i / steps
            w_t = math.sin(t * math.pi) ** 0.75 * W * (1.0 - 0.25 * t)
            lx = t * L
            ly = w_t
            pts.append((ox + lx * ca - ly * sa, oy + lx * sa + ly * ca))
        for i in range(steps, -1, -1):
            t = i / steps
            w_t = -math.sin(t * math.pi) ** 0.75 * W * (1.0 - 0.25 * t)
            lx = t * L
            ly = w_t
            pts.append((ox + lx * ca - ly * sa, oy + lx * sa + ly * ca))
        draw.polygon(pts, fill=(24, 58, 52, 255), outline=(10, 24, 22, 255))
        # Midrib highlight
        draw.line([(ox, oy), (ox + L * 0.92 * ca, oy + L * 0.92 * sa)], fill=(48, 102, 92, 255), width=4)

    img.resize((1024, 1024), Image.Resampling.LANCZOS).save(out_path, "PNG")
    return out_path


def generate_moonlit_sky_dome(out_path: Path) -> Path:
    """2048x1024 twilight-indigo sky with layered ink-wash distant ridges & clouds."""
    _ensure_dir(out_path)
    W, H = 2048, 1024
    y, x = np.mgrid[0:H, 0:W]
    v = 1.0 - (y / float(H - 1))  # 1 at top, 0 at bottom
    u = x / float(W)

    # Vertical sky gradient: zenith (#070D1A) -> horizon (#1E3856)
    r = 7.0 + (1.0 - v) ** 1.6 * 26.0
    g = 13.0 + (1.0 - v) ** 1.6 * 46.0
    b = 26.0 + (1.0 - v) ** 1.4 * 66.0

    # Soft drifting cloud bands
    cloud = (
        np.sin(u * 2.0 * math.pi * 3.0 + 0.5) * 0.5
        + np.sin(u * 2.0 * math.pi * 7.0 - 1.1) * 0.3
        + np.cos(v * 18.0 + u * 6.28) * 0.2
    )
    cloud_band = np.exp(-((v - 0.42) ** 2) / 0.012) * np.clip(cloud * 0.5 + 0.5, 0.0, 1.0)
    r += cloud_band * 18.0
    g += cloud_band * 28.0
    b += cloud_band * 42.0

    # Subtle stars in upper dome
    rng = np.random.default_rng(77)
    arr = np.stack([r, g, b, np.full_like(r, 255.0)], axis=-1)
    for _ in range(180):
        sx = int(rng.integers(0, W))
        sy = int(rng.integers(0, int(H * 0.45)))
        bright = int(rng.integers(140, 230))
        arr[sy, sx, :3] = np.maximum(arr[sy, sx, :3], [bright - 20, bright - 10, bright])

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    draw = ImageDraw.Draw(img)

    # Layered ink-wash distant mountain ridges near horizon (bottom 35% of sky texture)
    for layer_idx, (base_y, amp, freq, col) in enumerate(
        [
            (0.68, 0.09, 3, (16, 28, 46, 255)),
            (0.75, 0.06, 5, (11, 20, 34, 255)),
            (0.83, 0.04, 7, (7, 13, 24, 255)),
        ]
    ):
        poly = []
        for px in range(0, W + 16, 16):
            ang = (px / W) * 2.0 * math.pi
            h_frac = (
                base_y
                - amp * (0.5 + 0.5 * math.sin(ang * freq + layer_idx * 1.4))
                - 0.02 * math.cos(ang * (freq * 2 + 1))
            )
            poly.append((px, int(h_frac * H)))
        poly.extend([(W, H), (0, H)])
        draw.polygon(poly, fill=col)

    img.save(out_path, "PNG")
    return out_path


def generate_mist_alpha(out_path: Path) -> Path:
    """512x512 smooth elliptical mist gradient with zero visible card boundaries."""
    _ensure_dir(out_path)
    S = 512
    y, x = np.mgrid[0:S, 0:S]
    nx = (x - S / 2.0) / (S / 2.0)
    ny = (y - S / 2.0) / (S / 2.0)
    dist2 = nx * nx + ny * ny
    alpha = np.exp(-dist2 * 3.4) * (1.0 - np.clip(dist2, 0.0, 1.0))
    # Subtle internal wisp modulation
    wisp = 0.78 + 0.22 * np.sin(nx * 5.0 + ny * 2.0)
    alpha = np.clip(alpha * wisp * 255.0, 0, 255)
    arr = np.zeros((S, S, 4), dtype=np.uint8)
    arr[:, :, 0] = 148
    arr[:, :, 1] = 186
    arr[:, :, 2] = 224
    arr[:, :, 3] = alpha.astype(np.uint8)
    Image.fromarray(arr, "RGBA").save(out_path, "PNG")
    return out_path


def generate_all_textures(assets_root: Path) -> dict[str, Path]:
    """Generate and return paths to all original character & environment textures."""
    if Image is None or np is None:
        raise RuntimeError("Pillow and NumPy are required to generate textures (run via system python3)")
    paths = get_texture_paths(assets_root)
    return {
        "swordsman_face": generate_swordsman_face(paths["swordsman_face"], fierce=False),
        "swordsman_face_fierce": generate_swordsman_face(paths["swordsman_face_fierce"], fierce=True),
        "haori_wind_pattern": generate_haori_wind_pattern(paths["haori_wind_pattern"]),
        "opponent_face": generate_opponent_face(paths["opponent_face"]),
        "opponent_armor_cloth": generate_opponent_armor_cloth(paths["opponent_armor_cloth"]),
        "courtyard_stones": generate_courtyard_stones(paths["courtyard_stones"]),
        "bamboo_leaf_card": generate_bamboo_leaf_card(paths["bamboo_leaf_card"]),
        "moonlit_sky_dome": generate_moonlit_sky_dome(paths["moonlit_sky_dome"]),
        "mist_alpha": generate_mist_alpha(paths["mist_alpha"]),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--assets-root", type=Path, required=True)
    args = p.parse_args()
    out = generate_all_textures(args.assets_root)
    print(f"Generated {len(out)} textures under {args.assets_root}")
