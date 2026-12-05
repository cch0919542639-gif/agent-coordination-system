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
execution_mode: REPO_FIRST
---
# Team supervision: first step

The user prioritizes reliable delegation, supervision, issue diagnosis and
recovery, and teams of four to six. This first scoped change increases the
existing limit and makes planner failures visible. Continuous reassignment and
live task updates remain separate work, not part of this delivery.
