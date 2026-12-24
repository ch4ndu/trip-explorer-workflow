from __future__ import annotations

import hashlib
import io
import json
import os
import selectors
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from role_config import capability_identity, validate_role_configuration
from workflow_doctor import adapter_fingerprint
import cmux_role_runner
from cmux_role_runner import claude_command, codex_command
from run_report import RUNNER_STAGING, status_path
import run_report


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
            "codex-explorer": {"adapter": "codex-cli", "authority": "read-only", "effort": "high", "model": "gpt-5.2", "provider": "openai", "session": "retained"},
            "codex-plan": {"adapter": "codex-cli", "authority": "read-only", "effort": "medium", "model": "gpt-6.3-astra", "provider": "openai", "session": "retained"},
            "codex-writer": {"adapter": "codex-cli", "authority": "workspace-write", "effort": "xhigh", "model": "gpt-5.3-codex", "provider": "openai", "session": "retained"},
            "claude-review": {"adapter": "claude-cli", "authority": "read-only", "effort": "max", "model": "claude-opus-4-6", "provider": "anthropic", "session": "retained"},
            "claude-final": {"adapter": "claude-cli", "authority": "read-only", "effort": "max", "model": "claude-sonnet-4-6", "provider": "anthropic", "session": "fresh"},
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
        exclude = project / ".git/info/exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a") as stream:
            stream.write("\n/.local/trip-explorer/\n")

    def test_package_validator(self) -> None:
        result = command(str(SCRIPTS / "validate_package.py"), "--root", str(ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["valid"])

    def test_package_validator_rejects_changed_progression_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "VERSION", root / "VERSION")
            package = root / ROOT.name
            shutil.copytree(ROOT, package, ignore=shutil.ignore_patterns("__pycache__"))
            policy = package / "assets/templates/trip-explorer-workflow/assets/progression-policy.json"
            policy.write_text(policy.read_text().replace('"separate_recheck":true', '"separate_recheck":false'))
            result = command(str(SCRIPTS / "validate_package.py"), "--root", str(package))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("progression-policy.json", result.stdout)

    def test_package_validator_rejects_completion_watchers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "VERSION", root / "VERSION")
            package = root / ROOT.name
            shutil.copytree(ROOT, package, ignore=shutil.ignore_patterns("__pycache__"))
            guidance = package / "assets/templates/trip-explorer-workflow/references/maintenance.md"
            with guidance.open("a") as stream:
                stream.write("\nUse the host's completion-receipt\nwatcher when available.\n")
            result = command(str(SCRIPTS / "validate_package.py"), "--root", str(package))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("obsolete completion watcher", result.stdout)

    def test_fresh_install_requires_completed_preflight_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            before = (project / "AGENTS.md").read_bytes()
            result = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("completed agent-native preflight", result.stderr)
            self.assertFalse((project / ".agents/trip-explorer").exists())
            self.assertEqual((project / "AGENTS.md").read_bytes(), before)

    def test_agy_requires_its_own_adapter_even_for_an_executable_alias(self) -> None:
        import workflow_doctor
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = self.role_files(root)
            config, adapters, receipts = [json.loads(path.read_text()) for path in files]
            adapters["adapters"]["codex-cli"]["executable"] = "/local/bin/agy"
            self.assertIn("AGY built-in", str(validate_role_configuration(config, adapters, receipts)))
            agy = root / "agy"
            agy.touch(mode=0o700)
            alias = root / "adapter"
            alias.symlink_to(agy)
            with self.assertRaisesRegex(RuntimeError, "AGY built-in"):
                cmux_role_runner.resolve_executable(str(alias))
            with self.assertRaisesRegex(ValueError, "AGY built-in"):
                workflow_doctor.resolve_executable(str(alias), root)
            self.assertEqual(workflow_doctor.resolve_executable(str(alias), root, builtin="agy"), str(agy.resolve()))

    def test_agy_install_doctor_and_role_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            project = self.project(root)
            files = self.role_files(root)
            config, adapters, preflight = [json.loads(path.read_text()) for path in files]
            exe = root / "agy"
            session = "11111111-1111-4111-8111-111111111111"
            exe.write_text(
                "#!/usr/bin/env python3\nimport json, os, pathlib, sys\n"
                "if sys.argv[1:] == ['--version']: print('1.5.30'); sys.exit(0)\n"
                "pathlib.Path(os.environ['ARGS']).write_text(json.dumps(sys.argv[1:]))\n"
                f"print(json.dumps(dict(conversation_id='{session}', status='SUCCESS', response='DONE', debug='AGY_PRIVATE_DEBUG')))\n"
            )
            exe.chmod(0o755)
            adapter = dict(adapters["adapters"]["codex-cli"], builtin="agy", provider="google", executable=str(exe))
            adapters = {"adapters": {"agy-cli": adapter}}
            for profile in config["profiles"].values():
                profile.update(adapter="agy-cli", provider="google", model="gemini-4-neon-high", effort="high")
            for receipt in preflight["receipts"]:
                receipt.update(config["profiles"][receipt["profile_ids"][0]], cli_version="1.5.30",
                               cli_executable=str(exe), adapter_sha256=adapter_fingerprint(adapter))
            for path, doc in zip(files, (config, adapters, preflight)):
                path.write_text(json.dumps(doc))
            install = self.install(project, files)
            self.assertEqual(install.returncode, 0, install.stderr)
            state = project / ".agents/trip-explorer"
            doctor = command(str(state / "bin/workflow_doctor.py"), "--project", str(project), "--json")
            self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
            self.assertEqual(json.loads(doctor.stdout)["runtimes"][0]["status"], "verified")

            def invoke(role, label, resume=None, ok=True):
                work = project / ".local/trip-explorer" / label
                work.mkdir(parents=True)
                prompt, output, receipt = work / "prompt", work / "result", work / "done"
                prompt.write_text("fixture")
                captured = work / "args"
                result = command(str(state / "bin/cmux_role_runner.py"), "--project", str(project), "--role", role,
                                 "--prompt-file", str(prompt), "--result-file", str(output), "--completion-file", str(receipt),
                                 *(["--resume-session", resume] if resume else []), env=dict(os.environ, ARGS=str(captured)))
                record = json.loads(receipt.read_text())
                self.assertEqual(result.returncode == 0, ok, result.stderr)
                if not ok:
                    self.assertFalse(captured.exists() or output.exists())
                    self.assertEqual(record["delivery_state"], "pre-dispatch-failed")
                    return
                self.assertNotIn("AGY_PRIVATE_DEBUG", result.stdout + receipt.read_text())
                self.assertEqual(record["native_session_id"], session)
                self.assertEqual(record["result_sha256"], hashlib.sha256(b"DONE").hexdigest())
                self.assertEqual(output.read_text(), "DONE")
                args = json.loads(captured.read_text())
                self.assertIn("--sandbox", args)
                self.assertIn("--disable-slash-commands", args)
                self.assertNotIn("--continue", args)
                self.assertNotIn("--dangerously-skip-permissions", args)
                self.assertEqual(args[args.index("--model") + 1], "gemini-4-neon-high")
                self.assertEqual(args[args.index("--effort") + 1], "high")
                self.assertEqual("--conversation" in args, bool(resume))
                if resume:
                    self.assertEqual(args[args.index("--conversation") + 1], resume)
                policy = json.loads(args[args.index("--settings") + 1])["permissions"]
                self.assertTrue({"command(*)", "mcp(*)", "unsandboxed(*)"}.issubset(policy["deny"]))
                self.assertEqual("write_file(*)" in policy["deny"], role != "implementer")
                if role == "implementer":
                    self.assertIn(f"write_file({project})", policy["allow"])
                    self.assertIn(f"write_file({state.parent})", policy["deny"])

            for role in config["roles"]:
                invoke(role, role)
            invoke("code_reviewer", "resume", session)
            invoke("final_verifier", "reject-resume", session, ok=False)
            preflight["receipts"][0]["cli_version"] = "1.5.25"
            (state / "preflight.json").write_text(json.dumps(preflight))
            invoke("explorer", "stale", ok=False)
            config["profiles"]["codex-explorer"]["service_tier"] = "priority"
            self.assertIn("AGY does not support service_tier", str(validate_role_configuration(config, adapters, preflight)))
            del preflight["receipts"][0]["cli_version"]
            self.assertIn("AGY preflight requires cli_version", str(validate_role_configuration(config, adapters, preflight)))

    def test_agy_fails_closed_on_untrustworthy_results(self) -> None:
        from agy_cli import agy_result
        valid = dict(conversation_id="11111111-1111-4111-8111-111111111111", status="SUCCESS", response="OK")
        for changes in (dict(status="ERROR"), dict(error="quota"), dict(response=" "), dict(conversation_id=None),
                        dict(conversation_id="bogus")):
            with self.subTest(changes=changes), self.assertRaises(RuntimeError):
                agy_result(json.dumps(dict(valid, **changes)).encode(), None)
        with self.assertRaisesRegex(RuntimeError, "does not match"):
            agy_result(json.dumps(valid).encode(), "22222222-2222-4222-8222-222222222222")
        with self.assertRaises(RuntimeError):
            agy_result(b"{}{}", None)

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
            staged = Path(report["staging"])
            handoff = json.loads((staged / "handoff.json").read_text())
            key = "skills/trip-explorer-workflow/assets/progression-policy.json"
            policy = (staged / "new-base" / key).read_bytes()
            self.assertEqual(handoff["new_base"][key], hashlib.sha256(policy).hexdigest())
            self.assertEqual(handoff["new_base"][key], manifest["base"][key])
            self.assertEqual(json.loads(policy)["version"], report["version"])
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
            body = ("print('session id: 11111111-1111-4111-8111-111111111111', file=sys.stderr)\n"
                    "pathlib.Path(a[a.index('--output-last-message')+1]).write_text('done\\n')\n")
            argv, env, result, receipt = self.runner_fixture(root, "codex", body)
            log = root / "args.json"
            run = command(*argv, env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "gpt-5.3-codex")
            self.assertEqual(args[args.index("--sandbox") + 1], "workspace-write")
            self.assertEqual(json.loads(receipt.read_text())["adapter"], "codex-cli")
            self.assertEqual(json.loads(receipt.read_text())["native_session_id"], "11111111-1111-4111-8111-111111111111")
            self.assertEqual(result.read_text(), "done\n")

    def test_claude_runner_uses_selected_fresh_final_profile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            argv, env, result, receipt = self.runner_fixture(root, "claude", "final('APPROVED\\n')\n", role="final_verifier")
            log = root / "args.json"
            run = command(*argv, env=env)
            self.assertEqual(run.returncode, 0, run.stderr)
            args = json.loads(log.read_text())
            self.assertEqual(args[args.index("--model") + 1], "claude-sonnet-4-6")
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

    def runner_fixture(self, root: Path, provider: str, body: str, *, role: str | None = None,
                       install: bool = False) -> tuple[list[str], dict[str, str], Path, Path]:
        project = self.project(root)
        fake = root / provider
        helpers = """#!/usr/bin/env python3
import json,os,pathlib,sys
a=sys.argv[1:]
if a == ['--version']:
 print('1.2.3')
 sys.exit(0)
pathlib.Path(os.environ['ARGS']).write_text(json.dumps(a))
model=a[a.index('--model')+1]
"""
        if provider == "claude":
            helpers += """session=a[a.index('--resume' if '--resume' in a else '--session-id')+1]
def emit(event):
 print(json.dumps(event), flush=True)
def final(text):
 emit(dict(type='result', subtype='success', is_error=False, session_id=session, result=text))
emit(dict(type='system', subtype='init', session_id=session, model=model))
"""
        else:
            helpers += """print('OpenAI Codex v1.2.3', file=sys.stderr)
print('--------', file=sys.stderr)
print('model:', model, file=sys.stderr)
print('provider: openai', file=sys.stderr)
print('approval: never', file=sys.stderr)
effort=next(v for v in a if v.startswith('model_reasoning_effort='))
print('reasoning effort:', json.loads(effort.split('=',1)[1]), file=sys.stderr)
"""
        fake.write_text(helpers + body)
        fake.chmod(0o755)
        if role == "code_reviewer" and provider == "codex":
            # Clearing the override must reach the guard with a proven Claude default.
            shutil.copy(fake, root / "claude")
        files = self.role_files(root)
        config, adapters, proof = [json.loads(path.read_text()) for path in files]
        for entry in proof["receipts"]:
            adapter = adapters["adapters"][entry["adapter"]]
            executable = root / adapter["builtin"]
            if executable.exists():
                profile = config["profiles"][entry["profile_ids"][0]]
                runtime_identity = dict(cli_executable=str(executable.resolve()), cli_version="1.2.3",
                                        adapter_sha256=adapter_fingerprint(adapter))
                entry.update(capability_identity(profile, adapter, runtime_identity), continuity=True,
                             capability="read-only" if profile["authority"] == "read-only" else "read-write",
                             effective_model=profile["model"])
        files[2].write_text(json.dumps(proof))
        if install:
            installed = self.install(project, files)
            self.assertEqual(installed.returncode, 0, installed.stderr)
        else:
            self.installed_role_state(project, files)
        runtime = project / ".local/trip-explorer/test"
        runtime.mkdir(parents=True)
        prompt, result, receipt = runtime / "prompt", runtime / "result", runtime / "receipt.json"
        prompt.write_text("Perform the assigned role.")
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
                body = ""
                if provider == "codex":
                    body += f"print('\\x1b[1msession id:\\x1b[0m {session}', file=sys.stderr)\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL\\n')\n"
                else:
                    body += "final('FINAL\\n')\n"
                body += "print('diagnostic', file=sys.stderr)\n"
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

    def test_session_profile_rebinds_only_this_role_and_requires_matching_resume_evidence(self) -> None:
        session = "11111111-1111-4111-8111-111111111111"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            body = (f"print('session id:', os.environ.get('LANE_SESSION', '{session}'), file=sys.stderr)\n"
                    "pathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL')\n")
            args, env, result, receipt = self.runner_fixture(root, "codex", body, role="code_reviewer")
            state = root / "project/.agents/trip-explorer"
            config = (state / "config.json").read_bytes()
            proof = json.loads((state / "preflight.json").read_text())
            start = command(*args, "--session-profile", "codex-plan", "--session-effort", "high", env=env)
            self.assertEqual(start.returncode, 0, start.stderr)
            first = json.loads(receipt.read_text())
            self.assertEqual((first["role"], first["profile"], first["model"], first["resumed"]),
                             ("code_reviewer", "codex-plan", "gpt-6.3-astra", False))
            self.assertEqual((state / "config.json").read_bytes(), config)

            self.assertEqual((first["requested_effort"], first["tested_effort"], first["observed_effort"]),
                             ("high", "medium", "high"))

            def resume(label, profile="codex-plan", role="code_reviewer", prior=receipt, native=session, effort="high"):
                argv = args.copy()
                argv[argv.index("--role") + 1] = role
                argv[argv.index("--result-file") + 1] = str(result.with_name(label))
                completion = receipt.with_name(label + ".json")
                argv[argv.index("--completion-file") + 1] = str(completion)
                if profile is not None:
                    argv.extend(("--session-profile", profile))
                if effort:
                    argv.extend(("--session-effort", effort))
                argv.extend(("--resume-session", native))
                if prior:
                    argv.extend(("--resume-from", str(prior)))
                run = command(*argv, env=env)
                row = json.loads(completion.read_text())
                if label == "valid":
                    self.assertEqual(run.returncode, 0, run.stderr)
                    self.assertTrue(row["resumed"])
                else:
                    self.assertEqual(row["delivery_state"], "pre-dispatch-failed", run.stderr)
                    if label == "cleared":
                        self.assertIn("requires --resume-from", row["error"])

            sibling = args.copy()
            sibling[sibling.index("--result-file") + 1] = str(result.with_name("sibling"))
            sibling[sibling.index("--completion-file") + 1] = str(receipt.with_name("sibling.json"))
            second = command(*sibling, "--session-profile", "codex-plan", "--session-effort", "high",
                             env=dict(env, LANE_SESSION=str(uuid.uuid4())))
            self.assertEqual(second.returncode, 0, second.stderr)
            resume("valid")
            resume("changed-effort", effort="medium")
            resume("cleared-effort", effort=None)
            resume("cleared", profile=None, prior=None, effort=None)
            resume("cleared-old-receipt", profile=None, effort=None)
            resume("missing", prior=None)
            resume("empty", native="", prior=None)
            resume("profile", profile="codex-explorer", effort=None)
            resume("role", role="explorer")
            resume("uuid", native=str(uuid.uuid4()))
            other = receipt.parent.parent / "different-task"
            other.mkdir()
            for path in (receipt, result):
                shutil.copyfile(path, other / path.name)
            resume("cross-task", prior=other / receipt.name)
            result.write_text("changed")
            resume("artifact")
            result.write_text("FINAL")
            reset = [str(result.with_name("reset")) if arg == str(result) else
                     str(receipt.with_name("reset.json")) if arg == str(receipt) else arg for arg in args]
            reset_run = command(*reset, "--session-profile", "codex-plan", env=env)
            self.assertEqual(reset_run.returncode, 0, reset_run.stderr)
            resume("stale-generation")
            # A missing receipt for a replaced default must not block another role.
            proof["receipts"] = [r for r in proof["receipts"] if "claude-review" not in r["profile_ids"]]
            (state / "preflight.json").write_text(json.dumps(proof))
            with patch.dict(os.environ, env):
                self.assertEqual(cmux_role_runner.load_role(root / "project", "explorer")[0]["id"], "codex-explorer")
                with self.assertRaisesRegex(RuntimeError, "repeat affected profile preflight"):
                    cmux_role_runner.load_role(root / "project", "code_reviewer")

    def test_runner_rejects_fresh_resume_invalid_ids_and_reused_artifacts_before_launch(self) -> None:
        for scenario in ("fresh", "invalid", "missing-value", "stale-result", "stale-receipt", "alias", "symlink"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = self.runner_fixture(root, "claude", "print('FINAL')\n", role="final_verifier" if scenario == "fresh" else "code_reviewer")
                if scenario == "fresh":
                    args += ["--resume-session", "11111111-1111-4111-8111-111111111111"]
                elif scenario == "invalid":
                    args += ["--resume-session=--last"]
                elif scenario == "missing-value":
                    args += ["--resume-session", "--last"]
                elif scenario == "alias":
                    args[args.index("--completion-file") + 1] = str(result.parent / ".." / result.parent.name / result.name)
                elif scenario == "symlink":
                    receipt.symlink_to(root / "outside-receipt")
                else:
                    (result if scenario == "stale-result" else receipt).write_text("existing evidence")
                run = command(*args, env=env)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse((root / "args.json").exists())
                if scenario in ("fresh", "invalid"):
                    self.assertEqual(json.loads(receipt.read_text())["delivery_state"], "pre-dispatch-failed")
                else:
                    self.assertFalse(status_path(receipt).exists())
                if scenario.startswith("stale"):
                    self.assertEqual((result if scenario == "stale-result" else receipt).read_text(), "existing evidence")
                if scenario == "symlink":
                    self.assertFalse((root / "outside-receipt").exists())

    def test_runner_records_provider_failure_empty_result_and_session_mismatch(self) -> None:
        cases = [
            ("claude", "print('diagnostic', file=sys.stderr)\nsys.exit(7)\n", [], 7),
            ("claude", "pass\n", [], 1),
            ("claude", "emit(dict(type='assistant',message=dict(model='wrong')))\nfinal('ok')\n", [], 1),
            ("claude", "emit(dict(type='assistant',effort='low'))\nfinal('ok')\n", [], 1),
            ("claude", "emit(dict(type='assistant',message=dict(effectiveModel='wrong')))\nfinal('ok')\n", [], 1),
            ("claude", "emit(dict(type='assistant',effective_effort='low'))\nfinal('ok')\n", [], 1),
            ("claude", "emit(dict(type='assistant',effective_reasoning_effort='low'))\nfinal('ok')\n", [], 1),
            ("claude", "emit(dict(type='assistant',message=dict(model_reasoning_effort='low')))\nfinal('ok')\n", [], 1),
            ("claude", "print('not a stream event')\n", [], 1),
            ("codex", "print('session id: 11111111-1111-4111-8111-111111111111', file=sys.stderr)\n", [], 1),
            ("codex", "print('--------\\nuser\\nsession id: 11111111-1111-4111-8111-111111111111', file=sys.stderr)\n"
                      "pathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL')\n", [], 1),
            ("codex", "print('session id: 22222222-2222-4222-8222-222222222222', file=sys.stderr)\npathlib.Path(a[a.index('--output-last-message')+1]).write_text('FINAL')\n", ["--resume-session", "11111111-1111-4111-8111-111111111111"], 1),
        ]
        for provider, body, extra, expected in cases:
            with self.subTest(provider=provider, body=body), tempfile.TemporaryDirectory() as temporary:
                args, env, result, receipt = self.runner_fixture(Path(temporary), provider, body)
                run = command(*args, *extra, env=env)
                self.assertEqual(run.returncode, expected, run.stderr)
                value = json.loads(receipt.read_text())
                self.assertEqual(value["exit_code"], expected)
                self.assertEqual(value["provider_exit_code"], 7 if expected == 7 else 0)
                self.assertEqual(value["delivery_state"], "exited")
                self.assertLessEqual(value["dispatched_at"], value["provider_exited_at"])
                self.assertEqual(value["status"], "failed")
                self.assertNotIn("diagnostic", result.read_text() if result.exists() else "")

    def test_runner_records_safe_rejection_without_provider_dispatch(self) -> None:
        errors = ("stale-executable", "missing-interpreter", "malformed-config", "invalid-profile",
                  "missing-prompt", "invalid-prompt", "blocked-staging", "symlink-staging")
        for setup_error in errors:
            with self.subTest(setup_error=setup_error), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = self.runner_fixture(root, "codex", "raise AssertionError\n")
                adapters_file = root / "project/.agents/trip-explorer/adapters.json"
                adapters = json.loads(adapters_file.read_text())
                executable = root / "codex"
                if setup_error == "stale-executable":
                    adapters["adapters"]["codex-cli"]["executable"] = str(root / "removed")
                    adapters_file.write_text(json.dumps(adapters))
                elif setup_error == "missing-interpreter":
                    executable.write_text(f"#!{root / 'missing-interpreter'}\n")
                elif setup_error == "malformed-config":
                    adapters_file.write_text("{")
                elif setup_error == "invalid-profile":
                    config_file = adapters_file.with_name("config.json")
                    config = json.loads(config_file.read_text())
                    config["profiles"]["codex-writer"]["model"] = []
                    config_file.write_text(json.dumps(config))
                elif setup_error == "missing-prompt":
                    Path(args[args.index("--prompt-file") + 1]).unlink()
                elif setup_error == "invalid-prompt":
                    Path(args[args.index("--prompt-file") + 1]).write_bytes(b"\xff")
                elif setup_error == "blocked-staging":
                    (receipt.parent.parent / RUNNER_STAGING).write_text("foreign staging obstruction")
                else:
                    (receipt.parent.parent / RUNNER_STAGING).symlink_to(root, target_is_directory=True)
                run = command(*args, env=env)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse(result.exists())
                self.assertFalse((root / "args.json").exists())
                recorded = json.loads(receipt.read_text())
                # The manager checks this identity before looking at the exit code or result existence.
                self.assertEqual(recorded["result_file"], str(result.resolve()))
                self.assertEqual(recorded["exit_code"], 1)
                self.assertIsNone(recorded["result_artifact"])
                self.assertIsNone(recorded["result_sha256"])
                self.assertEqual(recorded["delivery_state"], "pre-dispatch-failed")
                self.assertIsNone(recorded["dispatched_at"])
                self.assertIsNone(recorded["provider_exit_code"])
                self.assertEqual(recorded["status_persistence"], "ok")

    def test_runner_rejects_prepared_prompt_aliases_before_dispatch(self) -> None:
        for flag, name in (("--result-file", "prompt.direct"), ("--completion-file", "prompt.direct/receipt")):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = self.runner_fixture(root, "codex", "raise AssertionError\n")
                prompt = receipt.parent / "prompt"
                aliased = receipt.parent / name
                args[args.index(flag) + 1] = str(aliased)
                if flag == "--completion-file":
                    receipt = aliased
                else:
                    result = aliased
                run = command(*args, env=env)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn("staged provider paths must be distinct", run.stderr)
                record = json.loads(receipt.read_text())
                self.assertEqual(record["delivery_state"], "pre-dispatch-failed")
                self.assertEqual(record["result_file"], str(result.resolve()))
                self.assertEqual(prompt.read_text(), "Perform the assigned role.")
                self.assertFalse(result.exists())
                self.assertFalse((root / "args.json").exists())

    def test_runner_rejects_exposed_output_before_writing_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            args, env, result, receipt = self.runner_fixture(root, "codex", "raise AssertionError\n")
            (root / "project/.git/info/exclude").write_text("")
            env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.excludesFile", GIT_CONFIG_VALUE_0=os.devnull)
            run = command(*args, env=env)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("Git must ignore task runtime path", run.stderr)
            for path in (result, receipt, status_path(receipt), root / "args.json"):
                self.assertFalse(path.exists())

    def test_runner_checks_exact_staged_paths_for_git_ignore_coverage(self) -> None:
        for exposed in (None, "prompt.direct", "result", "receipt.json"):
            with self.subTest(exposed=exposed), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                args, env, result, receipt = self.runner_fixture(root, "codex", "raise AssertionError\n")
                project = root / "project"
                exclude = project / ".git/info/exclude"
                exclude.write_text("")
                env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.excludesFile", GIT_CONFIG_VALUE_0=os.devnull)
                rules = "/.local/trip-explorer/.ignore-probe\n/.local/trip-explorer/test/\n"
                if exposed:
                    prefix = f"/.local/trip-explorer/{RUNNER_STAGING}/**/"
                    rules += f"{prefix}*.*\n{prefix}result\n!{prefix}{exposed}\n"
                ignore = project / ".gitignore"
                ignore.write_text(rules)
                run = command(*args, env=env)
                self.assertEqual(run.returncode, 1, run.stderr)
                self.assertIn("Git must ignore private runner staging path", run.stderr)
                self.assertIn("/test/" + (exposed or "prompt.direct"), run.stderr)
                self.assertEqual(json.loads(receipt.read_text())["delivery_state"], "pre-dispatch-failed")
                self.assertFalse(result.exists())
                self.assertFalse((root / "args.json").exists())
                self.assertFalse(any(path.is_file() for path in (receipt.parent.parent / RUNNER_STAGING).rglob("*")))
                self.assertEqual(ignore.read_text(), rules)
                self.assertEqual(exclude.read_text(), "")

    def test_runner_recovers_file_output_after_console_forwarding_fails(self) -> None:
        class ClosedConsole(io.StringIO):
            def write(self, text: str) -> int:
                if "provider console text" in text:
                    raise BrokenPipeError("console closed")
                return super().write(text)

        for writes_result in (True, False):
            with self.subTest(writes_result=writes_result), tempfile.TemporaryDirectory() as temporary:
                body = "pathlib.Path(a[a.index('--output-last-message')+1]).write_text('Concrete finding')\n" if writes_result else ""
                body += "print('provider console text', file=sys.stderr)\n"
                args, env, result, receipt = self.runner_fixture(Path(temporary), "codex", body)
                with patch.dict(os.environ, env), patch.object(sys, "argv", args), patch.object(sys, "stderr", ClosedConsole()):
                    self.assertEqual(cmux_role_runner.main(), 1)
                record = json.loads(receipt.read_text())
                self.assertEqual(record["provider_exit_code"], 0)
                self.assertEqual(record["delivery_state"], "exited")
                self.assertEqual(record["exit_code"], 1)
                self.assertEqual(record["status"], "failed")
                self.assertEqual(record["error"], "console closed")
                self.assertEqual(record["result_file"], str(result.resolve()))
                if writes_result:
                    self.assertEqual(result.read_text(), "Concrete finding")
                    self.assertEqual(record["result_artifact"], str(result.resolve()))
                    self.assertEqual(record["result_sha256"], hashlib.sha256(result.read_bytes()).hexdigest())
                else:
                    self.assertFalse(result.exists())
                    self.assertIsNone(record["result_artifact"])
                    self.assertIsNone(record["result_sha256"])

    def test_runner_preserves_assessment_on_nonzero_provider_exit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            args, env, result, receipt = self.runner_fixture(Path(temporary), "claude", "final('Concrete finding')\nsys.exit(7)\n")
            run = command(*args, env=env)
            self.assertEqual(run.returncode, 7, run.stderr)
            record = json.loads(receipt.read_text())
            self.assertEqual(record["status"], "failed")
            self.assertEqual(record["provider_exit_code"], 7)
            self.assertEqual(Path(record["result_file"]), result.resolve())
            self.assertEqual(record["result_artifact"], str(result.resolve()))
            self.assertEqual(record["result_sha256"], hashlib.sha256(result.read_bytes()).hexdigest())
            self.assertEqual(result.read_text(), "Concrete finding")

    def test_runner_preserves_result_that_appears_after_path_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            body = "pathlib.Path(os.environ['SHARED_RESULT']).write_text('Prior result')\nfinal('Current result')\n"
            args, env, result, receipt = self.runner_fixture(Path(temporary), "claude", body)
            env["SHARED_RESULT"] = str(result)
            run = command(*args, env=env)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(result.read_text(), "Prior result")
            record = json.loads(receipt.read_text())
            self.assertEqual(record["provider_exit_code"], 0)
            self.assertEqual(record["exit_code"], 1)
            self.assertEqual(record["result_file"], str(result.resolve()))
            artifact = Path(record["result_artifact"])
            self.assertEqual(artifact, result.resolve().parent.parent / RUNNER_STAGING / record["invocation_id"] / "test/result")
            self.assertEqual(artifact.read_text(), "Current result")
            self.assertEqual(record["result_sha256"], hashlib.sha256(artifact.read_bytes()).hexdigest())
            expected = {key: record[key] for key in run_report.PROFILE_FIELDS + run_report.ATTEMPT_FIELDS}
            row = run_report.inspect_attempt(expected)
            self.assertEqual((row["exit_code"], row["artifact"]), (1, "verified-staging"))

    def test_runner_does_not_attribute_a_colliding_private_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            body = "stage=next(pathlib.Path(os.environ['STAGING']).iterdir())\n(stage/'test/result').write_text('Foreign result')\nfinal('Current result')\n"
            args, env, result, receipt = self.runner_fixture(root, "claude", body)
            env["STAGING"] = str(receipt.parent.parent / RUNNER_STAGING)
            run = command(*args, env=env)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertFalse(result.exists())
            record = json.loads(receipt.read_text())
            self.assertEqual(record["provider_exit_code"], 0)
            self.assertEqual(record["result_file"], str(result.resolve()))
            self.assertIsNone(record["result_artifact"])
            self.assertIsNone(record["result_sha256"])
            collision = Path(env["STAGING"]) / record["invocation_id"] / "test/result"
            self.assertEqual(collision.read_text(), "Foreign result")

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
            # Pass the version check, then fail at the actual spawn.
            (root / "claude").write_text("#!/usr/bin/env python3\nfrom pathlib import Path\n"
                                         "Path(__file__).write_text('#!/nonexistent/trip-test-interpreter\\n')\n"
                                         "print('1.2.3')\n")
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

    def test_approved_launch_scope_cannot_be_overridden_by_trailing_flags(self) -> None:
        for launcher in (["cmux_role_runner.py"], ["cmux_observer.py", "launch", "--workspace", "workspace:7"]):
            scope = ["--project", "/project", "--global-state", "/state", "--role", "code_reviewer",
                     "--session-profile", "codex-plan", "--session-effort", "high"]
            suffix = ["--prompt-file", "/prompt", "--result-file", "/result", "--completion-file", "/receipt"]
            overrides = ["--role=implementer", "--project=/other", "--global-state=/other", "--session-profile=other", "--session-effort=medium"]
            if "launch" in launcher:
                overrides.append("--workspace=workspace:8")
            abbreviated = command(str(SCRIPTS / launcher[0]), *launcher[1:], *scope, *suffix, "--session-eff=high")
            self.assertEqual(abbreviated.returncode, 2, abbreviated.stderr)
            for override in overrides:
                with self.subTest(launcher=launcher, override=override):
                    run = command(str(SCRIPTS / launcher[0]), *launcher[1:], *scope, *suffix, override)
                    self.assertEqual(run.returncode, 2, run.stderr)
                    self.assertIn("launch scope cannot be specified twice", run.stderr)

    def test_installed_launch_prefix_survives_two_starts_and_retained_resume(self) -> None:
        import cmux_observer

        def render(template, values, global_mode):
            if not global_mode:
                template = template.replace(" --global-state {state}", "")
            if not values["session"]:
                template = template.replace(" --resume-session {session}", "").replace(" --surface {surface}", "")
            return [token.format(**values) for token in template.split()]

        def pane_command(visible):
            reply = subprocess.CompletedProcess([], 0, "OK surface:3", "")
            with patch.object(sys, "argv", visible[1:]), patch.object(cmux_observer, "__file__", visible[1]), \
                    patch.dict(os.environ, PYTHON="python3"), patch.object(cmux_observer, "result", return_value=0), \
                    patch.object(cmux_observer, "role_surface", return_value=("pane:2", "surface:3")), \
                    patch.object(cmux_observer, "available", return_value=("cmux", None)), \
                    patch.object(cmux_observer, "cmux_command", return_value=reply) as calls:
                self.assertEqual(cmux_observer.main(), 0)
            sent, = [call.args[-1] for call in calls.call_args_list if call.args[1] == "send"]
            return shlex.split(sent)

        with tempfile.TemporaryDirectory(prefix="TRIP launch ") as temporary:
            root = Path(temporary).resolve()
            _, env, _, receipt = self.runner_fixture(root, "claude", "final('Assessment')\n", install=True)
            project = root / "project"
            binary = project / ".agents/trip-explorer/bin"
            skill = project / ".agents/skills/trip-explorer-workflow"
            self.assertIn("cmux-recovery.md#direct-launch-and-approval-reuse", (skill / "SKILL.md").read_text())
            # Exercise the installed manager-facing commands, not just the provider subprocess.
            guide = (skill / "references/cmux-recovery.md").read_text()
            observer, runner = [line for line in guide.splitlines() if line.startswith("python3 {bin}/cmux_")]
            workspace = "workspace:7"
            role = "code_reviewer"
            sessions = []
            for index in range(3):
                session = sessions[0] if index == 2 else None
                invocation = str(uuid.uuid4())
                task = receipt.parent / invocation
                task.mkdir()
                prompt, result, completion = task / "prompt's text", task / "result", task / "receipt"
                prompt.write_text("Review this fixture.")
                values = dict(bin=binary, project=project, state=root / "trusted state", workspace=workspace,
                              role=role, uuid=invocation, prompt=prompt, result=result, completion=completion,
                              session=session, surface="surface:3")
                tail = ["--invocation-id", invocation, "--prompt-file", str(prompt),
                        "--result-file", str(result), "--completion-file", str(completion)]
                if session:
                    tail.extend(("--resume-session", session))
                for global_mode in (True, False):
                    scope = ["--project", str(project)]
                    if global_mode:
                        scope.extend(("--global-state", str(values["state"])))
                    direct = render(runner, values, global_mode)
                    visible = render(observer, values, global_mode)
                    self.assertEqual(direct, ["python3", str(binary / "cmux_role_runner.py"), *scope,
                                              "--role", role, *tail])
                    self.assertEqual(visible, ["python3", str(binary / "cmux_observer.py"), "launch", *scope,
                                               "--workspace", workspace, "--role", role, *tail]
                                     + (["--surface", "surface:3"] if session else []))
                    self.assertEqual(pane_command(visible), direct)

                # Execute one delivery per attempt with the installed project runner and local provider.
                expected = dict(project=str(project), role=role, profile="claude-review", provider="anthropic",
                                adapter="claude-cli", model="claude-opus-4-6", reasoning_effort="max", service_tier=None,
                                authority="read-only", session="retained", resume_session=session,
                                invocation_id=invocation, result_file=str(result), completion_file=str(completion))
                run = subprocess.run(render(runner, values, False), cwd=project, env=env,
                                     capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, 0, run.stderr)
                row = run_report.inspect_attempt(expected)
                self.assertEqual((row["exit_code"], row["artifact"]), (0, "verified"))
                sessions.append(json.loads(completion.read_text())["native_session_id"])
            self.assertNotEqual(sessions[0], sessions[1])
            self.assertEqual(sessions[0], sessions[2])

    def test_cmux_launch_forwards_role_and_identity_without_notice(self) -> None:
        import argparse
        import cmux_observer

        session = "11111111-1111-4111-8111-111111111111"
        invocation = "22222222-2222-4222-8222-222222222222"
        for role in ("explorer", "plan_reviewer", "implementer", "code_reviewer", "final_verifier"):
            for surface in (None, "surface:2"):
                resume = session if surface and role != "final_verifier" else None
                args = argparse.Namespace(workspace="workspace:1", surface=surface, role=role,
                                          project=Path("/project"), prompt_file=Path("/prompt"),
                                          result_file=Path("/result"), completion_file=Path("/receipt"),
                                          resume_session=resume, invocation_id=invocation, global_state=Path("/global state"))
                with self.subTest(role=role, surface=surface), patch.object(
                    cmux_observer, "cmux_command", return_value=subprocess.CompletedProcess([], 0, "OK surface:3", "")
                ) as call, patch("cmux_observer.subprocess.run") as probe, patch(
                    "cmux_observer.role_surface", return_value=("pane:2", surface or "surface:3")
                ) as select:
                    override = role == "plan_reviewer"
                    if override:
                        args.session_profile = "alternate"
                        args.session_effort = "medium"
                        if resume:
                            args.resume_from = Path("/prior completion")
                    self.assertEqual(cmux_observer.launch(args, "cmux"), 0)
                    probe.assert_not_called()
                    commands = [value.args[1:] for value in call.call_args_list]
                    select.assert_called_once_with("cmux", args.workspace, surface)
                    self.assertEqual([cmd[0] for cmd in commands], ["rename-tab", "send", "send-key"])
                    self.assertEqual(commands[-2][1:5], ("--workspace", args.workspace, "--surface", surface or "surface:3"))
                    delivered = shlex.split(commands[-2][-1])
                    self.assertEqual(delivered[2:], [
                        "--project", str(args.project.resolve()), "--global-state", str(args.global_state),
                        "--role", role, *(["--session-profile", "alternate", "--session-effort", "medium"] if override else []),
                        "--invocation-id", invocation, "--prompt-file", "/prompt",
                        "--result-file", "/result", "--completion-file", "/receipt",
                    ] + (["--resume-session", session] if resume else [])
                      + (["--resume-from", "/prior completion"] if override and resume else []))

    def test_cmux_launch_preserves_in_runtime_symlink_paths_for_runner_rejection(self) -> None:
        import argparse
        import cmux_observer

        for field in ("prompt_file", "result_file", "completion_file"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                _, env, result, receipt = self.runner_fixture(root, "claude", "final('FINAL')\n")
                target = receipt.parent / "target"
                target.mkdir()
                alias = receipt.parent / "alias"
                alias.symlink_to(target, target_is_directory=True)
                prompt = receipt.parent / "prompt"
                (target / prompt.name).write_text("Foreign prompt")
                args = argparse.Namespace(workspace="workspace:1", surface="surface:2", role="code_reviewer",
                                          project=root / "project", prompt_file=prompt, result_file=result,
                                          completion_file=receipt, resume_session=None)
                path = alias / getattr(args, field).name
                setattr(args, field, path)
                with patch.object(cmux_observer, "cmux_command", return_value=subprocess.CompletedProcess([], 0, "", "")) as call, \
                        patch.object(cmux_observer, "role_surface", return_value=("pane:2", args.surface)):
                    self.assertEqual(cmux_observer.launch(args, "cmux"), 0)
                send = next(value.args for value in call.call_args_list if value.args[1] == "send")
                delivered = shlex.split(send[-1])
                flag = "--" + field.replace("_", "-")
                self.assertEqual(delivered[delivered.index(flag) + 1], str(path))
                run = command(*delivered[1:], env=dict(env, TRIP_CMUX="off"))
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("must not use symlinks", run.stderr)
                self.assertFalse((root / "args.json").exists())
                self.assertFalse(status_path(args.completion_file).exists())
                self.assertEqual(list(target.iterdir()), [target / prompt.name])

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
            prompt = runtime / "inputs/role.prompt.md"
            prompt.parent.mkdir(parents=True)
            result, receipt = runtime / "outputs/initial.json", runtime / "evidence/initial.adapter"
            prompt.write_text("Implement only the assigned file.\n")
            captured = root / "captured.txt"
            fake = root / "custom-agent"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import os,pathlib,sys\n"
                "p=pathlib.Path(sys.argv[sys.argv.index('--prompt-file')+1])\n"
                "assert p.name == 'role.prompt.md.direct'\n"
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
            self.assertEqual(json.loads(receipt.read_text())["delivery_state"], "exited")
            session = "11111111-1111-4111-8111-111111111111"
            resumed_result = runtime / "outputs/resumed.{completion_file}.json"
            resumed_receipt = runtime / "evidence/resumed.receipt.json"
            resume_args = [str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer", "--project", str(project), "--prompt-file", str(prompt), "--result-file", str(resumed_result), "--completion-file", str(resumed_receipt), "--resume-session", session]
            rejected = command(*resume_args, env=env)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("cannot resume without", rejected.stderr)
            rejection = json.loads(resumed_receipt.read_text())
            self.assertEqual(rejection["delivery_state"], "pre-dispatch-failed")
            self.assertEqual(rejection["result_file"], str(resumed_result.resolve()))
            self.assertIsNone(rejection["result_artifact"])
            self.assertFalse(resumed_result.exists())
            resumed_receipt = resumed_receipt.with_name("continued.receipt.json")
            resume_args[resume_args.index("--completion-file") + 1] = str(resumed_receipt)
            adapters["adapters"]["custom-cli"]["invocation"]["arguments"] += ["--resume", "{session_id}", "--result", "{result_file}", "--completion", "{completion_file}"]
            (project / ".agents/trip-explorer/adapters.json").write_text(json.dumps(adapters))
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import pathlib,sys\n"
                "a=sys.argv\n"
                "assert a[a.index('--resume')+1] == '11111111-1111-4111-8111-111111111111'\n"
                "prompt=pathlib.Path(a[a.index('--prompt-file')+1])\n"
                "result=pathlib.Path(a[a.index('--result')+1])\n"
                "receipt=pathlib.Path(a[a.index('--completion')+1])\n"
                "base=prompt.parent.parent\n"
                "assert prompt.relative_to(base).as_posix() == 'inputs/role.prompt.md.direct'\n"
                "assert result.relative_to(base).as_posix() == 'outputs/resumed.{completion_file}.json'\n"
                "assert receipt.relative_to(base).as_posix() == 'evidence/continued.receipt.json'\n"
                "print('progress only')\n"
                "result.write_text('clean final')\n"
                "receipt.write_text('provider-owned data')\n"
            )
            resumed = command(*resume_args, env=env)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertIn("progress only", resumed.stdout)
            self.assertEqual(resumed_result.read_text(), "clean final")
            completion = json.loads(resumed_receipt.read_text())
            self.assertEqual(completion["native_session_id"], session)
            self.assertEqual(completion["result_artifact"], str(resumed_result.resolve()))
            staged_receipt = runtime.parent / RUNNER_STAGING / completion["invocation_id"] / "test/evidence/continued.receipt.json"
            self.assertEqual(staged_receipt.read_text(), "provider-owned data")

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
