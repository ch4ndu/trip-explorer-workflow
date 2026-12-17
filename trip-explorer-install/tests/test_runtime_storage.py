from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from runtime_storage import check_local_ignore, prepare_runtime


class RuntimeStorageTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name).resolve() / "project"
        self.project.mkdir()
        environment = patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.excludesFile",
                                 GIT_CONFIG_VALUE_0=os.devnull)
        environment.start()
        self.addCleanup(environment.stop)
        self.git("init", "-q")
        self.runtime = self.project / ".local/trip-explorer"
        self.exclude = self.project / ".git/info/exclude"
        self.exclude.parent.mkdir(exist_ok=True)
        self.original = b"# Local settings\r\n/private"
        self.exclude.write_bytes(self.original)

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.project), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_check_is_read_only_and_prepare_is_idempotent(self) -> None:
        args = [sys.executable, str(SCRIPTS / "runtime_storage.py"), "--project", str(self.project),
                "--context-id", "task_1"]
        self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
        self.assertEqual(self.exclude.read_bytes(), self.original)
        self.assertFalse(self.runtime.parent.exists())
        subprocess.run([*args, "--prepare"], check=True, capture_output=True)
        report = self.runtime / "task_1/report.html"
        report.write_text("prior work")
        subprocess.run(args, check=True, capture_output=True)
        self.assertEqual(prepare_runtime(self.project, "task_1"), report.parent)
        self.assertEqual(report.read_text(), "prior work")
        self.assertEqual(self.exclude.read_bytes(), self.original + b"\n/.local/trip-explorer/\n")
        self.git("check-ignore", "-q", str(report))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse((self.project / ".gitignore").exists())

    def test_existing_coverage_preserves_exclude_file(self) -> None:
        (self.project / ".gitignore").write_text("/.local/\n")
        self.assertEqual(prepare_runtime(self.project), self.runtime)
        self.assertTrue(self.runtime.is_dir())
        self.assertEqual(self.exclude.read_bytes(), self.original)

    def test_wildcard_must_cover_the_directory_and_its_reports_on_first_use(self) -> None:
        for extra in ("", "!/.local/trip-explorer/task/\n!/.local/trip-explorer/task/report.html\n"):
            with self.subTest(extra=extra):
                (self.project / ".gitignore").write_text("/.local/trip-explorer/**\n" + extra)
                task = prepare_runtime(self.project, "task")
                self.assertEqual(check_local_ignore(self.project, "task"), task)
                for name in ("report.md", "report.html"):
                    self.git("check-ignore", "-q", str(task / name))
                task.rmdir()
                self.runtime.rmdir()
                self.exclude.write_bytes(self.original)

    def test_explicit_negation_stops_before_creating_task_storage(self) -> None:
        ignore = self.project / ".gitignore"
        ignore.write_text("!/.local/trip-explorer/\n")
        with self.assertRaises(RuntimeError):
            prepare_runtime(self.project, "task")
        self.assertFalse((self.runtime / "task").exists())
        self.assertEqual(ignore.read_text(), "!/.local/trip-explorer/\n")
        self.assertEqual(self.exclude.read_bytes(), self.original)

    def test_read_only_checkout_stops_before_changing_exclusions(self) -> None:
        with patch("runtime_storage.os.access", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "not writable"):
                prepare_runtime(self.project, "task")
        self.assertEqual(self.exclude.read_bytes(), self.original)
        self.assertFalse(self.runtime.parent.exists())

    def test_linked_worktree_shares_only_exclude_file(self) -> None:
        try:
            self.git("config", "--get", "user.name")
            self.git("config", "--get", "user.email")
        except subprocess.CalledProcessError:
            self.skipTest("Creating a disposable worktree requires a configured Git identity")
        self.git("commit", "--allow-empty", "-m", "Seed linked worktree fixture")
        self.assertEqual(self.git("log", "-1", "--format=%B"), "Seed linked worktree fixture")
        linked = self.project.parent / "linked"
        self.git("worktree", "add", "--detach", str(linked))
        self.assertEqual(prepare_runtime(linked), linked / ".local/trip-explorer")
        self.assertFalse(self.runtime.exists())
        self.assertTrue(self.exclude.read_bytes().endswith(b"/.local/trip-explorer/\n"))

    def test_tracked_files_block_initialization(self) -> None:
        self.runtime.mkdir(parents=True)
        existing = self.runtime / "report.md"
        existing.write_text("tracked")
        self.git("add", "-f", str(existing))
        with self.assertRaises((RuntimeError, OSError)):
            prepare_runtime(self.project, "task")
        self.assertEqual(self.exclude.read_bytes(), self.original)
        self.assertEqual(existing.read_text(), "tracked")
        self.assertEqual(self.git("ls-files"), ".local/trip-explorer/report.md")
        self.assertFalse((self.runtime / "task").exists())

    def test_unsafe_paths_stop_before_writes(self) -> None:
        for context in ("../escape", ".runner-staging", str(self.project.parent / "escape")):
            with self.subTest(context=context), self.assertRaises((RuntimeError, OSError)):
                prepare_runtime(self.project, context)
        self.assertFalse(self.runtime.parent.exists())
        self.runtime.parent.symlink_to(self.project.parent, target_is_directory=True)
        with self.assertRaises((RuntimeError, OSError)):
            prepare_runtime(self.project)
        self.assertFalse((self.project.parent / "trip-explorer").exists())
        self.assertEqual(self.exclude.read_bytes(), self.original)

    def test_exclude_symlink_cannot_redirect_the_rule(self) -> None:
        target = self.project.parent / "unrelated"
        self.exclude.rename(target)
        self.exclude.symlink_to(target)
        with self.assertRaises((RuntimeError, OSError)):
            prepare_runtime(self.project)
        self.assertEqual(target.read_bytes(), self.original)
        self.assertFalse(self.runtime.parent.exists())
