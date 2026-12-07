# OpenCode workspace deviation: partial safety candidate

This index was added during document normalization. The dated candidate claims below are historical, not current release or task-acceptance status.

- Task ID: opencode-workspace-drift-01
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

The candidate marks the workspace scope as unverified and displays worker
errors alongside partial results. For certain structured ACP event forms it
detects a suspected session/worktree change and fails the worker, retaining
the observable results. Detection is limited to a few static forms; it may
miss indirect, dynamic or unreported operations, and the notification may
arrive after an operation. It does not impose a filesystem sandbox and has not
been shown to detect the actual OpenCode 2.2.0 incident.

An independent reviewer identified two state races; their repairs were
re-reviewed. The reviewer later identified an opt-in probe factory parameter
issue, which was repaired. Final independent re-review found no reproducible
blocking finding within this limited-warning scope (91 passed, 2 skipped); it
did not verify actual OpenCode events or confinement. Regression after the
final implementation: 116 passed, 2 skipped across agent control, native
teams, multi-model teams and team UI. These are synthetic tests; the real
OpenCode/provider opt-in probe was not run. The candidate remains uncommitted,
not installed or published. Live formal-version three-worker verification of
the requested full containment fix remains pending.
