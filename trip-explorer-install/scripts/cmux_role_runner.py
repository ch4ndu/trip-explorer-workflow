#!/usr/bin/env python3
"""Run one pinned TRIP role with Codex's ordinary console output."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


ROLE_PINS = {
    "explorer": ("gpt-5.6-sol", "high", "read-only"),
    "plan_reviewer": ("gpt-5.6-sol", "xhigh", "read-only"),
    "implementer": ("gpt-5.6-luna", "max", "workspace-write"),
    "code_reviewer": ("gpt-5.6-sol", "xhigh", "read-only"),
    "final_verifier": ("gpt-5.6-sol", "xhigh", "read-only"),
}

DIRECT_ROLE_PREAMBLE = """You are already the TRIP Explorer workflow's {role} role.
Perform this role directly. Do not invoke any TRIP-* or codex-* orchestration
skill or script, launch another Codex/agent process, or delegate the role.
"""


def resolve_codex() -> str:
    """Resolve the real Codex CLI without selecting a cmux shim or wrapper."""
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        candidate = Path(directory) / "codex"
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
    raise RuntimeError("real codex executable not found outside cmux shims/wrappers")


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
    parser.add_argument("--role", choices=tuple(ROLE_PINS), required=True)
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

    codex = resolve_codex()
    model, effort, sandbox = ROLE_PINS[args.role]
    role_prompt = DIRECT_ROLE_PREAMBLE.format(role=args.role).rstrip()
    role_prompt += "\n\n" + prompt_file.read_text(encoding="utf-8")
    command = [
        codex,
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
    print(f"TRIP role: {args.role} | {model} / {effort} | {sandbox}", flush=True)
    print("The stream below is Codex's ordinary verbose console output.", flush=True)
    environment = os.environ.copy()
    environment.pop("NO_COLOR", None)
    environment["CMUX_CODEX_HOOKS_DISABLED"] = "1"
    completed = subprocess.run(command, cwd=project, env=environment, check=False)
    write_json(
        completion_file,
        {
            "ended_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "exit_code": completed.returncode,
            "model": model,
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
