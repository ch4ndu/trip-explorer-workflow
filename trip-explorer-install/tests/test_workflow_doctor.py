from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from role_config import ROLE_REQUIREMENTS
from validate_installed import SKILLS, hashes, inspect_installation
from workflow_doctor import adapter_fingerprint, cli_version, diagnose, resolve_executable


class DoctorTest(unittest.TestCase):
    def test_global_roles_ignore_local_pins_and_isolate_proof_drift(self) -> None:
        from global_state import load_global_role

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project, local = self.fixture(root)
            state = root / "trusted"
            local.rename(state)
            incomplete = diagnose(project, state)
            self.assertEqual(incomplete["status"], "error")
            self.assertEqual(incomplete["profiles"][0]["missing"], ["capability", "continuity"])
            with self.assertRaisesRegex(RuntimeError, "explorer.*capability.*continuity"):
                load_global_role(project, "explorer", state)

            def qualify(data):
                for receipt in data["receipts"]:
                    capability = "read-write" if receipt["authority"] == "workspace-write" else "read-only"
                    receipt.update(continuity=True, capability=capability)

            self.update(state / "preflight.json", qualify)
            self.assertEqual(diagnose(project, state)["status"], "healthy")
            preflight = state / "preflight.json"
            qualified = preflight.read_text()
            self.update(preflight, lambda data: data["receipts"].pop(0))
            self.assertEqual(diagnose(project, state)["status"], "error")
            self.assertEqual(load_global_role(project, "implementer", state)[0]["id"], "implementer")
            with self.assertRaisesRegex(RuntimeError, "missing successful preflight.*explorer"):
                load_global_role(project, "explorer", state)
            preflight.write_text(qualified)
            local.mkdir()
            (local / "config.json").write_text(json.dumps({
                "roles": {"explorer": {"profile": "implementer"}},
                "testing": {"coverage": "minimal", "grant": True},
            }))
            with (root / "fake-codex").open("w") as fake:
                fake.write("""#!/bin/sh
if [ "$1" = --version ]; then echo 'codex-cli 0.159.2'; exit 0; fi
[ "$1" = exec ] && [ "$2" = --sandbox ] && [ "$3" = read-only ] || exit 77
while [ "$#" -gt 1 ]; do
    if [ "$1" = --output-last-message ]; then
        echo 'session id: 12345678-1234-4123-8123-123456789abc' >&2
        echo global > "$2"
        exit 0
    fi
    shift
done
exit 77
""")
            task = project / ".local/trip-explorer/task"
            task.mkdir(parents=True)
            (task / "prompt").write_text("Inspect")
            dispatch = subprocess.run([
                sys.executable, str(SCRIPTS / "cmux_role_runner.py"), "--project", str(project),
                "--global-state", str(state), "--role", "explorer", "--prompt-file", str(task / "prompt"),
                "--result-file", str(task / "result"), "--completion-file", str(task / "receipt.json"),
            ], capture_output=True, text=True, env=dict(os.environ, TRIP_CMUX="off"))
            self.assertEqual(dispatch.returncode, 0, dispatch.stderr)
            self.assertEqual((task / "result").read_text(), "global\n")
            self.assertEqual(json.loads((task / "receipt.json").read_text())["profile"], "explorer")
            self.update(state / "preflight.json", lambda data: data["receipts"][0].update(cli_version="0.1.0"))
            report = diagnose(project, state)
            self.assertEqual(report["sources"]["testing.coverage"], "project")
            self.assertEqual(report["sources"]["reports.format"], "global")
            self.assertEqual([p["profile"] for p in report["profiles"] if p["drift"]], ["explorer"])
            with self.assertRaisesRegex(RuntimeError, "explorer.*cli_version"):
                load_global_role(project, "explorer", state)
            self.assertEqual(load_global_role(project, "implementer", state)[0]["id"], "implementer")
            self.update(state / "adapters.json", lambda data: data["adapters"]["fixture"].update(description="changed"))
            report = diagnose(project, state)
            self.assertEqual(len(report["profiles"]), len(ROLE_REQUIREMENTS))
            self.assertTrue(all("adapter_sha256" in p["drift"] for p in report["profiles"]))

    def fixture(self, root: Path, *, evidence: bool = True) -> tuple[Path, Path]:
        project = root / "project"
        project.mkdir()
        subprocess.run(["git", "init", "-b", "main", str(project)], check=True, capture_output=True)
        (project / ".gitignore").write_text("/.local/trip-explorer/\n")
        (project / "AGENTS.md").write_text("Project guidance\n")
        executable = root / "fake-codex"
        executable.write_text("#!/bin/sh\n[ \"$#\" = 1 ] && [ \"$1\" = --version ] || exit 77\nprintf 'codex-cli 0.159.2\\n'\n")
        executable.chmod(0o755)
        state = project / ".agents/trip-explorer"
        runtime = state / "bin"
        runtime.mkdir(parents=True)
        for name in ("role_config.py", "runtime_storage.py", "validate_installed.py", "workflow_doctor.py"):
            shutil.copyfile(SCRIPTS / name, runtime / name)
        for skill in SKILLS:
            destination = project / ".agents/skills" / skill
            destination.mkdir(parents=True)
            (destination / "SKILL.md").write_text(f"# {skill}\n")
        adapter = {"builtin": "codex", "kind": "builtin-cli", "provider": "openai", "executable": str(executable), "capabilities": {key: True for key in ("fresh_session", "read_only", "resume", "workspace_write")}}
        profiles = {role: {"adapter": "fixture", "provider": "openai", "model": "model", "authority": authority, "session": session} for role, (authority, session) in ROLE_REQUIREMENTS.items()}
        config = {
            "project_name": "Fixture", "guidance": ["AGENTS.md"],
            "roles": {role: {"profile": role} for role in profiles}, "profiles": profiles,
            "verification": {"focused": [], "broad": [], "cleanup": []},
            "documentation": {"no_change_text": "No change"},
            "observability": {"cmux": "off"}, "testing": {"coverage": "moderate"}, "reports": {"format": "md"},
        }
        receipts = []
        for role, profile in profiles.items():
            receipt = dict(profile, result="pass", nonce_matched=True, model_evidence="provider-reported", profile_ids=[role])
            if evidence:
                receipt.update(cli_executable=str(executable.resolve()), cli_version="0.159.2", adapter_sha256=adapter_fingerprint(adapter))
            receipts.append(receipt)
        for name, value in (("config", config), ("adapters", {"adapters": {"fixture": adapter}}), ("preflight", {"receipts": receipts})):
            (state / f"{name}.json").write_text(json.dumps(value))
        base = state / "base/0.10.0"
        shutil.copytree(project / ".agents/skills", base / "skills")
        shutil.copytree(runtime, base / "bin")
        manifest = {"version": "0.10.0", "base": hashes(base), "bin": hashes(runtime), "config_sha256": hashlib.sha256((state / "config.json").read_bytes()).hexdigest()}
        (state / "manifest.json").write_text(json.dumps(manifest))
        return project, state

    def update(self, path: Path, change) -> None:
        value = json.loads(path.read_text())
        change(value)
        path.write_text(json.dumps(value))

    def test_project_context_counts_only_current_hints_and_refuses_unsafe_refresh(self) -> None:
        from runtime_storage import prepare_runtime

        with tempfile.TemporaryDirectory() as temporary:
            project, _ = self.fixture(Path(temporary).resolve())

            def discover(*args: str, expected: int = 0) -> dict:
                result = subprocess.run([sys.executable, str(SCRIPTS / "project_context.py"),
                                         "--project", str(project), *args], capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                return json.loads(result.stdout)

            self.assertEqual(discover()["sources"]["guidance"], ["AGENTS.md"])
            self.assertFalse((project / ".local").exists())
            cache = prepare_runtime(project) / "project-context.json"
            discover("--refresh")
            original = cache.read_text()
            (project / "CLAUDE.md").write_text("New guidance")
            current = discover()
            self.assertEqual(current["sources"]["guidance"], ["AGENTS.md", "CLAUDE.md"])
            self.assertEqual(current["unchanged"], 1)
            (project / "AGENTS.md").write_text("Changed")
            self.assertEqual(discover()["unchanged"], 0)
            self.assertEqual(cache.read_text(), original)
            discover("--refresh")
            self.assertEqual(discover()["unchanged"], 2)
            self.update(cache, lambda data: data["hints"].append(["invalid"]))
            self.assertEqual(discover()["unchanged"], 0)
            cache.unlink()
            cache.symlink_to(project / "AGENTS.md")
            discover("--refresh", expected=1)
            self.assertTrue(cache.is_symlink())
            self.assertEqual((project / "AGENTS.md").read_text(), "Changed")

    def test_offline_qualification_requires_versioned_models_and_codex_write_access(self) -> None:
        from qualify import qualify

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project, local = self.fixture(root)
            state = root / "trusted"
            local.rename(state)
            config = state / "config.json"
            profiles = json.loads(config.read_text())["profiles"]
            for profile in profiles.values():
                profile["model"] = "gpt-5.4"
            self.update(config, lambda data: data.update(profiles=profiles))
            with patch.object(Path, "cwd", return_value=project), patch("subprocess.Popen") as spawn:
                qualify(state, ["implementer"], False, None)
                with self.assertRaises(ValueError):
                    qualify(state, ["explorer"], False, None)
                self.update(state / "adapters.json", lambda data: data["adapters"]["fixture"].update(
                    builtin="claude", provider="anthropic"))
                for profile in profiles.values():
                    profile.update(provider="anthropic", model="claude-sonnet-4-5")
                self.update(config, lambda data: data.update(profiles=profiles))
                qualify(state, ["explorer"], False, None)
                for alias in ("sonnet", "claude-sonnet-4"):
                    profiles["explorer"]["model"] = alias
                    self.update(config, lambda data: data.update(profiles=profiles))
                    with self.assertRaises(ValueError):
                        qualify(state, ["explorer"], False, None)
                spawn.assert_not_called()

    def test_verified_runtime_and_installed_command_leave_tree_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project, state = self.fixture(Path(temporary))
            before = hashes(project)
            protected = [path for root in (state, project / ".agents/skills") for path in [root, *root.rglob("*")]]
            permissions = [(path, path.stat().st_mode & 0o777) for path in protected]
            try:
                for path in protected:
                    path.chmod(0o555 if path.is_dir() else 0o444)
                result = subprocess.run([sys.executable, str(state / "bin/workflow_doctor.py"), "--project", str(project), "--json"], capture_output=True, text=True)
            finally:
                for path, permission in permissions:
                    path.chmod(permission)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "healthy")
            self.assertEqual(report["runtimes"][0]["cli_version"], "0.159.2")
            self.assertEqual(before, hashes(project))
            self.assertFalse((state / "bin/__pycache__").exists())

    def test_old_preflight_evidence_is_unverified_not_a_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project, _ = self.fixture(Path(temporary), evidence=False)
            result = subprocess.run([sys.executable, str(SCRIPTS / "workflow_doctor.py"), "--project", str(project)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("preflight identity evidence is missing", result.stdout)
            self.assertIn("No repairs or provider/model preflight probes", result.stdout)

    def test_runtime_version_path_and_adapter_drift_are_actionable(self) -> None:
        for field, value in (("cli_version", "0.1.0"), ("cli_executable", "/previous/codex"), ("adapter_sha256", "outdated")):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                project, state = self.fixture(Path(temporary))
                self.update(state / "preflight.json", lambda data: data["receipts"][0].update({field: value}))
                report = diagnose(project)
                self.assertEqual(report["status"], "error")
                drift = next(check for check in report["checks"] if check["code"] == "runtime.drift")
                self.assertIn(field, drift["message"])
                self.assertIn("repeat affected profile preflight", drift["action"])

    def test_alias_evidence_is_unverified_and_canonical_target_changes_are_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project, state = self.fixture(root)
            original = root / "fake-codex"
            alias = root / "codex"
            alias.symlink_to(original)
            self.update(state / "adapters.json", lambda data: data["adapters"]["fixture"].update(executable=str(alias)))
            adapter = json.loads((state / "adapters.json").read_text())["adapters"]["fixture"]
            self.update(state / "preflight.json", lambda data: [receipt.update(adapter_sha256=adapter_fingerprint(adapter)) for receipt in data["receipts"]])
            canonical = diagnose(project)
            self.assertEqual(canonical["status"], "healthy")
            self.assertTrue(any(check["code"] == "runtime.matches" for check in canonical["checks"]))
            self.update(state / "preflight.json", lambda data: [receipt.update(cli_executable=str(alias)) for receipt in data["receipts"]])
            legacy = diagnose(project)
            self.assertEqual(legacy["status"], "unverified")
            self.assertEqual(legacy["runtimes"][0]["status"], "unverified")
            self.assertEqual(legacy["runtimes"][0]["cli_executable"], str(original.resolve()))
            self.assertTrue(any(check["code"] == "runtime.evidence_alias" for check in legacy["checks"]))
            self.assertFalse(any(check["code"] in ("runtime.drift", "runtime.matches") for check in legacy["checks"]))
            self.update(state / "preflight.json", lambda data: data["receipts"][0].update(cli_version="0.1.0"))
            self.assertEqual(diagnose(project)["status"], "error", "alias ambiguity must not mask version drift")
            self.update(state / "preflight.json", lambda data: [receipt.update(cli_executable=str(original.resolve()), cli_version="0.159.2") for receipt in data["receipts"]])
            replacement = root / "new-codex"
            shutil.copyfile(original, replacement)
            replacement.chmod(0o755)
            alias.unlink()
            alias.symlink_to(replacement)
            changed = diagnose(project)
            self.assertEqual(changed["status"], "error")
            self.assertEqual(changed["runtimes"][0]["cli_version"], "0.159.2")
            drift = next(check for check in changed["checks"] if check["code"] == "runtime.drift")
            self.assertIn("cli_executable", drift["message"])
            self.assertFalse(any(check["code"] == "runtime.evidence_alias" for check in changed["checks"]))

    def test_documented_identity_snippet_uses_canonical_path_and_exact_adapter_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project, state = self.fixture(root)
            alias = root / "alias-codex"
            alias.symlink_to(root / "fake-codex")
            self.update(state / "adapters.json", lambda data: data["adapters"]["fixture"].update(executable=str(alias), description="Caf\u00e9"))
            document = (SCRIPTS.parent / "assets/templates/trip-explorer-init/SKILL.md").read_text()
            snippet = document.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
            result = subprocess.run([sys.executable, "-", str(SCRIPTS), str(state / "adapters.json"), "fixture", str(project)], input=snippet, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            identity = json.loads(result.stdout)
            adapter = json.loads((state / "adapters.json").read_text())["adapters"]["fixture"]
            canonical = json.dumps(adapter, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
            self.assertEqual(identity["cli_executable"], str((root / "fake-codex").resolve()))
            self.assertEqual(identity["cli_version"], "0.159.2")
            self.assertEqual(identity["adapter_sha256"], hashlib.sha256(canonical).hexdigest())
            self.assertNotEqual(identity["adapter_sha256"], hashlib.sha256(canonical + b"\n").hexdigest())
            self.assertNotEqual(identity["adapter_sha256"], adapter_fingerprint({"fixture": adapter}))

    def test_concrete_role_errors_and_expected_customizations(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project, state = self.fixture(Path(temporary))
            skill = project / ".agents/skills/trip-explorer-workflow/SKILL.md"
            skill.write_text(skill.read_text() + "Local policy\n")
            report = diagnose(project)
            self.assertEqual(report["status"], "healthy")
            self.assertTrue(report["installation"]["customized_from_base"])
            self.assertTrue(any(check["code"] == "installation.skill_customization" and check["severity"] == "info" for check in report["checks"]))
            self.update(state / "config.json", lambda data: data["profiles"]["explorer"].update(authority="workspace-write"))
            report = diagnose(project)
            self.assertIn("role explorer requires authority read-only", report["installation"]["role_errors"])
            (state / "bin/role_config.py").write_text("# damaged\n")
            report, _ = inspect_installation(project)
            self.assertFalse(report["bin_matches_manifest"])

    def test_nondefault_skill_root_and_legacy_report_keys(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project, state = self.fixture(Path(temporary))
            (project / ".claude").mkdir()
            shutil.move(str(project / ".agents/skills"), project / ".claude/skills")
            self.update(state / "manifest.json", lambda data: data.update(skills_root=".claude/skills"))
            result = subprocess.run([sys.executable, str(SCRIPTS / "validate_installed.py"), "--project", str(project)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["skills_root"], ".claude/skills")
            for key in ("adapters_valid", "base_matches_manifest", "bin_matches_manifest", "config_valid", "init_skill_present", "installed_skill_present", "local_state_ignored", "upgrade_skill_present"):
                self.assertTrue(report[key], key)

    def test_malformed_missing_and_escaping_state_return_diagnostics(self) -> None:
        for mutation in ("missing", "malformed", "version", "root", "state-symlink", "file-symlink", "skill-symlink"):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                project, state = self.fixture(root)
                if mutation == "missing":
                    (state / "manifest.json").unlink()
                elif mutation == "malformed":
                    (state / "config.json").write_text("{ not-json-secret-value }")
                elif mutation == "version":
                    self.update(state / "manifest.json", lambda data: data.update(version="../../outside"))
                elif mutation == "root":
                    self.update(state / "manifest.json", lambda data: data.update(skills_root="../outside"))
                elif mutation == "state-symlink":
                    outside = root / "outside"
                    shutil.move(str(state), outside)
                    state.symlink_to(outside, target_is_directory=True)
                elif mutation == "file-symlink":
                    (root / "secret").write_text("not-json-secret-value")
                    (state / "preflight.json").unlink()
                    (state / "preflight.json").symlink_to(root / "secret")
                else:
                    (project / ".agents/skills/trip-explorer-workflow/outside").symlink_to(root / "absent")
                result = subprocess.run([sys.executable, str(SCRIPTS / "workflow_doctor.py"), "--project", str(project), "--json"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout)["status"], "error")
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotIn("not-json-secret-value", result.stdout)

    def test_native_and_custom_adapters_never_execute_a_version_command(self) -> None:
        for kind, expected in (("native-agent", "healthy"), ("custom-cli", "unverified")):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temporary:
                project, state = self.fixture(Path(temporary))
                def change(data):
                    data["adapters"]["fixture"].update(kind=kind, executable="must-not-run", invocation={"arguments": ["{prompt_file}"]})
                self.update(state / "adapters.json", change)
                adapter = json.loads((state / "adapters.json").read_text())["adapters"]["fixture"]
                self.update(state / "preflight.json", lambda data: [receipt.update(adapter_sha256=adapter_fingerprint(adapter)) for receipt in data["receipts"]])
                with patch("workflow_doctor.cli_version", side_effect=AssertionError("must not execute")):
                    report = diagnose(project)
                self.assertEqual(report["status"], expected)
                self.update(state / "preflight.json", lambda data: data["receipts"][0].update(adapter_sha256="outdated"))
                self.assertEqual(diagnose(project)["status"], "error")

    def test_version_is_bounded_and_does_not_disclose_bad_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "version"
            script.write_text(f"#!{sys.executable}\nimport time\nprint('credential-should-not-be-returned', flush=True)\ntime.sleep(10)\n")
            script.chmod(0o755)
            with patch("workflow_doctor.VERSION_TIMEOUT", 0.05):
                with self.assertRaisesRegex(ValueError, "timed out"):
                    cli_version(str(script), root)
            script.write_text(f"#!{sys.executable}\nprint('x' * 70000)\n")
            with self.assertRaisesRegex(ValueError, "exceeded limit"):
                cli_version(str(script), root)

    def test_executable_selection_matches_runner_and_skips_cmux(self) -> None:
        from cmux_role_runner import resolve_executable as runner_executable
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directories = [root / name for name in ("cmux-cli-shims", "wrappers", "real")]
            for directory in directories:
                directory.mkdir()
            wrapper = root / "cmux-codex-wrapper"
            wrapper.write_text("#!/bin/sh\nexit 88\n")
            wrapper.chmod(0o755)
            (directories[0] / "codex").write_text("#!/bin/sh\nexit 89\n")
            (directories[0] / "codex").chmod(0o755)
            (directories[1] / "codex").symlink_to(wrapper)
            real = directories[2] / "codex"
            real.write_text("#!/bin/sh\n[ \"$CMUX_CODEX_HOOKS_DISABLED\" = 1 ] || exit 90\nprintf 'codex-cli 0.159.2\\n'\n")
            real.chmod(0o755)
            with patch.dict(os.environ, {"PATH": os.pathsep.join(str(path) for path in directories)}):
                chosen = resolve_executable("codex", root)
                self.assertEqual(chosen, str(Path(runner_executable("codex")).resolve()))
                self.assertEqual(chosen, str(real.resolve()))
                self.assertEqual(cli_version(chosen, root), "0.159.2")


if __name__ == "__main__":
    unittest.main()
