#!/usr/bin/env python3
"""Deterministically validate the distributable package."""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path


REQUIRED = (
    "SKILL.md", "VERSION", "agents/openai.yaml", "references/adaptation-contract.md", "tests/test_package.py",
    "scripts/cmux_observer.py", "scripts/cmux_role_runner.py", "scripts/install.py", "scripts/role_config.py", "scripts/validate_installed.py",
    "scripts/claude_console.py", "runtime-files.json", "scripts/export_bundle.py",
    "scripts/workflow_doctor.py", "scripts/upgrade_preview.py", "scripts/run_report.py", "scripts/check_evidence.py",
    "assets/templates/trip-explorer-init/SKILL.md", "assets/templates/trip-explorer-init/agents/openai.yaml",
    "assets/templates/trip-explorer-upgrade/SKILL.md", "assets/templates/trip-explorer-upgrade/agents/openai.yaml",
    "assets/templates/trip-explorer-workflow/SKILL.md",
    "assets/templates/trip-explorer-workflow/agents/openai.yaml",
    "assets/templates/trip-explorer-workflow/references/explorer-activation.md",
    "assets/templates/trip-explorer-workflow/references/evidence-format.md",
    "assets/templates/trip-explorer-workflow/references/maintenance.md",
    "assets/templates/trip-explorer-workflow/references/guidance-quality.md",
    "assets/templates/trip-explorer-workflow/references/engineering-baseline.md",
    "assets/templates/trip-explorer-workflow/references/behavior-testing.md",
    "assets/templates/trip-explorer-workflow/references/cmux-recovery.md",
    "assets/templates/trip-explorer-workflow/references/reports.md",
    "assets/templates/trip-explorer-workflow/assets/report.html",
)
REQUIRED_RUNTIME = {"cmux_observer.py", "cmux_role_runner.py", "claude_console.py", "role_config.py",
                    "validate_installed.py", "workflow_doctor.py", "upgrade_preview.py", "run_report.py", "check_evidence.py"}


