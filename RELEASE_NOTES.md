# 0.11.0

- Diagnose installation damage, configuration errors, and CLI/preflight drift
  with the optional read-only workflow doctor.
- Save a three-way upgrade proposal, candidate files, conflicts, and input
  hashes before approval. Recheck those hashes before activation.
  Existing file and directory guidance remains supported; directory snapshots
  include their contents. Symlinked ancestry outside the resolved project root
  is accepted while symlinks within project-owned paths remain rejected.
- Keep privacy-minimal role activity and completion metadata and inspect it
  after a console closes. Report measured durations and provider-reported usage
  without counting resumed session totals twice.
- Check a machine-readable acceptance ledger for missing outcome evidence,
  stale inputs, unresolved findings, and unaccepted manual gaps.
- Export a complete offline ZIP with version, source identity, per-file hashes,
  and an archive checksum. Existing projects still upgrade through the staged,
  customization-preserving upgrade skill.

The Python helpers are optional. The active host remains the manager and owns
approval, live preflight, review, and completion. No automatic upgrade,
provider invocation, retry, model substitution, or receipt-based resume is
introduced. Usage reports are diagnostic estimates, not billing records.

# 0.10.0

- Support the installed Codex 0.159.2 and Claude Code 2.1.286 CLI interfaces.
- Resume exact retained sessions and enforce fresh final-verifier sessions.
- Restrict Claude read-only roles to Read, Grep, and Glob with the CLI's
  stronger authority controls.
- Show public Claude assistant/tool/status events live while capturing only
  the clean final result and writing an atomic completion receipt.

CLI versions identify the qualified interface targets. Each installation still
needs its own successful exact-model, authority, and session preflight.
