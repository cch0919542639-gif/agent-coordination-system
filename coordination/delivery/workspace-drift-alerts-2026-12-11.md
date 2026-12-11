# Workspace drift alerts: candidate delivery

The team-starting administrator is the responsible owner for a local alert.
On a supported OpenCode deviation, a pending path-free alert is recorded in the
private recovery database, the owned process is stopped, and the stop outcome
is recorded. The original team and native-successor paths install the handler
before the AgentSession thread starts. A recording failure is shown as a
degraded state and retains the native cleanup fence; cleanup is still attempted.

The authenticated owner can see outstanding alerts after login and acknowledge
the exact observed stop state. The database retains the actor, time and state
for each acknowledgement; a changed stop state becomes outstanding again.
Acknowledgement does not resolve the incident or restart work. The API requires
administrator role, owner/project partition and CSRF; no external notification
is sent. Pending alerts can be acknowledged as pending after restart without
claiming the worker stopped.

Independent security review found and prompted fixes for handler startup races,
pending-state acknowledgement races, hidden old outstanding alerts, and
combined persistence/cleanup failures. The reviewer found no remaining
reproducible blocking issue within the scoped candidate. Tests include an
opt-in real OpenCode 2.2.0 run with a synthetic local provider, real ACP
outside-location update, owned Job stop, and alert retrieval after reopening
the test database; its directory-privacy check is a test substitute.

The Windows regression across alert, agent, team, native executor, native
update, delivery-evidence and recovery-integration tests reported **175 passed,
2 skipped**, with the two opt-in OpenCode process tests enabled. After the
final alert insert-existence check and team integration-test refinement, the
affected alert/team tests were re-run: **11 passed, 17 deselected**. The
independent reviewer separately repeated those 11 tests and found no new
blocking issue. `git diff --check` passed.

Known limits: not a sandbox, events may arrive after an operation or omit it,
crash before durable alert creation can lose the alert, and filesystem stalls
can delay stop despite the bounded SQLite lock wait. Only the owner's logged-in
console displays the alert; no external delivery or human receipt is assumed.
The original worktree incident and real-provider/three-worker acceptance remain
open; do not interpret this review as task-wide acceptance.
