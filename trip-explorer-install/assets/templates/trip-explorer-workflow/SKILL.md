---
name: trip-explorer-workflow
description: Run an opt-in Explorer-assisted engineering workflow with repository-grounded planning, exact independent review roles, explicit approval before edits, one retained bounded implementer, verification pacing, per-task timing, and a manager-owned completion gate. Use only when the user invokes $trip-explorer-workflow or explicitly requests this workflow.
---

# TRIP Explorer Workflow

Run one continuous planning-to-verified-implementation workflow. Keep the
manager as the only user-facing orchestrator and completion owner. Read the
installed `.agents/trip-explorer/config.json`, the repository's configured
guidance, and only task-relevant documents. A missing or stale required path or
verification matrix is a project-adaptation gap; do not invent a substitute.

When cmux is active, run roles as terminal-native `codex exec` processes
through `.agents/trip-explorer/bin/cmux_observer.py launch`; do not also spawn
hidden collaboration duplicates. Without cmux, use direct collaboration roles
with the same pins and gates. Never launch a workflow role through `TRIP-*`,
`codex-*`, or another orchestration skill/script: that hides the role's normal
console and can recursively create another worker. Every role prompt must say
that it is already the assigned role and must perform the work directly without
delegating or launching another Codex/agent process.

## Entry and authority

1. Re-read the latest request and constraints. Inspect repository guidance,
   status, relevant source, current docs, and an approved plan when present.
2. Choose new-task planning or approved-plan resume. A plan artifact or role
   report is never approval evidence.
3. Keep planning read-only until the user approves the exact plan and separately
   authorizes implementation. Editing never implies commit, push, merge, tag,
   version, publish, release, device, destructive, or external authorization.
4. Preserve unrelated/user changes. Before and after every inspection role,
   compare HEAD, complete status, tracked/staged binary-diff hashes, hashes of
   pre-existing untracked files in touched/protected scopes, active ledger hash,
   and the complete workflow-owned ignored tree. If a protected untracked scope
   is too large to hash safely, stop and disclose the cost instead of silently
   weakening attribution.

## Exact roles

Fail closed rather than substituting an unavailable model, effort, or type.

| Role | Type | Model / effort | Authority |
| --- | --- | --- | --- |
| Explorer | `explorer` | `gpt-5.6-sol` / `high` | Persistent read-only evidence thread. |
| Plan reviewer | `default` | `gpt-5.6-sol` / `xhigh` | Retained independent reviewer; five calls maximum. |
| Implementer/fixer | `worker` | `gpt-5.6-luna` / `max` | One retained bounded writer; never completion owner. |
| Code reviewer | `default` | `gpt-5.6-sol` / `xhigh` | Retained independent reviewer; five ordinary calls. |
| Final verifier | `default` | `gpt-5.6-sol` / `xhigh` | Fresh verifier of the current candidate. |

For collaboration fallback, launch all with `fork_turns: "none"`. In cmux, the
installed role runner enforces the same model, effort, and sandbox pins. Before
every collaboration-fallback role call, enumerate
standalone custom-agent definitions in personal and repository configuration.
Resolve identity from declared names. Stop on malformed, duplicate, or
shadowing definitions for `default`, `worker`, or `explorer`; record sanitized
configuration fingerprints, never instructions or secrets.

Make Explorer, reviewers, and final verifiers explicitly read-only. Prohibit
file/Git/config changes, write-producing commands, builds, tests, formatters,
generators, and delegated writes. Never inspect while a writer is active.

## Identity and accounting

The collaboration delivery mechanics apply only to the non-cmux fallback. In
cmux, preserve the same logical roles, generations, counters, findings, and
full handoffs. A terminal invocation is delivered when its process starts; its
completion receipt and final response determine success or ambiguity. Reuse a
role pane after its process exits. Use a fresh ordinary-console invocation with
the complete preserved handoff when session resume would require JSON mode.

Normalize one workflow base and role labels to lowercase `[a-z0-9_]+`. Name
roles `<base>_<role>_g<generation>`, beginning at generation one and never
reusing a generation. Reuse retained roles while provenance is available;
rehydrate a lost role at its next generation with exact tuple, authority,
counters, findings, ownership, and authoritative context.

Every delivered or ambiguous reviewer attempt consumes one round. A creation
failure proven before delivery consumes none. Never retry uncounted or reset a
counter. Stop ordinary plan/code review before a sixth call.

Initialize `final_repair_round=0` with `code_round`. After ordinary review
convergence, a final-verifier change request may consume exactly one dedicated
consolidated Luna repair and retained-reviewer recheck, including when
`code_round==5`. It never changes the ordinary counter and cannot repair
ordinary-review nonconvergence.

