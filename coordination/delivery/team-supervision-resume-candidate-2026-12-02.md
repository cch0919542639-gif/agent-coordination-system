# Direct recovery candidate and native handoff prototype

This index was added during document normalization. The dated candidate claims below are historical, not current release or task-acceptance status.

- Task ID: team-supervision-03
- Phase: agent-control-center
- Agent: historical author not recorded here
- Status: historical candidate evidence; see current task board

## Acceptance Criteria Coverage

See the historical candidate scope and limitations below; this report does not itself establish complete task acceptance.

## Changed Files

The original report does not provide a complete per-file manifest. Inspect the associated candidate commit and task scope before relying on file-level provenance.

## Validation Steps Performed

See the original narrative below for reported tests, live checks, and their limitations.

## Known Residual Risks

See the original narrative below; later progress records may supersede historical implementation status without erasing earlier limits.

## Historical delivery

The candidate adds per-run OS leases, durable recovery claims and attempts,
and UI/API controls for selected direct text workers. Completed source results
remain in the encrypted source record; a missing attempt receipt is unknown and
is not automatically resent. Selected workers use credentials retrieved from the
local credential store and the UI explicitly discloses potential repeat charges.
Native unfinished work, unfinished updates and old runs without a lease remain
blocked. This does not constitute a complete mixed-team resume. The candidate
now attempts a bounded, separately
journaled summary once the selected direct attempts have receipts; the prompt
explicitly names unresolved native workers and updates. Reattached claims only
dispatch pending attempts; receipt and unknown attempts are not sent again.
Completed recovery controllers must be closed by the operator.

The separate Windows handle-relative native handoff research prototype is not
connected to the console. Its own synthetic suite reported 8 passed for its
restricted new-untracked-file case; it does not transfer tracked changes or
deletions and cannot prove preservation of all NTFS metadata, snapshot isolation
from the same account, or outside-worktree effects.

Relevant non-handoff regression reported 232 passed and 2 skipped. Later focused
API/runner/UI tests reported 7 passed. An independent reviewer completed some
synthetic lease and path tests, but a subsequent independent-review turn was
rejected by automatic policy review as possible cybersecurity risk. The security
review is incomplete; no release, installation, real provider validation or
three-party console run has occurred. See the recovery-gap incident.

Further independent functional review reported 7 passing synthetic tests for
safe error labels, reload/stop, reattachment and summary state; it did not
repeat the review turn rejected by automatic policy. Native handoff is still
unconnected and cannot transfer tracked edits/deletions or guarantee metadata.
The subsequent related non-handoff regression reported 243 passed, 2 skipped.
