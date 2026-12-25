"""End-to-end CLI tests proving JSON-only shot creation compiles & renders via Blender."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from agent25d.cli import main as cli_main
from agent25d.errors import EXIT_OK
from agent25d.paths import find_repo_root


class TestBlenderE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = find_repo_root()

    def test_doctor_and_catalog_verify_hashes(self) -> None:
        self.assertEqual(cli_main(["doctor"]), EXIT_OK)
        self.assertEqual(cli_main(["catalog", "--verify-hashes"]), EXIT_OK)

    def test_json_only_shot_authoring_builds_and_previews(self) -> None:
        # Author a brand-new shot strictly in JSON reusing registered assets -> build -> preview!
        shot_json = {
            "schema_version": 2,
            "fps": 24,
            "resolution": [1920, 1080],
            "seed": 123,
            "shot": {
                "id": "e2e_json_only_shot",
                "frames": 6,
                "backend": "blender",
                "environment": "moon_forest@1",
                "actors": [
                    {
                        "id": "swordsman",
                        "asset": "swordsman@1",
                        "action": "idle_wind@1",
                        "transform": {"location": [-1.2, 2.2, 0.0], "rotation_z_deg": 90.0},
                    },
                    {
                        "id": "opponent",
                        "asset": "opponent@1",
                        "action": "guard_ready@1",
                        "transform": {"location": [1.2, 2.2, 0.0], "rotation_z_deg": -90.0},
                    },
                ],
                "camera": {"template": "duel_over_shoulder@1"},
            },
        }
        tmp_shot = self.root / "projects" / "benchmark" / "_tmp_e2e_json_only_shot.json"
        try:
            tmp_shot.write_text(json.dumps(shot_json, indent=2), encoding="utf-8")
            rel = str(tmp_shot.relative_to(self.root))
            self.assertEqual(cli_main(["validate", rel, "--profile", "final"]), EXIT_OK)
            self.assertEqual(cli_main(["build", "--shot", rel]), EXIT_OK)
            self.assertEqual(cli_main(["preview", "--shot", rel, "--frames", "0,5"]), EXIT_OK)
            sheet = self.root / "renders" / "benchmark" / "preview" / "e2e_json_only_shot_sample" / "e2e_json_only_shot_preview_sheet.png"
            self.assertTrue(sheet.is_file())
        finally:
            tmp_shot.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
