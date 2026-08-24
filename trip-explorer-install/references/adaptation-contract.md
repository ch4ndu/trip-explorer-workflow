# Adaptation contract

The generic package owns workflow roles, approval boundaries, proportional
ownership/dependency mapping, review accounting, scoped snapshot safety,
verification pacing, final-repair semantics, reconciled task timing, and
optional cmux projection.
A project installation owns repository-specific guidance,
documentation ownership, build/test commands, platform gates, and final report
language.

## Required invariants

- Keep planning read-only until exact-plan approval and separate implementation
  authorization.
- Use one retained writer by default. Use several only for disjoint exact
  ownership after shared seams are frozen, with one manager integration owner.
- Name one serialized build owner per checkout; other writers do not run
  competing write-producing build, test, formatter, generator, or cleanup work.
- Default to zero new automated tests and give the shortest exact manual
  validation path. Add at most one cheap causal test only for a clearly
  justified deterministic risk that existing coverage, source tracing,
  compilation, and manual validation do not adequately protect. Pause for
  maintainer approval before a second case for one bounded outcome, more than
  three cases across a program-sized task, roughly 100 test/support lines for
  one outcome, a test-only production seam, new fake/helper framework,
  permanent harness, exhaustive permutations, or materially disproportionate
  test growth. Do not run a device, emulator, simulator, or live runtime path
  unless the current request explicitly authorizes it.
- Run one initial code review, one consolidated repair, and one retained
  recheck automatically. Any third call requires explicit maintainer authority
  and remains inside the five-call absolute cap.
- Track drift in owned/shared/protected paths and freeze the aggregate candidate
  once; unrelated outside-scope drift does not invalidate every lane.
- Run focused invalidated checks during development and one post-review final
  matrix for an unchanged candidate. Later repairs rerun only invalidated
  dimensions unless a shared/build/release input invalidates the aggregate.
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
- `review.final_reviewer`: `sol-xhigh` or `opus-max`

Commands are declarative evidence for the manager, not an automatic pipeline.
Select only checks applicable to the candidate and record freshness and
invalidation.

`sol-xhigh` uses the standard fresh Sol/xhigh final verifier. `opus-max` keeps
Sol/xhigh for ordinary review and reserves one direct, read-only Claude
Opus/max pass for the frozen final candidate. It is a final red-team selector,
not a replacement for ordinary review or manager adjudication. Every writer is
Terra/xhigh.

`auto` uses cmux when its CLI and socket are reachable. `on` requests the same
best-effort integration explicitly. Both fall back to direct collaboration on
any cmux failure; `off` skips probing. The installed `cmux_observer.py` attaches
to hook-disabled current workspaces and opens passive role terminals backed by
`cmux_role_runner.py`. The provider-aware runner invokes pinned Codex roles or
the configured direct Opus final verifier, writes only the final response and
completion receipt for manager orchestration, and does not auto-approve
commands.
