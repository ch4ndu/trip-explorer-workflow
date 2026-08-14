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
python3 trip-explorer-install/scripts/install.py --project /absolute/project
```

Optional adaptation arguments identify project guidance and verification:

```bash
python3 trip-explorer-install/scripts/install.py \
  --project /absolute/project \
  --guidance AGENTS.md \
  --focused-check "npm test" \
  --broad-check "npm run verify" \
  --cmux auto
```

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
plain terminal pane per active role. Each role is a terminal-native `codex
exec` process, so its pane shows ordinary verbose Codex console output instead
of a condensed ledger. Roles and follow-up turns launch directly through the
pinned runner, never through another `TRIP-*` or `codex-*` orchestration wrapper
and never by sending prose to an idle shell. Hook-disabled sessions resolve the
current cmux workspace explicitly. The workflow does not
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

## Validate

```bash
python3 -m unittest discover -s trip-explorer-install/tests -v
python3 trip-explorer-install/scripts/validate_package.py \
  --root trip-explorer-install
```
