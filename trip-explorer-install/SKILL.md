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
3. Ask the user to select exactly one test-coverage expectation for the project:
   `minimal`, `moderate`, or `extensive`. Explain that `minimal` uses the current
   zero-by-default/at-most-one-causal-test policy; `moderate` expects focused
   causal coverage of meaningful changed behavior; and `extensive` expects
   comprehensive relevant success/failure/boundary coverage where existing
   deterministic seams permit. Do not select a level by default.
4. Choose project-relative guidance paths and focused/broad verification
   commands from current repository evidence. Ask whether the final verifier
   should use the default `sol-xhigh` profile or the optional `opus-max`
   red-team profile. Do not invent commands or silently select Opus.
5. Run:

   ```bash
   python3 scripts/install.py --project /absolute/project \
     --guidance AGENTS.md \
     --focused-check "project focused command" \
     --broad-check "project broad command" \
     --test-coverage minimal \
     --final-reviewer sol-xhigh \
     --cmux auto
   ```

   Omit options that are genuinely absent. An empty verification matrix is
   installable but blocks verified-complete implementation claims.
6. Run `python3 scripts/validate_installed.py --project /absolute/project`.
7. Review the installed files before invoking `$trip-explorer-workflow`.

## Existing installation

Never overwrite it. `install.py` stages the new generic base beneath
`.local/trip-explorer/upgrade/<version>/` and prints a review handoff. Compare
the recorded installed base, customized workflow, and staged new base. Apply an
upgrade only after explicit approval and conflict resolution.
For installations that predate `testing.coverage`, ask the same three-way
question and pass the selection to `install.py`; the staged handoff records it
without overwriting current configuration.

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

The installer also makes concise comment/KDoc discipline an essential workflow
contract. Names and structure explain ordinary behavior; comments are brief and
limited to non-obvious contracts, invariants, rationale, lifecycle/concurrency,
security, or platform constraints. Writer prompts, manager integration review,
independent code review, and final conformance must reject code-narrating
comments. Projects may strengthen this rule but must not adapt it away or
replace it with a comment-count quota.

## Reviewer profiles and implementation role

The implementer/fixer is pinned to Codex Terra/xhigh. `sol-xhigh` keeps the
fresh final verifier on Codex Sol/xhigh. `opus-max` keeps Sol/xhigh for ordinary
plan and code review, then runs exactly one direct Claude Opus/max read-only
red-team pass on the frozen final candidate. The Opus command disables workflow
mode, skills, delegation, edits, builds, tests, and Git mutations. Missing
provider tooling fails closed; never substitute another model or effort.

The installed workflow scales this contract to every task. It reads the chosen
`testing.coverage` profile before planning and carries it through writer/repair
prompts, review, verification, and final conformance. Bounded work uses
one writer; independent exact-ownership lanes may run concurrently only after
shared seams are frozen, with one manager integration owner and one serialized
build owner. `minimal` keeps the existing zero-by-default and at-most-one-causal
test policy. `moderate` and `extensive` raise the expected automated coverage
without authorizing a new harness, dependency, test-only production seam, or
device run. Integrate once, run one initial review plus one
retained focused recheck, then one post-review final matrix before the fresh
final-verifier gate.

## Package maintenance

Before distributing a version, run:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_package.py --root .
```

Commit and publish this standalone source separately from project adaptations.
