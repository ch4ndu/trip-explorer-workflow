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
                "--test-coverage", "minimal",
            )
            self.assertEqual(install.returncode, 0, install.stderr)
            self.assertEqual(json.loads(install.stdout)["result"], "installed")
            self.assertTrue((project / ".agents/skills/trip-explorer-workflow/SKILL.md").is_file())
            installed_workflow = (project / ".agents/skills/trip-explorer-workflow/SKILL.md").read_text()
            self.assertIn("## Essential code readability contract", installed_workflow)
            self.assertIn("Comments and KDoc are brief", installed_workflow)
            self.assertIn("Judge comments by meaning rather than count", installed_workflow)
            self.assertIn("every implementation and accepted-finding repair prompt", installed_workflow)
            self.assertIn("every changed comment and KDoc", installed_workflow)
            self.assertTrue((project / ".agents/trip-explorer/bin/validate_installed.py").is_file())
            self.assertTrue((project / ".agents/trip-explorer/bin/cmux_observer.py").is_file())
            self.assertTrue((project / ".agents/trip-explorer/bin/cmux_role_runner.py").is_file())
            self.assertFalse((project / ".agents/trip-explorer/bin/cmux_ledger.py").exists())
            self.assertFalse((project / ".agents/trip-explorer/bin/tmux_dashboard.py").exists())
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            report = json.loads(validate.stdout)
            self.assertTrue(report["base_matches_manifest"])
            self.assertFalse(report["customized_from_base"])
            config = project / ".agents/trip-explorer/config.json"
            data = json.loads(config.read_text())
            self.assertEqual(data["observability"]["cmux"], "auto")
            self.assertEqual(data["review"]["final_reviewer"], "sol-xhigh")
            self.assertEqual(data["testing"]["coverage"], "minimal")
            self.assertNotIn("tmux", data)
            data["documentation"]["no_change_text"] = "No durable rule changed."
            config.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            customized = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(customized.returncode, 0, customized.stdout + customized.stderr)
            self.assertTrue(json.loads(customized.stdout)["config_customized"])
            upgrade = command(str(SCRIPTS / "install.py"), "--project", str(project))
            self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
            self.assertEqual(json.loads(upgrade.stdout)["result"], "already-current")

    def test_fresh_install_selects_opus_final_reviewer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            install = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--final-reviewer", "opus-max",
                "--test-coverage", "minimal",
            )
            self.assertEqual(install.returncode, 0, install.stderr)
            config = json.loads((project / ".agents/trip-explorer/config.json").read_text())
            self.assertEqual(config["review"]["final_reviewer"], "opus-max")
            validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)

    def test_previous_install_stages_readability_contract_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            install = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--test-coverage", "minimal",
            )
            self.assertEqual(install.returncode, 0, install.stderr)

            manifest_path = project / ".agents/trip-explorer/manifest.json"
            manifest = json.loads(manifest_path.read_text())
            manifest["version"] = "0.6.0"
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")

            config_path = project / ".agents/trip-explorer/config.json"
            config = json.loads(config_path.read_text())
            del config["testing"]
            config_path.write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")

            upgrade = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--test-coverage", "moderate",
            )
            self.assertEqual(upgrade.returncode, 0, upgrade.stderr)
            report = json.loads(upgrade.stdout)
            self.assertEqual(report["result"], "upgrade-staged")
            self.assertEqual(report["version"], "0.7.0")

            staged = Path(report["staging"])
            handoff = json.loads((staged / "handoff.json").read_text())
            self.assertEqual(handoff["current_version"], "0.6.0")
            self.assertEqual(handoff["target_version"], "0.7.0")
            self.assertEqual(handoff["test_coverage"], "moderate")
            staged_workflow = staged / "new-base/skills/trip-explorer-workflow/SKILL.md"
            self.assertIn("## Essential code readability contract", staged_workflow.read_text())

    def test_fresh_install_requires_and_preserves_test_coverage_choice(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            missing_project = self.project(Path(temporary))
            missing = command(str(SCRIPTS / "install.py"), "--project", str(missing_project))
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("minimal, moderate, extensive", missing.stderr)

        for coverage in ("minimal", "moderate", "extensive"):
            with self.subTest(coverage=coverage), tempfile.TemporaryDirectory() as temporary:
                project = self.project(Path(temporary))
                install = command(
                    str(SCRIPTS / "install.py"), "--project", str(project),
                    "--test-coverage", coverage,
                )
                self.assertEqual(install.returncode, 0, install.stderr)
                config = json.loads((project / ".agents/trip-explorer/config.json").read_text())
                self.assertEqual(config["testing"]["coverage"], coverage)
                validate = command(str(SCRIPTS / "validate_installed.py"), "--project", str(project))
                self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)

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

    def test_cmux_observer_maps_warning_level(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake = root / "cmux"
            command_log = root / "commands.log"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$CMUX_TEST_LOG\"\n"
                "if [ \"$1\" = ping ]; then exit 0; fi\n"
                "exit 0\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root)
            environment["CMUX_TEST_LOG"] = str(command_log)
            observed = command(
                str(SCRIPTS / "cmux_observer.py"), "--mode", "on", "emit",
                "--workspace", "workspace:2", "--source", "worker_g1",
                "--event", "scope-expansion-request", "--message", "paused",
                "--level", "warn", env=environment,
            )
            self.assertEqual(observed.returncode, 0, observed.stderr)
            self.assertTrue(json.loads(observed.stdout)["active"])
            commands = command_log.read_text()
            self.assertIn("--level warning", commands)
            self.assertNotIn("--level warn ", commands)

    def test_cmux_observer_parses_created_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake = root / "cmux"
            command_log = root / "commands.log"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$CMUX_TEST_LOG\"\n"
                "if [ \"$1\" = ping ]; then exit 0; fi\n"
                "if [ \"$1\" = new-workspace ]; then echo 'Created workspace workspace:7'; fi\n"
                "exit 0\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root)
            environment["CMUX_TEST_LOG"] = str(command_log)
            observed = command(
                str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "start",
                "--context", "bounded_test", "--project", str(root),
                "--ledger", str(root / "context.md"),
                env=environment,
            )
            self.assertEqual(observed.returncode, 0, observed.stderr)
            report = json.loads(observed.stdout)
            self.assertTrue(report["active"])
            self.assertEqual(report["workspace"], "workspace:7")
            self.assertEqual(report["operation_mode"], "dedicated-workspace")
            self.assertEqual(report["projection"], "role-console-panes")
            commands = command_log.read_text()
            self.assertNotIn("new-pane", commands)
            self.assertNotIn("markdown", commands)
            self.assertNotIn("diff", commands)

    def test_cmux_observer_attaches_hook_disabled_session_without_preview(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake = root / "cmux"
            command_log = root / "commands.log"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$CMUX_TEST_LOG\"\n"
                "if [ \"$1\" = ping ]; then exit 0; fi\n"
                "if [ \"$1\" = current-workspace ]; then echo 'workspace:2'; fi\n"
                "exit 0\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root)
            environment["CMUX_CODEX_HOOKS_DISABLED"] = "1"
            environment["CMUX_TEST_LOG"] = str(command_log)
            environment.pop("CMUX_WORKSPACE_ID", None)
            observed = command(
                str(SCRIPTS / "cmux_observer.py"), "--mode", "auto", "start",
                "--context", "bounded_test", "--project", str(root),
                "--ledger", str(root / "context.md"),
                env=environment,
            )
            self.assertEqual(observed.returncode, 0, observed.stderr)
            report = json.loads(observed.stdout)
            self.assertTrue(report["active"])
            self.assertFalse(report["created"])
            self.assertEqual(report["workspace"], "workspace:2")
            self.assertEqual(report["operation_mode"], "hook-disabled-current-workspace")
            self.assertEqual(report["projection"], "role-console-panes")
            commands = command_log.read_text()
            self.assertNotIn("new-workspace", commands)
            self.assertNotIn("new-pane", commands)
            self.assertNotIn("markdown", commands)
            self.assertNotIn("diff", commands)

    def test_cmux_observer_launches_unfocused_ordinary_console_pane(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fake = root / "cmux"
            command_log = root / "commands.log"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$CMUX_TEST_LOG\"\n"
                "if [ \"$1\" = ping ]; then exit 0; fi\n"
                "if [ \"$1\" = new-pane ]; then echo 'OK surface:8 pane:8 workspace:2'; fi\n"
                "exit 0\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root)
            environment["CMUX_TEST_LOG"] = str(command_log)
            project = self.project(root)
            runtime = project / ".local/trip-explorer/test/runtime"
            runtime.mkdir(parents=True)
            prompt = runtime / "prompt.txt"
            prompt.write_text("Inspect only.\n")
            launched = command(
                str(SCRIPTS / "cmux_observer.py"), "--mode", "on", "launch",
                "--workspace", "workspace:2", "--role", "explorer",
                "--project", str(project), "--prompt-file", str(prompt),
                "--result-file", str(runtime / "result.txt"),
                "--completion-file", str(runtime / "complete.json"),
                env=environment,
            )
            self.assertEqual(launched.returncode, 0, launched.stderr)
            report = json.loads(launched.stdout)
            self.assertEqual(report["projection"], "ordinary-role-console")
            commands = command_log.read_text()
            self.assertIn("new-pane --type terminal", commands)
            self.assertIn("--focus false", commands)
            self.assertIn("cmux_role_runner.py", commands)
            self.assertNotIn("--json", commands)
            self.assertNotIn("markdown", commands)
            self.assertNotIn(" diff ", commands)

    def test_role_runner_preserves_normal_console_and_pins_without_auto_approval(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            runtime = project / ".local/trip-explorer/test/runtime"
            runtime.mkdir(parents=True)
            prompt = runtime / "prompt.txt"
            result = runtime / "result.txt"
            completion = runtime / "complete.json"
            command_log = root / "codex-args.json"
            prompt.write_text("Implement only the approved bounded change.\n")
            fake = root / "codex"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "args = sys.argv[1:]\n"
                "assert 'NO_COLOR' not in os.environ\n"
                "pathlib.Path(os.environ['CODEX_TEST_LOG']).write_text(json.dumps(args))\n"
                "out = args[args.index('--output-last-message') + 1]\n"
                "pathlib.Path(out).write_text('final role response\\n')\n"
                "print('normal codex console event', flush=True)\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root) + os.pathsep + environment["PATH"]
            environment["CODEX_TEST_LOG"] = str(command_log)
            environment["NO_COLOR"] = "1"
            run = command(
                str(SCRIPTS / "cmux_role_runner.py"), "--role", "implementer",
                "--project", str(project), "--prompt-file", str(prompt),
                "--result-file", str(result), "--completion-file", str(completion),
                env=environment,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("normal codex console event", run.stdout)
            args = json.loads(command_log.read_text())
            self.assertNotIn("--json", args)
            self.assertNotIn("--approve-for-me", args)
            self.assertEqual(args[args.index("--sandbox") + 1], "workspace-write")
            self.assertEqual(args[args.index("--model") + 1], "gpt-5.6-terra")
            effort_arg = args[args.index("-c") + 1]
            self.assertEqual(effort_arg, 'model_reasoning_effort="xhigh"')
            role_prompt = args[-1]
            self.assertIn("already the TRIP Explorer workflow's implementer role", role_prompt)
            self.assertIn("Do not invoke any TRIP-* or codex-* orchestration", role_prompt)
            self.assertTrue(role_prompt.endswith(prompt.read_text()))
            self.assertEqual(json.loads(completion.read_text())["exit_code"], 0)

    def test_role_runner_uses_direct_safe_opus_final_verifier(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            state = project / ".agents/trip-explorer"
            state.mkdir(parents=True)
            (state / "config.json").write_text(
                json.dumps({"review": {"final_reviewer": "opus-max"}}) + "\n"
            )
            runtime = project / ".local/trip-explorer/test/runtime"
            runtime.mkdir(parents=True)
            prompt = runtime / "prompt.txt"
            result = runtime / "result.txt"
            completion = runtime / "complete.json"
            prompt.write_text("Review the frozen candidate and return a verdict.\n")
            command_log = root / "claude-args.json"
            fake = root / "claude"
            fake.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "pathlib.Path(os.environ['CLAUDE_TEST_LOG']).write_text(json.dumps(sys.argv[1:]))\n"
                "print('APPROVED')\n"
            )
            fake.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = str(root) + os.pathsep + environment["PATH"]
            environment["CLAUDE_TEST_LOG"] = str(command_log)
            run = command(
                str(SCRIPTS / "cmux_role_runner.py"), "--role", "final_verifier",
                "--project", str(project), "--prompt-file", str(prompt),
                "--result-file", str(result), "--completion-file", str(completion),
                env=environment,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("APPROVED", run.stdout)
            args = json.loads(command_log.read_text())
            self.assertIn("--safe-mode", args)
            self.assertIn("--disable-slash-commands", args)
            self.assertEqual(args[args.index("--model") + 1], "opus")
            self.assertEqual(args[args.index("--effort") + 1], "max")
            self.assertIn("Edit", args[args.index("--disallowedTools") + 1:])
            self.assertIn("Do not use workflow mode", args[-1])
            self.assertEqual(result.read_text(), "APPROVED\n")
            receipt = json.loads(completion.read_text())
            self.assertEqual(receipt["provider"], "anthropic")
            self.assertEqual(receipt["model"], "opus")

    def test_role_runner_bypasses_cmux_codex_shim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = self.project(root)
            runtime = project / ".local/trip-explorer/test/runtime"
            runtime.mkdir(parents=True)
            prompt = runtime / "prompt.txt"
            prompt.write_text("Inspect only.\n")
            shim_dir = root / "cmux-cli-shims" / "session"
            real_dir = root / "real-bin"
            shim_dir.mkdir(parents=True)
            real_dir.mkdir()
            shim_marker = root / "shim-invoked"
            command_log = root / "codex-args.json"
            shim = shim_dir / "codex"
            shim.write_text(
                "#!/bin/sh\n"
                f"touch {shim_marker}\n"
                "exit 99\n"
            )
            shim.chmod(0o755)
            real = real_dir / "codex"
            real.write_text(
                "#!/usr/bin/env python3\n"
                "import json, os, pathlib, sys\n"
                "args = sys.argv[1:]\n"
                "pathlib.Path(os.environ['CODEX_TEST_LOG']).write_text(json.dumps(args))\n"
                "out = args[args.index('--output-last-message') + 1]\n"
                "pathlib.Path(out).write_text('direct role response\\n')\n"
                "print('direct ordinary console', flush=True)\n"
            )
            real.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = os.pathsep.join((str(shim_dir), str(real_dir), environment["PATH"]))
            environment["CODEX_TEST_LOG"] = str(command_log)
            run = command(
                str(SCRIPTS / "cmux_role_runner.py"), "--role", "explorer",
                "--project", str(project), "--prompt-file", str(prompt),
                "--result-file", str(runtime / "result.txt"),
                "--completion-file", str(runtime / "complete.json"),
                env=environment,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("direct ordinary console", run.stdout)
            self.assertFalse(shim_marker.exists())
            self.assertTrue(command_log.is_file())

    def test_install_rejects_non_root_and_escaping_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            child = project / "child"
            child.mkdir()
            wrong_root = command(str(SCRIPTS / "install.py"), "--project", str(child))
            self.assertNotEqual(wrong_root.returncode, 0)
            escape = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--guidance", "../outside", "--test-coverage", "minimal",
            )
            self.assertNotEqual(escape.returncode, 0)

    def test_custom_config_rejects_escaping_guidance(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = self.project(Path(temporary))
            install = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--guidance", "AGENTS.md", "--test-coverage", "minimal",
            )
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
            install = command(
                str(SCRIPTS / "install.py"), "--project", str(project),
                "--test-coverage", "minimal",
            )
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
