# Adaptation contract

The generic package owns workflow roles, approval boundaries, review accounting,
snapshot safety, verification pacing, final-repair semantics, reconciled task
timing, and optional cmux projection.
A project installation owns repository-specific guidance,
documentation ownership, build/test commands, platform gates, and final report
language.

## Required invariants

- Keep planning read-only until exact-plan approval and separate implementation
  authorization.
- Keep one retained bounded writer and manager-owned completion.
- Preserve five ordinary review rounds and one separate final-verifier repair
  allowance, including when the ordinary counter is five.
- Run focused invalidated checks during development and one applicable final
  matrix for an unchanged candidate.
- Reconcile total wall time against exclusive phases and report unattributed
  time, waits, overlap, retries, and discarded work. Timing measures work; it
  never imposes a phase time budget.
- Keep cmux optional and observational. Missing or failed cmux must never block
  the workflow, and cmux must never hold authoritative state. When active, use
  one unfocused plain terminal pane per workflow role to show ordinary Codex
  console output. Never replace it with summaries, inject Git status/diff
  commands, add pane-locking machinery, or open Markdown, diff, browser, or
  simulator previews.
- Launch each role directly through the installed cmux role runner. Never route
  it through another `TRIP-*` or `codex-*` orchestration wrapper, and require
  every role prompt to prohibit nested delegation or agent launches.
- Reuse an idle role pane only through the observer's launch action. Never send
  prompt or control prose directly to a pane because its shell will execute the
  text after the prior Codex process exits.
- Keep active user updates within 60 seconds and require causal controls for
  focused behavior tests.
- Do not infer commit, push, merge, tag, version, publish, release, device, or
  destructive authorization from implementation authorization.

## Project configuration

`.agents/trip-explorer/config.json` contains:

- `project_name`
- `guidance`: project-relative files to read when relevant
- `verification.focused`: development and repair commands
- `verification.broad`: broad/project-wide final commands
- `verification.cleanup`: cleanup commands after verification
- `documentation.no_change_text`
- `observability.cmux`: `auto`, `on`, or `off`; `TRIP_CMUX` may override it

Commands are declarative evidence for the manager, not an automatic pipeline.
Select only checks applicable to the candidate and record freshness and
invalidation.

`auto` uses cmux when its CLI and socket are reachable. `on` requests the same
best-effort integration explicitly. Both fall back to direct collaboration on
any cmux failure; `off` skips probing. The installed `cmux_observer.py` attaches
to hook-disabled current workspaces and opens passive role terminals backed by
`cmux_role_runner.py`. The runner invokes ordinary non-JSON `codex exec`, writes
only the final response and completion receipt for manager orchestration, and
does not auto-approve commands.
