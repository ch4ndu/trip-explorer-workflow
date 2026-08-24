---
name: trip-explorer-install
description: Install or safely stage an upgrade of the generic project-local TRIP Explorer workflow, including repository guidance, verification adaptation, reconciled timing, optional cmux observability, and manifest validation. Use when a repository should adopt, validate, or upgrade the Explorer-assisted manager/worker workflow from the standalone package.
---

# Install TRIP Explorer Workflow

Install the generic workflow into a target Git repository. Do not run the
engineering workflow from this global installer directory.

## Fresh installation

1. Resolve the target repository root and inspect its status and guidance.
2. Read [adaptation-contract.md](references/adaptation-contract.md).
3. Choose project-relative guidance paths and focused/broad verification
   commands from current repository evidence. Ask whether the final verifier
   should use the default `sol-xhigh` profile or the optional `opus-max`
   red-team profile. Do not invent commands or silently select Opus.
4. Run:

   ```bash
   python3 scripts/install.py --project /absolute/project \
     --guidance AGENTS.md \
     --focused-check "project focused command" \
     --broad-check "project broad command" \
     --final-reviewer sol-xhigh \
     --cmux auto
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

## Timing and optional cmux

The installed workflow reconciles total elapsed time against exclusive phases
and nested work units, then reports coverage, unattributed time, slow units,
retries, waits, duplication, discarded work, and recovery. Timing creates no
deadlines. Optional cmux integration defaults to `auto`, is observational, and
falls back to direct collaboration on any cmux failure. It opens one unfocused
plain terminal per active role and shows the selected provider's ordinary
console output. It never injects Git status/diff commands, adds pane-locking
machinery, or opens Markdown, diff, browser, or simulator previews. Active user updates
remain within 60 seconds, and focused behavior tests require causal controls.
Roles run directly and must never be routed through another `TRIP-*` or
`codex-*` orchestration wrapper, which would hide their console or recurse.
It installs no timer daemon or polling process.

## Reviewer profiles and implementation role

The implementer/fixer is pinned to Codex Terra/xhigh. `sol-xhigh` keeps the
fresh final verifier on Codex Sol/xhigh. `opus-max` keeps Sol/xhigh for ordinary
plan and code review, then runs exactly one direct Claude Opus/max read-only
red-team pass on the frozen final candidate. The Opus command disables workflow
mode, skills, delegation, edits, builds, tests, and Git mutations. Missing
provider tooling fails closed; never substitute another model or effort.

The installed workflow scales this contract to every task. Bounded work uses
one writer; independent exact-ownership lanes may run concurrently only after
shared seams are frozen, with one manager integration owner and one serialized
build owner. Each outcome starts with zero new automated tests and an exact
manual validation path. At most one cheap causal test may be added for a
clearly justified deterministic risk; a second case or new test machinery
pauses for explicit approval. Integrate once, run one initial review plus one
retained focused recheck, then one post-review final matrix before the fresh
final-verifier gate.

## Package maintenance

Before distributing a version, run:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_package.py --root .
```

Commit and publish this standalone source separately from project adaptations.
