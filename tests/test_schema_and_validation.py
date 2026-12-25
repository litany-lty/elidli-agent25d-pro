"""Tests for v2 schemas, path security containment, license/status/hash gates, and manual_required exits."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agent25d.cli import main as cli_main
from agent25d.errors import EXIT_MANUAL_REQUIRED, EXIT_VALIDATION, ManualRequiredError, PathSecurityError, ValidationError
from agent25d.paths import find_repo_root, resolve_within
from agent25d.validate import validate_target


class TestSchemaAndValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.root = find_repo_root()
        cls.s04 = cls.root / "projects" / "benchmark" / "s04_strike.json"
        cls.s04_data = json.loads(cls.s04.read_text(encoding="utf-8"))

    def test_path_traversal_rejected(self) -> None:
        with self.assertRaises(PathSecurityError):
            resolve_within(self.root, "../../etc/passwd")

    def test_unknown_action_exits_manual_required(self) -> None:
        bad = json.loads(json.dumps(self.s04_data))
        bad["shot"]["actors"][0]["action"] = "flying_dragon_spin@1"
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "benchmark") as tf:
            json.dump(bad, tf)
            tf.flush()
            rc = cli_main(["validate", tf.name])
            self.assertEqual(rc, EXIT_MANUAL_REQUIRED)

    def test_non_blender_backend_no_silent_downgrade(self) -> None:
        bad = json.loads(json.dumps(self.s04_data))
        bad["shot"]["backend"] = "cpu_animatic"
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "benchmark") as tf:
            json.dump(bad, tf)
            tf.flush()
            with self.assertRaises(ManualRequiredError):
                validate_target(self.root, Path(tf.name))

    def test_unapproved_asset_blocked_in_final_profile(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "benchmark") as tf:
            json.dump(self.s04_data, tf)
            tf.flush()
            # Simulate draft manifest status via custom asset_map
            from agent25d.catalog import lookup_asset_map
            from agent25d.validate import validate_v2_shot
            amap = lookup_asset_map(self.root)
            amap["swordsman@1"] = {**amap["swordsman@1"], "status": "draft"}
            # Draft allowed in preview, rejected in final
            ok_prev = validate_v2_shot(self.root, Path(tf.name), profile="preview", asset_map=amap)
            self.assertTrue(ok_prev["ok"])
            with self.assertRaises(ManualRequiredError):
                validate_v2_shot(self.root, Path(tf.name), profile="final", asset_map=amap)

    def test_hash_mismatch_rejected(self) -> None:
        from agent25d.catalog import lookup_asset_map
        from agent25d.validate import validate_v2_shot
        amap = lookup_asset_map(self.root)
        amap["swordsman@1"] = {**amap["swordsman@1"], "sha256": "0" * 64}
        with self.assertRaises(ValidationError):
            validate_v2_shot(self.root, self.s04, profile="preview", asset_map=amap)

    def test_out_of_bounds_vfx_interval_rejected(self) -> None:
        bad = json.loads(json.dumps(self.s04_data))
        bad["shot"]["vfx"][0]["end_exclusive"] = 999
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=self.root / "projects" / "benchmark") as tf:
            json.dump(bad, tf)
            tf.flush()
            rc = cli_main(["validate", tf.name])
            self.assertEqual(rc, EXIT_VALIDATION)


if __name__ == "__main__":
    unittest.main()
