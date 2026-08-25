# TRIP Explorer Workflow

Private source package for an Explorer-assisted, manager-gated engineering
workflow. It installs a generic project-local skill and preserves a versioned
base so later releases can stage non-destructive upgrades.

Requires Git and Python 3.9 or newer.

## Install

Install the private repository subdirectory with `$skill-installer`, or clone it
and copy `trip-explorer-install` into `${CODEX_HOME:-$HOME/.codex}/skills/`.
The installer can also be run directly from a checkout:

```bash
python3 trip-explorer-install/scripts/install.py \
  --project /absolute/project \
  --test-coverage minimal
```

Optional adaptation arguments identify project guidance and verification:

```bash
python3 trip-explorer-install/scripts/install.py \
  --project /absolute/project \
  --guidance AGENTS.md \
  --focused-check "npm test" \
  --broad-check "npm run verify" \
  --test-coverage moderate \
  --final-reviewer opus-max \
  --cmux auto
```

`--final-reviewer sol-xhigh` is the default. Select `opus-max` to retain Sol
for ordinary plan/code review and use one direct, read-only Claude Opus/max
red-team pass on the frozen final candidate. The implementer/fixer is always
Terra/xhigh.

Every fresh installation requires the user to select `--test-coverage minimal`,
`moderate`, or `extensive`. The selection is stored in project configuration
and governs planning, writer and repair prompts, review, verification, and final
conformance for every task. `minimal` preserves the zero-by-default policy shown
below. `moderate` expects focused causal coverage of meaningful changed
behavior. `extensive` expects comprehensive relevant success, failure, boundary,
regression, and interaction coverage wherever existing deterministic seams
permit. No level silently authorizes new test infrastructure or device runs.

The project receives the workflow under `.agents/skills/` and a versioned
manifest/base under `.agents/trip-explorer/`. Existing installations are never
overwritten; a new version is staged under `.local/trip-explorer/upgrade/`.

## Timing and engineering visibility

The workflow reconciles the entire wall clock across exclusive manager phases
and nested agent, implementation, review, verification, wait, retry, and
recovery units in the existing ignored ledger. Terminal reports include timing
coverage, unattributed time, the slowest units, duplicated or discarded work,
and evidence-backed efficiency opportunities. Timers never impose deadlines.

`--cmux auto` is the default. When the `cmux` CLI and socket are reachable, the
workflow uses the active cmux workspace for the manager plus one unfocused
plain terminal pane per active role. Each role is launched by the pinned
provider-aware runner, so its pane shows the selected provider's ordinary
console output instead of a condensed ledger. Roles and follow-up turns launch
directly through the runner, never through another `TRIP-*` or `codex-*`
orchestration wrapper and never by sending prose to an idle shell. Hook-disabled
sessions resolve the current cmux workspace explicitly. The workflow does not
add post-patch Git status/diff commands, pane-locking machinery, Markdown
previews, diff previews, browsers, or simulators. The user keeps all
interaction in the manager pane; role panes
are passive by convention and remain open for scrollback. `--cmux off`
disables integration; `TRIP_CMUX` can override the installed setting per run.
Missing or failing cmux falls back to direct collaboration without blocking
work. No timer daemon, polling loop, terminal multiplexer dependency, or
separate timing database is installed.

During active work, the manager reports progress at least every 60 seconds and
checks a silent role before recovery. Focused tests must prove causal boundaries
with observable downstream controls rather than matching return values alone.
Writers must publish a warning and pause before material scope expansion so the
user can intervene through the normal Codex conversation.

Code readability is an installed essential contract, not a project-specific
option. Names and structure explain the normal path. Comments and KDoc stay
brief and are reserved for non-obvious contracts, invariants, rationale,
lifecycle or concurrency constraints, security boundaries, and platform
limitations; they never narrate the next line. Writer, manager-integration,
code-review, and final-conformance gates all enforce this rule by meaning rather
than by a comment quota.

## Proportional execution for every task

Every task gets a concise ownership/dependency map. Tightly coupled work uses
one retained writer; independent exact-file lanes may run concurrently after
shared seams are frozen. One manager-owned build slot serializes commands that
share build state. The installed test-coverage profile determines whether a
task uses minimal, moderate, or extensive automated coverage; all profiles keep
tests causal and make manual boundaries explicit. New support machinery remains
a separate approval decision. The manager integrates once, runs one
independent review and one retained recheck, then runs one applicable
post-review final matrix. These rules apply to bounded, broad, sliced, and
consolidated work—not only audit remediation.

## Validate

```bash
python3 -m unittest discover -s trip-explorer-install/tests -v
python3 trip-explorer-install/scripts/validate_package.py \
  --root trip-explorer-install
```
