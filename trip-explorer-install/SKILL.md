---
name: trip-explorer-install
description: Install or safely stage an upgrade of the generic project-local TRIP Explorer workflow, including repository guidance and verification adaptation, manifest validation, and an optional fail-open tmux dashboard. Use when a repository should adopt, validate, or upgrade the Explorer-assisted manager/worker workflow from the standalone package.
---

# Install TRIP Explorer Workflow

Install the generic workflow into a target Git repository. Do not run the
engineering workflow from this global installer directory.

## Fresh installation

1. Resolve the target repository root and inspect its status and guidance.
2. Read [adaptation-contract.md](references/adaptation-contract.md).
3. Choose project-relative guidance paths and focused/broad verification
   commands from current repository evidence. Do not invent commands.
4. Run:

   ```bash
   python3 scripts/install.py --project /absolute/project \
     --guidance AGENTS.md \
     --focused-check "project focused command" \
     --broad-check "project broad command"
   ```

   Omit options that are genuinely absent. An empty verification matrix is
   installable but blocks verified-complete implementation claims.
5. Run `python3 scripts/validate_installed.py --project /absolute/project`.
6. Review the installed files before invoking `$trip-explorer-workflow`.

## Existing installation

Never overwrite it. `install.py` stages the new generic base beneath
`.local/trip-explorer/upgrade/<version>/` and prints a review handoff. Compare
the recorded installed base, customized workflow, and staged new base. Apply an
upgrade only after explicit approval and conflict resolution.

## tmux

The installed dashboard is optional presentation. Use `auto` by default,
`off` to disable, or `attach` when the user wants an attachable session. tmux
failure never changes workflow truth or blocks work. Continue normal chat
checkpoints and record the dashboard degradation.

Never put prompts, hidden reasoning, credentials, tokens, headers, private user
data, or raw logs into a pane. Display sanitized phase, role, generation,
counters, elapsed time, last progress, verification freshness, and verdict
summaries only.

## Package maintenance

Before distributing a version, run:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_package.py --root .
```

Commit and publish this standalone source separately from project adaptations.
