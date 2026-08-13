#!/usr/bin/env python3
"""Optional fail-open tmux observer for TRIP Explorer workflow events."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import secrets
import subprocess
from pathlib import Path


SAFE = re.compile(r"[^A-Za-z0-9 _./:@+,-]+")


def clean(value: str, limit: int = 240) -> str:
    return SAFE.sub("?", value.replace("\n", " "))[:limit]


def state_path(project: Path, context: str) -> Path:
    if not re.fullmatch(r"[a-z0-9_]+", context):
        raise ValueError("context must match lowercase [a-z0-9_]+")
    local = project / ".local"
    if local.exists() and local.is_symlink():
        raise ValueError(".local must not be a symlink")
    root = local / "trip-explorer"
    if root.exists() and root.is_symlink():
        raise ValueError(".local/trip-explorer must not be a symlink")
    context_root = root / context
    if context_root.exists() and context_root.is_symlink():
        raise ValueError("dashboard context directory must not be a symlink")
    resolved_root = root.resolve(strict=root.exists())
    if project != resolved_root and project not in resolved_root.parents:
        raise ValueError("dashboard state escapes project")
    path = context_root / "tmux.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], check=False, capture_output=True, text=True, timeout=3)


def emit(data: dict[str, object]) -> int:
    print(json.dumps(data, sort_keys=True))
    return 0


def available(mode: str) -> bool:
    return mode != "off" and shutil.which("tmux") is not None


def pane_text(pane: str, title: str, lines: list[str]) -> bool:
    command = "clear; printf '%s\\n' " + " ".join("'" + clean(value).replace("'", "") + "'" for value in [title, *lines])
    return run("send-keys", "-t", pane, command, "Enter").returncode == 0


def owned(data: dict[str, object], project: Path, context: str) -> bool:
    expected = f"trip-explorer-{hashlib.sha256(f'{project}:{context}'.encode()).hexdigest()[:10]}"
    session = data.get("session")
    owner = data.get("owner")
    panes = data.get("panes")
    if data.get("context") != context or session != expected or not isinstance(owner, str) or not isinstance(panes, list) or len(panes) != 3:
        return False
    marker = run("show-options", "-v", "-t", expected, "@trip_explorer_owner")
    if marker.returncode != 0 or marker.stdout.strip() != owner:
        return False
    live = set(run("list-panes", "-t", f"{expected}:workflow", "-F", "#{pane_id}").stdout.splitlines())
    return set(panes) == live


def start(args: argparse.Namespace) -> int:
    path = state_path(args.project, args.context)
    if not available(args.mode):
        return emit({"enabled": False, "reason": "off" if args.mode == "off" else "tmux-unavailable"})
    suffix = hashlib.sha256(f"{args.project}:{args.context}".encode()).hexdigest()[:10]
    session = f"trip-explorer-{suffix}"
    if run("has-session", "-t", session).returncode == 0:
        return emit({"enabled": False, "reason": "session-exists", "session": session})
    created = run("new-session", "-d", "-s", session, "-n", "workflow")
    if created.returncode != 0:
        return emit({"enabled": False, "reason": "tmux-start-failed"})
    try:
        owner = secrets.token_hex(16)
        if run("set-option", "-t", session, "@trip_explorer_owner", owner).returncode != 0:
            raise RuntimeError("tmux ownership marker failed")
        if run("split-window", "-h", "-t", f"{session}:workflow").returncode != 0:
            raise RuntimeError("tmux first split failed")
        if run("split-window", "-v", "-t", f"{session}:workflow.1").returncode != 0:
            raise RuntimeError("tmux second split failed")
        panes = run("list-panes", "-t", f"{session}:workflow", "-F", "#{pane_id}").stdout.splitlines()
        if len(panes) != 3:
            raise RuntimeError("tmux layout failed")
        data = {"context": args.context, "mode": args.mode, "owner": owner, "panes": panes, "session": session}
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        temporary.replace(path)
        initialized = (
            pane_text(panes[0], "TRIP Explorer", ["phase: initialized", f"context: {args.context}"])
            and pane_text(panes[1], "Roles", ["manager: active", "workers: pending"])
            and pane_text(panes[2], "Evidence", ["verification: pending", "review: pending"])
        )
        if not initialized or not owned(data, args.project, args.context):
            raise RuntimeError("tmux pane initialization failed")
    except Exception:
        killed = run("kill-session", "-t", session)
        if killed.returncode == 0 or run("has-session", "-t", session).returncode != 0:
            path.unlink(missing_ok=True)
        return emit({"enabled": False, "reason": "tmux-start-failed"})
    payload: dict[str, object] = {"enabled": True, "session": session, "state": str(path)}
    if args.mode == "attach":
        payload["attach_command"] = f"tmux attach-session -t {session}"
    return emit(payload)


def update(args: argparse.Namespace) -> int:
    path = state_path(args.project, args.context)
    if not path.is_file():
        return emit({"enabled": False, "reason": "dashboard-not-started"})
    data = json.loads(path.read_text())
    if shutil.which("tmux") is None or not owned(data, args.project, args.context):
        return emit({"enabled": False, "reason": "tmux-session-unavailable"})
    panes = data["panes"]
    overview = [f"phase: {args.phase}", f"elapsed: {args.elapsed}", f"last progress: {args.last_progress}"]
    roles = [f"role: {args.role}", f"generation: {args.generation}", f"rounds: {args.rounds}"]
    evidence = [f"verification: {args.verification}", f"freshness: {args.freshness}", f"verdict: {args.verdict}"]
    ok = all((pane_text(panes[0], "TRIP Explorer", overview), pane_text(panes[1], "Roles", roles), pane_text(panes[2], "Evidence", evidence)))
    return emit({"enabled": ok, "reason": "updated" if ok else "tmux-update-failed", "session": data["session"]})


def finish(args: argparse.Namespace) -> int:
    args.phase = "complete" if args.outcome == "complete" else "incomplete"
    args.elapsed = args.elapsed or "reported in workflow"
    args.last_progress = args.outcome
    args.role = "manager"
    args.generation = "-"
    args.rounds = args.rounds or "recorded in workflow"
    args.verification = args.verification or args.outcome
    args.freshness = args.freshness or "final"
    args.verdict = args.verdict or args.outcome
    return update(args)


def close(args: argparse.Namespace) -> int:
    path = state_path(args.project, args.context)
    if not path.is_file():
        return emit({"enabled": False, "reason": "dashboard-not-started"})
    data = json.loads(path.read_text())
    expected = f"trip-explorer-{hashlib.sha256(f'{args.project}:{args.context}'.encode()).hexdigest()[:10]}"
    if shutil.which("tmux") is not None and not owned(data, args.project, args.context):
        return emit({"enabled": False, "reason": "session-marker-mismatch"})
    if shutil.which("tmux") is not None:
        killed = run("kill-session", "-t", expected)
        if killed.returncode != 0 and run("has-session", "-t", expected).returncode == 0:
            return emit({"enabled": True, "reason": "tmux-close-failed", "session": expected})
    path.unlink(missing_ok=True)
    return emit({"enabled": False, "reason": "closed", "session": expected})


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    sub = result.add_subparsers(dest="command", required=True)
    for name in ("start", "update", "finish", "close"):
        command = sub.add_parser(name)
        command.add_argument("--project", type=Path, required=True)
        command.add_argument("--context", required=True)
        command.add_argument("--mode", choices=("auto", "off", "attach"), default="auto")
        command.add_argument("--phase", default="unknown")
        command.add_argument("--elapsed", default="unknown")
        command.add_argument("--last-progress", default="unknown")
        command.add_argument("--role", default="unknown")
        command.add_argument("--generation", default="unknown")
        command.add_argument("--rounds", default="unknown")
        command.add_argument("--verification", default="unknown")
        command.add_argument("--freshness", default="unknown")
        command.add_argument("--verdict", default="pending")
        command.add_argument("--outcome", choices=("complete", "incomplete"), default="complete")
    return result


def main() -> int:
    args = parser().parse_args()
    args.project = args.project.resolve(strict=True)
    try:
        return {"start": start, "update": update, "finish": finish, "close": close}[args.command](args)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, json.JSONDecodeError, subprocess.TimeoutExpired) as error:
        return emit({"enabled": False, "reason": clean(str(error))})


if __name__ == "__main__":
    raise SystemExit(main())
