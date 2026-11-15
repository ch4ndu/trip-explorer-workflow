# Default engineering baseline

Apply this baseline to engineering work, proportionately to uncertainty, cost,
and impact. A small understood change needs only a brief assessment and focused
verification. No separate document, experiment, review, agent launch, or approval
is required solely to satisfy this baseline. Use existing task records.

This reference can be adopted by project instructions independently of TRIP.
Reading it does not activate TRIP, its delegated roles, live preflight, or review
ceremony. When TRIP is invoked, its configured roles and authority gates still
apply. Project and user constraints remain authoritative.

## Request and evidence

- Reconcile the latest request, added constraints, existing decisions, relevant
  guidance, current source, and existing authorization. Clarify only consequential
  ambiguity that available evidence cannot resolve.
- Define the observable outcome and evidence needed to establish it. Distinguish
  source inspection, build checks, behavior tests, runtime/integration checks,
  and external or human acceptance. One category does not silently prove another.
- Identify critical assumptions: those whose failure prevents completion,
  changes the approach, or wastes substantial dependent work. Separate established
  evidence from assumptions and state the consequence of unresolved ones. Do not
  inventory every hypothetical risk.

## Feasibility before dependent work

- Establish both the required capability and the ability to obtain acceptance
  evidence in the intended environment. Naming a test is insufficient: check
  relevant access, interfaces, data, tooling, and observability.
- Reuse evidence that applies to the relevant version, configuration, authority,
  and execution path. Otherwise use the smallest authorized representative check.
  Before running it, state the question, results that support or change the
  approach, bounded scope, and next decision. Avoid building a general harness.
- Resolve fundamental capability, access, compatibility, and proof uncertainties
  before substantial dependent implementation. Independent work may continue if
  it remains useful when the assumption fails. Make material speculative
  investment explicit and apply existing scope/authority rules.
- Order coherent increments by prerequisite dependencies. Exercise a representative
  end-to-end path early when integration is a material uncertainty. Final
  verification should confirm feasibility, not first discover a critical blocker.
  When a prerequisite can only be checked later, make that dependency and the
  exposure explicit before investing in dependent work.

## Justify complexity

Introduced complexity must support a requested behavior, an established project
need, or a concrete relevant failure. For a substantial new mechanism, identify
the simplest adequate alternative, the specific constraint that makes it
insufficient, and the chosen approach's ongoing maintenance obligations. Reuse
existing project mechanisms when they meet the requirement.

Do not add generality solely for hypothetical future consumers. Current
duplication, a shared invariant, or an unstable boundary can justify an
abstraction; state that justification. Apply this assessment to implementation,
verification, recovery, review steps, and evidence infrastructure alike.
Reassess material growth through existing scope and authority gates. File/line
counts, test counts, and task duration are signals to investigate, not verdicts.
No separate document, review round, or routine permission gate is added.

## Keep verification infrastructure proportional

Define the acceptance claim before choosing test machinery. Consider applicable
existing evidence, existing fixtures, focused tests at established seams, and
bounded disposable probes or authorized manual checks before proposing a new
permanent harness. This is an order of consideration, not a requirement to run
every option. Preserve the installed coverage policy and acceptance criteria:
manual checks do not replace required regression coverage, and unit tests do
not establish external enforcement or runtime behavior they cannot observe.

New permanent test infrastructure requires a concrete recurring need and an
explanation of why simpler options cannot establish the required evidence.
Account for setup, execution, cleanup, dependencies, failure diagnosis, and
maintenance. "More coverage" or "future reuse" alone is insufficient.

Treat substantial verification infrastructure as part of the solution and apply
the existing complexity-expansion gate. New process/service orchestration,
duplicated bootstraps/configuration, persistent state, dependencies, retry or
recovery systems, and generic testing frameworks are reassessment triggers,
not automatically defects. In the existing plan or scope discussion identify:
the claim, simpler checks considered, their specific insufficiency, the smallest
proposed addition, and ongoing cost. Do not silently classify a support system
as routine testing; existing scope authority determines any required decision.

If verification machinery grows materially or repeatedly fails independently
of product behavior, reassess the method before extending it. Distinguish a
product defect, an environmental limitation, and unnecessary infrastructure.
Check whether the evidence is obtainable at all; more machinery cannot resolve
an observability limitation by itself. Keep one-off probes disposable and
promote them only when recurring value justifies maintenance. Disposable probes
still respect existing runtime, scope, and permission boundaries.

## Execution and reassessment

- Implement within established ownership, coding standards, and authorization.
  Distinguish a bounded defect from evidence that the approach cannot satisfy an
  accepted requirement. Revisit the affected decision before more dependent work.
- Before another failed experiment or review cycle, state what changed and why
  the next attempt can yield different or more decisive evidence. An unchanged
  retry needs a concrete transient-failure hypothesis and a bounded retry policy;
  existing stricter retry limits still apply. Review counts and approval are not
  feasibility evidence.
- Pause only affected work. Use existing scope and authority rules for a new
  mechanism, material expansion, or changed acceptance criteria. Never silently
  weaken completion criteria. Do not restart the whole plan or repeat valid
  checks merely because execution became difficult.
- Reuse existing authorization. This baseline adds no routine permission gate
  and does not bypass sandbox/tool boundaries. Explain actual blockers and
  continue unaffected authorized work.

## Request verification and completion

Re-read the request and constraints; verify each named behavior, screen, flow,
and platform path. For UI work trace relevant user actions through their wiring.
Build success alone is insufficient. Check whether subsequent changes invalidate
prior evidence and repeat only affected checks when needed.

State incomplete or descoped work and continue useful authorized work. Claim
completion only when the request is satisfied or the user has accepted the gap.
Separate request verification from build/test verification in the final report,
including material evidence limits. Preserve existing Git identity, attribution,
commit/release authority, and completion-driven waiting rules.

## Role handoffs and review

The manager owns overall prerequisites and completion. Every delegated role
receives the relevant outcome, owned/protected scope, established assumptions
and evidence, unresolved prerequisites/stop conditions, required verification,
and existing authority. Workers apply this baseline within their scope, report
contradictory evidence, and do not restart program planning or redesign silently.
A worker's passing checks do not replace manager request verification.

During an already-required plan review, assess:

1. Which unresolved assumption could invalidate substantial work, and where is
   it resolved before dependent investment?
2. Can the proposed verification establish the claim in the intended environment,
   and can the required evidence actually be obtained?
3. What result changes or stops the approach rather than triggering more repairs
   or retries?

4. Does each substantial mechanism earn its complexity? What simpler adequate
   alternative was considered, which constraint rules it out, and what ongoing
   maintenance does the chosen approach introduce?
5. Are we verifying the requested behavior with the simplest adequate method,
   or creating a second system that needs its own engineering and verification?

During existing code and final reviews, check whether introduced or materially
changed mechanisms still serve the accepted outcome. Complexity findings must
name the unnecessary or duplicated responsibility, a concrete maintenance or
correctness consequence, and a simpler approach preserving accepted behavior.
Do not report over-engineering from size, style preference, or unfamiliarity
alone. Remove unnecessary mechanisms within scope; do not turn this check into
an unrelated refactor or an additional review round.

Use the existing plan/report for substantial work: outcome and evidence;
critical assumptions and consequences; prerequisite checks and decisions;
dependency order; remaining evidence limits. No new ledger schema is required.
