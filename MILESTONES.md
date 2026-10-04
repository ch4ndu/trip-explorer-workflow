# Milestones

Accepted on 2026-10-04. Work proceeds in the order below. Status records source
delivery and runtime qualification separately; a passing test suite alone does
not close a requested behavior. Package version: **0.12.0**.
The user separately authorized this version bump and a local commit on
2026-10-04. Tags, publication, and changes to other project installations
remain outside that authorization.

## M1 — Runtime compatibility and waiting

Status: **complete in the working tree — 2026-10-04**.

- [x] **M1.1 — Current CLI qualification.** Recheck the latest stable Codex and
  Claude Code versions, compare launcher flags, and exercise authenticated
  fresh and retained/resumed calls in disposable fixtures. Verify exact session
  identity, authority, visible activity, and clean final capture. Record model,
  effort, CLI version, tested paths, and limitations; do not generalize one
  profile's results to every installation.
- [x] **M1.2 — Completion-driven waits.** Prefer native completion notifications
  or blocking waits. For external jobs use the host's supported receipt watcher
  when available, bound to the exact manager and invocation. Remove periodic
  polling requirements. Preserve explicit failed/ambiguous delivery handling,
  no automatic retry, and evidence-based stall diagnosis.

Completion evidence: eight authenticated adapter probes passed on Codex 0.160.0
(`gpt-6.1-sol`, low) and Claude Code 2.1.289 (`claude-fable-5-1`, low). Verified
session recall after fixture removal, fresh-session separation, final capture,
read-only behavior, and an allowed writer action. See the
[dated qualification record](trip-explorer-install/references/cli-qualification.md)
for authority evidence and limits. All launcher help flags matched. Waiting
instructions now use the host's completion mechanism; the local watcher was
armed and queue delivery accepted, and the exact receipt was handled once.
Automatic resumption of a yielded manager was not independently tested.

## M2 — Guidance and planning quality

Status: **complete in the working tree — 2026-10-04**.

- [x] **M2.1 — Optional guidance drift audit.** Add an explicitly requested,
  read-only audit of configured project guidance. Report concrete claims,
  source evidence, discrepancies, coverage gaps, and proposed corrections.
  Preserve project-owned files until edits are authorized. Use existing agent
  tools; no new parser, mandatory per-task audit, or ARCHI.md convention.
- [x] **M2.2 — Discovery recommendations.** Ask only consequential unresolved
  questions, put a source-backed recommendation and its tradeoff first, and
  stop once aligned. Honor a request to use recommendations for remaining
  non-blocking choices. Never infer approval from silence or a question limit.

Completion evidence: traced README -> workflow audit branch ->
[guidance-quality reference](trip-explorer-install/assets/templates/trip-explorer-workflow/references/guidance-quality.md)
-> report/return, before role preflight. A manual fixture walkthrough identified
two stale claims, one implementation gap against desired policy, and one
unverified runtime claim; all input hashes remained unchanged. The normal
planning branch links discovery recommendations while retaining approval
boundaries. Offline bundle/install coverage verifies the reference is shipped.
This is an instruction-based feature, not a claim that all future agent behavior
can be enforced mechanically.

## M3 — Upgrade review clarity

Status: **complete in the working tree — 2026-10-04**.

- [x] **M3.1 — Final-candidate comparisons.** Keep existing old-to-active and
  old-to-incoming evidence. Add active-to-candidate and incoming-to-candidate
  comparisons for a complete candidate, including an explicitly reconciled
  candidate. Bind reviewed artifacts to hashes and keep unresolved conflicts
  blocking. No automatic conflict resolution or activation.
- [x] **M3.2 — Usage reporting clarity.** Distinguish unavailable cumulative
  usage from ambiguous session attribution. Keep excluded values out of totals
  and preserve separate invocation versus session accounting.

Completion evidence: `final.diff` shows both final comparisons without masking
the input diffs. A fresh preview accepts an explicitly reconciled complete tree
and per-conflict reasons, preserves non-conflicting decisions, and binds both
inputs to hashes. Unresolved conflicts remain blocked. Regression tests cover
the CLI path, customization preservation, candidate/reason/artifact drift,
unexpected edits, path boundaries, and absent approval. Reporting tests show
separate unavailable/ambiguous counts, unchanged valid cumulative totals, and
separate main-loop tokens; the legacy combined field remains available.

## M4 — Agreed process proposal integration

Status: **complete in the working tree — 2026-10-04**.

