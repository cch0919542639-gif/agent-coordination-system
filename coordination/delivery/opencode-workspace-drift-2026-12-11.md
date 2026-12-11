# Workspace drift: follow-up evidence (2026-12-11)

- Task: `opencode-workspace-drift-01`; status remains **IN_PROGRESS**.
- Base: `9c914a86de45a594278c0e60264321167a0a126b`; isolated development worktree `codex/workspace-drift-recovery`.
- Host: Windows 11 Home/Core build 26300, Python 3.12.10, desktop OpenCode CLI `opencode v2.2.0`. No live provider was used.

The existing guard only observes specific static workspace-move tool identifiers and Code Mode calls in ACP tool notifications for the owned session. The added regression cases cover the `name` field and a static tool-call update, as well as non-tool and quoted-text negatives. They do not demonstrate that OpenCode 2.2.0 emits the incident's actual event, or detect wrapped, indirect, dynamic, unreported, or ordinary external file operations. Notifications may arrive after the operation. The native bridge's automatic permission behavior is not an OS boundary or evidence of per-operation human approval.

## Disposable negative control

A same-account Python process was started with its working directory in a fresh temporary `inside` directory, adjacent to a fresh temporary `outside` directory. The process successfully wrote inside, read and overwrote an outside synthetic sentinel, deleted it, and spawned a child which wrote a second outside synthetic file. All files were temporary and contained only synthetic text. This demonstrates that the tested working-directory configuration is not a file-access boundary; it is not a test of OpenCode or a proposed sandbox, and does not establish any containment.

Prior AppContainer profile/process/cleanup probing was rejected before execution by automatic policy review with the reason `blocked by policy`. No attempt was made here to bypass that rejection or alter host permissions. Windows Sandbox is unsupported on this Home edition; WSL visibility of Windows drives and the previous incomplete mount probe do not establish isolation either.

## Independent security review

An independent reviewer inspected the added tests and existing guard and ran
`test_agent_control.py -k workspace_move`: **8 passed, 74 deselected**. The
reviewer found no new security defect in the test-only changes, but identified
the missing OS boundary and real ACP evidence as blocking task acceptance. The
unit tests stub cleanup, so they do not prove actual worker termination. This
is a scoped review of the partial candidate, not approval of the task.

The final combined run of `test_agent_control.py`, `test_model_team.py`, and
`test_team_native.py` with a fresh external pytest base directory reported
**126 passed, 2 skipped**. The initial run using pytest's default temporary
directory failed setup with Windows access denied; no permissions were changed.
The skipped cases and the synthetic suite do not verify a real provider, the
three-worker live path, or OS confinement. `git diff --check` passed.

## Remaining acceptance work

User direction later on 2026-12-11 selected lightweight detection, stopping the affected worker, and human review instead of requiring OS sandboxing. An OS boundary remains necessary before making any confinement claim, but is no longer a prerequisite for the requested warning workflow. Verify actual OpenCode ACP behavior and appropriate live three-agent behavior separately; preserve the open incident until its scope is accepted.

## Lightweight candidate

In addition to the previously supported static workspace-move signals, the
candidate observes ACP tool-call `locations` containing explicitly reported
absolute paths lexically outside the assigned tree. It marks the affected
worker failed, requests owned-process cleanup, and presents a fixed warning
in the console. Failed or unconfirmed cleanup is reported separately. Other
workers and summary processing may continue. The console provides no verified
push, named-recipient routing, or acknowledgement of human receipt. This
metadata-based observation cannot guarantee all deviations will be detected or
prevent operations already performed; symlinks, junctions, relative and
unreported paths are not resolved or monitored. Actual OpenCode 2.2.0 event
coverage and live three-agent behavior remain unverified.

An independent security reviewer identified two issues during review: missing
warnings for some unconfirmed stops, and Windows rooted paths without a drive.
The candidate was amended and independently re-reviewed; no further blocking
defect was found within this limited scope. The reviewer's focused synthetic
run reported **16 passed, 89 deselected**. The tests use Job substitutes and
do not prove actual worker or child-process termination. A crash before the
team persists the deviation can lose its alert.

After the review fixes, the scoped synthetic suite `test_agent_control.py`,
`test_model_team.py`, and `test_team_native.py` reported **131 passed, 2
skipped** on Windows using a fresh external pytest base directory.

## Real OpenCode follow-up

Using the installed `opencode v2.2.0`, two opt-in Windows tests passed with
fresh temporary configuration and synthetic files. One injects a synthetic
location event into the real console session and checks the owned processes'
identities after cleanup. The other starts a loopback-only synthetic model
provider, uses a temporary copy of the bridge with its model configuration
changed to that provider, and requests a fixed `read` of a synthetic outside
file. The actual OpenCode emitted a `tool_call_update` with status
`in_progress` and an outside location; the existing guard marked the session
failed and stopped the owned Job. The test observed at least two owned
OpenCode executable images, checked retained process identities and confirmed
the Job reported zero active processes after stopping.

The local provider received the synthetic model request. This is not proof of
complete network isolation, absence of other credential sources, or the role
of each same-named process, and does not rule out activity outside the owned
Job. The event was already in progress, so this does not show prevention of the
read. It does not reproduce the historical worktree change, a real provider,
outside writes/deletes, or a three-agent workflow. The temporary bridge model
configuration differs from production, though the production bridge and guard
logic are otherwise used. No real model request or private data was deliberately
sent by the test.

An independent reviewer checked the tests and the proposed human notification
design, requested stronger process-name and Job-accounting assertions, and
found no further blocking issue within this limited scope. See
`workspace-drift-human-notification-plan-2026-12-11.md` for the unimplemented
notification and authenticated acknowledgement design.

Final Windows regression with both opt-in real-process probes enabled:
**133 passed, 2 skipped** across `test_agent_control.py`, `test_model_team.py`,
and `test_team_native.py`, using a fresh external pytest base directory.
