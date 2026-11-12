from __future__ import annotations

import json
import os
import selectors
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from role_config import validate_role_configuration
from cmux_role_runner import claude_command, codex_command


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
            "testing": {"coverage": "moderate"}, "reports": {"format": "md"},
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

    def test_report_preference_is_required_preserved_and_used_by_upgrade_preview(self) -> None:
        from upgrade_preview import create_preview, check_preview
        for preference in (None, "pdf", "md", "html"):
            with self.subTest(preference=preference), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                project = self.project(root)
                files = self.role_files(root)
                config = json.loads(files[0].read_text())
                if preference is None:
                    config.pop("reports")
                else:
                    config["reports"] = {"format": preference}
                files[0].write_text(json.dumps(config))
                before = (project / ".git/info/exclude").read_bytes()
                result = self.install(project, files)
                if preference not in ("md", "html"):
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("reports.format", result.stderr)
                    self.assertFalse((project / ".agents").exists())
                    self.assertEqual((project / ".git/info/exclude").read_bytes(), before)
                    continue
                self.assertEqual(result.returncode, 0, result.stderr)
                state = project / ".agents/trip-explorer"
                config_before = (state / "config.json").read_bytes()
                self.assertEqual(json.loads(config_before)["reports"]["format"], preference)
                checked = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                version = json.loads((state / "manifest.json").read_text())["version"]
                candidate = root / "candidate"
                shutil.copytree(state / "base" / version, candidate)
                (candidate / "bin/<unsafe>.txt").write_text("sample")
                output = project / ".local/preview"
                proposal = create_preview(project, output, new_base=candidate, target_version="99.0.0")
                self.assertEqual(json.loads(proposal.read_text())["report"], "review." + preference)
                self.assertFalse((output / ("review.md" if preference == "html" else "review.html")).exists())
                content = (output / ("review." + preference)).read_text()
                self.assertIn("&lt;unsafe&gt;" if preference == "html" else "<unsafe>", content)
                self.assertTrue(check_preview(proposal)["ready_for_review"])
                alternate = "html" if preference == "md" else "md"
                override = create_preview(project, project / ".local/override", new_base=candidate,
                                          target_version="99.0.0", report_format=alternate)
                self.assertEqual(json.loads(override.read_text())["report"], "review." + alternate)
                self.assertEqual((state / "config.json").read_bytes(), config_before)
                legacy = json.loads(config_before)
                legacy.pop("reports")
                (state / "config.json").write_text(json.dumps(legacy))
                with self.assertRaisesRegex(ValueError, "report-format"):
                    create_preview(project, project / ".local/legacy", new_base=candidate,
                                   target_version="99.0.0")
                self.assertFalse((project / ".local/legacy").exists())
                explicit = create_preview(project, project / ".local/legacy", new_base=candidate,
                                          target_version="99.0.0", report_format=preference)
                self.assertTrue(check_preview(explicit)["ready_for_review"])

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
            fake.write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys\na=sys.argv[1:]\npathlib.Path(os.environ['ARGS']).write_text(json.dumps(a))\nprint('session id: 11111111-1111-4111-8111-111111111111', file=sys.stderr)\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('done\\n')\n")
            fake.chmod(0o755)
            env = os.environ.copy(); env["PATH"] = str(root) + os.pathsep + env["PATH"]; env["ARGS"] = str(log)
            run = command(str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt), env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "gpt-writer")
            self.assertEqual(args[args.index("--sandbox") + 1], "workspace-write")
            self.assertEqual(json.loads(receipt.read_text())["adapter"], "codex-cli")
            self.assertEqual(json.loads(receipt.read_text())["native_session_id"], "11111111-1111-4111-8111-111111111111")
            self.assertEqual(result.read_text(), "done\n")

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
            fake.write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys\na=sys.argv[1:]\npathlib.Path(os.environ['ARGS']).write_text(json.dumps(a))\nprint(json.dumps(dict(type='result', subtype='success', is_error=False, session_id=a[a.index('--session-id')+1], result='APPROVED\\n')))\n")
            fake.chmod(0o755)
            env = os.environ.copy(); env["PATH"] = str(root) + os.pathsep + env["PATH"]; env["ARGS"] = str(log)
            run = command(str(SCRIPTS / "cmux_role_runner.py"), "--role", "final_verifier", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt), env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "verifier")
            self.assertIn("--safe-mode", args)
            self.assertIn("--restricted", args)
            self.assertIn("--strict-mcp-config", args)
            self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob")
            self.assertNotIn("Bash", args)
            self.assertIn("--no-session-persistence", args)
            self.assertNotIn("--resume", args)
            self.assertEqual(json.loads(receipt.read_text())["session"], "fresh")
            self.assertEqual(json.loads(receipt.read_text())["native_session_id"], args[args.index("--session-id") + 1])
            self.assertEqual(result.read_text(), "APPROVED\n")

    def runner_fixture(self, root: Path, provider: str, body: str, *, role: str | None = None) -> tuple[list[str], dict[str, str], Path, Path]:
        project = self.project(root)
        self.installed_role_state(project, self.role_files(root))
        runtime = project / ".local/trip-explorer/test"
        runtime.mkdir(parents=True)
        prompt, result, receipt = runtime / "prompt", runtime / "result", runtime / "receipt.json"
        prompt.write_text("Perform the assigned role.")
        fake = root / provider
        helpers = ""
        if provider == "claude":
            helpers = "session=a[a.index('--resume' if '--resume' in a else '--session-id')+1]\ndef emit(event):\n print(json.dumps(event), flush=True)\ndef final(text):\n emit(dict(type='result', subtype='success', is_error=False, session_id=session, result=text))\n"
        fake.write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys\na=sys.argv[1:]\npathlib.Path(os.environ['ARGS']).write_text(json.dumps(a))\n" + helpers + body)
        fake.chmod(0o755)
        env = os.environ.copy()
        env.update(PATH=str(root) + os.pathsep + env["PATH"], ARGS=str(root / "args.json"))
        arguments = [str(SCRIPTS / "cmux_role_runner.py"), "--role", role or ("implementer" if provider == "codex" else "code_reviewer"), "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(result), "--completion-file", str(receipt)]
        return arguments, env, result, receipt

    def test_builtin_commands_preserve_exact_profile_and_session_policy(self) -> None:
        session = "11111111-1111-4111-8111-111111111111"
        for authority in ("read-only", "workspace-write"):
            for fresh in (False, True):
                profile = {"model": "exact-model", "effort": "xhigh", "authority": authority, "session": "fresh" if fresh else "retained", "service_tier": "priority"}
                for resume in (None, session) if not fresh else (None,):
                    with self.subTest(authority=authority, fresh=fresh, resume=resume):
                        args = codex_command("codex", Path("/project"), "prompt", Path("/result"), profile, resume)
                        self.assertIn('model_reasoning_effort="xhigh"', args)
                        self.assertIn('service_tier="priority"', args)
                        self.assertIn('approval_policy="never"', args)
                        self.assertEqual(args[args.index("--model") + 1], "exact-model")
                        self.assertEqual("--ephemeral" in args, fresh)
                        if resume:
                            self.assertEqual(args[1:3], ["exec", "resume"])
                            self.assertEqual(args[-2:], [session, "prompt"])
                            self.assertIn('sandbox_mode=' + json.dumps(authority), args)
                            for unsupported in ("--sandbox", "--color", "--cd", "--last", "--all"):
                                self.assertNotIn(unsupported, args)
                        else:
                            self.assertEqual(args[args.index("--sandbox") + 1], authority)
                        claude_profile = dict(profile)
                        claude_profile.pop("service_tier")
                        args = claude_command("claude", "prompt", claude_profile, session, bool(resume))
                        self.assertEqual(args[args.index("--model") + 1], "exact-model")
                        self.assertEqual(args[args.index("--effort") + 1], "xhigh")
                        self.assertEqual(args[args.index("--resume" if resume else "--session-id") + 1], session)
                        self.assertEqual("--no-session-persistence" in args, fresh)
                        self.assertEqual(args[args.index("--output-format") + 1], "stream-json")
                        self.assertIn("--verbose", args)
                        self.assertNotIn("--fallback-model", args)
                        if authority == "read-only":
                            for flag in ("--safe-mode", "--restricted", "--strict-mcp-config"):
                                self.assertIn(flag, args)
                            self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob")
                            self.assertEqual(args[args.index("--permission-prompts") + 1], "none")
                        else:
                            self.assertIn("Bash", args)
                            self.assertIn("Write", args)

    def test_retained_builtin_resumes_record_exact_identity(self) -> None:
        session = "11111111-1111-4111-8111-111111111111"
        for provider in ("codex", "claude"):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                body = "print('diagnostic', file=sys.stderr)\n"
                if provider == "codex":
                    body += f"print('\\x1b[1msession id:\\x1b[0m {session}', file=sys.stderr)\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL\\n')\n"
                else:
                    body += "final('FINAL\\n')\n"
                args, env, result, receipt = self.runner_fixture(root, provider, body)
                run = command(*args, "--resume-session", session, env=env)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(result.read_text(), "FINAL\n")
                value = json.loads(receipt.read_text())
                self.assertEqual(value["native_session_id"], session)
                self.assertEqual(value["requested_session_id"], session)
                self.assertTrue(value["resumed"])
                self.assertEqual(value["provider_exit_code"], 0)
                self.assertEqual(value["status"], "completed")
                self.assertLessEqual(value["started_at"], value["ended_at"])
                self.assertIn("diagnostic", run.stderr)
                delivered = json.loads((root / "args.json").read_text())
                self.assertNotIn("--no-session-persistence", delivered)
                self.assertNotIn("--last", delivered)

    def test_runner_rejects_fresh_resume_invalid_ids_and_reused_artifacts_before_launch(self) -> None:
        for scenario in ("fresh", "invalid", "stale-result", "stale-receipt", "alias"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = self.runner_fixture(root, "claude", "print('FINAL')\n", role="final_verifier" if scenario == "fresh" else "code_reviewer")
                if scenario in ("fresh", "invalid"):
                    args += ["--resume-session", "11111111-1111-4111-8111-111111111111" if scenario == "fresh" else "--last"]
                elif scenario == "alias":
                    args[args.index("--completion-file") + 1] = str(result)
                else:
                    (result if scenario == "stale-result" else receipt).write_text("existing evidence")
                run = command(*args, env=env)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse((root / "args.json").exists())
                if scenario.startswith("stale"):
                    self.assertEqual((result if scenario == "stale-result" else receipt).read_text(), "existing evidence")

    def test_runner_records_provider_failure_empty_result_and_session_mismatch(self) -> None:
        cases = [
            ("claude", "print('diagnostic', file=sys.stderr)\nsys.exit(7)\n", [], 7),
            ("claude", "pass\n", [], 1),
            ("codex", "print('session id: 11111111-1111-4111-8111-111111111111', file=sys.stderr)\n", [], 1),
            ("codex", "pathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL')\n", [], 1),
            ("codex", "print('session id: 22222222-2222-4222-8222-222222222222', file=sys.stderr)\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL')\n", ["--resume-session", "11111111-1111-4111-8111-111111111111"], 1),
        ]
        for provider, body, extra, expected in cases:
            with self.subTest(provider=provider, body=body), tempfile.TemporaryDirectory() as temporary:
                args, env, result, receipt = self.runner_fixture(Path(temporary), provider, body)
                run = command(*args, *extra, env=env)
                self.assertEqual(run.returncode, expected, run.stderr)
                value = json.loads(receipt.read_text())
                self.assertEqual(value["exit_code"], expected)
                self.assertEqual(value["status"], "failed")
                self.assertNotIn("diagnostic", result.read_text() if result.exists() else "")

    def test_claude_tool_activity_is_visible_before_result_and_exit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            args, env, result, receipt = self.runner_fixture(Path(temporary), "claude", "emit(dict(type='assistant',message=dict(content=[dict(type='tool_use',id='t1',name='Read',input=dict(file_path='VISIBLE.txt'))])))\nsys.stdin.readline()\nemit(dict(type='user',message=dict(content=[dict(type='tool_result',tool_use_id='t1',content='file contents')])))\nfinal('FINAL')\nprint('diagnostic', file=sys.stderr)\n")
            with subprocess.Popen([sys.executable, *args], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(process.stdout, selectors.EVENT_READ)
                        output = b""
                        while b"VISIBLE" not in output:
                            self.assertTrue(selector.select(timeout=5), "provider output was buffered until exit")
                            chunk = os.read(process.stdout.fileno(), 4096)
                            self.assertTrue(chunk, "runner exited before forwarding output")
                            output += chunk
                    self.assertIsNone(process.poll())
                    self.assertFalse(receipt.exists())
                    self.assertFalse(result.exists())
                    _, stderr = process.communicate(input=b"continue\n", timeout=5)
                    self.assertEqual(process.returncode, 0, stderr)
                    self.assertEqual(result.read_text(), "FINAL")
                    self.assertNotIn("diagnostic", result.read_text())
                    self.assertEqual(json.loads(receipt.read_text())["status"], "completed")
                    self.assertEqual(json.loads(receipt.read_text())["session_id_source"], "stream-event")
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()

    def test_spawn_failure_still_writes_failed_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args, env, result, receipt = self.runner_fixture(root, "claude", "print('FINAL')\n")
            (root / "claude").write_text("#!/nonexistent/trip-test-interpreter\n")
            run = command(*args, env=env)
            self.assertEqual(run.returncode, 1)
            value = json.loads(receipt.read_text())
            self.assertEqual(value["status"], "failed")
            self.assertIsNone(value["provider_exit_code"])
            self.assertIsNone(value["native_session_id"])
            self.assertIsNone(value["session_id_source"])
            self.assertTrue(value["requested_session_id"])
            self.assertTrue(value["error"])
            self.assertFalse(result.exists())

    def test_service_tier_must_match_preflight_and_be_supported(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            files = self.role_files(Path(temporary))
            config, adapters, preflight = (json.loads(path.read_text()) for path in files)
            config["profiles"]["claude-final"]["service_tier"] = None
            self.assertEqual(validate_role_configuration(config, adapters, preflight), [])
            config["profiles"]["codex-writer"]["service_tier"] = "priority"
            self.assertTrue(any("service_tier mismatch" in issue for issue in validate_role_configuration(config, adapters, preflight)))
            for receipt in preflight["receipts"]:
                if receipt["profile_ids"] == ["codex-writer"]:
                    receipt["service_tier"] = "priority"
            self.assertEqual(validate_role_configuration(config, adapters, preflight), [])
            config["profiles"]["claude-final"]["service_tier"] = "priority"
            self.assertTrue(any("does not support service_tier" in issue for issue in validate_role_configuration(config, adapters, preflight)))

    def test_cmux_launch_forwards_exact_resume_to_existing_surface(self) -> None:
        import argparse
        import cmux_observer
        args = argparse.Namespace(workspace="workspace:1", surface="surface:2", role="code_reviewer", project=Path("/project"), prompt_file=Path("/prompt"), result_file=Path("/result"), completion_file=Path("/receipt"), resume_session="11111111-1111-4111-8111-111111111111")
        with patch.object(cmux_observer, "cmux_command", return_value=subprocess.CompletedProcess([], 0, "", "")) as call:
            self.assertEqual(cmux_observer.launch(args, "cmux"), 0)
        send = next(value.args for value in call.call_args_list if value.args[1] == "send")
        delivered = shlex.split(send[-1])
        self.assertEqual(delivered[delivered.index("--resume-session") + 1], args.resume_session)
        self.assertFalse(any(value.args[1] == "new-pane" for value in call.call_args_list))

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
            session = "11111111-1111-4111-8111-111111111111"
            resumed_result, resumed_receipt = runtime / "resumed-result", runtime / "resumed-receipt.json"
            resume_args = [str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(resumed_result), "--completion-file", str(resumed_receipt), "--resume-session", session]
            rejected = command(*resume_args, env=env)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("cannot resume without", rejected.stderr)
            self.assertFalse(resumed_receipt.exists())
            adapters["adapters"]["custom-cli"]["invocation"]["arguments"] += ["--resume", "{session_id}", "--result", "{result_file}"]
            (project / ".agents/trip-explorer/adapters.json").write_text(json.dumps(adapters))
            fake.write_text("#!/usr/bin/env python3\nimport pathlib,sys\na=sys.argv\nassert a[a.index('--resume')+1] == '11111111-1111-4111-8111-111111111111'\nprint('progress only')\npathlib.Path(a[a.index('--result')+1]).write_text('clean final')\n")
            resumed = command(*resume_args, env=env)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertIn("progress only", resumed.stdout)
            self.assertEqual(resumed_result.read_text(), "clean final")
            self.assertEqual(json.loads(resumed_receipt.read_text())["native_session_id"], session)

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

    def test_installed_runner_includes_console_module_without_mutating_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            self.assertEqual(self.install(project, self.role_files(root)).returncode, 0)
            binary = project / ".agents/trip-explorer/bin"
            self.assertTrue((binary / "claude_console.py").is_file())
            result = command(str(binary / "cmux_role_runner.py"), "--help")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((binary / "__pycache__").exists())
            validation = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validation.returncode, 0, validation.stdout + validation.stderr)

    def test_cmux_observer_falls_back_without_cmux(self) -> None:
        env = os.environ.copy(); env["PATH"] = ""
        result = command(str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "emit", "--source", "worker", "--event", "done", "--message", "ok", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["reason"], "cmux-not-installed")


if __name__ == "__main__":
    unittest.main()
