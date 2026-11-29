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
execution_mode: REPO_FIRST
---
# Team workspace base and summary limits

Keep existing user changes and worktrees intact. Do not claim the prior provider
termination was a length limit unless the provider finish reason proves it.
