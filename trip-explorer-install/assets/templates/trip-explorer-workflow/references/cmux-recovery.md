# cmux access and workspace recovery

Run `cmux_observer.py --mode auto probe` before selecting the route (use the
configured mode instead of `auto` when different). This read-only command reports
executable, exit code, bounded stderr, timeout or socket access evidence, and
workspace context. `cmux-access-denied` means blocked access, not missing cmux;
`cmux-connection-failed` does not by itself prove a stopped server or ACL denial.
For a blocked probe, use the host's approval mechanism for one read-only probe
outside the sandbox when permitted. Never bypass a denial or change cmux access
settings as automatic recovery. If that succeeds, subsequent observer operations
need the same approved execution path; child roles retain their configured sandboxes. If it still fails,
record both results and use the supported direct-role fallback only when no role
delivery is unresolved. Do not retry a launch whose delivery is ambiguous.

A daemon-backed tool may have neither cmux process ancestry nor its terminal
environment even when the user starts in cmux. Its `cmuxOnly` access policy can
therefore still reject a host-side connection. Preserve the originating workspace
from `CMUX_WORKSPACE_ID` or a previously verified task ledger and pass it explicitly
with `start --workspace` across execution boundaries. Never guess it from the
currently focused workspace. Without that context, startup returns
`workspace-required`; recover the original target or use direct-role fallback.
Use `start --new-workspace` only when a separate workspace is intended. Missing
hook variables, including hook-disabled sessions, no longer create one implicitly.

For a daemon blocked by `cmuxOnly`, offer the documented same-user setup:
`automation.socketControlMode: "automation"` in `~/.config/cmux/cmux.json`.
This permits other processes of the current macOS user to control cmux, so obtain
explicit approval before changing it. Back up the file, preserve unrelated
settings (including Codex hooks), reload, and require both `cmux ping` and the
observer probe to succeed through the approved host execution path. Do not use
`allowAll`, disable the agent sandbox, or restart active terminals automatically.
If context was lost, inspect live workspace/surface metadata to establish the
exact task target; ask when ambiguous. Save the verified workspace in the ledger
and pass it to `start --workspace` and every role launch. Directory or focus alone
is insufficient when multiple tasks share a workspace.
