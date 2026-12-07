# Native auto-handoff candidate: cross-restart validation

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

Task: `team-supervision-03`. Candidate base: `f9b05b1e8c8909fbe148f75fba311800173805ce`.

The candidate adds explicitly acknowledged replanning, durable native stop
proof, serialized automatic native handoff for eligible unsent work, and
clearer recovery status. Unknown native outcomes remain blocked. See
`coordination/reviews/2026-12-05-auto-native-handoff-review.md` for independent
functional review and the issues fixed during review.

Validation: 51 integrated synthetic tests passed; the reviewer reported 16
independent synthetic tests passed; the subsequent focused queue/UI run passed
3. `node --check web/static/app.js` passed. The default pytest temporary
directory had a permission error; separate test directories were used.

In the candidate console a synthetic mixed team was stopped during planning,
with no native prompt and complete native stop receipts. The console was
restarted before the user logged in and initiated acknowledged replanning and
native recovery. Without using the manual handoff button, a new OpenCode
worktree was prepared and its successor executed. DeepSeek, Agnes, OpenCode,
and the summary returned responses; cleanup was confirmed. An independent local
check found the target at the base above, with only an untracked
`restart-auto-test.txt` containing the exact bytes `RESTART-AUTO-20261205`.
The summary described the file result as a worker claim, not its own check.

Limits: this validates one unsent-native cross-restart case, not automatic
replay of unknown native effects, operating-system sandboxing, or key isolation.
The original planning request was unconfirmed and replanning may have incurred
another charge. Existing unrelated and prior candidate changes are intermingled
in the dirty checkout; integration must select the reviewed dependency set and
preserve other work. No candidate commit, merge, push, or release has occurred.
