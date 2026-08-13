from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def command(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], check=False, capture_output=True, text=True, env=env)


class PackageTest(unittest.TestCase):
    def project(self, root: Path) -> Path:
        project = root / "project"
        project.mkdir()
        subprocess.run(["git", "init", "-b", "main", str(project)], check=True, capture_output=True)
        (project / "AGENTS.md").write_text("# Guidance\n")
        return project

    def test_package_validator(self) -> None:
        result = command(str(SCRIPTS / "validate_package.py"), "--root", str(ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["valid"])

    def test_fresh_install_validate_and_stage_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            install = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--guidance", "AGENTS.md", "--focused-check", "make test",
                "--broad-check", "make verify", "--tmux", "off",
            )
            self.assertEqual(install.returncode, 0, install.stderr)
            self.assertEqual(json.loads(install.stdout)["result"], "installed")
            self.assertTrue((project / ".agents/skills/trip-explorer-workflow/SKILL.md").is_file())
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            report = json.loads(validate.stdout)
            self.assertTrue(report["base_matches_manifest"])
            self.assertFalse(report["customized_from_base"])
            config = project / ".agents/trip-explorer/config.json"
            data = json.loads(config.read_text())
            data["tmux"]["mode"] = "auto"
            config.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            customized = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(customized.returncode, 0, customized.stdout + customized.stderr)
            self.assertTrue(json.loads(customized.stdout)["config_customized"])
            upgrade = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
            self.assertEqual(json.loads(upgrade.stdout)["result"], "already-current")

    def test_install_rejects_non_root_and_escaping_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            child = project / "child"
            child.mkdir()
            wrong_root = command(str(SCRIPTS / "install.py"), "--project", str(child))
            self.assertNotEqual(wrong_root.returncode, 0)
            escape = command(str(SCRIPTS / "install.py"), "--project", str(project), "--guidance", "../outside")
            self.assertNotEqual(escape.returncode, 0)

    def test_custom_config_rejects_escaping_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            install = command(str(SCRIPTS / "install.py"), "--project", str(project), "--guidance", "AGENTS.md")
            self.assertEqual(install.returncode, 0, install.stderr)
            config = project / ".agents/trip-explorer/config.json"
            data = json.loads(config.read_text())
            data["guidance"] = ["../outside"]
            config.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertNotEqual(validate.returncode, 0)
            self.assertFalse(json.loads(validate.stdout)["config_valid"])

    def test_custom_config_rejects_symlinked_guidance_ancestry(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            docs = project / "docs"
            docs.mkdir()
            (docs / "GUIDE.md").write_text("# Guide\n")
            (project / "guide-alias").symlink_to(docs, target_is_directory=True)
            install = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertEqual(install.returncode, 0, install.stderr)
            config = project / ".agents/trip-explorer/config.json"
            data = json.loads(config.read_text())
            data["guidance"] = ["guide-alias/GUIDE.md"]
            config.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertNotEqual(validate.returncode, 0)
            self.assertFalse(json.loads(validate.stdout)["config_valid"])

    def test_install_rejects_symlinked_destination_ancestry(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            outside = root / "outside"
            outside.mkdir()
            (project / ".agents").symlink_to(outside, target_is_directory=True)
            install = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertNotEqual(install.returncode, 0)
            self.assertEqual(list(outside.iterdir()), [])

    def test_tmux_off_and_unavailable_are_successful(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            off = command(str(SCRIPTS / "tmux_dashboard.py"), "start", "--project", str(project), "--context", "example", "--mode", "off")
            self.assertEqual(off.returncode, 0, off.stderr)
            self.assertEqual(json.loads(off.stdout)["reason"], "off")
            environment = dict(os.environ)
            empty_path = Path(temporary) / "empty-path"
            empty_path.mkdir()
            environment["PATH"] = str(empty_path)
            unavailable = command(str(SCRIPTS / "tmux_dashboard.py"), "start", "--project", str(project), "--context", "example", "--mode", "auto", env=environment)
            self.assertEqual(unavailable.returncode, 0, unavailable.stderr)
            self.assertEqual(json.loads(unavailable.stdout)["reason"], "tmux-unavailable")
            invalid = command(str(SCRIPTS / "tmux_dashboard.py"), "start", "--project", str(project), "--context", "feature-a", "--mode", "off")
            self.assertEqual(invalid.returncode, 0, invalid.stderr)
            self.assertIn("context must match", json.loads(invalid.stdout)["reason"])
            outside = Path(temporary) / "outside"
            outside.mkdir()
            state_root = project / ".local/trip-explorer"
            state_root.mkdir(parents=True, exist_ok=True)
            (state_root / "aliased").symlink_to(outside, target_is_directory=True)
            aliased = command(str(SCRIPTS / "tmux_dashboard.py"), "start", "--project", str(project), "--context", "aliased", "--mode", "off")
            self.assertEqual(aliased.returncode, 0, aliased.stderr)
            self.assertIn("must not be a symlink", json.loads(aliased.stdout)["reason"])


if __name__ == "__main__":
    unittest.main()
