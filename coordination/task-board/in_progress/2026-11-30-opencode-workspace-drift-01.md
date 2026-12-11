---
task_id: opencode-workspace-drift-01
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
  - coordination/reviews/**
  - coordination/incidents/**
  - PROGRESS.md
forbidden_scope:
  - credential disclosure or private transcripts
  - overwriting existing source worktrees
  - unauthorized merge push or release
acceptance:
  - Determine actual OpenCode workspace deviation and detection boundaries.
  - Avoid falsely claiming workspace confinement when it is unverified.
  - Detect supported, explicit deviation signals with privacy-safe messages.
  - Independently review and test the candidate and record residual limits.
  - Verify live three-agent behavior only with the appropriate tested version.
  - Establish and test an OS-enforced boundary before claiming OpenCode is confined.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# OpenCode workspace deviation

Prior live work was created in a different, older worktree although the console
showed only its assigned worktree. A worktree is not an operating system sandbox.

## Objective

Detect supported workspace-deviation signals, stop the affected worker, and
surface an actionable warning for human review. Per user direction on
2026-12-11, OS sandboxing is not a prerequisite for this lightweight workflow;
do not claim confinement without establishing and testing it.

## Context

A live worker wrote to a different older worktree.

## Constraints

Follow the allowed and forbidden scopes and acceptance criteria above.

## Implementation Notes

Preserve observable results; treat a worktree and warning signals as insufficient proof of confinement.
The console warning is not a guaranteed external notification or delivery to a
named person. Record real-event, process-stop, and three-agent verification
separately from synthetic tests; unreported operations can be missed.

## Validation Steps

Validate the acceptance criteria with scoped tests and retain delivery and review evidence; see the existing delivery records and PROGRESS.md for results and limitations.

## Escalation Rules

Record blockers and preserve uncertain work; do not weaken the stated safety boundaries or imply acceptance from this formatting update.
