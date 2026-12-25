"""Labeled frame-grid contact sheet generator using Pillow."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont


def make_contact_sheet(
    image_paths: Sequence[Path],
    labels: Sequence[str],
    out_path: Path,
    *,
    cols: int = 4,
    tile_size: tuple[int, int] = (480, 270),
    title: str | None = None,
) -> Path:
    """Arrange labeled frames into a clean dark-slate grid PNG."""
    if not image_paths:
        raise ValueError("make_contact_sheet requires at least one image")
    rows = math.ceil(len(image_paths) / cols)
    tw, th = tile_size
    pad = 12
    header_h = 36 if title else 12
    label_h = 24
    w = cols * tw + (cols + 1) * pad
    h = header_h + rows * (th + label_h) + (rows + 1) * pad

    sheet = Image.new("RGB", (w, h), (14, 18, 28))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    if title:
        draw.text((pad, 10), title, fill=(220, 236, 255), font=font)

    for idx, (img_path, label) in enumerate(zip(image_paths, labels)):
        r = idx // cols
        c = idx % cols
        x = pad + c * (tw + pad)
        y = header_h + pad + r * (th + label_h + pad)
        with Image.open(img_path) as im:
            im_rgb = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            sheet.paste(im_rgb, (x, y))
        draw.rectangle([x, y + th, x + tw, y + th + label_h], fill=(22, 28, 42))
        draw.text((x + 8, y + th + 6), label, fill=(205, 225, 248), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "PNG")
    return out_path
