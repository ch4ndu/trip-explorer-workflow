#!/usr/bin/env python3
"""Install the generic workflow or stage a non-destructive upgrade."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

sys.dont_write_bytecode = True
from role_config import validate_role_configuration
from validate_package import REQUIRED_RUNTIME
from validate_installed import guidance_path


VERSION_PATTERN = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
TEST_COVERAGE_LEVELS = ("minimal", "moderate", "extensive")


def hash_tree(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise RuntimeError(f"symlinks are not supported: {path}")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def repository(path: Path) -> Path:
    resolved = path.resolve(strict=True)
    if not resolved.is_dir() or resolved == Path(resolved.anchor):
        raise RuntimeError("project must be a non-root directory")
    command = ["git", "-C", str(resolved), "rev-parse", "--show-toplevel"]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("project must be inside a Git repository")
    root = Path(result.stdout.strip()).resolve(strict=True)
    if root != resolved:
        raise RuntimeError(f"--project must be the repository root: {root}")
    return root


def version_tuple(value: str) -> tuple[int, int, int, str]:
    if not VERSION_PATTERN.fullmatch(value):
        raise RuntimeError(f"invalid package version: {value}")
    major, minor, patch = (int(part) for part in value.split("."))
    return major, minor, patch, ""


def safe_destination(project: Path, relative: str) -> Path:
    candidate = project
    for part in Path(relative).parts:
        candidate = candidate / part
        if candidate.exists() and candidate.is_symlink():
            raise RuntimeError(f"destination ancestry contains symlink: {candidate}")
    resolved_parent = candidate.parent.resolve(strict=candidate.parent.exists())
    if project != resolved_parent and project not in resolved_parent.parents:
        raise RuntimeError(f"destination escapes project: {candidate}")
    return candidate


def ensure_local_ignore(project: Path) -> None:
    safe_destination(project, ".local/trip-explorer")
    probe = ".local/trip-explorer/.ignore-probe"
    check = subprocess.run(["git", "-C", str(project), "check-ignore", "-q", probe], check=False)
    if check.returncode == 0:
        return
    location = subprocess.run(
        ["git", "-C", str(project), "rev-parse", "--git-path", "info/exclude"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    exclude = Path(location)
    if not exclude.is_absolute():
        exclude = project / exclude
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text() if exclude.exists() else ""
    rule = "/.local/trip-explorer/"
    if rule not in existing.splitlines():
        with exclude.open("a") as stream:
            if existing and not existing.endswith("\n"):
                stream.write("\n")
            stream.write(rule + "\n")
    verified = subprocess.run(["git", "-C", str(project), "check-ignore", "-q", probe], check=False)
    if verified.returncode != 0:
        raise RuntimeError("failed to establish ignore rule for .local/trip-explorer/")


def relative_paths(project: Path, values: list[str]) -> list[str]:
    checked: list[str] = []
    for value in values:
        candidate = Path(value)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise RuntimeError(f"guidance must be project-relative: {value}")
        guidance_path(project, value)
        checked.append(candidate.as_posix())
    return checked


def copy_package(template: Path, destination: Path, scripts: Path) -> None:
    for skill in ("trip-explorer-init", "trip-explorer-upgrade", "trip-explorer-workflow"):
        shutil.copytree(template / skill, destination / "skills" / skill)
    bin_dir = destination / "bin"
    bin_dir.mkdir(parents=True)
    names = json.loads((scripts.parent / "runtime-files.json").read_text())
    if not isinstance(names, list) or not names or any(
        not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]*\.py", name)
        for name in names
    ) or len(names) != len(set(names)):
        raise RuntimeError("invalid runtime-files.json")
    if not REQUIRED_RUNTIME.issubset(names):
        raise RuntimeError("runtime-files.json omits required helpers")
    for name in names:
        if (scripts / name).is_symlink() or not (scripts / name).is_file():
            raise RuntimeError(f"missing or symlinked runtime helper: {name}")
        shutil.copy2(scripts / name, bin_dir / name)


def stage_upgrade(package: Path, project: Path, version: str, requested_coverage: Optional[str]) -> Path:
    target = safe_destination(project, f".local/trip-explorer/upgrade/{version}")
    if target.exists():
        raise RuntimeError(f"upgrade staging already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{version}-", dir=target.parent) as temporary:
        staged = Path(temporary)
        copy_package(package / "assets" / "templates", staged / "new-base", package / "scripts")
        current = json.loads((project / ".agents" / "trip-explorer" / "manifest.json").read_text())
        config = json.loads((project / ".agents" / "trip-explorer" / "config.json").read_text())
        testing = config.get("testing")
        configured_coverage = testing.get("coverage") if isinstance(testing, dict) else None
        selected_coverage = requested_coverage or configured_coverage
        reports = config.get("reports")
        report_format = reports.get("format") if isinstance(reports, dict) else None
        handoff = {
            "action": "compare installed base, current customization, and new-base; apply only after explicit approval",
            "current_manifest": str(project / ".agents" / "trip-explorer" / "manifest.json"),
            "current_version": current["version"],
            "new_base": hash_tree(staged / "new-base"),
            "project_config": str(project / ".agents" / "trip-explorer" / "config.json"),
            "test_coverage": selected_coverage,
            "report_format": report_format,
            "report_format_decision": "offer md or html; preserve the current choice unless the user changes it",
            "target_version": version,
        }
        if selected_coverage not in TEST_COVERAGE_LEVELS:
            handoff["required_configuration_decision"] = (
                "choose testing.coverage: minimal, moderate, or extensive before applying the upgrade"
            )
        if report_format not in ("md", "html"):
            handoff["report_format_decision"] = "choose reports.format: md or html before applying the upgrade"
        (staged / "handoff.json").write_text(json.dumps(handoff, indent=2, sort_keys=True) + "\n")
        staged.rename(target)
    return target


def load_json_file(path: Optional[Path], label: str) -> dict[str, object]:
    if path is None:
        raise RuntimeError(f"fresh install requires --{label}-file from the completed agent-native preflight")
    value = json.loads(path.resolve(strict=True).read_text())
    if not isinstance(value, dict):
        raise RuntimeError(f"{label} file must contain a JSON object")
    return value


def fresh_install(package: Path, project: Path, args: argparse.Namespace, version: str) -> Path:
    skills_target = safe_destination(project, ".agents/skills/trip-explorer-workflow")
    init_target = safe_destination(project, ".agents/skills/trip-explorer-init")
    upgrade_target = safe_destination(project, ".agents/skills/trip-explorer-upgrade")
    state_target = safe_destination(project, ".agents/trip-explorer")
    if skills_target.exists() or init_target.exists() or upgrade_target.exists() or state_target.exists():
        raise RuntimeError("installation target appeared; refusing to overwrite")
    config = load_json_file(args.config_file, "config")
    adapters = load_json_file(args.adapters_file, "adapters")
    preflight = load_json_file(args.preflight_file, "preflight")
    config["guidance"] = relative_paths(project, list(config.get("guidance", [])))
    role_problems = validate_role_configuration(config, adapters, preflight)
    if role_problems:
        raise RuntimeError("invalid role preflight: " + "; ".join(role_problems))
    reports = config.get("reports")
    if not isinstance(reports, dict) or reports.get("format") not in ("md", "html"):
        raise RuntimeError("select reports.format: md or html before installation")
    ensure_local_ignore(project)
    project.joinpath(".agents", "skills").mkdir(parents=True, exist_ok=True)
    created_state = False
    with tempfile.TemporaryDirectory(prefix="trip-explorer-install-", dir=project / ".agents") as temp:
        staged = Path(temp)
        copy_package(package / "assets" / "templates", staged, package / "scripts")
        (staged / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")
        (staged / "adapters.json").write_text(json.dumps(adapters, indent=2, sort_keys=True) + "\n")
        (staged / "preflight.json").write_text(json.dumps(preflight, indent=2, sort_keys=True) + "\n")
        base = staged / "base" / version
        shutil.copytree(staged / "skills", base / "skills")
        shutil.copytree(staged / "bin", base / "bin")
        manifest = {
            "base": hash_tree(base),
            "bin": hash_tree(staged / "bin"),
            "adapters_sha256": hashlib.sha256((staged / "adapters.json").read_bytes()).hexdigest(),
            "config_sha256": hashlib.sha256((staged / "config.json").read_bytes()).hexdigest(),
            "installed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "preflight_sha256": hashlib.sha256((staged / "preflight.json").read_bytes()).hexdigest(),
            "skills_root": ".agents/skills",
            "version": version,
        }
        (staged / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        moved_skills: list[Path] = []
        try:
            state_target.mkdir()
            created_state = True
            for name in ("base", "bin", "adapters.json", "config.json", "manifest.json", "preflight.json"):
                shutil.move(str(staged / name), state_target / name)
            for name, target in (
                ("trip-explorer-workflow", skills_target),
                ("trip-explorer-init", init_target),
                ("trip-explorer-upgrade", upgrade_target),
            ):
                shutil.move(str(staged / "skills" / name), target)
                moved_skills.append(target)
        except Exception:
            for target in moved_skills:
                shutil.rmtree(target, ignore_errors=True)
            if created_state:
                shutil.rmtree(state_target, ignore_errors=True)
            raise
    return state_target / "manifest.json"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--config-file", type=Path)
    parser.add_argument("--adapters-file", type=Path)
    parser.add_argument("--preflight-file", type=Path)
    args = parser.parse_args()
    package = Path(__file__).resolve().parent.parent
    version = package.joinpath("VERSION").read_text().strip()
    version_tuple(version)
    project = repository(args.project)
    state = project / ".agents" / "trip-explorer" / "manifest.json"
    try:
        from validate_installed import safe_path
        manifest = json.loads(state.read_text()) if state.exists() else {}
        if not isinstance(manifest, dict):
            raise RuntimeError("installed manifest must be an object")
        skills = safe_path(project, manifest.get("skills_root", ".agents/skills"))
        installed_skills = [(skills / name).exists() for name in
                            ("trip-explorer-init", "trip-explorer-upgrade", "trip-explorer-workflow")]
        if state.exists() != all(installed_skills) or any(installed_skills) != all(installed_skills):
            raise RuntimeError("partial installation detected; reconcile all three skills and manifest before retrying")
        if state.exists():
            ensure_local_ignore(project)
            current = str(manifest.get("version", ""))
            current_key = version_tuple(current)
            target_key = version_tuple(version)
            if target_key == current_key:
                from validate_installed import REQUIRED, inspect_installation
                report, _ = inspect_installation(project)
                if not all(report.get(key) for key in REQUIRED) or any(
                    item.get("severity") == "error" for item in report.get("checks", [])
                ):
                    raise RuntimeError("same-version installation needs repair; run workflow_doctor.py --project " + str(project))
                print(json.dumps({"result": "already-current", "version": version}, sort_keys=True))
                return 0
            if target_key < current_key:
                raise RuntimeError(f"refusing package downgrade from {current} to {version}")
            staging = stage_upgrade(package, project, version, None)
            print(json.dumps({"result": "upgrade-staged", "staging": str(staging), "version": version}, sort_keys=True))
        else:
            manifest = fresh_install(package, project, args, version)
            print(json.dumps({"manifest": str(manifest), "result": "installed", "version": version}, sort_keys=True))
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
