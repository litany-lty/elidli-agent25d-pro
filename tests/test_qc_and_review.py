"""Tests for Section 9 QC (cadence/hold-aware duplicate check, black frame, contact/foot) and review gate."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from agent25d.errors import RenderQCError
from agent25d.paths import find_repo_root
from agent25d.quality.qc import inspect_shot_outputs
from agent25d.quality.review import evaluate_review_gate


class TestQCAndReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = find_repo_root()

    def test_review_gate_thresholds(self) -> None:
        scores_ok = {
            "drawing_line": 4.5,
            "motion_acting": 4.5,
            "camera_space": 4.2,
            "vfx_lighting": 4.5,
            "continuity": 4.0,
            "sound_rhythm": 4.0,
        }
        w, status = evaluate_review_gate(scores_ok, [])
        self.assertGreaterEqual(w, 85.0)
        self.assertEqual(status, "pending")
        self.assertEqual(evaluate_review_gate(scores_ok, [], human_confirmation="confirmed")[1], "approved")
        self.assertEqual(evaluate_review_gate(scores_ok, [], human_confirmation="rejected")[1], "rejected")
        self.assertEqual(evaluate_review_gate(scores_ok, [], human_confirmation="confirmed", issues=[{"severity":"major"}])[1], "rejected")

        # One dimension < 3 rejects even if weighted >= 85
        scores_low_dim = {**scores_ok, "sound_rhythm": 2.5, "drawing_line": 5.0, "motion_acting": 5.0}
        w2, status2 = evaluate_review_gate(scores_low_dim, [])
        self.assertGreaterEqual(w2, 85.0)
        self.assertEqual(status2, "rejected")

        # Blocker rejects regardless of score
        _, status3 = evaluate_review_gate(scores_ok, ["weapon_detached"])
        self.assertEqual(status3, "rejected")

    def test_qc_hold_aware_and_black_frame_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            shot_path = base / "shot.json"
            build_dir = base / "build"
            render_dir = base / "render"
            report_dir = base / "report"
            (build_dir).mkdir(parents=True)
            (render_dir / "frames").mkdir(parents=True)

            # 6 frames with on_twos cadence -> pairs of identical frames must NOT trigger static freeze failure!
            shot = {
                "schema_version": 2,
                "fps": 24,
                "resolution": [1920, 1080],
                "shot": {
                    "id": "qc_test",
                    "frames": 6,
                    "backend": "blender",
                    "environment": "moon_forest@1",
                    "actors": [
                        {"id": "swordsman", "asset": "swordsman@1", "action": "idle_wind@1", "cadence": {"default_step": 2}}
                    ],
                    "camera": {"template": "establishing_parallax@1"},
                    "events": [{"frame": 2, "type": "foot_plant", "actor": "swordsman"}],
                },
            }
            shot_path.write_text(json.dumps(shot), encoding="utf-8")
            (build_dir / "build_manifest.json").write_text(json.dumps({"asset_hashes": {}}), encoding="utf-8")
            tel_frames = [
                {
                    "frame": f,
                    "actors": {
                        "swordsman": {
                            "foot_l_contact": {"world": [0, 0, 0.002], "ndc": [0.5, 0.5, 3.0]},
                            "foot_r_contact": {"world": [0.2, 0, 0.01], "ndc": [0.5, 0.5, 3.0]},
                        }
                    },
                }
                for f in range(6)
            ]
            (build_dir / "telemetry.json").write_text(json.dumps({"total_frames": 6, "frames": tel_frames}), encoding="utf-8")

            for f in range(6):
                # Pair identical frames on-twos (0==1, 2==3, 4==5)
                val = 40 + (f // 2) * 35
                arr = np.full((540, 960, 3), val, dtype=np.uint8)
                Image.fromarray(arr, "RGB").save(render_dir / "frames" / f"frame_{f:04d}.png", "PNG")

            rep = inspect_shot_outputs(self.root, shot_path, build_dir, render_dir, report_dir, profile="preview")
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["unexpected_static_runs"], [])

            # Now corrupt frame 3 to all-black -> must fail RenderQCError!
            black = np.zeros((540, 960, 3), dtype=np.uint8)
            Image.fromarray(black, "RGB").save(render_dir / "frames" / "frame_0003.png", "PNG")
            with self.assertRaises(RenderQCError):
                inspect_shot_outputs(self.root, shot_path, build_dir, render_dir, report_dir, profile="preview")


if __name__ == "__main__":
    unittest.main()