Scope: the October 4 agreed proposal, including its user-approved softened
ASD-STE100 target. Incorporation was explicitly requested after the proposal's
analysis. The proposal's historical critique is not a review of this source diff.

- [x] **P1 — Assessable explanations.** Result first; aim for “80% of the way
  to ASD-STE100” without strict compliance. Choose the simplest useful format,
  label source/runtime/proposal/simulation evidence, and check artifacts
  proportionately. Route planning, difficult investigation, and final reporting.
- [x] **P2 — Corrections.** Fix the active task, classify the correction, and
  propose durable guidance only for evidenced lessons that generalize. Use
  existing owners and authorized mechanisms; do not automatically edit memories.
- [x] **P3 — Repair versus replanning.** Diagnose routine failures; revisit
  invalidated decisions through existing authority. Pause only affected work.
- [x] **P4 — Stable review criteria.** Preserve accepted completeness criteria
  and dispositions; separate discovery, diff review, and finding rechecks.
  Keep absence claims provisional until scope, variants, and a positive control
  have been checked.
- [x] **P5 — Verification reuse.** Retain the existing receipt/final-matrix
  owner; clarify the final requirement-to-behavior/evidence/uncertainty view.
- [x] **P6 — Proportionate execution.** Retain conditional Explorer activation
  and owned delegation. Clarify failure attribution and concrete design criteria.
- [x] **P7 — Meaningful tests.** Add the routed testing reference; reconcile
  the moderate profile's per-defect new-test wording with the genuine-gap rule.
  Preserve profiles, causal evidence, exact contracts, and expansion limits.

Guidance owners: [explanations, corrections, and execution decisions](trip-explorer-install/assets/templates/trip-explorer-workflow/references/guidance-quality.md)
and [behavior testing](trip-explorer-install/assets/templates/trip-explorer-workflow/references/behavior-testing.md),
routed from the existing workflow stages. No new stage, ledger, mandatory TDD,
explainer infrastructure, runtime adapter, or installer mechanism is introduced.

Completion evidence: manager source review covered all seven proposal items and
walked through a simple fix, architecture proposal, timing investigation,
scope-changing discovery, preference correction, and the testing edge cases.
The full local suite passed **94 tests** (20.925 seconds). Package validation,
Python 3.9 grammar, local links/anchors, diff hygiene, and final bundle/install
checks passed. The main workflow remains below its 500-line limit. Detailed
machine-local evidence is in `.local/proposal-integration-20261004/`. This is
source/package validation, not measured proof of future agent compliance or
an independent provider review of the integration.

Deferred: a separately authorized consecutive-task observation cohort (size and
observer undecided), memory repair, retrieval/graph tooling, and new harnesses.
No measured productivity or cost improvement is claimed by this integration.

## Upstream assessment and boundaries

Selective adaptations were assessed against
[PiLastDigit/TRIP-workflow v2.8.4, 3e5d4f0](https://github.com/PiLastDigit/TRIP-workflow/tree/3e5d4f0).
M2 borrows the documentation-sync and discovery ideas; M3.1 borrows comparisons
against the final merged result. Our existing base snapshots, staged upgrades,
configuration preservation, and activation checks remain authoritative.

Not scheduled:

- Self-fetching upgrades: first establish this project's distribution source
  and release process; this checkout currently has no remote or tags.
- Receipt-based automatic session recovery: explicitly excluded from 0.11.0;
  completion notification does not authorize resume or retry.
- Upstream's fixed model defaults, YOLO approval bypass, broad release/doc
  finding exclusions, and weaker late-round review gates: not adopted.

## Verification log

- 2026-10-04: all six milestone items implemented and checked in the accepted
  order; independent source work continued while M1's live probes completed.
- Full local suite: **94 tests passed** (22.456 seconds), including bundle
  export/verification, offline installation, CLI fixtures, upgrade previews,
  and reporting. This is separate from the eight authenticated live probes.
- Package validation passed; all 21 Python source/test files parse with Python
  3.9 grammar; `git diff --check` passed. Grammar parsing is not execution on
  every CI Python/OS combination; remote CI was not run.
- Local evidence: `.local/milestones-20261004/tests.txt`,
  `qualification/result.json`, `qualification/help-checks.json`, and
  `guidance-audit/report.md` beneath the same evidence directory. These ignored
  artifacts are machine-local; the qualification record above is distributable.
- The milestone checks above preceded the separately authorized 0.12.0 version
  bump and local commit. No other project installation was upgraded. Tagging,
  publication, and automatic recovery remain outside these completed milestones.
