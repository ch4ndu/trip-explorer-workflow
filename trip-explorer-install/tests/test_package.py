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
sys.path.insert(0, str(SCRIPTS))
from role_config import validate_role_configuration


def command(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], check=False, capture_output=True, text=True, env=env)


class PackageTest(unittest.TestCase):
    def project(self, root: Path, *, agents: str = "# Existing guidance\n") -> Path:
        project = root / "project"
        project.mkdir()
        subprocess.run(["git", "init", "-b", "main", str(project)], check=True, capture_output=True)
        (project / "AGENTS.md").write_text(agents)
        return project

    def role_files(self, root: Path, *, valid: bool = True) -> tuple[Path, Path, Path]:
        adapters = {
            "adapters": {
                "codex-cli": {
                    "builtin": "codex", "capabilities": {"fresh_session": True, "read_only": True, "resume": True, "workspace_write": True},
                    "executable": "codex", "kind": "builtin-cli", "provider": "openai",
                },
                "claude-cli": {
                    "builtin": "claude", "capabilities": {"fresh_session": True, "read_only": True, "resume": True, "workspace_write": True},
                    "executable": "claude", "kind": "builtin-cli", "provider": "anthropic",
                },
            }
        }
        profiles = {
            "codex-explorer": {"adapter": "codex-cli", "authority": "read-only", "effort": "high", "model": "gpt-explorer", "provider": "openai", "session": "retained"},
            "codex-plan": {"adapter": "codex-cli", "authority": "read-only", "effort": "xhigh", "model": "gpt-review", "provider": "openai", "session": "retained"},
            "codex-writer": {"adapter": "codex-cli", "authority": "workspace-write", "effort": "xhigh", "model": "gpt-writer", "provider": "openai", "session": "retained"},
            "claude-review": {"adapter": "claude-cli", "authority": "read-only", "effort": "max", "model": "reviewer", "provider": "anthropic", "session": "retained"},
            "claude-final": {"adapter": "claude-cli", "authority": "read-only", "effort": "max", "model": "verifier", "provider": "anthropic", "session": "fresh"},
        }
        config = {
            "documentation": {"no_change_text": "No durable guidance changed."},
            "guidance": ["AGENTS.md"],
            "observability": {"cmux": "auto"},
            "profiles": profiles,
            "project_name": "Fixture",
            "roles": {
                "explorer": {"profile": "codex-explorer"}, "plan_reviewer": {"profile": "codex-plan"},
                "implementer": {"profile": "codex-writer"}, "code_reviewer": {"profile": "claude-review"},
                "final_verifier": {"profile": "claude-final"},
            },
            "testing": {"coverage": "moderate"},
            "verification": {"broad": ["make verify"], "cleanup": [], "focused": ["make test"]},
        }
        receipts = []
        for profile_id, profile in profiles.items():
            receipts.append({
                "adapter": profile["adapter"], "authority": profile["authority"], "effort": profile["effort"],
                "model": profile["model"], "model_evidence": "provider-reported", "nonce_matched": valid,
                "profile_ids": [profile_id], "provider": profile["provider"], "result": "pass" if valid else "fail",
                "session": profile["session"],
            })
        preflight = {"receipts": receipts}
        paths = (root / "config.json", root / "adapters.json", root / "preflight.json")
        for path, value in zip(paths, (config, adapters, preflight)):
            path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
        return paths

    def install(self, project: Path, files: tuple[Path, Path, Path]) -> subprocess.CompletedProcess[str]:
        config, adapters, preflight = files
        return command(str(SCRIPTS / "install.py"), "--project", str(project), "--config-file", str(config), "--adapters-file", str(adapters), "--preflight-file", str(preflight))

    def installed_role_state(self, project: Path, files: tuple[Path, Path, Path]) -> None:
        state = project / ".agents/trip-explorer"
        state.mkdir(parents=True, exist_ok=True)
        for source, name in zip(files, ("config.json", "adapters.json", "preflight.json")):
            (state / name).write_text(source.read_text())

    def test_package_validator(self) -> None:
        result = command(str(SCRIPTS / "validate_package.py"), "--root", str(ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["valid"])

    def test_fresh_install_requires_completed_preflight_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            before = (project / "AGENTS.md").read_bytes()
            result = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("completed agent-native preflight", result.stderr)
            self.assertFalse((project / ".agents/trip-explorer").exists())
            self.assertEqual((project / "AGENTS.md").read_bytes(), before)

    def test_fresh_install_preserves_agents_and_validates_provider_neutral_state(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            before = (project / "AGENTS.md").read_bytes()
            result = self.install(project, self.role_files(root))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((project / "AGENTS.md").read_bytes(), before)
            for skill in ("trip-explorer-init", "trip-explorer-upgrade", "trip-explorer-workflow"):
                self.assertTrue((project / ".agents/skills" / skill / "SKILL.md").is_file())
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            report = json.loads(validate.stdout)
            self.assertTrue(report["adapters_valid"])
            self.assertTrue(report["base_matches_manifest"])

    def test_failed_preflight_leaves_target_uninstalled(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            result = self.install(project, self.role_files(root, valid=False))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid role preflight", result.stderr)
            self.assertFalse((project / ".agents/trip-explorer").exists())

    def test_role_schema_rejects_capability_mismatch_and_missing_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config_path, adapters_path, preflight_path = self.role_files(Path(temporary))
            config = json.loads(config_path.read_text())
            adapters = json.loads(adapters_path.read_text())
            preflight = json.loads(preflight_path.read_text())
            adapters["adapters"]["codex-cli"]["capabilities"]["workspace_write"] = False
            config["roles"]["final_verifier"]["profile"] = "missing"
            problems = validate_role_configuration(config, adapters, preflight)
            self.assertTrue(any("workspace-write" in item for item in problems))
            self.assertTrue(any("final_verifier" in item and "existing profile" in item for item in problems))

    def test_role_schema_rejects_profile_adapter_provider_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config_path, adapters_path, preflight_path = self.role_files(Path(temporary))
            config = json.loads(config_path.read_text())
            adapters = json.loads(adapters_path.read_text())
            preflight = json.loads(preflight_path.read_text())
            config["profiles"]["codex-explorer"]["provider"] = "anthropic"
            problems = validate_role_configuration(config, adapters, preflight)
            self.assertTrue(any("provider must match adapter" in item for item in problems))

    def test_custom_adapter_rejects_shell_evaluation_and_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            config_path, adapters_path, preflight_path = self.role_files(Path(temporary))
            config = json.loads(config_path.read_text())
            adapters = json.loads(adapters_path.read_text())
            preflight = json.loads(preflight_path.read_text())
            adapters["adapters"]["unsafe"] = {
                "api_token": "nope", "capabilities": {"fresh_session": True, "read_only": True, "resume": True, "workspace_write": True},
                "executable": "agent", "invocation": {"arguments": ["$(touch hacked)", "{unknown}"]},
                "kind": "custom-cli", "provider": "custom",
            }
            problems = validate_role_configuration(config, adapters, preflight)
            self.assertTrue(any("secret-like" in item for item in problems))
            self.assertTrue(any("shell evaluation" in item for item in problems))
            self.assertTrue(any("unsupported placeholders" in item for item in problems))

    def test_upgrade_stages_new_package_without_changing_agents_or_config(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            self.assertEqual(self.install(project, files).returncode, 0)
            agents_before = (project / "AGENTS.md").read_bytes()
            config_path = project / ".agents/trip-explorer/config.json"
            config_before = config_path.read_bytes()
            manifest_path = project / ".agents/trip-explorer/manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["version"] = "0.7.0"
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
            result = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["result"], "upgrade-staged")
            self.assertTrue((Path(report["staging"]) / "handoff.json").is_file())
            self.assertEqual((project / "AGENTS.md").read_bytes(), agents_before)
            self.assertEqual(config_path.read_bytes(), config_before)

    def test_validate_rejects_escaping_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            self.assertEqual(self.install(project, files).returncode, 0)
            config = project / ".agents/trip-explorer/config.json"
            value = json.loads(config.read_text())
            value["guidance"] = ["../outside"]
            config.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
            result = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(json.loads(result.stdout)["config_valid"])

    def test_install_rejects_non_root_and_symlinked_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            child = project / "child"
            child.mkdir()
            self.assertNotEqual(command(str(SCRIPTS / "install.py"), "--project", str(child)).returncode, 0)
            outside = root / "outside"
            outside.mkdir()
            (project / ".agents").symlink_to(outside, target_is_directory=True)
            self.assertNotEqual(command(str(SCRIPTS / "install.py"), "--project", str(project)).returncode, 0)
            self.assertEqual(list(outside.iterdir()), [])

    def test_codex_runner_uses_selected_implementer_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            self.installed_role_state(project, files)
            runtime = project / ".local/trip-explorer/test"
            runtime.mkdir(parents=True)
            prompt, result, receipt = runtime / "prompt", runtime / "result", runtime / "receipt.json"
            prompt.write_text("Implement the bounded change.\n")
            log = root / "args.json"
            fake = root / "codex"
            fake.write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys\na=sys.argv[1:]\npathlib.Path(os.environ['ARGS']).write_text(json.dumps(a))\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('done\\n')\n")
            fake.chmod(0o755)
            env = os.environ.copy(); env["PATH"] = str(root) + os.pathsep + env["PATH"]; env["ARGS"] = str(log)
            run = command(str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt), env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "gpt-writer")
            self.assertEqual(args[args.index("--sandbox") + 1], "workspace-write")
            self.assertEqual(json.loads(receipt.read_text())["adapter"], "codex-cli")

    def test_claude_runner_uses_selected_fresh_final_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            self.installed_role_state(project, files)
            runtime = project / ".local/trip-explorer/test"
            runtime.mkdir(parents=True)
            prompt, result, receipt = runtime / "prompt", runtime / "result", runtime / "receipt.json"
            prompt.write_text("Verify the frozen candidate.\n")
            log = root / "args.json"
            fake = root / "claude"
            fake.write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys\npathlib.Path(os.environ['ARGS']).write_text(json.dumps(sys.argv[1:]))\nprint('APPROVED')\n")
            fake.chmod(0o755)
            env = os.environ.copy(); env["PATH"] = str(root) + os.pathsep + env["PATH"]; env["ARGS"] = str(log)
            run = command(str(SCRIPTS / "cmux_role_runner.py"), "--role", "final_verifier", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt), env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "verifier")
            self.assertIn("--safe-mode", args)
            self.assertNotIn("--resume", args)
            self.assertEqual(json.loads(receipt.read_text())["session"], "fresh")

    def test_custom_runner_receives_structured_direct_role_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            config = json.loads(files[0].read_text())
            adapters = json.loads(files[1].read_text())
            preflight = json.loads(files[2].read_text())
            adapters["adapters"]["custom-cli"] = {
                "capabilities": {"fresh_session": True, "read_only": True, "resume": True, "workspace_write": True},
                "executable": "custom-agent", "invocation": {"arguments": ["--prompt-file", "{prompt_file}", "--model", "{model}"]},
                "kind": "custom-cli", "provider": "custom-provider",
            }
            profile = config["profiles"]["codex-writer"]
            profile["adapter"] = "custom-cli"
            profile["provider"] = "custom-provider"
            for receipt_value in preflight["receipts"]:
                if receipt_value["profile_ids"] == ["codex-writer"]:
                    receipt_value["adapter"] = "custom-cli"
                    receipt_value["provider"] = "custom-provider"
            files[0].write_text(json.dumps(config))
            files[1].write_text(json.dumps(adapters))
            files[2].write_text(json.dumps(preflight))
            self.installed_role_state(project, files)
            runtime = project / ".local/trip-explorer/test"
            runtime.mkdir(parents=True)
            prompt, result, receipt = runtime / "prompt", runtime / "result", runtime / "receipt.json"
            prompt.write_text("Implement only the assigned file.\n")
            captured = root / "captured.txt"
            fake = root / "custom-agent"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import os,pathlib,sys\n"
                "p=pathlib.Path(sys.argv[sys.argv.index('--prompt-file')+1])\n"
                "pathlib.Path(os.environ['CAPTURED']).write_text(p.read_text())\n"
                "print('done')\n"
            )
            fake.chmod(0o755)
            env = os.environ.copy(); env["PATH"] = str(root) + os.pathsep + env["PATH"]; env["CAPTURED"] = str(captured)
            run = command(str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt), env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            delivered = captured.read_text()
            self.assertIn("already the TRIP Explorer workflow's implementer role", delivered)
            self.assertIn("Implement only the assigned file.", delivered)

    def test_validator_rejects_missing_companion_skill(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            files = self.role_files(root)
            self.assertEqual(self.install(project, files).returncode, 0)
            missing = project / ".agents/skills/trip-explorer-init/SKILL.md"
            missing.unlink()
            result = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(json.loads(result.stdout)["init_skill_present"])

    def test_cmux_observer_falls_back_without_cmux(self) -> None:
        env = os.environ.copy(); env["PATH"] = ""
        result = command(str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "emit", "--source", "worker", "--event", "done", "--message", "ok", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["reason"], "cmux-not-installed")


if __name__ == "__main__":
    unittest.main()
