---
task_id: team-supervision-02
phase: agent-control-center
status: IN_PROGRESS
owner: ORCHESTRATOR
reviewer: INDEPENDENT
priority: high
dependencies:
  - team-supervision-first-step-01
allowed_scope:
  - web/**
  - tests/scripts/**
  - docs/operations/agent-control-center-guide.md
  - coordination/task-board/**
  - coordination/delivery/**
  - coordination/reviews/**
  - coordination/incidents/**
  - PROGRESS.md
forbidden_scope:
  - credential disclosure or private transcripts
  - overwriting existing source worktrees
  - unauthorized merge push or release
acceptance:
  - Accept authenticated, deduplicated task updates while the team is active.
  - Identify rate-limit failures and make bounded capability-matched reassignment.
  - Preserve previous tasks, results and attempt evidence.
  - Do not automatically rerun native work with uncertain filesystem effects.
  - Cover failure, update, cancellation and concurrent-state boundaries.
  - Obtain independent review and repair findings before delivery.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# Ongoing team supervision

The operator requested continuing task updates and recovery. The existing
planner is also a worker, and sessions accept only one prompt at a time.
Recovery must not pretend a model can perform tools it does not have or assume
that a rate limit always means exhausted credit.

## Objective

Support authenticated queued updates and bounded direct-worker reassignment.

## Context

A planner is also a worker and a session handles only one prompt at a time.

## Constraints

Follow the allowed and forbidden scopes and acceptance criteria above.

## Implementation Notes

Preserve original attempts; never automatically repeat uncertain native effects.

## Validation Steps

Validate the acceptance criteria with scoped tests and retain delivery and review evidence; see the existing delivery records and PROGRESS.md for results and limitations.

## Escalation Rules

Record blockers and preserve uncertain work; do not weaken the stated safety boundaries or imply acceptance from this formatting update.