def frontmatter(path: Path) -> tuple[str, str]:
    match = re.match(r"\A---\n(.*?)\n---\n", path.read_text(), re.DOTALL)
    if not match:
        raise ValueError(f"missing frontmatter: {path}")
    fields = {}
    for line in match.group(1).splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = value.strip()
    return fields.get("name", ""), fields.get("description", "")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    problems: list[str] = []
    for name in REQUIRED:
        if not (root / name).is_file():
            problems.append(f"missing {name}")
    if not problems:
        for relative, expected in (
            ("SKILL.md", "trip-explorer-install"),
            ("assets/templates/trip-explorer-init/SKILL.md", "trip-explorer-init"),
            ("assets/templates/trip-explorer-upgrade/SKILL.md", "trip-explorer-upgrade"),
            ("assets/templates/trip-explorer-workflow/SKILL.md", "trip-explorer-workflow"),
        ):
            name, description = frontmatter(root / relative)
            if name != expected or not description:
                problems.append(f"invalid frontmatter: {relative}")
        version = (root / "VERSION").read_text().strip()
        parent_version = root.parent / "VERSION"
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            problems.append("invalid VERSION")
        if not parent_version.is_file() or parent_version.read_text().strip() != version:
            problems.append("root and installer VERSION differ")
        try:
            runtime = json.loads((root / "runtime-files.json").read_text())
            if not isinstance(runtime, list) or not runtime or any(
                not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*\.py", name)
                for name in runtime
            ) or len(runtime) != len(set(runtime)):
                raise ValueError("expected unique Python basenames")
            if not REQUIRED_RUNTIME.issubset(runtime):
                problems.append("runtime manifest omits required helpers")
            for name in runtime:
                if not (root / "scripts" / name).is_file() or (root / "scripts" / name).is_symlink():
                    problems.append(f"missing or symlinked runtime helper: {name}")
        except (ValueError, TypeError) as error:
            problems.append(f"invalid runtime-files.json: {error}")
        workflow_yaml = (root / "assets/templates/trip-explorer-workflow/agents/openai.yaml").read_text()
        policy_lines = [line.strip() for line in workflow_yaml.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        policy_ok = "policy:" in policy_lines and "allow_implicit_invocation: false" in policy_lines
        if not policy_ok:
            problems.append("workflow metadata must disable implicit invocation")
        for source in sorted((root / "scripts").glob("*.py")) + sorted((root / "tests").glob("*.py")):
            try:
                ast.parse(source.read_text(), filename=str(source))
            except SyntaxError as error:
                problems.append(f"invalid Python syntax: {source.name}: {error}")
        template = (root / "assets/templates/trip-explorer-workflow/SKILL.md").read_text()
        explorer_activation = (root / "assets/templates/trip-explorer-workflow/references/explorer-activation.md").read_text()
        normalized_explorer_activation = " ".join(explorer_activation.split())
        forbidden = ("JellyScope", "Jellyfin", "shared-ui", "desktop-app", "./gradlew", "scripts/verify.sh")
        for value in forbidden:
            if value in template:
                problems.append(f"generic template contains project-specific text: {value}")
        if len(template.splitlines()) >= 500:
            problems.append("generic workflow must remain below 500 lines")
        required_terms = (
            "program-sized",
            "final_repair_round",
            "code_round==5",
            "Start one overall monotonic timer",
            "three slowest units",
            "exclusive top-level phase",
            "acceptance matrix",
            "verification receipt",
            "No phase has a time budget",
            "cmux_observer.py",
            "cmux_role_runner.py",
            "selected provider's ordinary console",
            "`--output-format stream-json --verbose`",
            "`claude_console.py`",
            "Never launch a workflow role through `TRIP-*`",
            "Never send prompt, correction, stop, or follow-up prose directly",
            "never call `cmux markdown` or `cmux diff`",
            "manager alone declares completion",
            "roles.<role>.profile",
            "Required session",
            "never resumes another role",
            "ownership/dependency map",
            "one build owner",
            "New automated tests default to zero",
            "Installed test coverage policy",
            "Honor `testing.coverage` for every task",
            "`moderate`: require focused causal coverage",
            "`extensive`: plan comprehensive automated coverage",
            "selected test coverage profile",
            "second new test",
            "one initial review",
            "one retained focused recheck",
            "scoped hashes",
            "post-review final matrix",
            "Essential code readability contract",
            "Prefer fewer comments",
            "ordinary control flow, assignments, delegation",
            "Do not add KDoc merely because a declaration is public",
            "Retained comments and KDoc are brief",
            "Judge comments by meaning rather than count",
            "every implementation and accepted-finding repair prompt",
            "every added or changed comment and KDoc",
            "Explorer is conditional, never a routine relay",
            "references/explorer-activation.md",
            "Explorer not invoked",
            "Final Explorer not invoked",
        )
        for value in required_terms:
            if value not in template:
                problems.append(f"generic workflow missing contract: {value}")
        for value in (
            "Bounded scope census",
            "Production edits span two or more build modules",
            "expected non-mechanical production edit set exceeds eight files",
            "same verification gate still fails after two consecutive repair attempts",
            "One rescue is the default maximum",
            "Target at most about 800 words",
            "manager reads avoided",
        ):
            if value not in normalized_explorer_activation:
                problems.append(f"Explorer activation reference missing contract: {value}")
        installer = (root / "scripts/install.py").read_text()
        for value in ("--config-file", "--adapters-file", "--preflight-file", "validate_role_configuration"):
            if value not in installer:
                problems.append(f"installer missing provider-neutral contract: {value}")
        init_skill = (root / "assets/templates/trip-explorer-init/SKILL.md").read_text()
        for value in ("Never replace it", "Before installation writes", "Any failure blocks installation", "The manager is never selectable"):
            if value not in init_skill:
                problems.append(f"init skill missing contract: {value}")
        upgrade_skill = (root / "assets/templates/trip-explorer-upgrade/SKILL.md").read_text()
        for value in ("Upgrade never edits it", "three-way proposal", "Never change selected providers"):
            if value not in upgrade_skill:
                problems.append(f"upgrade skill missing contract: {value}")
        forbidden_contracts = (
            "one retained bounded implementer",
            "One retained bounded writer",
            "remains sequential bounded Terra waves",
            "launch one retained Terra writer",
            "Ask Explorer for an implementation capsule",
            "Request a no-verdict Explorer traceability packet",
        )
        for value in forbidden_contracts:
            if value in template:
                problems.append(f"generic workflow retains obsolete contract: {value}")
    report = {"problems": problems, "valid": not problems, "version": (root / "VERSION").read_text().strip() if (root / "VERSION").is_file() else None}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
