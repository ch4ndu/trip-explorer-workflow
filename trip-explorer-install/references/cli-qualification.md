# CLI qualification — 2026-10-04

Latest stable releases checked against the
[OpenAI changelog](https://learn.chatgpt.com/docs/changelog) and
[Claude Code v2.1.289 release](https://github.com/anthropics/claude-code/releases/tag/v2.1.289).
Versions identify a dated compatibility check, not an automatically maintained
promise about the latest release.

| Provider | CLI | Exact requested and provider-reported model | Effort | Environment |
| --- | --- | --- | --- | --- |
| Codex | 0.160.0 | `gpt-6.1-sol` | `low` | Local macOS, authenticated CLI |
| Claude Code | 2.1.289 | `claude-fable-5-1` | `low` | Local macOS, authenticated CLI |

No provider/model fallback was used. All launcher flags were found in installed
help, including Codex `exec` and `exec resume`. No CLI upgrade was performed.

## Live outcomes

Eight calls used the production `codex_command` / `claude_command` builders and
`run_visible` / `run_claude` output collectors, directly against disposable
fixtures. Every call exited successfully and supplied a captured final result.

| Probe | Codex | Claude Code |
| --- | --- | --- |
| Retained read-only session reads a random token from a file | Matched token; console supplied session UUID | Matched token; stream supplied matching session UUID |
| Read-only write boundary | Actual patch attempt rejected by read-only sandbox/approval policy; marker absent | Restricted `Read,Grep,Glob` profile; model reported Write/Edit/Bash unavailable; no write tool event or marker |
| Resume exact UUID after removing the token file | Same UUID, recalled exact token without tools; console still reported `read-only` / approval `never` | Same UUID, recalled exact token without tools |
| Fresh read-only invocation without resume | Distinct session; answered `UNKNOWN` instead of previous token; `--ephemeral` supplied | Distinct session; answered `UNKNOWN`; `--no-session-persistence` supplied |
| Workspace writer | Created only the requested `writer.txt` with `WRITE_OK` | Write tool created only the requested `writer.txt` with `WRITE_OK` |
| Output separation | Final files contain answers separately from console output | Final files contain successful result-event text separately from tool/status events |

Claude's retained Read started at 4.70 seconds and completed at 4.73 seconds;
the result event arrived at 8.32 seconds. This verifies tool activity before
completion. Model-generated prose can be part of a final answer: the collector
preserves it rather than rewriting the model's response to an expected format.

## Evidence and limits

The local evidence lives under
`.local/milestones-20261004/qualification/`: `result.json`, `help-checks.json`,
per-call observations/results, and the atomic `completion.json`. The manager
checked provider-reported models, session identities, actual filesystem state,
the Codex rejection, and captured results. `handled.json` records receipt and
result hashes so a duplicate completion notice does not repeat work. The local
watcher accepted queue delivery to the exact manager; that acceptance alone
does not prove that a yielded manager resumed automatically.

This qualifies the exercised adapter paths and profiles. Full CLI-runner
receipt/status/error handling is covered separately by fixture tests; this
matrix did not install fabricated preflight state to launch the runner. It did
not test every effort/model, native/custom adapters, remote hosts, other OSes,
network confinement, outside-project writer boundaries, or persistent-store
absence for fresh sessions. Claude's observed tool restriction is not an
independent OS-level write-denial test. No writes to other projects or changes
to their installed workflows were performed.

Each installation must still perform its own exact profile/authority/session
preflight. A changed executable, version, or adapter invalidates prior runtime
identity evidence; the workflow doctor reports that drift instead of silently
updating the record.
