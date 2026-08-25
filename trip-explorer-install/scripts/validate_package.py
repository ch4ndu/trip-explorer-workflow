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
    "scripts/cmux_observer.py", "scripts/cmux_role_runner.py", "scripts/install.py", "scripts/validate_installed.py",
    "assets/templates/trip-explorer-workflow/SKILL.md",
    "assets/templates/trip-explorer-workflow/agents/openai.yaml",
)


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
        for relative, expected in (("SKILL.md", "trip-explorer-install"), ("assets/templates/trip-explorer-workflow/SKILL.md", "trip-explorer-workflow")):
            name, description = frontmatter(root / relative)
            if name != expected or not description:
                problems.append(f"invalid frontmatter: {relative}")
        version = (root / "VERSION").read_text().strip()
        parent_version = root.parent / "VERSION"
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            problems.append("invalid VERSION")
        if not parent_version.is_file() or parent_version.read_text().strip() != version:
            problems.append("root and installer VERSION differ")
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
            "`--json`",
            "Never launch a workflow role through `TRIP-*`",
            "Never send prompt, correction, stop, or follow-up prose directly",
            "never call `cmux markdown` or `cmux diff`",
            "manager alone declares completion",
            "`gpt-5.6-terra` / `xhigh`",
            "review.final_reviewer",
            "`opus-max`",
            "ownership/dependency map",
            "one build owner",
            "New automated tests default to zero",
            "Installed test coverage policy",
            "Honor `testing.coverage` for every task",
            "`moderate`: add focused causal tests",
            "`extensive`: plan comprehensive automated coverage",
            "selected test coverage profile",
            "second new test",
            "one initial review",
            "one retained focused recheck",
            "scoped hashes",
            "post-review final matrix",
            "Essential code readability contract",
            "Comments and KDoc are brief",
            "Judge comments by meaning rather than count",
            "every implementation and accepted-finding repair prompt",
            "every changed comment and KDoc",
        )
        for value in required_terms:
            if value not in template:
                problems.append(f"generic workflow missing contract: {value}")
        installer = (root / "scripts/install.py").read_text()
        for value in ("--test-coverage", '"minimal", "moderate", "extensive"', '"testing": {"coverage"'):
            if value not in installer:
                problems.append(f"installer missing test coverage contract: {value}")
        forbidden_contracts = (
            "one retained bounded implementer",
            "One retained bounded writer",
            "remains sequential bounded Terra waves",
            "launch one retained Terra writer",
        )
        for value in forbidden_contracts:
            if value in template:
                problems.append(f"generic workflow retains obsolete contract: {value}")
    report = {"problems": problems, "valid": not problems, "version": (root / "VERSION").read_text().strip() if (root / "VERSION").is_file() else None}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
