# PR 25 scoped acceptance and outstanding work

The independently reviewed PR delivers supported OpenCode drift warnings,
owned-worker stop attempts, durable per-owner alerts and authenticated,
stop-state-bound acknowledgement. The local alert feature is complete within
that scope. This is not acceptance of the broader workspace-drift task.

On candidate commit `0f913ffb79a2d36bfb9fb7375814a05ab19b42ca`, an independent
reviewer found that alerts depended on successful loading of another console
page. The candidate was repaired to poll alerts independently after login,
with bounded request time, logout cancellation and stale-session protection.
The reviewer rechecked the repair and reported no further reproducible
blocking finding in scope. The independent UI tests reported 2 passed and 8
deselected. After the repair, focused Windows tests, including the real
OpenCode 2.2.0/local synthetic-provider probes, reported 42 passed and 88
deselected. An earlier broader Windows regression reported 175 passed and 2
skipped; see the alert delivery for scope and test limitations.

The original worktree incident remains OPEN and `opencode-workspace-drift-01`
remains IN_PROGRESS. The original drift cause, real-provider behavior and
appropriately controlled three-worker flow have not been demonstrated. No OS
confinement, complete event coverage, pre-operation prevention, external alert
delivery, or receipt by a person is claimed. A crash before recording may lose
an alert. GitHub had no reported CI checks or formal GitHub review at the
time of this review; independent local review and tests are recorded here,
not represented as GitHub checks or approvals.
