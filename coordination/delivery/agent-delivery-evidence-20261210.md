# Delivery Report

- Task ID: agent-delivery-evidence-20261210
- Agent: Codex
- Phase: agent-control-center
- Status: independently reviewed candidate

## Acceptance Criteria Coverage

This user-directed delivery is a separate visibility improvement. It does not
change the existing `opencode-workspace-drift-01` card or close its incident;
that task still owns real deviation verification and OS isolation. Controller
snapshots distinguish not collected, collected, failed and unknown/stale;
collection has a timestamp and remains an observation, not proof of confinement.
Worker reports and the model summary explicitly remain unverified. Historic
records without these fields remain unknown; no recovery schema was expanded.

## Changed Files

- `web/model_team.py`, `web/static/app.js`, `web/static/index.html`
- `tests/scripts/test_team_delivery_evidence.py`,
  `tests/scripts/test_model_team_ui_review.py`
- `docs/operations/agent-control-center-guide.md`, this report and `PROGRESS.md`

## Validation Steps Performed

- Windows Python 3.12 affected team/native/UI/model/recovery/local-loop regression:
  122 passed, 1 skipped. The skip is the explicit opt-in real OpenCode probe.
  Subsequent changes were limited to UI warnings and character escaping; the
  final affected UI, delivery-evidence and cleanup regression passed 8 tests.
- Final `node --check web/static/app.js`, coordination validation and diff check
  passed. Tests used isolated synthetic data and no real provider or key.
- Independent security reviewer accepted the final visibility scope after
  identifying and rechecking cancellation/cleanup races, stale render caching,
  missing/failed states, unverified model summaries and bidi/DEL/C1 filenames.
  The reviewer's final focused suite passed 8 tests; board validation and diff
  check passed. Their earlier broader 52-pass/1-skip run preceded final UI edits.
- Earlier attempts exposed test fixture import and cleanup-fixture failures;
  those were repaired and the affected tests rerun. No failure is counted as a pass.

## Known Residual Risks

The observation excludes ignored files and writes outside the assigned worktree;
it can become stale immediately and is not an OS or credential security boundary.
Agent claims are not tested or accepted by this feature. The real OpenCode probe,
live provider operation and visual browser interaction were not run. The scoped
security review is not an independent review of full OS confinement or a release
authorization. No task card or unrelated review decision was changed.
