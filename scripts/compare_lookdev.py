#!/usr/bin/env python3
"""Build reproducible before/after lookdev sheets without subjective quality scores."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps


ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ("Face & costume", "swordsman_closeup_1080p.png"),
    ("Environment", "environment_medium_1080p.png"),
    ("Anticipation", "s04_strike/frames/frame_0022.png"),
    ("Weapon contact", "s04_strike/frames/frame_0026.png"),
    ("Follow-through", "s04_strike/frames/frame_0038.png"),
]


def _luma_stats(im: Image.Image) -> dict[str, float]:
    sample = np.asarray(im.convert("RGB").resize((320, 180)), dtype=np.float32)
    y = sample[:, :, 0] * 0.2126 + sample[:, :, 1] * 0.7152 + sample[:, :, 2] * 0.0722
    return {
        "mean_luma": round(float(y.mean()), 2),
        "p05_luma": round(float(np.percentile(y, 5)), 2),
        "p95_luma": round(float(np.percentile(y, 95)), 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", default="lookdev_v3")
    parser.add_argument("--candidate", default="lookdev_v5")
    args = parser.parse_args()
    if args.baseline == args.candidate:
        parser.error("Baseline and candidate must differ")
    out_dir = ROOT / "reports" / args.candidate
    out_dir.mkdir(parents=True, exist_ok=True)
    cell_w, cell_h, caption = 960, 540, 34
    sheet = Image.new("RGB", (cell_w * 2, (cell_h + caption) * len(CASES)), "#11171f")
    draw = ImageDraw.Draw(sheet)
    records = []
    for i, (label, relative) in enumerate(CASES):
        rec = {"label": label, "file": relative}
        for col, version in enumerate((args.baseline, args.candidate)):
            path = ROOT / "renders" / version / relative
            if not path.is_file():
                raise FileNotFoundError(path)
            with Image.open(path) as source:
                im = source.convert("RGB")
            rec[version] = {"dimensions": list(im.size), **_luma_stats(im)}
            thumb = ImageOps.contain(im, (cell_w, cell_h), method=Image.Resampling.LANCZOS)
            x, y = col * cell_w, i * (cell_h + caption)
            sheet.paste(thumb, (x + (cell_w - thumb.width) // 2, y + caption))
            draw.text((x + 14, y + 9), f"{label} | {version}", fill="#e8eee9")
        records.append(rec)
    jpg = out_dir / "lookdev_comparison.jpg"
    sheet.save(jpg, "JPEG", quality=90, optimize=True)
    manifest = {
        "baseline": args.baseline,
        "candidate": args.candidate,
        "cases": records,
        "quality_review": "visual review required: luminance and dimensions are NOT an artistic quality score",
    }
    (out_dir / "lookdev_comparison.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(jpg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
