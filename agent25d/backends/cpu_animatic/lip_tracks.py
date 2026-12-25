"""Phoneme & amplitude-driven lip-sync track generator for CPU animatic (v0.1.0)."""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

import numpy as np

MOUTH_STATES = ("closed", "narrow", "wide", "open")


def generate_lip_track_from_text(
    text: str,
    *,
    fps: int = 24,
    start_frame: int = 0,
    end_frame: int | None = None,
    syllable_frames: int = 4,
) -> list[dict[str, Any]]:
    """Generate deterministic frame-keyed mouth states from dialogue syllables."""
    clean = [ch for ch in text.strip() if not ch.isspace()]
    if not clean:
        return [{"frame": start_frame, "mouth": "closed"}]

    vowel_map = {
        "a": "open", "o": "open", "á": "open", "à": "open",
        "e": "wide", "i": "wide", "é": "wide", "í": "wide",
        "u": "narrow", "ü": "narrow", "ú": "narrow",
    }
    track: list[dict[str, Any]] = []
    cur = start_frame
    for idx, ch in enumerate(clean):
        if end_frame is not None and cur >= end_frame:
            break
        low = ch.lower()
        if low in vowel_map:
            state = vowel_map[low]
        elif ord(ch) > 127:
            # CJK character cycle for expressive anime lip-flap
            state = ("open", "wide", "narrow", "closed")[idx % 4]
        else:
            state = ("narrow", "open", "wide")[idx % 3]
        track.append({"frame": cur, "mouth": state, "char": ch})
        cur += max(2, syllable_frames // 2)
    track.append({"frame": end_frame if end_frame is not None else cur, "mouth": "closed"})
    return track


def generate_lip_track_from_wav(wav_path: Path, *, fps: int = 24) -> list[dict[str, Any]]:
    """Quantize WAV RMS amplitude per frame into closed/narrow/wide/open mouth shapes."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_ch = wf.getnchannels()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if n_ch > 1:
        pcm = pcm.reshape(-1, n_ch).mean(axis=1)

    spf = max(1, int(round(sr / float(fps))))
    n_frames = max(1, len(pcm) // spf)
    rms_vals = []
    for f in range(n_frames):
        seg = pcm[f * spf : (f + 1) * spf]
        rms_vals.append(float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0)

    peak = max(1e-5, max(rms_vals))
    track: list[dict[str, Any]] = []
    prev_state = None
    for f, r in enumerate(rms_vals):
        norm = r / peak
        if norm < 0.08:
            state = "closed"
        elif norm < 0.30:
            state = "narrow"
        elif norm < 0.62:
            state = "wide"
        else:
            state = "open"
        if state != prev_state:
            track.append({"frame": f, "mouth": state, "rms": round(norm, 3)})
            prev_state = state
    return track


def sample_mouth_state(track: list[dict[str, Any]], frame: int) -> str:
    state = "closed"
    for entry in track:
        if int(entry["frame"]) <= frame:
            state = str(entry["mouth"])
        else:
            break
    return state if state in MOUTH_STATES else "closed"
