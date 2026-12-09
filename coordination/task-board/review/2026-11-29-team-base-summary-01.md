---
task_id: team-base-summary-01
phase: agent-control-center
status: REVIEW
owner: ORCHESTRATOR
reviewer: INDEPENDENT
priority: high
dependencies: []
allowed_scope:
  - web/**
  - tests/scripts/**
  - docs/operations/agent-control-center-guide.md
  - coordination/task-board/**
  - coordination/delivery/**
  - coordination/reviews/**
  - PROGRESS.md
forbidden_scope:
  - credential disclosure or private transcripts
  - overwriting existing source worktrees
  - automatic merge push or publication
acceptance:
  - Explicitly preview and confirm a selectable current project or local origin main base without changing the source checkout.
  - Keep commit and ref race checks and existing project isolation.
  - Improve bounded summary output and accurately report provider termination reasons without losing worker results.
  - Independent review, focused regression, and three-party validation.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# Team workspace base and summary limits

Keep existing user changes and worktrees intact. Do not claim the prior provider
termination was a length limit unless the provider finish reason proves it.

## Objective

Allow explicit workspace base selection and improve bounded summaries.

## Context

The original summary failure finish reason was not preserved.

## Constraints

Follow the allowed and forbidden scopes and acceptance criteria above.

## Implementation Notes

Confirm the selected SHA and retain results; do not infer the old finish reason.

## Validation Steps

Validate the acceptance criteria with scoped tests and retain delivery and review evidence; see the existing delivery records and PROGRESS.md for results and limitations.

## Escalation Rules

Record blockers and preserve uncertain work; do not weaken the stated safety boundaries or imply acceptance from this formatting update.
