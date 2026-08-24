#!/usr/bin/env python3
"""Run one pinned TRIP role with its provider's ordinary console output."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


CODEX_ROLE_PINS = {
    "explorer": ("gpt-5.6-sol", "high", "read-only"),
    "plan_reviewer": ("gpt-5.6-sol", "xhigh", "read-only"),
    "implementer": ("gpt-5.6-terra", "xhigh", "workspace-write"),
    "code_reviewer": ("gpt-5.6-sol", "xhigh", "read-only"),
    "final_verifier": ("gpt-5.6-sol", "xhigh", "read-only"),
}

FINAL_REVIEWERS = ("sol-xhigh", "opus-max")

DIRECT_ROLE_PREAMBLE = """You are already the TRIP Explorer workflow's {role} role.
Perform this role directly. Do not invoke any TRIP-* or codex-* orchestration
skill or script, launch another Codex/agent process, or delegate the role.
"""

DIRECT_OPUS_PREAMBLE = """You are already the TRIP Explorer workflow's final verifier.
Work alone and perform a fresh source-backed review of the frozen candidate.
Do not use workflow mode, skills, agents, subagents, delegation, or reviewer
orchestration. Remain read-only: do not edit files, run builds or tests, or
mutate Git or configuration. Read-only shell inspection is allowed.
"""


def resolve_executable(name: str) -> str:
    """Resolve a real CLI without selecting a cmux shim or wrapper."""
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        candidate = Path(directory) / name
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        resolved = candidate.resolve()
        candidate_text = candidate.as_posix()
        resolved_text = resolved.as_posix()
        if "/cmux-cli-shims/" in candidate_text:
            continue
        if resolved.name == "cmux-codex-wrapper" or "/cmux.app/" in resolved_text.lower():
            continue
        return str(candidate)
    raise RuntimeError(f"real {name} executable not found outside cmux shims/wrappers")


def final_reviewer(project: Path) -> str:
    config_path = project / ".agents" / "trip-explorer" / "config.json"
    if not config_path.is_file():
        return "sol-xhigh"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    review = config.get("review", {})
    selected = review.get("final_reviewer", "sol-xhigh") if isinstance(review, dict) else None
    if selected not in FINAL_REVIEWERS:
        raise RuntimeError(f"invalid final reviewer selection: {selected}")
    return str(selected)


def runtime_path(path: Path, root: Path, *, must_exist: bool) -> Path:
    candidate = path.resolve(strict=must_exist)
    if candidate == root or root not in candidate.parents:
        raise RuntimeError(f"runtime path escapes {root}: {candidate}")
    return candidate


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        temporary = Path(stream.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", choices=tuple(CODEX_ROLE_PINS), required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--prompt-file", type=Path, required=True)
    parser.add_argument("--result-file", type=Path, required=True)
    parser.add_argument("--completion-file", type=Path, required=True)
    args = parser.parse_args()

    project = args.project.resolve(strict=True)
    git_root = subprocess.run(
        ["git", "-C", str(project), "rev-parse", "--show-toplevel"],
        check=False,
        capture_output=True,
        text=True,
    )
    if git_root.returncode != 0 or Path(git_root.stdout.strip()).resolve() != project:
        raise RuntimeError("--project must be the Git repository root")
    runtime_root = (project / ".local" / "trip-explorer").resolve()
    prompt_file = runtime_path(args.prompt_file, runtime_root, must_exist=True)
    result_file = runtime_path(args.result_file, runtime_root, must_exist=False)
    completion_file = runtime_path(args.completion_file, runtime_root, must_exist=False)
    result_file.parent.mkdir(parents=True, exist_ok=True)

    selected_reviewer = final_reviewer(project) if args.role == "final_verifier" else "sol-xhigh"
    provider = "anthropic" if selected_reviewer == "opus-max" else "openai"
    if provider == "anthropic":
        model, effort, sandbox = "opus", "max", "read-only"
        role_prompt = DIRECT_OPUS_PREAMBLE.rstrip() + "\n\n" + prompt_file.read_text(encoding="utf-8")
        command = [
            resolve_executable("claude"),
            "--safe-mode",
            "--disable-slash-commands",
            "--model",
            model,
            "--effort",
            effort,
            "--permission-mode",
            "dontAsk",
            "--allowedTools",
            "Read",
            "Grep",
            "Glob",
            "Bash",
            "--disallowedTools",
            "Edit",
            "Write",
            "NotebookEdit",
            "--output-format",
            "text",
            "--no-session-persistence",
            "-p",
            role_prompt,
        ]
    else:
        model, effort, sandbox = CODEX_ROLE_PINS[args.role]
        role_prompt = DIRECT_ROLE_PREAMBLE.format(role=args.role).rstrip()
        role_prompt += "\n\n" + prompt_file.read_text(encoding="utf-8")
        command = [
            resolve_executable("codex"),
            "exec",
            "--skip-git-repo-check",
            "--sandbox",
            sandbox,
            "--color",
            "always",
            "--model",
            model,
            "-c",
            f'model_reasoning_effort="{effort}"',
            "--output-last-message",
            str(result_file),
            "--cd",
            str(project),
            role_prompt,
        ]

    started = dt.datetime.now(dt.timezone.utc).isoformat()
    print(f"TRIP role: {args.role} | {provider} | {model} / {effort} | {sandbox}", flush=True)
    print(f"The stream below is {provider}'s ordinary console output.", flush=True)
    environment = os.environ.copy()
    environment.pop("NO_COLOR", None)
    environment["CMUX_CODEX_HOOKS_DISABLED"] = "1"
    if provider == "anthropic":
        completed = subprocess.run(command, cwd=project, env=environment, check=False, capture_output=True, text=True)
        result_file.write_text(completed.stdout, encoding="utf-8")
        if completed.stdout:
            print(completed.stdout, end="" if completed.stdout.endswith("\n") else "\n", flush=True)
        if completed.stderr:
            print(completed.stderr, file=sys.stderr, end="" if completed.stderr.endswith("\n") else "\n", flush=True)
    else:
        completed = subprocess.run(command, cwd=project, env=environment, check=False)
    write_json(
        completion_file,
        {
            "ended_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "exit_code": completed.returncode,
            "model": model,
            "provider": provider,
            "reasoning_effort": effort,
            "result_file": str(result_file),
            "role": args.role,
            "sandbox": sandbox,
            "started_at": started,
        },
    )
    print(f"TRIP role finished with exit code {completed.returncode}.", flush=True)
    return completed.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)
