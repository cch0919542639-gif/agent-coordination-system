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
execution_mode: REPO_FIRST
---
# OpenCode workspace deviation

Prior live work was created in a different, older worktree although the console
showed only its assigned worktree. A worktree is not an operating system sandbox.
