from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_workflow_doctor as doctor_fixtures
import test_package as package_fixtures
from upgrade_preview import create_preview
from validate_installed import guidance_path, inspect_installation
from workflow_doctor import diagnose


class GuidancePathsTest(unittest.TestCase):
    def test_directory_guidance_survives_fresh_install_same_version_check_and_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            fixture = package_fixtures.PackageTest()
            project = fixture.project(root)
            (project / "docs/nested").mkdir(parents=True)
            (project / "docs/nested/guide.md").write_text("Retain directory guidance")
            files = fixture.role_files(root)
            config = json.loads(files[0].read_text())
            config["guidance"] = ["AGENTS.md", "docs"]
            files[0].write_text(json.dumps(config))
            first = fixture.install(project, files)
            self.assertEqual(first.returncode, 0, first.stderr)
            again = fixture.install(project, files)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(json.loads(again.stdout)["result"], "already-current")
            report, _ = inspect_installation(project)
            self.assertTrue(report["config_valid"])
            output = project / ".local/trip-explorer/preview"
            base = project / ".agents/trip-explorer/base" / report["version"]
            create_preview(project, output, new_base=base, target_version="999.0.0")
            policy = "skills/trip-explorer-workflow/assets/progression-policy.json"
            self.assertEqual((output / "proposed" / policy).read_bytes(), (base / policy).read_bytes())
            self.assertEqual((output / "snapshot/guidance/docs/nested/guide.md").read_text(),
                             "Retain directory guidance")

    def test_progression_policy_drift_blocks_same_version_install(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            fixture = package_fixtures.PackageTest()
            project = fixture.project(root)
            files = fixture.role_files(root)
            first = fixture.install(project, files)
            self.assertEqual(first.returncode, 0, first.stderr)
            policy = project / ".agents/skills/trip-explorer-workflow/assets/progression-policy.json"
            policy.write_text("{}")
            report, _ = inspect_installation(project)
            self.assertTrue(report["base_matches_manifest"])
            errors = {item["code"] for item in report["checks"] if item["severity"] == "error"}
            self.assertIn("installation.policy", errors)
            self.assertNotEqual(fixture.install(project, files).returncode, 0)
            self.assertEqual(policy.read_text(), "{}")

    def test_directory_guidance_is_valid_without_hashing_its_contents(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project, state = doctor_fixtures.DoctorTest().fixture(Path(temporary))
            directory = project / "docs"
            (directory / "nested/empty").mkdir(parents=True)
            (directory / "nested/guide.md").write_text("Project guidance")
            config = json.loads((state / "config.json").read_text())
            config["guidance"] = ["docs", "docs/nested", "docs/nested/guide.md"]
            (state / "config.json").write_text(json.dumps(config))
            with patch.object(Path, "read_bytes", side_effect=AssertionError("guidance validation must not hash contents")):
                self.assertEqual(guidance_path(project, "docs"), directory)
            self.assertTrue(inspect_installation(project)[0]["config_valid"])
            self.assertEqual(diagnose(project)["status"], "healthy")

    def test_directory_guidance_rejects_links_special_files_and_missing_paths(self) -> None:
        for mutation in ("link", "dangling-link", "special", "missing"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                project, state = doctor_fixtures.DoctorTest().fixture(root)
                (project / "docs/nested").mkdir(parents=True)
                config = json.loads((state / "config.json").read_text())
                config["guidance"] = ["docs"]
                (state / "config.json").write_text(json.dumps(config))
                if mutation == "link":
                    (project / "docs/nested/link").symlink_to(root, target_is_directory=True)
                elif mutation == "dangling-link":
                    (project / "docs/nested/link").symlink_to(root / "absent")
                elif mutation == "special":
                    os.mkfifo(project / "docs/nested/pipe")
                else:
                    config["guidance"] = ["absent"]
                    (state / "config.json").write_text(json.dumps(config))
                self.assertFalse(inspect_installation(project)[0]["config_valid"])
                self.assertEqual(diagnose(project)["status"], "error")


if __name__ == "__main__":
    unittest.main()
