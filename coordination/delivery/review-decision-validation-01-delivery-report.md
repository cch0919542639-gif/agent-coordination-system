# Delivery Report

- Task ID: review-decision-validation-01
- Agent: ORCHESTRATOR
- Phase: agent-control-center
- Status: REVIEW

## Acceptance Criteria Coverage

Formal review metadata requires exactly one canonical top-level decision before
the first section. Explicit `historical-functional` notes carry no task-level
decision; duplicate, invalid, misplaced and conflicting fields are rejected.
Nine historical records now use that explicit marker. Their narratives and all
existing task decisions remain unchanged. An integration test verifies the
runtime's dependency check refuses a historical note and accepts a formal
accepted decision. Independent review is pending.

## Changed Files

- `scripts/validate_coordination_files.py` and
  `tests/scripts/test_review_decision_validation.py`.
- Nine historical records under `coordination/reviews/`.
- This task card, delivery, incident, evidence, progress and decision records.

## Validation Steps Performed

- Focused validator, profile-aware validation and profile end-to-end suites:
  **50 passed** on Linux with an external pytest basetemp.
- `python scripts/orchestrate.py validate`: passed.
- Expanded run adding `tests/scripts/test_parallel_runtime.py`: **57 passed,
  18 failed**. Seventeen failures show the resource breaker refusing work;
  the competing-process test also observed no admitted process. The resource
  sampler explicitly refuses non-Windows platforms. Full output is retained at
  `coordination/evidence/review-decision-validation-01/linux-expanded-tests.log.gz` (lossless gzip).
  This expanded run is not a clean regression or Windows verification.
- `git diff --check` flagged trailing whitespace in the original pytest log;
  the complete log is retained losslessly as gzip, after which the staged diff
  check passed.
- Follow-up using a test-only synthetic healthy resource sample on Linux:
  `test_parallel_runtime.py -k 'not native_competing_admissions'` reported
  **22 passed, 3 failed, 1 deselected**. The remaining failures exercise the
  native mock launcher, which explicitly refuses non-Windows platforms. Two
  tests then expected effects of a launch that had already been refused. The
  adapter and complete output are retained under
  `coordination/evidence/review-decision-validation-01/` as
  `linux_resource_test_plugin.py` and `linux-synthetic-resource-tests.log.gz`.
  This substitution tests neither real resource sampling nor Windows Jobs.

## Known Residual Risks

The change modifies a shared validator and requires independent review. Native
Windows runtime tests, OS confinement and credential isolation were not verified.
The seven previously pending task decisions were not made or changed. The
historic note marker does not authorize a task or satisfy an accepted dependency.

## Windows continuation (2026-12-09)

On Windows, a follow-up found that `local_agent_loop.accepted` searches for the
literal accepted decision anywhere in a review. A historical note containing an
indented accepted decision could therefore pass the original validator and be
mistaken for acceptance. The validator now rejects that literal in historical
notes. A regression exercises the actual local-loop acceptance path and verifies
that bypassing validation reproduces the false acceptance. No task decision was
created. Independent review of the updated candidate remains pending.

The first Windows pytest attempt failed during fixture setup because the default
`pytest-of-angel` temporary directory denied access; using fresh dedicated
basetemp paths resolved that environment problem. On the initial candidate the
validator, profile and parallel-runtime suites passed 76 tests natively. After
the validator repair, those suites passed 77 tests; a final focused run including
the additional local-loop integration test passed 21. Coordination validation
passed.

The 22-file Windows team, recovery, handoff and console regression listed in
`PROGRESS.md` passed 224 tests with one skip, without the Linux substitution
plugins. This is not evidence of live providers, OS confinement or credential
isolation. The initial added substring test failed because its synthetic file
ended without a newline; the guard was broadened and the test subsequently
passed. The failed attempt is not counted as a clean run.
