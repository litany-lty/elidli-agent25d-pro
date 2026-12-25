"""Tests for Agent25D v0.1.0 CPU Pillow animatic backend & lip-tracks (12 tests)."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from agent25d.backends.cpu_animatic.lip_tracks import (
    generate_lip_track_from_text,
    generate_lip_track_from_wav,
    sample_mouth_state,
)
from agent25d.backends.cpu_animatic.renderer import (
    render_animatic_frame,
    render_animatic_preview_frame,
    render_animatic_video,
)
from agent25d.cli import main as cli_main
from agent25d.errors import EXIT_OK, EXIT_VALIDATION, ValidationError
from agent25d.paths import find_repo_root
from agent25d.quality.qc import verify_video_ffprobe
from agent25d.validate import validate_target


class TestV1Animatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = find_repo_root()
        cls.sample_path = cls.root / "projects" / "animatic_v1_sample" / "project.json"
        cls.sample_data = json.loads(cls.sample_path.read_text(encoding="utf-8"))

    def test_01_v1_schema_validation_passes(self) -> None:
        res = validate_target(self.root, self.sample_path)
        self.assertEqual(res["schema_version"], 1)
        self.assertEqual(res["frames"], 168)

    def test_02_parent_child_transform_moves_child(self) -> None:
        img0 = np.asarray(render_animatic_frame(self.sample_data, 0))
        img84 = np.asarray(render_animatic_frame(self.sample_data, 84))
        self.assertGreater(float(np.mean(np.abs(img0.astype(np.float32) - img84.astype(np.float32)))), 1.5)

    def test_03_parallax_differs_from_foreground(self) -> None:
        # Moon has parallax=0.15 vs hero_root parallax=1.0; moving camera_keyframes shifts them differently
        d = json.loads(json.dumps(self.sample_data))
        d["layers"] = [l for l in d["layers"] if l["id"] in ("moon", "ground")]
        f0 = np.asarray(render_animatic_frame(d, 0), dtype=np.float32)
        f167 = np.asarray(render_animatic_frame(d, 167), dtype=np.float32)
        self.assertGreater(float(np.mean(np.abs(f0 - f167))), 0.1)

    def test_04_keyframe_interpolation_is_continuous(self) -> None:
        f20 = np.asarray(render_animatic_frame(self.sample_data, 20), dtype=np.float32)
        f21 = np.asarray(render_animatic_frame(self.sample_data, 21), dtype=np.float32)
        diff = float(np.mean(np.abs(f20 - f21)))
        self.assertGreater(diff, 0.01)
        self.assertLess(diff, 25.0)

    def test_05_reusable_clip_expands_and_renders(self) -> None:
        d = json.loads(json.dumps(self.sample_data))
        d["layers"] = [l for l in d["layers"] if l["id"] == "bg_bamboo_a"]
        arr = np.asarray(render_animatic_frame(d, 10))
        # Ensure bamboo color pixels exist beyond background
        self.assertGreater(int(np.sum(arr[:, :, 1] > 35)), 100)

    def test_06_lip_tracks_from_text_generates_states(self) -> None:
        tr = generate_lip_track_from_text("月下断风", fps=24, start_frame=10, end_frame=40)
        self.assertGreaterEqual(len(tr), 4)
        self.assertEqual(sample_mouth_state(tr, 10), "open")
        self.assertEqual(sample_mouth_state(tr, 40), "closed")

    def test_07_lip_tracks_from_wav_generates_states(self) -> None:
        wav = self.root / "assets" / "audio" / "metal_clash_v1" / "metal_clash.wav"
        tr = generate_lip_track_from_wav(wav, fps=24)
        self.assertGreaterEqual(len(tr), 2)
        self.assertIn(tr[0]["mouth"], ("closed", "narrow", "wide", "open"))

    def test_08_preview_single_frame_960x540(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_png = Path(td) / "preview_960x540.png"
            render_animatic_preview_frame(self.sample_data, 30, out_png, resolution=(960, 540))
            with Image.open(out_png) as im:
                self.assertEqual(im.size, (960, 540))

    def test_09_render_full_7s_168_frames_480x270_video(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = render_animatic_video(self.sample_data, Path(td), resolution=(480, 270))
            self.assertEqual(res["frames"], 168)
            mp4 = Path(res["video_path"])
            self.assertTrue(mp4.is_file())
            probe = verify_video_ffprobe(
                mp4, expected_width=480, expected_height=270, expected_fps=24, expected_frames=168, require_audio=False
            )
            self.assertTrue(probe["ok"])

    def test_10_missing_parent_rejected(self) -> None:
        bad = json.loads(json.dumps(self.sample_data))
        bad["layers"][0]["parent"] = "nonexistent_parent"
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "animatic_v1_sample") as tf:
            json.dump(bad, tf)
            tf.flush()
            with self.assertRaises(ValidationError):
                validate_target(self.root, Path(tf.name))

    def test_11_cli_lip_tracks_and_preview_animatic(self) -> None:
        rc1 = cli_main(["lip-tracks", "--text", "风之呼吸", "--fps", "24"])
        self.assertEqual(rc1, EXIT_OK)
        rc2 = cli_main(["preview", "--animatic", "--project", "projects/animatic_v1_sample/project.json", "--frames", "24"])
        self.assertEqual(rc2, EXIT_OK)

    def test_12_v1_rejects_v2_fields_without_silent_upgrade(self) -> None:
        bad = json.loads(json.dumps(self.sample_data))
        bad["shots"] = []
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "animatic_v1_sample") as tf:
            json.dump(bad, tf)
            tf.flush()
            rc = cli_main(["validate", tf.name])
            self.assertEqual(rc, EXIT_VALIDATION)


if __name__ == "__main__":
    unittest.main()
