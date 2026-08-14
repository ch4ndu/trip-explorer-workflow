#!/usr/bin/env python3
"""Best-effort cmux projection for TRIP Explorer workflow events."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


MAX_MESSAGE = 900
MAX_SOURCE = 80
CONTEXT_PATTERN = re.compile(r"^[a-z0-9_]+$")
WORKSPACE_PATTERN = re.compile(
    r"\b(workspace:[0-9]+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,36})\b"
)


def compact(value: str, limit: int) -> str:
    normalized = " ".join(value.split())
    return normalized if len(normalized) <= limit else normalized[: limit - 1] + "…"


def result(active: bool, **values: object) -> int:
    print(json.dumps({"active": active, **values}, sort_keys=True))
    return 0


def cmux_command(
    binary: str, *arguments: str, workspace: str | None = None
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    if workspace:
        environment["CMUX_WORKSPACE_ID"] = workspace
    return subprocess.run(
        [binary, *arguments], check=False, capture_output=True, text=True,
        timeout=5, env=environment,
    )


def available(mode: str) -> tuple[str | None, str | None]:
    selected = os.environ.get("TRIP_CMUX", mode).lower()
    if selected == "off":
        return None, "disabled"
    binary = shutil.which("cmux")
    if binary is None:
        return None, "cmux-not-installed"
    try:
        ping = cmux_command(binary, "ping")
    except (OSError, subprocess.TimeoutExpired):
        return None, "cmux-unreachable"
    if ping.returncode != 0:
        return None, "cmux-unreachable"
    return binary, None


def workspace_arguments(workspace: str | None) -> list[str]:
    return ["--workspace", workspace] if workspace else []


def parse_workspace(output: str) -> str | None:
    match = WORKSPACE_PATTERN.search(output)
    return match.group(1) if match else None


def start(args: argparse.Namespace, binary: str) -> int:
    workspace = args.workspace or os.environ.get("CMUX_WORKSPACE_ID")
    created = False
    if not workspace:
        command = cmux_command(
            binary,
            "new-workspace",
            "--name",
            f"TRIP {args.context}",
            "--description",
            "Live engineering ledger; workflow state remains repository-owned",
            "--cwd",
            str(args.project.resolve()),
            "--focus",
            "false",
        )
        workspace = parse_workspace(command.stdout)
        if command.returncode != 0 or not workspace:
            return result(False, reason="workspace-create-failed")
        created = True
    target = workspace_arguments(workspace)
    commands = [
        ("set-status", "trip-phase", "starting", *target, "--icon", "hammer"),
        ("set-progress", "0.0", "--label", "Starting workflow", *target),
        ("log", "--level", "info", "--source", "manager", *target, "workflow started"),
    ]
    if args.ledger:
        commands.append(("markdown", "open", str(args.ledger.resolve()), "--focus", "false"))
    for command in commands:
        try:
            completed = cmux_command(binary, *command, workspace=workspace)
        except (OSError, subprocess.TimeoutExpired):
            return result(False, reason="cmux-command-failed", workspace=workspace)
        if completed.returncode != 0:
            return result(False, reason="cmux-command-failed", workspace=workspace)
    return result(True, created=created, workspace=workspace)


def emit(args: argparse.Namespace, binary: str) -> int:
    source = compact(args.source, MAX_SOURCE)
    message = compact(args.message, MAX_MESSAGE)
    target = workspace_arguments(args.workspace)
    commands: list[tuple[str, ...]] = [
        ("log", "--level", args.level, "--source", source, *target, f"{args.event}: {message}"),
    ]
    if args.phase:
        commands.append(("set-status", "trip-phase", compact(args.phase, 80), *target, "--icon", "hammer"))
    if args.progress is not None:
        commands.append(("set-progress", str(args.progress), "--label", compact(args.phase or args.event, 80), *target))
    for command in commands:
        try:
            completed = cmux_command(binary, *command)
        except (OSError, subprocess.TimeoutExpired):
            return result(False, reason="cmux-command-failed")
        if completed.returncode != 0:
            return result(False, reason="cmux-command-failed")
    return result(True, workspace=args.workspace)


def finish(args: argparse.Namespace, binary: str) -> int:
    target = workspace_arguments(args.workspace)
    for command in (
        ("set-status", "trip-phase", args.outcome, *target, "--icon", "checkmark"),
        ("set-progress", "1.0", "--label", args.outcome, *target),
        ("log", "--level", "info", "--source", "manager", *target, f"workflow {args.outcome}"),
    ):
        try:
            completed = cmux_command(binary, *command)
        except (OSError, subprocess.TimeoutExpired):
            return result(False, reason="cmux-command-failed")
        if completed.returncode != 0:
            return result(False, reason="cmux-command-failed")
    return result(True, workspace=args.workspace)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("auto", "on", "off"), default="auto")
    subparsers = parser.add_subparsers(dest="action", required=True)

    start_parser = subparsers.add_parser("start")
    start_parser.add_argument("--context", required=True)
    start_parser.add_argument("--project", required=True, type=Path)
    start_parser.add_argument("--ledger", type=Path)
    start_parser.add_argument("--workspace")

    emit_parser = subparsers.add_parser("emit")
    emit_parser.add_argument("--workspace")
    emit_parser.add_argument("--source", required=True)
    emit_parser.add_argument("--event", required=True)
    emit_parser.add_argument("--message", required=True)
    emit_parser.add_argument("--phase")
    emit_parser.add_argument("--progress", type=float)
    emit_parser.add_argument("--level", choices=("debug", "info", "warn", "error"), default="info")

    finish_parser = subparsers.add_parser("finish")
    finish_parser.add_argument("--workspace")
    finish_parser.add_argument("--outcome", choices=("complete", "incomplete", "failed"), required=True)

    args = parser.parse_args()
    if getattr(args, "context", None) and not CONTEXT_PATTERN.fullmatch(args.context):
        return result(False, reason="invalid-context")
    if getattr(args, "progress", None) is not None and not 0.0 <= args.progress <= 1.0:
        return result(False, reason="invalid-progress")
    binary, reason = available(args.mode)
    if binary is None:
        return result(False, reason=reason)
    if args.action == "start":
        return start(args, binary)
    if args.action == "emit":
        return emit(args, binary)
    return finish(args, binary)


if __name__ == "__main__":
    raise SystemExit(main())
