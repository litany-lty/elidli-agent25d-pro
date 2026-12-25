"""Original procedural 48kHz stereo SFX & Japanese pentatonic score generator (CC0-1.0)."""

from __future__ import annotations

import argparse
import math
import wave
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, sosfilt

SAMPLE_RATE = 48000


def _write_stereo_wav(path: Path, stereo: np.ndarray, sr: int = SAMPLE_RATE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(stereo, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _read_stereo_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        n_ch = wf.getnchannels()
        frames = wf.readframes(wf.getnframes())
        arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if n_ch == 1:
            return np.stack([arr, arr], axis=-1)
        return arr.reshape(-1, 2)


def _bandpass(sig: np.ndarray, lo: float, hi: float, sr: int = SAMPLE_RATE, order: int = 3) -> np.ndarray:
    nyq = sr * 0.5
    sos = butter(order, [max(20.0, lo) / nyq, min(nyq - 100.0, hi) / nyq], btype="bandpass", output="sos")
    return sosfilt(sos, sig)


def _lowpass(sig: np.ndarray, cutoff: float, sr: int = SAMPLE_RATE, order: int = 3) -> np.ndarray:
    nyq = sr * 0.5
    sos = butter(order, min(nyq - 100.0, cutoff) / nyq, btype="lowpass", output="sos")
    return sosfilt(sos, sig)


def generate_wind_ambience(out_path: Path, duration_sec: float = 10.0) -> Path:
    rng = np.random.default_rng(101)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    noise_l = rng.standard_normal(n).astype(np.float32)
    noise_r = rng.standard_normal(n).astype(np.float32)
    bed_l = _bandpass(noise_l, 160.0, 950.0) * 0.16
    bed_r = _bandpass(noise_r, 180.0, 1050.0) * 0.16
    gust = 0.55 + 0.45 * np.sin(2.0 * math.pi * 0.28 * t + 0.4)
    whistle = _bandpass(noise_l, 620.0, 1180.0) * (0.04 * (0.5 + 0.5 * np.sin(2.0 * math.pi * 0.41 * t)))
    fade = np.minimum(1.0, np.minimum(t / 0.25, (duration_sec - t) / 0.25))
    stereo = np.stack([(bed_l + whistle) * gust * fade, (bed_r + whistle * 0.8) * gust * fade], axis=-1)
    return _write_stereo_wav(out_path, stereo)


def generate_cloth_rustle(out_path: Path, duration_sec: float = 0.65) -> Path:
    rng = np.random.default_rng(202)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    env = np.exp(-t * 6.5) * (1.0 - np.exp(-t * 95.0))
    snap = _bandpass(rng.standard_normal(n).astype(np.float32), 900.0, 4200.0) * env * 0.42
    low = _bandpass(rng.standard_normal(n).astype(np.float32), 220.0, 680.0) * env * 0.28
    stereo = np.stack([snap + low, snap * 0.92 + low * 1.05], axis=-1)
    return _write_stereo_wav(out_path, stereo)


def generate_footstep_dash(out_path: Path, duration_sec: float = 0.35) -> Path:
    rng = np.random.default_rng(303)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    thump = np.sin(2.0 * math.pi * (95.0 * np.exp(-t * 14.0) + 45.0) * t) * np.exp(-t * 22.0) * 0.55
    grit = _bandpass(rng.standard_normal(n).astype(np.float32), 1400.0, 5200.0) * np.exp(-t * 18.0) * 0.30
    sig = thump + grit
    return _write_stereo_wav(out_path, np.stack([sig, sig * 0.96], axis=-1))


def generate_sword_whoosh(out_path: Path, duration_sec: float = 0.85) -> Path:
    rng = np.random.default_rng(404)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    # Sharp doppler wind slice peaking around t = 0.26s
    env = np.exp(-((t - 0.26) ** 2) / (2.0 * 0.085 ** 2))
    raw = rng.standard_normal(n).astype(np.float32)
    hi = _bandpass(raw, 1100.0, 3600.0) * env * 0.58
    mid = _bandpass(raw, 280.0, 950.0) * env * 0.48
    # Resonant blade whistle chirp
    freq = 950.0 - 520.0 * np.clip(t / 0.55, 0.0, 1.0)
    phase = 2.0 * math.pi * np.cumsum(freq) / SAMPLE_RATE
    whistle = np.sin(phase) * env * 0.16
    l = (hi * 0.9 + mid + whistle) * 0.85
    r = (hi * 1.1 + mid * 0.95 + whistle) * 0.85
    return _write_stereo_wav(out_path, np.stack([l, r], axis=-1))


def generate_metal_clash(out_path: Path, duration_sec: float = 1.6) -> Path:
    rng = np.random.default_rng(505)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    # Sharp broadband steel impact transient
    burst = _bandpass(rng.standard_normal(n).astype(np.float32), 1600.0, 11000.0) * np.exp(-t * 36.0) * 0.72
    sub_hit = np.sin(2.0 * math.pi * (160.0 * np.exp(-t * 16.0) + 58.0) * t) * np.exp(-t * 18.0) * 0.45
    # Inharmonic katana steel ring modes
    ring_l = np.zeros(n, dtype=np.float32)
    ring_r = np.zeros(n, dtype=np.float32)
    for idx, (freq, amp, decay) in enumerate([
        (1340.0, 0.24, 3.2),
        (2180.0, 0.20, 4.1),
        (3410.0, 0.16, 5.2),
        (4890.0, 0.11, 6.8),
        (6720.0, 0.07, 8.5),
    ]):
        ring_l += np.sin(2.0 * math.pi * freq * t) * np.exp(-t * decay) * amp
        ring_r += np.sin(2.0 * math.pi * (freq * 1.004) * t + idx * 0.4) * np.exp(-t * decay) * amp
    l = np.tanh((burst + sub_hit + ring_l) * 1.15) * 0.85
    r = np.tanh((burst * 0.95 + sub_hit + ring_r) * 1.15) * 0.85
    return _write_stereo_wav(out_path, np.stack([l, r], axis=-1))


def _karplus_strong(freq: float, dur: float, rng: np.random.Generator, damping: float = 0.996) -> np.ndarray:
    period = max(8, int(round(SAMPLE_RATE / freq)))
    n = int(SAMPLE_RATE * dur)
    buf = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    out = np.zeros(n, dtype=np.float32)
    idx = 0
    for i in range(n):
        out[i] = buf[idx]
        nxt = (idx + 1) % period
        buf[idx] = damping * 0.5 * (buf[idx] + buf[nxt])
        idx = nxt
    return out


def generate_moonlight_score(out_path: Path, duration_sec: float = 32.0) -> Path:
    """Original atmospheric In-sen pentatonic score (taiko pulse + koto + shakuhachi pad)."""
    rng = np.random.default_rng(606)
    n = int(SAMPLE_RATE * duration_sec)
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    mix = np.zeros((n, 2), dtype=np.float32)

    # 1. Deep drone pad (D2 + A2 fifth)
    drone = (
        0.10 * np.sin(2.0 * math.pi * 73.42 * t)
        + 0.06 * np.sin(2.0 * math.pi * 110.0 * t)
        + 0.04 * np.sin(2.0 * math.pi * 146.83 * t)
    ) * (0.7 + 0.3 * np.sin(2.0 * math.pi * 0.12 * t))
    mix[:, 0] += drone
    mix[:, 1] += drone

    # 2. Deep cinematic taiko hits every ~1.75s
    hit_times = [0.0, 1.75, 3.5, 4.4, 5.25, 7.0, 9.0, 11.0, 13.0, 15.0, 17.5, 20.0, 22.5, 25.0, 28.0]
    for ht in hit_times:
        if ht >= duration_sec:
            continue
        start = int(ht * SAMPLE_RATE)
        dur_s = int(0.9 * SAMPLE_RATE)
        end = min(n, start + dur_s)
        lt = np.linspace(0.0, (end - start) / SAMPLE_RATE, end - start, endpoint=False)
        taiko = np.sin(2.0 * math.pi * (88.0 * np.exp(-lt * 8.0) + 46.0) * lt) * np.exp(-lt * 4.8) * 0.32
        mix[start:end, 0] += taiko
        mix[start:end, 1] += taiko

    # 3. Plucked koto-like In-sen scale notes (D4, Eb4, G4, A4, C5, D5)
    scale = [293.66, 311.13, 392.00, 440.00, 523.25, 587.33]
    pattern = [0, 3, 2, 1, 0, 4, 3, 2, 5, 3, 1, 0]
    step_t = 0.0
    p_idx = 0
    while step_t < duration_sec - 0.5:
        freq = scale[pattern[p_idx % len(pattern)]]
        note = _karplus_strong(freq, 1.6, rng, damping=0.9965) * 0.16
        s_i = int(step_t * SAMPLE_RATE)
        e_i = min(n, s_i + len(note))
        pan = 0.35 + 0.30 * ((p_idx % 3) / 2.0)
        mix[s_i:e_i, 0] += note[: e_i - s_i] * (1.0 - pan * 0.4)
        mix[s_i:e_i, 1] += note[: e_i - s_i] * (0.6 + pan * 0.4)
        step_t += 0.875 if (p_idx % 4 != 3) else 1.75
        p_idx += 1

    # Smooth fade in/out
    fade = np.minimum(1.0, np.minimum(t / 0.4, (duration_sec - t) / 1.0))
    mix[:, 0] *= fade
    mix[:, 1] *= fade
    return _write_stereo_wav(out_path, mix)


def generate_all_audio_assets(assets_root: Path) -> dict[str, Path]:
    au = assets_root / "audio"
    return {
        "wind_ambience": generate_wind_ambience(au / "wind_ambience_v1" / "wind_ambience.wav"),
        "cloth_rustle": generate_cloth_rustle(au / "cloth_rustle_v1" / "cloth_rustle.wav"),
        "footstep_dash": generate_footstep_dash(au / "footstep_dash_v1" / "footstep_dash.wav"),
        "sword_whoosh": generate_sword_whoosh(au / "sword_whoosh_v1" / "sword_whoosh.wav"),
        "metal_clash": generate_metal_clash(au / "metal_clash_v1" / "metal_clash.wav"),
        "moonlight_score": generate_moonlight_score(au / "moonlight_score_v1" / "moonlight_score.wav"),
    }


def _resolve_audio_path(assets_root: Path, asset_ref: str) -> Path:
    base, ver = asset_ref.split("@")
    candidate = assets_root / "audio" / f"{base}_v{ver}" / f"{base}.wav"
    if not candidate.is_file():
        raise FileNotFoundError(f"Audio asset WAV not found: {candidate}")
    return candidate


def mix_timeline_audio(
    *,
    assets_root: Path,
    total_frames: int,
    fps: int,
    cues: list[dict[str, Any]],
    out_wav: Path,
    ambience_asset: str | None = "wind_ambience@1",
    ambience_gain_db: float = -8.0,
    music_asset: str | None = "moonlight_score@1",
    music_gain_db: float = -6.0,
) -> Path:
    """Mix ambience, score bed, and frame-exact SFX cues into a 48kHz stereo WAV."""
    n = int(round((total_frames / float(fps)) * SAMPLE_RATE))
    mix = np.zeros((n, 2), dtype=np.float32)

    def add_bed(asset_ref: str | None, gain_db: float) -> None:
        if not asset_ref:
            return
        wav = _read_stereo_wav(_resolve_audio_path(assets_root, asset_ref))
        gain = 10.0 ** (gain_db / 20.0)
        reps = math.ceil(n / len(wav))
        tiled = np.tile(wav, (reps, 1))[:n]
        mix[:] += tiled * gain

    add_bed(ambience_asset, ambience_gain_db)
    add_bed(music_asset, music_gain_db)

    for cue in cues:
        frame = int(cue["global_frame"])
        asset_ref = cue["asset"]
        gain = 10.0 ** (float(cue.get("gain_db", 0.0)) / 20.0)
        wav = _read_stereo_wav(_resolve_audio_path(assets_root, asset_ref))
        start = int(round((frame / float(fps)) * SAMPLE_RATE))
        if start >= n:
            continue
        end = min(n, start + len(wav))
        mix[start:end] += wav[: end - start] * gain

    # Gentle fade-out on final 6 frames
    fade_len = min(n, int(0.25 * SAMPLE_RATE))
    if fade_len > 0:
        mix[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)[:, None]

    # Soft peak limiter
    mix = np.tanh(mix * 0.92) * 0.95
    return _write_stereo_wav(out_wav, mix)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--assets-root", type=Path, required=True)
    args = p.parse_args()
    res = generate_all_audio_assets(args.assets_root)
    print(f"Generated {len(res)} audio WAV assets under {args.assets_root / 'audio'}")
