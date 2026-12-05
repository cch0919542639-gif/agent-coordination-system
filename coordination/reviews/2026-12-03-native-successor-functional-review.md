# Native successor candidate: independent functional review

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
