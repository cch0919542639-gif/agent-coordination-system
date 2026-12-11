# OpenCode workspace deviation: containment unverified

- Incident ID: 2026-11-30-opencode-workspace-drift-01
- Agent: historical author not recorded
- Task ID: opencode-workspace-drift-01
- Phase: agent-control-center
- Severity: historical severity not recorded
- Category: capability_mismatch
- Status: OPEN
- Created At: 2026-11-30

## Summary

Observed work outside the assigned tree; OS confinement remains unverified.

## What Was Attempted

See the dated investigation and candidate history below; later entries supersede earlier capability snapshots where stated.

## Exact Blocker

The required end-to-end isolation and safe handling of uncertain native effects are not established by the historical evidence below.

## Scope / Risk Impact

Do not represent a worktree or functional test as an OS or credential boundary; preserve uncertain work.

## Recommended Next Action

Continue the scoped task and validate any proposed boundary and recovery against its acceptance criteria.

During an authorized three-worker task, the console provisioned a worktree at
f9b05b1, while OpenCode reported and wrote a test in a separate older 77394cb
worktree. The assigned worktree remained unchanged and the team summary did not
establish the discrepancy. No credential or private transcript was inspected.

The current ACP bridge starts the native process and session in the assigned
directory but cannot impose an OS boundary. The deployed UI only lists changes
in the assigned tree. OpenCode documents worktree/session-move operations that
do not always request permission; shell path checks are best effort. There is
no evidence yet that the locally installed 2.2.0 emits a complete, timely ACP
event for the observed operation. A limited event-warning candidate is under
review; it cannot prove or enforce exclusive workspace access.

## Strict isolation investigation (2026-12-01)

Windows 11 Home does not provide Windows Sandbox on this machine. AppContainer
is a possible OS boundary, but compatibility with OpenCode, its child processes,
ACP transport and provider access is unproven. An attempted synthetic
AppContainer profile/process/cleanup test was rejected before execution by
automatic policy review with only "blocked by policy"; no temporary profile,
directory or ACL changes were made. WSL Ubuntu started and basic user and mount
namespaces were created, but a private tmpfs mount probe did not complete within
10 seconds and the investigator stopped only that probe. Windows drives are
visible by default, so WSL alone is not confinement. Existing WSL configuration
was not changed. No real credentials or private transcripts were inspected.

The isolated worker must use an independent copy rather than a Git linked
worktree sharing its common Git directory. Acceptance requires both successful
in-scope work and denied out-of-scope read/write/delete attempts, including
child processes and link escapes, followed by real ACP and team verification.
The existing warning-only candidate is not this boundary. Do not label or ship
it as isolation; the strict fix and live verification remain outstanding.

## Scope update (2026-12-11)

The user selected lightweight detection, stopping the affected worker, and
human review instead of requiring an OS sandbox for the workflow. Do not claim
confinement; actual event coverage and live team behavior still require
verification. See `coordination/delivery/opencode-workspace-drift-2026-12-11.md`.

Subsequent local-provider testing observed a real OpenCode 2.2.0 ACP outside
location in an in-progress tool update and confirmed cleanup of the owned Job.
This does not reproduce the original worktree change or establish that the
operation was prevented, nor that no work exists outside the Job. The incident
remains open; human notification and acknowledgement are still a plan.
