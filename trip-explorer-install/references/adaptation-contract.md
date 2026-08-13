# Adaptation contract

The generic package owns workflow roles, approval boundaries, review accounting,
snapshot safety, verification pacing, final-repair semantics, and optional tmux
presentation. A project installation owns repository-specific guidance,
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
- Treat tmux as optional, sanitized, and non-authoritative.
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
- `tmux.mode`: `auto`, `off`, or `attach`

Commands are declarative evidence for the manager, not an automatic pipeline.
Select only checks applicable to the candidate and record freshness and
invalidation.
