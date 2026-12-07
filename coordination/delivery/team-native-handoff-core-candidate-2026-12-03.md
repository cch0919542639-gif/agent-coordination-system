# Native handoff and recovery core candidate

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

Native handoff can prepare a separate worktree only when the original owned
AgentSession is supplied and its cleanup is confirmed. A durable intent is
written before preparation; receipt records the target, and failed or unknown
attempts are not automatically retried. Existing source and failed target are
retained. The caller must bind the AgentSession to the original team and worker;
the core does not prove that binding itself. A native-only claim retains its mode
for reattachment. The candidate does not launch a replacement native agent.

The handoff helper supports a limited set of tracked edits/deletions/additions,
including new nested directories. An independent ordinary-function check passed
6 tests; it did not repeat the previously rejected security-review activity.
Cross-process interrupted native work without verified stop evidence stays
blocked. The candidate console API and UI can request handoff preparation for
the original team and owned worker in the same authenticated session. This
preparation does not create or start a replacement agent, and is not automated
reassignment. It cannot reconstruct stop evidence after the old session ends.

An independent functional review checked session binding, stopping during
preparation, and prevention of premature summary using synthetic tests (9
passed). It found the missing replacement startup and a misleading summary
status; the latter was corrected and covered by a UI regression test. This was
not an independent security review and did not validate real credentials.
The reviewer rechecked the final neutral status wording. Broader synthetic
regression: 101 passed, 1 skipped; the final wording change also passed its
focused UI regression separately.

Native bridge subprocess environment now excludes common secret-name patterns.
An owned synthetic child test verified the child did not inherit a synthetic
API key while retaining PATH. Environment-based native provider authentication
may stop working. This is not same-account identity isolation: arbitrary-named
secrets, configuration files, Windows Credential Manager and network access
are outside the guarantee. The UI and guide disclose this limitation.

Related synthetic regression: 92 passed. This does not verify real provider
authentication or real three-party delegation. The earlier automated policy
review stopped an independent security-review turn as possible cybersecurity
risk; that review remains incomplete. No install, merge or release was made.
