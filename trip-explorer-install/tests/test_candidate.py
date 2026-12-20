from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from runtime_storage import prepare_runtime


class CandidateTest(unittest.TestCase):
    def test_handoff_allows_owned_edits_that_stale_frozen_review(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()

        def git(*args: str) -> None:
            subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)

        git("init", "-q")
        name = "nested/file [1]"
        owned = root / name
        owned.parent.mkdir()
        owned.write_text("removed\n")
        (root / "guard").write_text("private\n")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-qm", "base")
        task = prepare_runtime(root, "task")
        scope = task / "scope.json"
        scope.write_text(json.dumps({"owned": [name], "shared": [], "protected": ["guard"],
                                     "reviewable": [name]}))
        owned.write_text("staged\n")
        git("add", "--", name)
        owned.write_text("unstaged\n")
        index = root / ".git/index"
        before = index.read_bytes()

        def run(*args: str, expected: int = 0) -> dict:
            result = subprocess.run([sys.executable, str(SCRIPTS / "candidate.py"), "--project",
                                     str(root), "--context-id", "task", "--packet", "one", *args],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, expected, result.stderr)
            return json.loads(result.stdout)

        receipt = run("freeze", "--scope", str(scope))
        patch = (Path(receipt["packet"]) / "changes.patch").read_text()
        for line in ("-removed", "+staged", "-staged", "+unstaged"):
            self.assertIn(line, patch.splitlines())
        self.assertNotIn("private", patch)
        compare = ("compare", "--sha256", receipt["sha256"], "--phase")
        self.assertTrue(run(*compare, "frozen")["ok"])
        owned.unlink()
        self.assertEqual(run(*compare, "handoff")["changed"], [name])
        self.assertEqual(run(*compare, "frozen", expected=2)["blocked"], [name])
        (root / "guard").write_text("altered\n")
        self.assertEqual(run(*compare, "handoff", expected=2)["blocked"], ["guard"])
        self.assertEqual(index.read_bytes(), before)
