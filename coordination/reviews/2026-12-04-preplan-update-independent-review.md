# Pre-plan update recovery: independent functional review

The live candidate encountered a stopped mixed team whose planner had not yet
returned assignments. All worker tasks were empty and a general update was
provably still queued. The previous resume constructor refused the empty worker
selection even though the update was eligible to run independently.

The candidate permits an empty selection in native mode only when the planner
is direct, a native worker is present, no worker has a task or completed phase,
and the first unfinished update is a non-targeted paused update. Review checked
that this condition does not consume a permanent claim for an earlier unknown
update, a native-targeted update, or a partially planned team. The UI now
identifies that the original worker selection remains empty and that the
original assignments are not automatically recovered.

Independent synthetic tests checked that the update executes once, receives a
durable receipt, is not resent on reattachment, leaves workers blocked, and does
not start a summary. The review regression ran `test_resume_preplan_independent.py`,
`test_resume_updates.py`, `test_team_resume.py`, `test_team_resume_api.py`, and
`test_model_team_ui_review.py`: **46 passed**. No real credential, provider,
native process, or previously rejected security activity was used.

Limits: this is update-only recovery, not restoration of the original plan or a
native successor. Its permanent claim fixes the empty worker selection. Live
candidate verification and the user's requested broader mixed-team recovery are
separate checks; this review does not establish key isolation.
