"""Tests for deterministic cache keys, single-shot invalidation, and resumable rendering."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent25d.cache import compute_shot_cache_key, compute_backend_source_hash
from agent25d.cli import main as cli_main
from agent25d.errors import EXIT_OK
from agent25d.paths import find_repo_root


class TestCacheAndIncremental(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = find_repo_root()
        cls.s04 = cls.root / "projects" / "benchmark" / "s04_strike.json"

    def test_cache_key_deterministic_and_sensitive_to_edits(self) -> None:
        k1 = compute_shot_cache_key(self.root, self.s04, blender_version="5.3.0")["cache_key"]
        k2 = compute_shot_cache_key(self.root, self.s04, blender_version="5.3.0")["cache_key"]
        self.assertEqual(k1, k2)

        modified = json.loads(self.s04.read_text(encoding="utf-8"))
        modified["seed"] = 999999
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "benchmark") as tf:
            json.dump(modified, tf)
            tf.flush()
            k3 = compute_shot_cache_key(self.root, Path(tf.name), blender_version="5.3.0")["cache_key"]
            self.assertNotEqual(k1, k3)

    def test_backend_source_hash_changes_on_code_edit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            backend=root/"agent25d/backends/blender"
            backend.mkdir(parents=True)
            src=backend/"sample.py"
            src.write_text("VALUE=1")
            key=compute_backend_source_hash(root)
            src.write_text("VALUE=2")
            self.assertNotEqual(key,compute_backend_source_hash(root))

    def test_resumable_render_skips_existing_and_restores_missing_frame(self) -> None:
        # Create a small 4-frame test shot using registered assets, render all 4 frames,
        # delete frame_0002.png, and verify re-render renders ONLY 1 frame (frame 2)!
        shot_json = {
            "schema_version": 2,
            "fps": 24,
            "resolution": [1920, 1080],
            "seed": 77,
            "shot": {
                "id": "cache_resume_test",
                "frames": 4,
                "backend": "blender",
                "environment": "moon_forest@1",
                "actors": [
                    {"id": "swordsman", "asset": "swordsman@1", "action": "idle_wind@1"}
                ],
                "camera": {"template": "establishing_parallax@1"},
            },
        }
        tmp_shot = self.root / "projects" / "benchmark" / "_tmp_cache_resume_test.json"
        try:
            tmp_shot.write_text(json.dumps(shot_json, indent=2), encoding="utf-8")
            self.assertEqual(cli_main(["render", "--shot", str(tmp_shot.relative_to(self.root)), "--profile", "preview"]), EXIT_OK)
            frames_dir = self.root / "renders" / "benchmark" / "preview" / "cache_resume_test" / "frames"
            f2 = frames_dir / "frame_0002.png"
            self.assertTrue(f2.is_file())
            f2.unlink()
            self.assertFalse(f2.exists())

            # Re-render without --force -> should restore ONLY frame_0002.png!
            self.assertEqual(cli_main(["render", "--shot", str(tmp_shot.relative_to(self.root)), "--profile", "preview"]), EXIT_OK)
            self.assertTrue(f2.is_file())
            rm = json.loads((frames_dir.parent / "render_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(rm["rendered_frames"], [2])
            self.assertEqual(rm["skipped_cached_count"], 3)
        finally:
            tmp_shot.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
