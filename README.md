# TRIP Explorer Workflow

Private source package for an Explorer-assisted, manager-gated engineering
workflow. It installs a generic project-local skill and preserves a versioned
base so later releases can stage non-destructive upgrades.

Requires Git and Python 3.9 or newer. tmux is optional; the dashboard is tested
with modern tmux 3.x and fails open when tmux is absent or unusable.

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
  --broad-check "npm run verify"
```

The project receives the workflow under `.agents/skills/` and a versioned
manifest/base under `.agents/trip-explorer/`. Existing installations are never
overwritten; a new version is staged under `.local/trip-explorer/upgrade/`.

## Optional tmux dashboard

tmux is an observer only. It never owns approval, role state, counters, or
completion. `auto` uses it when available and otherwise succeeds in disabled
mode; `off` never invokes it; `attach` creates an attachable session.

```bash
python3 .agents/trip-explorer/bin/tmux_dashboard.py start \
  --project . --context example --mode auto
```

Updates are event-driven; there is no daemon or polling loop.

## Validate

```bash
python3 -m unittest discover -s trip-explorer-install/tests -v
python3 trip-explorer-install/scripts/validate_package.py \
  --root trip-explorer-install
```
