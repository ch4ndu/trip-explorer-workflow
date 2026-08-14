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
                "--broad-check", "make verify",
            )
            self.assertEqual(install.returncode, 0, install.stderr)
            self.assertEqual(json.loads(install.stdout)["result"], "installed")
            self.assertTrue((project / ".agents/skills/trip-explorer-workflow/SKILL.md").is_file())
            self.assertTrue((project / ".agents/trip-explorer/bin/validate_installed.py").is_file())
            self.assertTrue((project / ".agents/trip-explorer/bin/cmux_observer.py").is_file())
            self.assertFalse((project / ".agents/trip-explorer/bin/tmux_dashboard.py").exists())
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            report = json.loads(validate.stdout)
            self.assertTrue(report["base_matches_manifest"])
            self.assertFalse(report["customized_from_base"])
            config = project / ".agents/trip-explorer/config.json"
            data = json.loads(config.read_text())
            self.assertEqual(data["observability"]["cmux"], "auto")
            self.assertNotIn("tmux", data)
            data["documentation"]["no_change_text"] = "No durable rule changed."
            config.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            customized = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(customized.returncode, 0, customized.stdout + customized.stderr)
            self.assertTrue(json.loads(customized.stdout)["config_customized"])
            upgrade = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
            self.assertEqual(json.loads(upgrade.stdout)["result"], "already-current")

    def test_cmux_observer_falls_back_without_cmux(self) -> None:
        environment = os.environ.copy()
        environment["PATH"] = ""
        observed = command(
            str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "emit",
            "--source", "worker", "--event", "tool-completed",
            "--message", "focused tests passed",
            env=environment,
        )
        self.assertEqual(observed.returncode, 0, observed.stderr)
        report = json.loads(observed.stdout)
        self.assertFalse(report["active"])
        self.assertEqual(report["reason"], "cmux-not-installed")

    def test_cmux_observer_parses_created_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake = root / "cmux"
            fake.write_text(
                "#!/bin/sh\n"
                "if [ \"$1\" = ping ]; then exit 0; fi\n"
                "if [ \"$1\" = new-workspace ]; then echo 'Created workspace workspace:7'; fi\n"
                "exit 0\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root)
            observed = command(
                str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "start",
                "--context", "bounded_test", "--project", str(root),
                env=environment,
            )
            self.assertEqual(observed.returncode, 0, observed.stderr)
            report = json.loads(observed.stdout)
            self.assertTrue(report["active"])
            self.assertEqual(report["workspace"], "workspace:7")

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


if __name__ == "__main__":
    unittest.main()
