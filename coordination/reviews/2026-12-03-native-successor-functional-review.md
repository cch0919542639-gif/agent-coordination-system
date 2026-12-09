# Native successor candidate: independent functional review

This index was added during document normalization; it does not create a task acceptance or change the historical review below.

- Review ID: 2026-12-03-native-successor-functional-review
- Task ID: team-supervision-03
- Phase: agent-control-center
- Reviewer: independent reviewer; identity not recorded here
- Review Type: historical-functional
- Historical Result: limited functional review only; no task-board decision recorded in this document
- Reviewed At: 2026-12-03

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

Reviewed the candidate recovery core and controller with synthetic executors
and test data. This is a functional review, not an isolation or security
review, and no real provider or native agent was launched.

The initial candidate accepted a response even when executor cleanup had not
been confirmed. It could also release the run lease after an executor returned
without confirmed cleanup. The author changed this so a receipt requires a
completed cleanup signal with no cleanup failure; unconfirmed cleanup retains
the in-process lease and is exposed as a cleanup failure. The reviewer also
identified that an executor failure after confirmed cleanup was unnecessarily
treated as unconfirmed cleanup. The author added a durable `cleaned_unknown`
state: reattachment is allowed, but the affected attempt remains unknown and
blocked and cannot be sent again. The reviewer rechecked these changes.

Synthetic checks confirmed that a native receipt enters the summary, mixed
direct/native completion in either order produces one summary, stop preserves
the lease while execution is in flight, and an unknown attempt is not replayed.
Independent related regression: **37 passed** across
`test_team_native_successor.py`, `test_team_resume.py`,
`test_team_resume_runner.py`, and `test_team_handoff_api.py`.

Limits: the production API does not provide a native successor executor and
the default factory is disabled. Runtime identity and credential isolation are
not implemented or validated. An unconfirmed intent blocks reattachment to
its source, but durable global blocking across restart and other teams is not
implemented. Unfinished task updates are reported and remain unresolved; they
are not automatically replayed. Real mixed-team recovery, native-process
cleanup, provider calls, and three-way console delegation were not tested.
This review does not authorize enabling the native successor factory.
