# Native successor recovery candidate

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

This candidate extends the existing console handoff preparation with a
durable native successor intent and receipt. A receipt unblocks the original
native worker and contributes its result to the mixed-team summary. An intent
without a receipt remains unknown and is never replayed automatically. The
executor is injected for synthetic verification; the console supplies no
native executor, so production handoff still only prepares files.

Independent functional review found that cleanup failure could be mistaken
for a successful receipt, and that a failed model request with confirmed
cleanup could unnecessarily retain the lease. Both were fixed and rechecked:
unconfirmed cleanup remains fenced in the current process; confirmed cleanup
with an uncertain result retains an unknown attempt without automatic resend.
The review reported 37 synthetic tests passed. Broader regression run before
the final cleaned-error refinement: 111 passed, 1 skipped. After that change,
focused regression: 41 passed. None used real provider credentials.

There is no verified isolated launcher or completed cross-restart global fence
for a native process whose cleanup is unknown. Pending or unknown task updates
are reported as unfinished, not replayed. The native process and real
three-provider workflow have not been run for this candidate. It is not
installed, merged, or released.

An isolation candidate is a separate least-privileged local Windows account
using its own native model authorization, while direct-model credentials remain
in the console account. It also needs an independent project/Git copy, private
ACLs, authenticated restricted IPC, cleanup and crash recovery. Different users
alone do not establish these properties. Microsoft's
[CreateProcessWithLogonW documentation](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createprocesswithlogonw)
describes launching in a specified account's security context; the required
launcher, permissions and end-to-end isolation tests are not implemented.
The prior automatic policy rejection of a synthetic AppContainer launch and an
independent security-review turn remains unresolved; no such activity was
retried.
