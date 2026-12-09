# Team base and summary candidate

This index was added during document normalization. The dated candidate claims below are historical, not current release or task-acceptance status.

- Task ID: team-base-summary-01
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

The local candidate provides explicit HEAD or locally recorded origin/main base
selection with SHA confirmation and ref rechecks. It bounds summary output,
retries once only for an explicit length termination, and identifies partial
summary input. Other provider finish reasons no longer masquerade as length.
The earlier real finish reason cannot be recovered from the old classification.

Regression: model team, direct bridge, native team, team UI and agent control
tests: 145 passed, 2 skipped, using isolated fixtures. Review findings and their
repair are recorded in review-team-base-summary-01.md.

Live candidate verification: the UI selected D:/codex work local origin/main
f252905c291ec3f92e43088fa1031afc4ec9e7a5; DeepSeek, Agnes AI and OpenCode all
completed and the summary succeeded. Independent local inspection confirmed
the native workspace HEAD equals that SHA, its sole untracked test file has
the expected bytes, and the original checkout remains at 77394cb without that
file. This successful live run did not trigger the length-only retry; that path
was validated with isolated synthetic tests. No release or merge is claimed.