## Durable context, timing, and acceptance

Use one ignored ledger at `.local/trip-explorer/<context_id>/context.md` after
write authorization. Validate that it is a strict non-symlink descendant.
Before writing, require `git check-ignore` to confirm `.local/trip-explorer/`
is ignored; stop with an adaptation error if it is not.
During read-only planning keep the full handoff in chat. Record request,
constraints, plan/hash/authority, classifications, roles/generations/tuples,
counters/verdicts/findings/dispositions, branch/snapshots/ownership,
verification freshness, conformance, health, docs, risks, and next action.
Never store secrets, private data, hidden reasoning, or raw logs.

Start one overall monotonic timer when the workflow begins or resumes. Maintain
exactly one exclusive top-level phase at all times: discovery/planning, approval
wait, implementation/repair, review, verification, recovery, or release when
separately authorized. Time nested roles, waves, commands, and checks within
that phase. Store UTC timestamps only for auditability and prefer the execution
tool's measured wall time for commands. No phase has a time budget; timing is
diagnostic evidence, never a deadline or reason to truncate work.

Record each completed or interrupted work unit in the existing ledger with a
stable label, category, owner/role/generation, round or retry, start, finish,
elapsed wall time, active work/tool wait/agent wait/user wait classification,
outcome, blocker, produced evidence, discarded work, and verification
invalidation. Close a role timer on delivery, failure, ambiguity, or
interruption; never leave it running across a user wait. Do not create a timer
daemon, polling loop, timing database, or separate timing artifact. Nested and
parallel units may overlap and must not be summed as total elapsed time.

Maintain a living acceptance matrix in the ledger from request through final
gate. For every requested outcome record owner, paths/platforms, implementation
state, focused evidence, review disposition, final evidence, and any manual or
device boundary. Scope discoveries update this matrix and may reclassify the
task; they do not silently widen authorization.

At every terminal complete or incomplete handoff, reconcile overall wall time
against the exclusive phases. Report coverage percentage and unattributed time
prominently; the total must approximately equal exclusive phases plus
unattributed time. Include nested active/tool/agent/user waits, useful overlap,
retries, repeated checks, discarded work, and outcomes delivered. Rank the
three slowest units and state evidence-backed inconsistencies or efficiency
improvements. Mark unavailable historical timing as `unknown`; never invent
precision or present a partial measured interval as the whole task.

## Optional cmux role consoles

The ledger and normal workflow always operate without cmux. Read
`observability.cmux`; `TRIP_CMUX=auto|on|off` may override it. Invoke
`.agents/trip-explorer/bin/cmux_observer.py` best-effort at workflow start,
role launches, phase changes, and terminal handoff. Record its returned
workspace and disabled reason in the ledger. Any missing executable,
unreachable socket, timeout, malformed response, or command failure falls back
to direct collaboration and never blocks, retries, changes, or completes work.

When invoked from a cmux terminal, operate in-place in that workspace. Use
`CMUX_WORKSPACE_ID` normally. When `CMUX_CODEX_HOOKS_DISABLED=1` removes the
normal hook environment, resolve `cmux current-workspace` and report
`hook-disabled-current-workspace`. Create an unfocused TRIP workspace only when
neither invocation signal is present.

Use one cmux workspace with the manager pane plus one unfocused plain terminal
pane per active role. Launch each role through `cmux_observer.py launch`, which
runs `cmux_role_runner.py` and Codex's ordinary verbose console mode. Do not
pass `--json`, replace the stream with summaries, or inject extra Git
status/diff commands. The visible stream is the public console output that a
normal `codex exec` task produces, including tool activity and file operations.
The runner may add only a short role/pin header and completion line.

Keep user interaction and authority decisions in the manager pane. Role panes
are passive observation surfaces by convention; do not add input locks, key
interception, or custom terminal security. Never open Markdown, diff, browser,
or simulator previews, and never call `cmux markdown` or `cmux diff`. Leave
completed panes and their scrollback open for inspection.

Store each role prompt, final response, and completion receipt under the active
ignored `.local/trip-explorer/<context_id>/` runtime. The receipt is only an
exit/result pointer, not a second console stream. Poll it only at the bounded
cadence needed for manager updates. Reuse a role pane only after its prior
process exits, and always reuse it through `cmux_observer.py launch --surface`.
Never send prompt, correction, stop, or follow-up prose directly to the pane:
after the Codex process exits, the shell would execute that prose as commands.
Never run a writer and inspector concurrently.

