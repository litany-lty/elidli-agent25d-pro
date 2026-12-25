#!/usr/bin/env python3
"""Agent-readable, measured QC of a dual-character performance candidate.

This detects missing hero/rival visibility, weapon-contact drift, below-floor
foot penetrations and missing frame evidence. It does not pretend to judge art.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ACTORS = ("swordsman", "opponent")


def analyze(name: str) -> dict:
    if not re.fullmatch(r"lookdev_v[0-9]+", name):
        raise ValueError("Unsafe candidate name")
    root = ROOT / "build" / name
    frames_dir = ROOT / "renders" / name / "s04_strike" / "frames"
    telem = json.loads((root / "s04_strike" / "telemetry.json").read_text())
    if telem["total_frames"] != 60 or len(telem["frames"]) != 60:
        raise AssertionError("S04 is expected to have 60 telemetry frames")
    details = {}
    failures = []
    for actor in ACTORS:
        ndc = [f["actors"][actor]["head_eye_focus"]["ndc"] for f in telem["frames"]]
        if any(not (0.02 <= q[0] <= 0.98 and 0.02 <= q[1] <= 0.98) for q in ndc):
            failures.append(f"{actor}: cropped or missing head in motion")
        feet = [
            f["actors"][actor][side]["world"][2]
            for f in telem["frames"]
            for side in ("foot_l_contact", "foot_r_contact")
        ]
        if min(feet) < -0.03:
            failures.append(f"{actor}: foot penetrates floor >30mm")
        details[actor] = {
            "head_ndc_x_range": [round(min(x[0] for x in ndc), 4), round(max(x[0] for x in ndc), 4)],
            "head_ndc_y_range": [round(min(x[1] for x in ndc), 4), round(max(x[1] for x in ndc), 4)],
            "min_foot_z_m": round(min(feet), 4),
            "max_foot_z_m": round(max(feet), 4),
        }
    for frame_no in (26, 27, 28):
        f = telem["frames"][frame_no]
        a = f["actors"]["swordsman"]["weapon_mid"]["world"]
        b = f["actors"]["opponent"]["weapon_mid"]["world"]
        dist = math.dist(a, b)
        details[f"weapon_contact_{frame_no}_m"] = round(dist, 4)
        if dist > 0.12:
            failures.append(f"Contact drift at frame {frame_no}: {dist:.3f}m")
    selected = (0, 16, 22, 26, 28, 38, 59)
    dims = {}
    for f in selected:
        source = frames_dir / f"frame_{f:04d}.png"
        with Image.open(source) as im:
            dims[str(f)] = list(im.size)
            if im.size != (1920, 1080):
                failures.append(f"Frame {f}: expected 1080p")
    for actor in ACTORS:
        source = root / "assets" / "characters" / (actor + "_v1") / (actor + ".blend")
        if not source.is_file():
            failures.append(f"Missing Blender source for {actor}")
    library = root / "assets" / "motions" / "actions_lib.blend"
    if not library.is_file():
        failures.append("Missing compiled actions library")
    log = (ROOT / "reports" / (name + "_rebuild.log")).read_text()
    found = re.search(r"AGENT25D_PERFORMANCE_REFINEMENT:\s*\{'slash':\s*(\d+),\s*'parry':\s*(\d+)\}", log)
    motion_data = {"slash_extra_channels": int(found.group(1)), "parry_extra_channels": int(found.group(2))} if found else None
    if motion_data is None:
        failures.append("No performance refinement proof in build log")
    report = {
        "candidate": name, "result": "PASS" if not failures else "FAIL",
        "checks": "visibility, ground penetration, contact, resolution, asset presence, action evidence",
        "not_checked": "acting quality, identity design, fabric collisions, cinematography or art approval",
        "calibration": telem["calibration"], "actors": details,
        "rendered_1080p_keyframes": dims, "motion_refinement": motion_data,
        "failures": failures,
    }
    dest = ROOT / "reports" / name / "performance_qc.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", default="lookdev_v7")
    args = parser.parse_args()
    output = analyze(args.candidate)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    raise SystemExit(0 if output["result"] == "PASS" else 5)
