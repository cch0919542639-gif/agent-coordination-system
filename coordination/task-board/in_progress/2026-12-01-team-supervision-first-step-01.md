---
task_id: team-supervision-first-step-01
phase: agent-control-center
status: IN_PROGRESS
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
  - PROGRESS.md
  - DECISIONS.md
forbidden_scope:
  - credential disclosure or private transcripts
  - overwriting existing source worktrees
  - unauthorized merge push or release
acceptance:
  - Support two through six team members through the UI and API.
  - Give a safe actionable diagnostic when planning fails, without provider secrets.
  - Include safe worker failure categories in the final planner input.
  - Test six-way dispatch and planning failure without real provider credentials.
  - Document remaining supervision and recovery gaps without claiming autonomy.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# Team supervision: first step

The user prioritizes reliable delegation, supervision, issue diagnosis and
recovery, and teams of four to six. This first scoped change increases the
existing limit and makes planner failures visible. Continuous reassignment and
live task updates remain separate work, not part of this delivery.

## Objective

Support two to six workers and safe planner and worker failure diagnostics.

## Context

The requested first step is bounded; later live supervision and recovery are separate.

## Constraints

Follow the allowed and forbidden scopes and acceptance criteria above.

## Implementation Notes

Preserve provider privacy and do not present model replies as verified outcomes.

## Validation Steps

Validate the acceptance criteria with scoped tests and retain delivery and review evidence; see the existing delivery records and PROGRESS.md for results and limitations.

## Escalation Rules

Record blockers and preserve uncertain work; do not weaken the stated safety boundaries or imply acceptance from this formatting update.