Require the writer prompt to stop and return `scope-expansion-request` before
adding an unplanned abstraction, dependency, fixture, state machine, timer/job,
module, platform path, or file outside assigned ownership. Pause the affected
wave until the manager reconciles it with the approved plan; obtain user
authority for a material expansion. Treat a closed role pane as a failed role
invocation and recover under the normal generation/accounting rules. cmux never
owns workflow state.

At role/wave start, material progress, phase boundary, suspected stall, and
recovery, report one of `planning/review`, `waiting/blocked`,
`active implementation`, `verification`, `broad review`, `possible stall`, or
`recovery invoked`, with phase start, elapsed time, and last progress. Update
the user at least every 60 seconds during an active turn; stricter host rules
win. Bound agent waits and polls to preserve that cadence. If a role produces
no useful evidence at the first checkpoint, inspect its pane and tell the user
what is running. If it remains active without evidence at the next checkpoint,
inspect the pane's public scrollback and completion receipt before recovery.
Waiting for the user is never a stall. Elapsed time alone never proves one.
Track launch, first visible output, last useful evidence, last file change,
process status, current tool, and delivery. Recover only a failed,
disconnected, hung, or evidence-backed non-progressing role under the exact
identity/accounting rules. After two materially identical stalled command
attempts, never make an unchanged third attempt: narrow the check, inspect the
failure, use an existing focused/compile alternative, or record an
infrastructure boundary.

## Planning and size

1. Conduct manager/user discovery and use Explorer for factual paths,
   contracts, consumers, tests, contradictions, uncertainties, and decisions.
2. Interpret evidence and draft the file-level plan yourself with scope,
   architecture, edge cases, docs, verification, and exclusions.
3. Before plan review, classify exactly once:
   - **bounded:** one tightly coupled outcome; ordinary multi-file/layer
     traversal is not automatically broad;
   - **broad:** one coherent outcome with materially wide ownership/blast
     radius across platform, shared/public, build, release, or verification
     contracts;
   - **program-sized:** multiple independently reviewable outcomes or major
     subsystem/platform slices with materially long work.
4. For program-sized work, expose coherent slices, ownership, verification,
   rough elapsed range, uncertainty, and cost. Obtain an explicit sliced versus
   consolidated choice. Slices use bounded outcome matrices. Consolidated work
   remains sequential bounded Luna waves and receives one aggregate plan matrix
   from combined blast radius. Never silently create branches/releases/workflows
   or override a one-go choice. Reclassify after substantive scope change.
5. Have the retained plan reviewer return exactly `APPROVED`,
   `REQUEST_CHANGES`, or `NEEDS_REWORK`. Preserve every finding/disposition and
   revise/re-review until approval or the five-call stop. Then obtain exact-plan
   approval and separate implementation authorization.

## Authorized implementation and review

1. Ask Explorer for a bounded implementation capsule with outcome,
   classification, constraints, approved plan/snapshot, paths/contracts,
   acceptance checks, docs, ownership/protection, ignored artifacts, and risks.
2. Reconcile it yourself, then launch one retained Luna writer. The worker must
   preserve concurrent changes, stay within explicit ownership, and write
   focused tests that establish the intended causal boundary. For a bounded
   outcome, state that the approved plan is the execution specification:
   inspect only assigned paths and directly invoked helpers needed to implement
   and compile the change; do not reopen settled outcome, architecture,
   ownership, exclusions, test/documentation choices, or rejected alternatives.
   Name the task-specific high-risk invariants, then require the specified
   mechanism, prescribed focused checks, and a direct return. Apply the same
   contract to bounded continuations and accepted-finding repairs. If execution
   requires broader discovery or a changed decision, return
   `scope-expansion-request` instead of redesigning the plan.
3. After each coherent wave, inspect effective behavior and evidence, run diff
   hygiene plus the affected formatter/focused test before review, apply the
   repository documentation policy, and request only material Explorer deltas.
4. Consolidate routine failures. A material scope/product/architecture change
   pauses edits and returns through plan review, approval, and authorization.
5. Start fresh independent code review with `code_round=0`. Require exactly
   one terminal `APPROVED`, `REQUEST_CHANGES`, or `NEEDS_REWORK`. Malformed
   output consumes the attempted round. `NEEDS_REWORK` stops; `REQUEST_CHANGES`
   enters manager disposition. The manager adjudicates every finding and gives all accepted
   findings from a round to one consolidated Luna repair wave. Re-run only the
   invalidated verification matrix, then return to the same reviewer. Stop on
   approval, structural rework, or exhausted ordinary budget.

