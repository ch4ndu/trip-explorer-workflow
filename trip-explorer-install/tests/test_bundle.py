from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_bundle import export_bundle, sources, verify_bundle
import test_package as fixtures
from test_package import command

ROOT = Path(__file__).resolve().parents[2]


class BundleTest(unittest.TestCase):
    def test_complete_archive_round_trip_installs_offline(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "workflow.zip"
            report = export_bundle(ROOT, archive)
            self.assertTrue(verify_bundle(archive)["valid"])
            self.assertEqual(report["version"], (ROOT / "VERSION").read_text().strip())
            self.assertEqual(archive.with_suffix(".zip.sha256").read_text().split()[0],
                             hashlib.sha256(archive.read_bytes()).hexdigest())
            with zipfile.ZipFile(archive) as bundle:
                self.assertTrue(all("/.git/" not in name and "/.local/" not in name and "__pycache__" not in name
                                    for name in bundle.namelist()))
                bundle.extractall(root / "extracted")
            package = root / "extracted" / f"trip-explorer-workflow-{report['version']}" / "trip-explorer-install"
            checked = command(str(package / "scripts/validate_package.py"), "--root", str(package))
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            fixture = fixtures.PackageTest()
            project = fixture.project(root)
            config, adapters, preflight = fixture.role_files(root)
            installed = command(str(package / "scripts/install.py"), "--project", str(project),
                                "--config-file", str(config), "--adapters-file", str(adapters),
                                "--preflight-file", str(preflight))
            self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
            runtime = json.loads((package / "runtime-files.json").read_text())
            for name in runtime:
                self.assertEqual((project / ".agents/trip-explorer/bin" / name).read_bytes(),
                                 (package / "scripts" / name).read_bytes())
            checked = command(str(project / ".agents/trip-explorer/bin/validate_installed.py"), "--project", str(project))
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            self.assertEqual((project / "AGENTS.md").read_text(), "# Existing guidance\n")
            for reference in ("references/guidance-quality.md", "references/behavior-testing.md",
                              "references/reports.md", "references/engineering-baseline.md", "assets/report.html"):
                self.assertEqual((project / ".agents/skills/trip-explorer-workflow" / reference).read_bytes(),
                                 (package / "assets/templates/trip-explorer-workflow" / reference).read_bytes())

    def test_deterministic_no_overwrite_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "one.zip", root / "two.zip"
            export_bundle(ROOT, first)
            export_bundle(ROOT, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with self.assertRaisesRegex(ValueError, "unused"):
                export_bundle(ROOT, first)
            tampered = root / "tampered.zip"
            with zipfile.ZipFile(first) as source, zipfile.ZipFile(tampered, "w") as target:
                for info in source.infolist():
                    data = source.read(info.filename)
                    if info.filename.endswith("/README.md"):
                        data += b"changed"
                    target.writestr(info, data)
            with self.assertRaisesRegex(ValueError, "checksums"):
                verify_bundle(tampered)
            with zipfile.ZipFile(root / "escape.zip", "w") as target:
                target.writestr("root/../outside", "no")
            with self.assertRaisesRegex(ValueError, "unsafe"):
                verify_bundle(root / "escape.zip")

    def test_source_symlinks_and_same_version_damage_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "trip-explorer-install").symlink_to(ROOT / "trip-explorer-install", target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlink"):
                sources(root)
            fixture = fixtures.PackageTest()
            project = fixture.project(root)
            installed = fixture.install(project, fixture.role_files(root))
            self.assertEqual(installed.returncode, 0, installed.stderr)
            (project / ".agents/trip-explorer/bin/claude_console.py").write_text("damaged\n")
            again = command(str(ROOT / "trip-explorer-install/scripts/install.py"), "--project", str(project))
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("needs repair", again.stderr)

    def test_same_version_install_recognizes_manifest_host_skill_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fixture = fixtures.PackageTest()
            project = fixture.project(root)
            installed = fixture.install(project, fixture.role_files(root))
            self.assertEqual(installed.returncode, 0, installed.stderr)
            (project / ".claude").mkdir()
            shutil.move(str(project / ".agents/skills"), str(project / ".claude/skills"))
            manifest_path = project / ".agents/trip-explorer/manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["skills_root"] = ".claude/skills"
            manifest_path.write_text(json.dumps(manifest))
            again = command(str(ROOT / "trip-explorer-install/scripts/install.py"), "--project", str(project))
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(json.loads(again.stdout)["result"], "already-current")

    def test_hidden_scratch_and_unlisted_scripts_are_excluded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, data in sources(ROOT).items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            for name in ("scripts/.local/private.py", "scripts/secrets.py", "scripts/scratch/private.py",
                         "assets/templates/.local/private.md", "tests/.private.py", "tests/__pycache__/private.py"):
                target = root / "trip-explorer-install" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("private fixture data")
            for name in ("MILESTONES.md", ".local/planning/MILESTONES.md",
                         ".local/cli-compatibility/cli-qualification-20261004.md",
                         ".local/research/proposal.md", ".local/audits/report.md", ".local/reviews/review.md"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("private fixture data")
            self.assertFalse(any(data == b"private fixture data" for data in sources(root).values()))

    def test_malformed_manifest_and_incomplete_runtime_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = root / "original.zip"
            export_bundle(ROOT, original)
            for case in ("manifest-array", "runtime-incomplete"):
                altered = root / (case + ".zip")
                with zipfile.ZipFile(original) as source:
                    contents = {item.filename: source.read(item.filename) for item in source.infolist()}
                manifest_name = next(name for name in contents if name.endswith("/bundle-manifest.json"))
                if case == "manifest-array":
                    contents[manifest_name] = b"[]"
                else:
                    runtime_name = next(name for name in contents if name.endswith("/runtime-files.json"))
                    contents[runtime_name] = b'["cmux_role_runner.py"]'
                    manifest = json.loads(contents[manifest_name])
                    manifest["files"]["trip-explorer-install/runtime-files.json"] = hashlib.sha256(contents[runtime_name]).hexdigest()
                    contents[manifest_name] = json.dumps(manifest).encode()
                with zipfile.ZipFile(altered, "w") as target:
                    for name, data in contents.items():
                        target.writestr(name, data)
                result = command(str(ROOT / "trip-explorer-install/scripts/export_bundle.py"), "--verify", str(altered))
                self.assertNotEqual(result.returncode, 0, case)
                self.assertFalse(json.loads(result.stdout)["valid"], case)
                self.assertNotIn("Traceback", result.stderr)
