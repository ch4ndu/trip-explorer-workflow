---
name: trip-explorer-install
description: Copy and initialize, or safely stage an upgrade of, the provider-neutral project-local TRIP Explorer workflow without requiring Python on the target machine.
---

# Install TRIP Explorer

Install into an existing Git repository through the active coding agent. Git
and a file-capable host agent are required; Python is optional enhanced-runtime
tooling, not an installation requirement.

## Optional global use

Only on explicit selection, stage the bundled workflow and init templates as
sibling skill directories in a **separate**, trusted user location. Copy the
scripts named by `runtime-files.json` from this package's `scripts/` into
`trip-explorer-workflow/bin/`. Compare the copies to their sources. Preserve
any customized installation, role bindings, proof and rollback copy. Review
the differences before separately authorized activation and record exactly
what changed. Never point the global skill at project-provided executables.

Follow [global setup and discovery](assets/templates/trip-explorer-workflow/references/maintenance.md#global-setup-and-discovery)
to qualify the machine once. Check a plain checkout and any existing project
preferences before activation. No project init or onboarding is required for
each new repository. To revert, select the previous trusted copy and its
matching settings. Leave project reports and counters in place.

For fresh installs, global copies and upgrades, include
`trip-explorer-workflow/assets/progression-policy.json` in the skill inventory
and versioned base hashes. Compare its exact bytes with the trusted package
before activation. Never treat an upgrade as a new task grant.

## Fresh installation

1. Resolve the exact target repository root and inspect status, existing agent
   guidance, and supported project skill directory.
2. Copy `assets/templates/trip-explorer-init`,
   `trip-explorer-workflow`, and `trip-explorer-upgrade` into that skill
   directory without overwriting existing paths.
3. Read the copied `trip-explorer-init/SKILL.md` completely and perform it in
   the target repository. Do not invoke the engineering workflow before init
   validates the installation.

Init owns interactive project adaptation. It preserves existing `AGENTS.md`,
presents an exact patch for missing guidance, and applies it only after user
approval. It asks the user to select the adapter/provider/model for Explorer,
Plan reviewer, Implementer/fixer, Code reviewer, and Final verifier. The active
host remains manager. Init also asks for Markdown or HTML task reports and
stores the choice as `reports.format`. Every unique role profile must pass live invocation and
authority preflight before installation writes begin. Never silently select or
substitute a provider or model.

## Existing installation

Never overwrite it. Copy the new package to a repository-local ignored staging
directory, then read and perform the installed `trip-explorer-upgrade/SKILL.md`.
Read the staged package’s init/upgrade instructions and release notes as well:
older installed upgrade instructions cannot describe newly introduced guidance.
Include incoming baseline adoption requirements in the upgrade proposal while
preserving the installed ownership and activation boundaries.
Upgrade preserves project-owned `AGENTS.md`, config, role selections, profiles,
custom adapters, and preflight evidence. Required schema changes are exact
proposals and affected profiles are re-probed before activation.

## Optional deterministic helpers

The Python scripts remain available for package maintenance, deterministic
validation, and enhanced cmux/CLI projection. `scripts/install.py` is not the
primary user flow and accepts only a completed config, adapter definition, and
successful preflight receipt set; it does not choose roles. A target without
Python uses the copied agent-native init and upgrade skills.

`runtime-files.json` lists the complete installed runtime; keep it together with
the templates. Optional `workflow_doctor.py`, `upgrade_preview.py`,
`run_report.py`, and `check_evidence.py` provide diagnostics, saved proposals,
activity/usage reports, and evidence consistency checks. They do not grant
approval or replace the manager's verdict. Maintainers can distribute the
complete source with `scripts/export_bundle.py --output <unused-path>.zip`.

Before distributing this package, run its focused tests, package validator, and
frontmatter validation for all three copied skills. Verify request-level
installation and upgrade paths separately from helper syntax/tests.
