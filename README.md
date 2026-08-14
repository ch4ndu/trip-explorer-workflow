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

`--cmux auto` is the default. When the `cmux` CLI and socket are reachable, one
observational workspace receives bounded phase, progress, engineering-event,
tool-result, and small patch summaries. It never automatically renders the
whole accumulated diff. `--cmux off` disables the projection; `TRIP_CMUX` can
override the installed setting per run. Missing, closed, or failing cmux always
falls back to the same ledger-only workflow without blocking agents or work.
No timer daemon, polling loop, terminal multiplexer dependency, or separate
timing database is installed.

## Validate

```bash
python3 -m unittest discover -s trip-explorer-install/tests -v
python3 trip-explorer-install/scripts/validate_package.py \
  --root trip-explorer-install
```
