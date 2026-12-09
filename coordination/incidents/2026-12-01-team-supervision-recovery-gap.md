# Native team reassignment and restart recovery remain incomplete

- Incident ID: 2026-12-01-team-supervision-03
- Agent: historical author not recorded
- Task ID: team-supervision-03
- Phase: agent-control-center
- Severity: historical severity not recorded
- Category: capability_mismatch
- Status: OPEN
- Created At: 2026-12-01

## Summary

Recovery of uncertain native effects and identity isolation remain limited.

## What Was Attempted

See the dated investigation and candidate history below; later entries supersede earlier capability snapshots where stated.

## Exact Blocker

The required end-to-end isolation and safe handling of uncertain native effects are not established by the historical evidence below.

## Scope / Risk Impact

Do not represent a worktree or functional test as an OS or credential boundary; preserve uncertain work.

## Recommended Next Action

Continue the scoped task and validate any proposed boundary and recovery against its acceptance criteria.

The user requested live updates, native reassignment, and recovery after
interruption, followed by real console validation. A candidate can dispatch a
new text-only update while other work continues, but it cannot change a prompt
already executing inside an AgentSession. ACP cancellation is not implemented
or verified against the installed OpenCode; a cancellation request alone would
not prove that side effects stopped.

Native agents may have modified their worktree, other paths or external state.
The existing change listing omits ignored files and cannot establish complete
side effects or confinement. A stopped or crashed session has no durable
receipt proving safe retry and its Git worktree is not an OS sandbox. Native
reassignment therefore remains unimplemented; do not automatically rerun it or
claim that a successor received all work. Preserve the old worktree.

The team state is currently held by the console process and login session. A
metadata-only recovery-store prototype was evaluated with synthetic tests but
not integrated: without task content and results it cannot resume work. A real
recovery contract needs private bounded task/result storage, authenticated
owner/project binding, durable dispatch intent and receipts, unknown-state
handling after a crash, safe credential reacquisition, and independently tested
replay boundaries. Do not claim interrupted work is resumed by the present code.

The user requested real console validation after these capabilities are done;
do not claim or substitute a live complete-workflow validation before then.

## Candidate progress (2026-12-02)

An ACP cancellation candidate can direct an update to a running native worker
only after a matching cancellation or natural completion response; late new
permission requests are cancelled by the bridge. This preserves a partial prior
reply, but has not been tested with the installed OpenCode. The handoff
prototype was independently shown vulnerable to path replacement during source
reads. Its current API refuses all handoffs; this is not native reassignment.

The recovery candidate encrypts structured state under the Windows user account,
records bounded operation intents and receipts and exposes owner/project-bound
history. On reload unconfirmed work remains unknown; there is no resume path.
Free text may include sensitive data, same-account processes can decrypt it,
recent worker response checkpoints can lose roughly two seconds, only the most
recent 100 histories are discoverable, and 104 non-cleanup operations per run
are permitted to reserve capacity for cleanup. These are candidate limitations,
not evidence of successful process restart or actual-provider verification.

## Further candidate work (2026-12-02)

Direct-only recovery now has an OS run lease, a durable single claim and
per-worker intent/receipt. It retains prior results, uses saved credentials at
execution time and requires explicit acknowledgement before retrying unknown
direct work. Native unfinished work and unfinished updates remain blocked;
legacy records without a run lease cannot be resumed. The UI/API candidate is
not installed or published. Results still require review; a bounded summary
reports missing native work, but there is no automatic resumption of the complete
mixed team.

A Windows handle-relative handoff prototype supports only new untracked regular
files in restrictive cases. It does not cover tracked edits/deletions, all NTFS
metadata, concurrent same-account tree mutation or outside-worktree effects. It
is not connected to the console. One independent reviewer turn was stopped by
automatic policy review with the stated reason that the content was flagged for
possible cybersecurity risk. This is not an accepted independent review. Do not
claim native handoff or full end-to-end console verification is complete.

## Further candidate work (2026-12-03)

The native handoff research implementation now handles ordinary tracked edits,
deletions and additions by creating a separate new worktree. Existing targets
are not used for tracked replacement. Deterministic CRLF checkout cases are
supported for explicit attributes and the machine's core.autocrlf=true setting;
unsupported filters and ambiguous metadata remain refused. The independent
ordinary-function review reported 6 synthetic tests passed, including preserving
the old and failed target trees.
This is still not connected to ModelTeam, does not account for external side
effects or all NTFS metadata, and did not receive the previously blocked security
review. It must not be described as complete or installed as an automatic path.

When all direct workers have completed and a native worker remains incomplete,
the candidate can now produce a summary without redispatching direct workers.
It preserves the native unknown/blocked state and unfinished updates. If any
direct worker remains incomplete, summary-only refuses without consuming the
permanent recovery claim. Independent synthetic core and console-API tests
reported 3 passed; this is not real provider or native recovery validation.

## Native handoff core candidate (later 2026-12-03)

The resume core can prepare a fresh handoff only when a caller supplies the
confirmed-stopped original owned AgentSession. It records a durable intent and
receipt, retains partial target data on failure and does not rerun unknown
attempts. This is not wired to the production console, cannot authenticate the
original agent across a process restart, and never launches a replacement. The
native-only claim mode can be reattached, but does not change those limitations.

The bridge now filters native subprocess environment variables with common
secret names. This may break environment-key provider authentication and does
not prevent same-account access to credential stores or unknown secret names.
The UI and operator guide disclose these limits. Prior independent security
review was stopped by automatic policy; ordinary functional review and tests
do not establish isolation or authorize an unsafe live three-party run.

## Credential isolation investigation (2026-12-03)

The machine uses Windows Home; Windows Sandbox is unavailable, and the existing
WSL installation is not by itself a Windows credential boundary. A candidate
design runs the native agent under a dedicated low-privilege Windows account
with its own native model authorization, while direct-model credentials stay
with the console account. It requires a controlled process launcher, private
workspace ACLs, restricted console authentication and IPC, process cleanup, and
synthetic cross-account verification. Merely using a different account is not
proof; secrets in prompts or project files remain exposed to the worker. The
existing linked Git worktree shares its common Git directory; a future isolated
executor needs an independent repository copy or an equivalently verified Git
metadata boundary rather than write access to the original common directory. The
current non-elevated session and existing platform-managed accounts are not an
authorized or verified setup for this design. No system account, credential or
machine configuration was changed, and no isolation claim is made.
