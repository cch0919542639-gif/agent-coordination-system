---
task_id: team-supervision-03
phase: agent-control-center
status: IN_PROGRESS
owner: ORCHESTRATOR
reviewer: INDEPENDENT
priority: high
dependencies:
  - team-supervision-02
allowed_scope:
  - web/**
  - scripts/console_setup.py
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
  - Process eligible updates while other team work continues.
  - Implement and verify running native updates, safe native reassignment and restart recovery without repeating uncertain effects.
  - Independently review and test changes, preserving existing work and secrets.
  - Validate actual console delegation when a tested candidate and required sessions are available.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# Live supervision and safe recovery

The user requested immediate updates, native reassignment and interrupted-run
recovery. Native workspace scope is unverified and model sessions cannot accept
concurrent prompts; no code may imply otherwise or discard existing evidence.

## Objective

Support live updates and safe native handoff and restart recovery.

## Context

Existing native work can have unverified effects beyond the assigned workspace.

## Constraints

Follow the allowed and forbidden scopes and acceptance criteria above.

## Implementation Notes

Keep unknown effects blocked and preserve worktrees and evidence.

## Validation Steps

Validate the acceptance criteria with scoped tests and retain delivery and review evidence; see the existing delivery records and PROGRESS.md for results and limitations.

## Escalation Rules

Record blockers and preserve uncertain work; do not weaken the stated safety boundaries or imply acceptance from this formatting update.