Do not add permanent integration/server/bootstrap/UI/screenshot/device harnesses
without explicit user authorization. Prefer existing helpers, focused tests,
targeted probes, and reported manual boundaries.

## Verification pacing and conformance

During implementation and ordinary repair, run focused behavior checks and
affected module/source-set/platform compiles from project configuration. Reuse
evidence only while relevant files, contracts, build inputs, and configuration
are unchanged; record every invalidation. Never repeat a broad matrix solely
because a review round is new.

Accept a focused test as causal evidence only when it would fail if the guarded
behavior were bypassed. For permission or early-return paths, assert the outward
result, make forbidden downstream work observable with a counter, spy, or
fail-fast fake, and assert zero calls or side effects. For visibility and route
gates, cover disabled exclusion/rejection and the enabled control when that
branch remains in production. Do not count a mock that independently returns
the expected denial, a compile-only check, or an assertion disconnected from
the production path. Prefer existing helpers; this rule does not authorize a
new integration harness, server fixture, simulator, emulator, or device run.

Write a verification receipt for every completed check: candidate Git/diff
identity, command or inspection, covered acceptance rows/platforms, relevant
inputs, result, elapsed time, and invalidation conditions. Before any later
gate—including an authorized release—reuse every still-valid receipt and rerun
only missing or invalidated dimensions. A release-metadata-only change gets
lightweight consistency and diff hygiene; rebuild only artifacts whose embedded
metadata changed. Record a reason whenever a full gate is repeated, and count
unnecessary conservative duplication separately in the final timing report.

After ordinary convergence, run exactly one applicable final matrix for the
candidate entering final verification. Bounded work uses the configured
proportionate plan matrix. Broad/project-wide work uses configured broad checks.
Sliced program outcomes use bounded matrices; a consolidated program uses one
aggregate plan-specific matrix across all affected outcomes/platforms. Run a
broad check earlier only when a broad contract itself changed and name why
focused evidence is insufficient. Empty/missing applicable configuration blocks
verified completion.

Then the manager checks every conformance dimension before Explorer
traceability/final verification: exact module/source-set/platform placement,
visibility, named docs/contracts, owned/protected paths, prohibited dependencies
or abstractions, preservation constraints, one documentation owner/no-doc
disposition, and presence/location/boundary coverage for every named test. All
must pass. Candidate defects use ordinary repair only while budget remains;
material plan divergence returns to plan authority. At `code_round==5`, an
unresolved manager divergence is incomplete and cannot borrow final repair.

Workflow structure or verification speed alone does not justify a module split.
Use existing module/source-set boundaries first. Any actual split requires a
separately approved measured architecture plan proving cohesive ownership,
acyclic direction, measured current scope, and material reduction.

## Fresh final gate

1. Request a no-verdict Explorer traceability packet.
2. Launch a fresh exact final verifier with authoritative paths/evidence only.
   Require exactly one `APPROVED`, `REQUEST_CHANGES`, or `NEEDS_REWORK`.
   `APPROVED` proceeds to the manager gate. A malformed result fails the gate.
   `NEEDS_REWORK` is structural and ends incomplete without consuming the
   dedicated repair. Only `REQUEST_CHANGES` may enter step 3.
3. On `REQUEST_CHANGES`, consume the one dedicated repair before delivery,
   adjudicate into one Luna wave, run invalidated focused checks and one fresh
   applicable final matrix, then require the retained code reviewer to return
   explicit `APPROVED`. `REQUEST_CHANGES`, `NEEDS_REWORK`, malformed output, or
   delivery failure from that recheck ends incomplete.
   Refresh every conformance dimension invalidated by repair; remaining
   divergence ends incomplete. Only then launch one second fresh verifier. Its
   `REQUEST_CHANGES`, `NEEDS_REWORK`, or malformed output ends incomplete;
   never grant a second cycle.
4. The manager rereads request/plan/diff, traces every requested behavior and
   platform, consumes fresh evidence, and runs only missing/invalidated
   configured dimensions. Apply project documentation policy and separate
   request verification, builds, tests, manual/device evidence, docs, and risk.
5. The manager alone declares completion. Stop at verified implementation by
   default. Require separate authority for Git integration or release.
6. Report a Luna-max quality assessment from observed ownership, review rounds,
   finding severity/repetition, repair regressions, manager corrections,
   documentation compliance, and retained-context behavior.

Stop for unavailable exact roles, unresolved decisions, unsafe ownership,
exhausted review budgets, failed dedicated repair, unresolved verification, or
new destructive/external/device/fixture authority.
