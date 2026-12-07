# Restart fence and resumed updates: independent functional review

This index was added during document normalization; it does not create a task acceptance or change the historical review below.

- Review ID: 2026-12-04-recovery-fence-update-review
- Task ID: team-supervision-03
- Phase: agent-control-center
- Reviewer: independent reviewer; identity not recorded here
- Review Type: historical-functional
- Historical Result: limited functional review only; no task-board decision recorded in this document
- Reviewed At: 2026-12-04

## Summary

The dated review narrative below is authoritative for the reviewed candidate and its limits.

## Findings

See the original findings and rechecks below.

## Required Changes

See the original findings and any remaining limitations below; this index adds no new review decision.

## Scope Compliance

The review scope is limited to the candidate and checks described below; it does not establish task-wide acceptance.

## Validation Check

See the original review narrative below for test results, omissions, and timing.

## Accepted Artifacts

No task-level acceptance is recorded by this index. The artifacts examined are identified in the historical narrative below.

## Historical review

Scope: current candidate console lifecycle marker, Windows-user shared fence,
synthetic interrupted-update resume and the queued-to-paused stop transition.
No native agent, provider, credential, private transcript or previously
rejected security activity was used in this review.

Findings fixed and rechecked:

- A legacy permanent recovery claim omitted previously unsent queued updates.
  Reattachment now adds them only while the summary is pending; a previously
  sent or uncertain summary is not reopened. Existing attempt intents and
  receipts are preserved. The independent regression is
  `tests/scripts/test_resume_updates_review_1204.py`.
- Update failures were attributed to summary instead of the update. Missing
  credentials and provider 429 now have update-specific safe categories.
- Summaries containing many update results could exceed the intended request
  budget. Workers and updates now share one bounded prompt budget.
- A native team stopping or cleaning up was treated as an active exemption
  to the fence. It now remains blocked until cleanup is confirmed.
- If one of the local and shared cleanup receipts was committed and the other
  temporarily failed, retry could not complete. Receipt completion is now
  idempotent while missing or invalid markers still refuse.

The final independent synthetic integration run passed **48 tests**:
`test_native_restart_fence.py`, `test_team_supervision.py`,
`test_team_resume_api.py`, `test_team_handoff_api.py`,
`test_resume_updates_review_1204.py`, and `test_resume_updates.py`.
It covers lost process ownership, distinct state directories sharing one
synthetic Windows-user store, stopping and confirmed cleanup, store failures,
ordered updates, unknown results, interrupted update migration, and summary
coordination. An earlier run had seven regression failures because the shared
test console fixture did not provide the newly required recovery factory;
the fixture was updated and the final run passed. A later run observed one
Windows file-use failure while its test file was being edited concurrently;
the stabilized test passed in the final run.

Limits: the shared store is per Windows user, not machine-wide across distinct
Windows accounts. Earlier activity recorded only in a different legacy state
directory cannot be discovered retroactively; an older console or an external
agent that does not use this shared journal is not fenced. A receipt lost after real cleanup
can conservatively block later work, and no reviewed operator-clear workflow is
provided. The production API still does not inject a native successor executor;
automatic native handoff execution is unavailable. Updates resumed here are
provably unsent general text updates; targeted native updates and unknown work
are not replayed, and a text response is not proof of file or tool work. The
functional checks do not establish identity/key isolation, verify real process
cleanup or constitute a live three-provider console run.
