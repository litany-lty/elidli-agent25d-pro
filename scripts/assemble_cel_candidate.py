#!/usr/bin/env python3
"""Assemble the seven-second cel animation candidate, preserving its original audio packets.

Run on the Mac from the project root, or pass --original on another system.
Inputs are complete, video-only or audiovisual shot files at 24 fps. Omitted shots
come from the verified benchmark master. Times and frame indices are zero-based.
"""
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

FPS = 24
SHOTS = (("s01", 24), ("s02", 30), ("s03", 30), ("s04", 60), ("s05", 24))
ORIGINAL = Path("renders/benchmark/final/yue_xia_duan_feng_1080p.mp4")
OLD_SHA = "ab8fae843d53e4908985a6bf7d9af4e44819d7be498180680610117a5c645a63"
NORMALIZE = ("scale=1920:1080:force_original_aspect_ratio=decrease:"
             "flags=lanczos,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,"
             "setsar=1,format=yuv420p")


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def command(*args, binary=False):
    result = subprocess.run([str(p) for p in args], check=True, stdout=subprocess.PIPE)
    return result.stdout if binary else result.stdout.decode().strip()


def probe(path):
    info = json.loads(command("ffprobe", "-v", "error", "-show_streams",
                              "-show_format", "-of", "json", path))
    return {s["codec_type"]: s for s in info["streams"]}


def verify_video(path, frames):
    v = probe(path)["video"]
    if int(v["nb_frames"]) != frames or Fraction(v["avg_frame_rate"]) != FPS:
        raise ValueError(f"{path} must contain exactly {frames} frames at 24 fps")
    if abs(float(v["duration"]) - frames / FPS) > 0.001:
        raise ValueError(f"Unexpected duration in {path}")
    return {k: v[k] for k in ("codec_name", "width", "height", "nb_frames", "avg_frame_rate", "duration")}


def audio_hash(path):
    return command("ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-c:a",
                   "copy", "-f", "hash", "-hash", "sha256", "-").split("=")[-1]


def get_luminance(path, frame_filter=""):
    suffix = "scale=64:36:flags=area,format=gray"
    return command("ffmpeg", "-v", "error", "-filter_threads", "1", "-threads", "2",
                   "-i", path, "-map", "0:v:0", "-vf", frame_filter + suffix,
                   "-an", "-f", "rawvideo", "-pix_fmt", "gray", "-", binary=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--original", type=Path, default=ORIGINAL)
    ap.add_argument("--out", type=Path, required=True, help="Candidate folder for MP4 and QA JSON")
    ap.add_argument("--require-all", action="store_true", help="Require all five new shots")
    for key, _ in SHOTS:
        ap.add_argument("--" + key, type=Path)
    args = ap.parse_args()
    original, dest = args.original.resolve(), args.out.resolve()
    if not original.is_file() or sha(original) != OLD_SHA:
        raise ValueError("Original 1080p master is absent or differs from the verified SHA-256")
    if original.parent == dest or original.parent in dest.parents:
        raise ValueError("Choose a separate candidate folder outside the benchmark master directory")
    if args.require_all and any(getattr(args, key) is None for key, _ in SHOTS):
        raise ValueError("--require-all requires a replacement for each shot")
    verify_video(original, 168)
    if not any(getattr(args, key) for key, _ in SHOTS):
        raise ValueError("At least one replacement shot is required")
    if (dest / "assembly_qa.json").exists() and not (dest / "yue_xia_duan_feng_cel_1080p.mp4").is_file():
        raise ValueError("Choose a separate directory for the cel candidate and its QA report")
    if dest == Path(__file__).resolve().parents[1] / "renders/candidates/v8_handdrawn":
        raise ValueError("Choose a separate directory for the cel candidate and its QA report")
    dest.mkdir(parents=True, exist_ok=True)
    offsets, sources, input_args, chains, report = 0, [], [], [], []
    for i, (key, frames) in enumerate(SHOTS):
        replacement = getattr(args, key)
        source = replacement.resolve() if replacement else original
        if replacement:
            verify_video(source, frames)
        first = 0 if replacement else offsets
        select = f"trim=start_frame={first}:end_frame={first + frames}"
        input_args += ["-threads", "2", "-i", str(source)]
        chains.append(f"[{i}:v:0]{select},setpts=N/({FPS}*TB),{NORMALIZE}[v{i}]")
        sources.append((source, select, frames))
        report.append({"shot": key.upper(), "start_frame": offsets, "frames": frames,
                       "replacement": bool(replacement), "source": source.name, "sha256": sha(source)})
        offsets += frames
    chains.append("".join(f"[v{i}]" for i in range(len(SHOTS))) + "concat=n=5:v=1:a=0[v]")
    with tempfile.TemporaryDirectory(prefix="assembly-", dir=dest) as scratch:
        output = Path(scratch) / "yue_xia_duan_feng_cel_1080p.mp4"
        command("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "2",
                *input_args, "-i", original, "-filter_complex", ";".join(chains), "-map", "[v]",
                "-map", "5:a:0", "-c:v", "libx264", "-threads", "4", "-crf", "16",
                "-preset", "medium", "-pix_fmt", "yuv420p", "-r", "24", "-c:a", "copy",
                "-movflags", "+faststart", output)
        video = verify_video(output, 168)
        audio = probe(output)["audio"]
        if video["width"] != 1920 or video["height"] != 1080:
            raise ValueError("Candidate output size mismatch")
        if (audio["codec_name"], audio["channels"], int(audio["sample_rate"])) != ("aac", 2, 48000):
            raise ValueError("Candidate audio stream format differs from reference")
        if abs(float(audio["duration"]) - 7.0) > 0.001 or abs(float(audio["start_time"])) > 0.001:
            raise ValueError("Candidate audio time or duration differs from reference")
        original_audio_sha, candidate_audio_sha = audio_hash(original), audio_hash(output)
        if original_audio_sha != candidate_audio_sha:
            raise ValueError("Original and candidate AAC packet hashes differ")
        # Check every decoded frame against the chosen shot at its intended exact cut position.
        assembled = get_luminance(output)
        stride, start = 64 * 36, 0
        if len(assembled) != 168 * stride:
            raise ValueError("Unexpected decoded candidate frame count")
        for shot, (source, select, frames) in zip(report, sources):
            # trim keeps source PTS. Start each reference at zero before rawvideo CFR output.
            reference = get_luminance(source, select + ",setpts=PTS-STARTPTS," + NORMALIZE + ",")
            actual = assembled[start * stride : (start + frames) * stride]
            if len(reference) != len(actual):
                raise ValueError(f"Frame count mismatch in {shot['shot']}")
            errors = [sum(abs(a-b) for a,b in zip(reference[j:j+stride], actual[j:j+stride])) / stride
                      for j in range(0, len(reference), stride)]
            shot["max_frame_luma_mae_8bit"] = round(max(errors), 3)
            if max(errors) > 3.0:
                raise ValueError(f"Decoded candidate deviates from {shot['shot']} at frame {errors.index(max(errors))}")
            start += frames
        if sha(original) != OLD_SHA:
            raise ValueError("Original master changed during assembly")
        data = {"original": original.name, "original_sha256_before_and_after": OLD_SHA,
                "video": video, "audio": {k: audio[k] for k in ("codec_name", "channels", "sample_rate",
                "duration", "start_time")}, "original_and_candidate_aac_packets_sha256": candidate_audio_sha,
                "candidate_sha256": sha(output), "shots": report}
        report_path = Path(scratch) / "assembly_qa.json"
        report_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(output, dest / output.name)
        os.replace(report_path, dest / report_path.name)
        print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
