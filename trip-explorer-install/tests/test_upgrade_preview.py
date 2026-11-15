from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from upgrade_preview import SKILLS, check_preview, create_preview, tree


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


class UpgradePreviewTest(unittest.TestCase):
    def fixture(self, root: Path, skills_root: str = ".agents/skills") -> tuple[Path, Path, Path]:
        project = root / "project"
        project.mkdir()
        subprocess.run(["git", "init", "-q", str(project)], check=True, capture_output=True)
        state = project / ".agents/trip-explorer"
        base = state / "base/0.1.0"
        for name in SKILLS:
            write(base / "skills" / name / "SKILL.md", f"old {name}\n")
        write(base / "bin/runner.py", "print('old')\n")
        for name in ("upstream.txt", "local.txt", "conflict.txt", "identical.txt", "removed.txt", "local-delete.txt", "both-delete.txt", "delete-modified.txt"):
            write(base / "bin" / name, "old\n")
        for name in SKILLS:
            shutil.copytree(base / "skills" / name, project / skills_root / name)
        shutil.copytree(base / "bin", state / "bin")
        manifest = {"version": "0.1.0", "base": {name: entry["sha256"] for name, entry in tree(base).items() if entry["kind"] == "file"}}
        if skills_root != ".agents/skills":
            manifest["skills_root"] = skills_root
        write(state / "manifest.json", json.dumps(manifest))
        write(state / "config.json", json.dumps({"guidance": ["docs/guidance.md"], "reports": {"format": "md"}}))
        write(state / "adapters.json", '{"adapters": {"custom": "preserved"}}')
        write(state / "preflight.json", '{"receipts": []}')
        write(project / "AGENTS.md", "Project-owned instructions\n")
        write(project / "docs/guidance.md", "Project-owned guidance\n")
        new_base = root / "candidate"
        shutil.copytree(base, new_base)
        output = project / ".local/previews/0.2.0"
        return project, new_base, output

    def preview(self, project: Path, candidate: Path, output: Path) -> dict:
        path = create_preview(project, output, new_base=candidate, target_version="0.2.0")
        return json.loads(path.read_text())

    def test_three_way_proposal_preserves_customization_and_marks_conflicts(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            active = project / ".agents/trip-explorer/bin"
            write(candidate / "bin/upstream.txt", "new upstream\n")
            write(active / "local.txt", "local customization\n")
            write(active / "conflict.txt", "local divergence\n")
            write(candidate / "bin/conflict.txt", "upstream divergence\n")
            write(active / "identical.txt", "same edit\n")
            write(candidate / "bin/identical.txt", "same edit\n")
            (candidate / "bin/removed.txt").unlink()
            (active / "local-delete.txt").unlink()
            (active / "both-delete.txt").unlink()
            (candidate / "bin/both-delete.txt").unlink()
            write(active / "delete-modified.txt", "keep customization\n")
            (candidate / "bin/delete-modified.txt").unlink()
            write(active / "custom.py", "custom adapter\n")
            write(candidate / "bin/added.py", "new runtime\n")
            write(active / "collision.py", "active addition\n")
            write(candidate / "bin/collision.py", "upstream addition\n")
            before_state = tree(project / ".agents")
            proposal = self.preview(project, candidate, output)
            self.assertEqual(tree(project / ".agents"), before_state)
            entries = {entry["path"]: entry for entry in proposal["entries"]}
            expected = {"upstream.txt": "upstream-only", "local.txt": "local-only", "conflict.txt": "conflict",
                        "identical.txt": "both-changed", "removed.txt": "removed", "local-delete.txt": "local-only",
                        "both-delete.txt": "removed", "delete-modified.txt": "conflict", "custom.py": "local-only",
                        "added.py": "added", "collision.py": "conflict", "runner.py": "unchanged"}
            for name, classification in expected.items():
                self.assertEqual(entries["bin/" + name]["classification"], classification, name)
            self.assertEqual((output / "proposed/bin/upstream.txt").read_text(), "new upstream\n")
            self.assertEqual((output / "proposed/bin/local.txt").read_text(), "local customization\n")
            self.assertEqual((output / "proposed/bin/custom.py").read_text(), "custom adapter\n")
            self.assertFalse((output / "proposed/bin/conflict.txt").exists())
            self.assertFalse((output / "proposed/bin/removed.txt").exists())
            self.assertFalse((output / "proposed/bin/local-delete.txt").exists())
            self.assertEqual((output / "snapshot/active/bin/conflict.txt").read_text(), "local divergence\n")
            self.assertEqual((output / "snapshot/state/config.json").read_bytes(), (project / ".agents/trip-explorer/config.json").read_bytes())
            self.assertEqual((output / "snapshot/guidance/AGENTS.md").read_bytes(), (project / "AGENTS.md").read_bytes())
            diff = (output / "changes.diff").read_text()
            self.assertIn("+local divergence", diff)
            self.assertIn("+upstream divergence", diff)
            self.assertIn("-old", diff)
            self.assertIn("No complete candidate", (output / "final.diff").read_text())
            checked = check_preview(output / "proposal.json")
            self.assertTrue(checked["current"])
            self.assertFalse(checked["ready_for_review"])
            self.assertFalse(checked["activation_approved"])

    def test_final_comparisons_show_activation_changes_and_preserved_customization(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            active = project / ".agents/trip-explorer/bin"
            write(active / "local.txt", "project customization\n")
            write(candidate / "bin/upstream.txt", "new upstream behavior\n")
            (candidate / "bin/removed.txt").unlink()
            self.preview(project, candidate, output)
            diff = (output / "final.diff").read_text()
            self.assertIn("--- active/bin/upstream.txt", diff)
            self.assertIn("+new upstream behavior", diff)
            self.assertIn("--- incoming/bin/local.txt", diff)
            self.assertIn("+project customization", diff)
            self.assertIn("--- active/bin/removed.txt", diff)
            self.assertNotIn("--- active/bin/local.txt", diff)
            self.assertTrue(check_preview(output / "proposal.json")["ready_for_review"])
            write(output / "final.diff", "concealed change\n")
            with self.assertRaisesRegex(ValueError, "artifacts changed"):
                check_preview(output / "proposal.json")

    def test_explicit_reconciliation_creates_a_new_bound_preview_without_activation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            active = project / ".agents/trip-explorer/bin"
            write(active / "conflict.txt", "project behavior\n")
            write(candidate / "bin/conflict.txt", "upstream behavior\n")
            self.preview(project, candidate, output)
            resolved = project / ".local/reconciled"
            shutil.copytree(output / "proposed", resolved)
            write(resolved / "bin/conflict.txt", "project behavior\nupstream behavior\n")
            reasons = project / ".local/resolutions.json"
            write(reasons, json.dumps({"bin/conflict.txt": "Keep project behavior and incorporate the upstream addition."}))
            new_output = project / ".local/previews/resolved"
            before = tree(project / ".agents")
            result = subprocess.run([sys.executable, str(SCRIPTS / "upgrade_preview.py"), "--project", str(project),
                                     "--new-base", str(candidate), "--target-version", "0.2.0", "--output", str(new_output),
                                     "--resolved-candidate", str(resolved), "--resolutions", str(reasons)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            checked = check_preview(new_output / "proposal.json")
            self.assertTrue(checked["ready_for_review"])
            self.assertEqual(checked["resolved_conflicts"], ["bin/conflict.txt"])
            self.assertEqual(checked["conflicts"], [])
            self.assertFalse(checked["activation_approved"])
            self.assertEqual(tree(project / ".agents"), before)
            self.assertFalse(check_preview(output / "proposal.json")["ready_for_review"])
            diff = (new_output / "final.diff").read_text()
            self.assertIn("--- active/bin/conflict.txt", diff)
            self.assertIn("+upstream behavior", diff)
            self.assertIn("--- incoming/bin/conflict.txt", diff)
            self.assertIn("+project behavior", diff)
            write(resolved / "bin/conflict.txt", "unreviewed drift\n")
            with self.assertRaisesRegex(ValueError, "reconciliation inputs changed"):
                check_preview(new_output / "proposal.json")
            write(resolved / "bin/conflict.txt", "project behavior\nupstream behavior\n")
            write(reasons, json.dumps({"bin/conflict.txt": "Different decision"}))
            with self.assertRaisesRegex(ValueError, "reconciliation inputs changed"):
                check_preview(new_output / "proposal.json")

    def test_reconciliation_rejects_missing_dispositions_scope_changes_and_symlinks(self) -> None:
        for case in ("missing-reason", "blank-reason", "non-conflict", "extra", "symlink", "overlap"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                project, candidate, output = self.fixture(Path(temp).resolve())
                write(project / ".agents/trip-explorer/bin/conflict.txt", "local\n")
                write(candidate / "bin/conflict.txt", "upstream\n")
                self.preview(project, candidate, output)
                resolved = project / ".local/reconciled"
                shutil.copytree(output / "proposed", resolved)
                write(resolved / "bin/conflict.txt", "resolved\n")
                reasons = project / ".local/resolutions.json"
                write(reasons, json.dumps({"bin/conflict.txt": "Explicit reconciliation"}))
                if case == "missing-reason":
                    write(reasons, "{}")
                elif case == "blank-reason":
                    write(reasons, json.dumps({"bin/conflict.txt": " "}))
                elif case == "non-conflict":
                    write(resolved / "bin/local.txt", "unrelated overwrite")
                elif case == "extra":
                    write(resolved / "new.txt", "unplanned")
                elif case == "symlink":
                    (resolved / "bin/conflict.txt").unlink()
                    (resolved / "bin/conflict.txt").symlink_to(candidate / "bin/conflict.txt")
                new_output = resolved / "nested" if case == "overlap" else project / ".local/previews/resolved"
                with self.assertRaises(ValueError):
                    create_preview(project, new_output, new_base=candidate, target_version="0.2.0",
                                   resolved_candidate=resolved, resolutions=reasons)
                self.assertFalse(new_output.exists())

    def test_inventory_detects_all_source_changes_including_additions_and_deletions(self) -> None:
        mutations = {
            "active-add": lambda p, c: write(p / ".agents/trip-explorer/bin/new.py", "new"),
            "active-delete": lambda p, c: (p / ".agents/trip-explorer/bin/runner.py").unlink(),
            "candidate-add": lambda p, c: write(c / "bin/new.py", "new"),
            "candidate-delete": lambda p, c: (c / "bin/runner.py").unlink(),
            "candidate-mode": lambda p, c: (c / "bin/runner.py").chmod(0o755),
            "config": lambda p, c: write(p / ".agents/trip-explorer/config.json", '{"guidance": []}'),
            "adapters": lambda p, c: write(p / ".agents/trip-explorer/adapters.json", '{"changed": true}'),
            "preflight": lambda p, c: write(p / ".agents/trip-explorer/preflight.json", '{"changed": true}'),
            "state-add": lambda p, c: write(p / ".agents/trip-explorer/custom-adapter.py", "new"),
            "guidance": lambda p, c: write(p / "docs/guidance.md", "changed"),
            "agents": lambda p, c: write(p / "AGENTS.md", "changed"),
            "base": lambda p, c: write(p / ".agents/trip-explorer/base/0.1.0/bin/runner.py", "changed"),
            "manifest": lambda p, c: write(p / ".agents/trip-explorer/manifest.json", (p / ".agents/trip-explorer/manifest.json").read_text() + "\n"),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                project, candidate, output = self.fixture(Path(temp).resolve())
                self.preview(project, candidate, output)
                self.assertTrue(check_preview(output / "proposal.json")["ready_for_review"])
                mutate(project, candidate)
                with self.assertRaises(ValueError):
                    check_preview(output / "proposal.json")

    def test_generated_artifacts_cannot_be_silently_changed_or_preview_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            self.preview(project, candidate, output)
            with self.assertRaisesRegex(ValueError, "already exists"):
                self.preview(project, candidate, output)
            write(output / "proposed/bin/runner.py", "unreviewed replacement")
            with self.assertRaisesRegex(ValueError, "artifacts changed"):
                check_preview(output / "proposal.json")

    def test_old_base_missing_or_hash_mismatch_requires_explicit_migration(self) -> None:
        for mutation in ("missing", "mismatch"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                project, candidate, output = self.fixture(Path(temp).resolve())
                base = project / ".agents/trip-explorer/base/0.1.0"
                if mutation == "missing":
                    base.rename(base.parent / "unmatched-version")
                else:
                    write(base / "bin/runner.py", "changed")
                with self.assertRaisesRegex(ValueError, "old base"):
                    self.preview(project, candidate, output)
                self.assertFalse(output.exists())

    def test_symlinks_escaping_skills_root_and_candidate_overlap_are_rejected(self) -> None:
        for mutation in ("candidate", "active", "output", "guidance", "skills-escape", "overlap"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                root = Path(temp).resolve()
                project, candidate, output = self.fixture(root)
                outside = root / "outside"
                outside.mkdir()
                if mutation == "candidate":
                    (candidate / "bin/link").symlink_to(outside, target_is_directory=True)
                elif mutation == "active":
                    (project / ".agents/trip-explorer/bin/link").symlink_to(outside, target_is_directory=True)
                elif mutation == "output":
                    (project / ".local").symlink_to(outside, target_is_directory=True)
                elif mutation == "guidance":
                    (project / "docs/guidance.md").unlink()
                    (project / "docs/guidance.md").symlink_to(outside / "missing")
                elif mutation == "skills-escape":
                    manifest = project / ".agents/trip-explorer/manifest.json"
                    value = json.loads(manifest.read_text())
                    value["skills_root"] = "../../outside"
                    manifest.write_text(json.dumps(value))
                else:
                    relocated = project / ".local/candidate"
                    relocated.parent.mkdir()
                    candidate.rename(relocated)
                    candidate, output = relocated, relocated / "preview"
                with self.assertRaises(ValueError):
                    self.preview(project, candidate, output)
                self.assertEqual(list(outside.iterdir()), [])

    def test_nonstandard_skills_root_and_file_directory_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve(), ".claude/skills")
            active = project / ".agents/trip-explorer/bin"
            write(active / "collision/local.py", "preserve")
            write(candidate / "bin/collision", "new file")
            proposal = self.preview(project, candidate, output)
            self.assertEqual(proposal["bindings"]["skills_root"], ".claude/skills")
            self.assertIn("bin/collision", proposal["conflicts"])
            self.assertIn("bin/collision/local.py", proposal["conflicts"])
            self.assertFalse((output / "proposed/bin/collision").exists())
            self.assertEqual((output / "snapshot/active/bin/collision/local.py").read_text(), "preserve")

    def test_output_cannot_create_directories_inside_local_active_skills(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, _ = self.fixture(Path(temp).resolve(), ".local/skills")
            output = project / ".local/skills/trip-explorer-workflow/previews/new"
            before = tree(project)
            with self.assertRaisesRegex(ValueError, "overlap active installation"):
                self.preview(project, candidate, output)
            self.assertEqual(tree(project), before)

    def test_removed_directory_with_kept_local_file_is_preserved_with_its_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            state = project / ".agents/trip-explorer"
            base = state / "base/0.1.0"
            for root in (base, state):
                write(root / "bin/customized/old.py", "old")
                (root / "bin/customized").chmod(0o750)
            manifest = json.loads((state / "manifest.json").read_text())
            manifest["base"] = {name: entry["sha256"] for name, entry in tree(base).items() if entry["kind"] == "file"}
            write(state / "manifest.json", json.dumps(manifest))
            write(state / "bin/customized/local.py", "local")
            proposal = self.preview(project, candidate, output)
            entries = {entry["path"]: entry for entry in proposal["entries"]}
            self.assertEqual(entries["bin/customized"]["action"], "preserve-active-only-directory")
            self.assertEqual(entries["bin/customized/old.py"]["action"], "remove")
            self.assertEqual((output / "proposed/bin/customized/local.py").read_text(), "local")
            self.assertEqual((output / "proposed/bin/customized").stat().st_mode & 0o777, 0o750)
            self.assertTrue(check_preview(output / "proposal.json")["ready_for_review"])

    def test_read_only_source_directories_can_be_snapshotted_before_permissions_are_restored(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            directory = project / ".agents/trip-explorer/bin/read_only"
            write(directory / "custom.py", "preserve")
            directory.chmod(0o555)
            self.preview(project, candidate, output)
            self.assertEqual((output / "snapshot/active/bin/read_only/custom.py").read_text(), "preserve")
            self.assertEqual((output / "snapshot/active/bin/read_only").stat().st_mode & 0o777, 0o555)

    def test_complete_candidate_package_and_cli_check_without_executing_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            project, new_base, output = self.fixture(root)
            package = root / "package"
            shutil.copytree(new_base / "skills", package / "assets/templates")
            write(package / "scripts/runner.py", "raise RuntimeError('candidate code must never execute')\n")
            write(package / "runtime-files.json", '["runner.py"]')
            write(package / "VERSION", "0.2.0\n")
            command = [sys.executable, str(SCRIPTS / "upgrade_preview.py")]
            result = subprocess.run(command + ["--project", str(project), "--candidate", str(package), "--output", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((output / "proposed/bin/runner.py").read_bytes(), (package / "scripts/runner.py").read_bytes())
            checked = subprocess.run(command + ["--check", str(output / "proposal.json")], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            self.assertFalse(json.loads(checked.stdout)["activation_approved"])
            write(package / "README.md", "new candidate inventory item")
            stale = subprocess.run(command + ["--check", str(output / "proposal.json")], capture_output=True, text=True)
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("stale", stale.stderr)

    def test_current_package_delivers_baseline_without_mutating_project_guidance(self) -> None:
        package = SCRIPTS.parent
        for skills_root in (".agents/skills", ".claude/skills"):
            with self.subTest(skills_root=skills_root), tempfile.TemporaryDirectory() as temp:
                project, _, output = self.fixture(Path(temp).resolve(), skills_root)
                before_guidance = (project / "AGENTS.md").read_bytes()
                before_state = tree(project / ".agents/trip-explorer")
                preview = create_preview(project, output, candidate=package)
                reference = "trip-explorer-workflow/references/engineering-baseline.md"
                self.assertEqual((output / "proposed/skills" / reference).read_bytes(),
                                 (package / "assets/templates" / reference).read_bytes())
                self.assertEqual((output / "proposed/skills/trip-explorer-workflow/SKILL.md").read_bytes(),
                                 (package / "assets/templates/trip-explorer-workflow/SKILL.md").read_bytes())
                self.assertTrue(check_preview(preview)["ready_for_review"])
                self.assertEqual((project / "AGENTS.md").read_bytes(), before_guidance)
                self.assertEqual(tree(project / ".agents/trip-explorer"), before_state)
                self.assertFalse((project / skills_root / reference).exists())

    def test_invalid_runtime_inventory_is_rejected_without_staging(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            project, new_base, output = self.fixture(root)
            package = root / "package"
            shutil.copytree(new_base / "skills", package / "assets/templates")
            write(package / "VERSION", "0.2.0")
            write(package / "runtime-files.json", '["../escape.py"]')
            with self.assertRaisesRegex(ValueError, "Python basenames"):
                create_preview(project, output, candidate=package)
            self.assertFalse(output.exists())

    def test_external_project_and_candidate_aliases_preserve_internal_link_restrictions(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            real = root / "real"
            real.mkdir()
            project, candidate, output = self.fixture(real)
            alias = root / "link"
            alias.symlink_to(real, target_is_directory=True)
            proposal = create_preview(alias / "project", alias / "project/.local/previews/0.2.0",
                                      new_base=alias / "candidate", target_version="0.2.0")
            self.assertEqual(proposal, output / "proposal.json")
            self.assertTrue(check_preview(alias / "project/.local/previews/0.2.0/proposal.json")["ready_for_review"])
            in_project_candidate = project / ".local/candidate"
            shutil.copytree(candidate, in_project_candidate)
            mixed = create_preview(project, alias / "project/.local/previews/mixed",
                                   new_base=alias / "project/.local/candidate", target_version="0.2.0")
            self.assertTrue(check_preview(mixed)["ready_for_review"])
            (project / ".local/alias").symlink_to(output, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlinks"):
                check_preview(alias / "project/.local/alias/proposal.json")
            (project / "candidate-link").symlink_to(candidate, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "symlinks"):
                create_preview(alias / "project", alias / "project/.local/previews/another",
                               new_base=alias / "project/candidate-link", target_version="0.2.0")
            (candidate / "bin/nested-link").symlink_to(root / "missing")
            with self.assertRaisesRegex(ValueError, "symlinks"):
                create_preview(alias / "project", alias / "project/.local/previews/another",
                               new_base=alias / "candidate", target_version="0.2.0")

    def test_directory_guidance_snapshot_deduplicates_roots_and_tracks_empty_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            project, candidate, output = self.fixture(Path(temp).resolve())
            write(project / "docs/nested/a.md", "nested guidance")
            (project / "docs/empty").mkdir()
            (project / "docs/empty").chmod(0o750)
            config = project / ".agents/trip-explorer/config.json"
            config.write_text(json.dumps({"guidance": ["docs/nested", "docs", "docs/guidance.md", "docs/empty", "docs"], "reports": {"format": "md"}}))
            before = tree(project / "docs")
            proposal = self.preview(project, candidate, output)
            guidance = proposal["bindings"]["protected_guidance"]
            self.assertEqual(set(guidance), {"AGENTS.md", "docs", "docs/guidance.md", "docs/nested", "docs/nested/a.md", "docs/empty"})
            self.assertEqual(tree(output / "snapshot/guidance/docs"), before)
            self.assertEqual(tree(project / "docs"), before)
            self.assertTrue(check_preview(output / "proposal.json")["ready_for_review"])
            (project / "docs/empty/new-empty").mkdir()
            with self.assertRaisesRegex(ValueError, "stale"):
                check_preview(output / "proposal.json")

    def test_directory_guidance_additions_deletions_modes_and_nested_symlinks_are_rejected_as_drift(self) -> None:
        for mutation in ("addition", "deletion", "mode", "nested-link", "initial-link"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temp:
                project, candidate, output = self.fixture(Path(temp).resolve())
                write(project / "docs/nested/a.md", "guidance")
                write(project / ".agents/trip-explorer/config.json", '{"guidance": ["docs"], "reports": {"format": "md"}}')
                if mutation == "initial-link":
                    (project / "docs/nested/link").symlink_to(candidate)
                    with self.assertRaisesRegex(ValueError, "symlinks"):
                        self.preview(project, candidate, output)
                    self.assertFalse(output.exists())
                    continue
                self.preview(project, candidate, output)
                if mutation == "addition":
                    write(project / "docs/new.md", "new")
                elif mutation == "deletion":
                    (project / "docs/nested/a.md").unlink()
                elif mutation == "mode":
                    (project / "docs/nested").chmod(0o700)
                else:
                    (project / "docs/nested/link").symlink_to(candidate)
                with self.assertRaises(ValueError):
                    check_preview(output / "proposal.json")

    def test_preview_output_cannot_mutate_bound_guidance_directories(self) -> None:
        cases = ((".local", ".local/new-parent/preview"),
                 (".local/docs", ".local/docs/new-parent/preview"),
                 (".local/existing/guidance.md", ".local/existing"))
        for guidance, destination in cases:
            with self.subTest(guidance=guidance), tempfile.TemporaryDirectory() as temp:
                project, candidate, _ = self.fixture(Path(temp).resolve())
                if guidance.endswith(".md"):
                    write(project / guidance, "Preserve guidance")
                else:
                    (project / guidance).mkdir(parents=True)
                write(project / ".agents/trip-explorer/config.json", json.dumps({"guidance": [guidance], "reports": {"format": "md"}}))
                before = tree(project)
                with self.assertRaises(ValueError):
                    self.preview(project, candidate, project / destination)
                self.assertEqual(tree(project), before)


if __name__ == "__main__":
    unittest.main()
