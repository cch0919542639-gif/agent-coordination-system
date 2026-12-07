---
task_id: review-decision-validation-01
phase: agent-control-center
status: REVIEW
owner: ORCHESTRATOR
reviewer: INDEPENDENT
priority: high
dependencies: []
allowed_scope:
  - scripts/validate_coordination_files.py
  - tests/scripts/**
  - coordination/reviews/**
  - coordination/task-board/**
  - coordination/incidents/**
  - coordination/delivery/**
  - coordination/evidence/**
  - coordination/progress/**
  - PROGRESS.md
  - DECISIONS.md
forbidden_scope:
  - fabricating task acceptance or changing existing review decisions
  - exposing credentials or private transcripts
  - altering unrelated runtime behavior
acceptance:
  - Require a single valid top-level decision for formal review records.
  - Distinguish explicit historical functional review records without inferring task acceptance.
  - Reject malformed or contradictory review type and decision fields.
  - Preserve historical narratives and existing formal review decisions.
  - Validate with focused regression and coordination board checks and record review limitations.
expected_artifacts:
  - code_changes
  - tests
  - evidence
execution_mode: REPO_FIRST
---
# Review decision validation

## Objective

Repair the review validator gap exposed by the 2026-12-07 coordination closeout.

## Context

The validator currently matches the decision label as a substring but validates
only top-level values. Nine historical reviews have no task-level decision.

## Constraints

Do not invent or infer formal acceptance. Preserve review content and decisions.

## Implementation Notes

Use an explicit historical functional review type; formal reviews require one
top-level decision. Conflicting or malformed records must fail validation.

## Validation Steps

Exercise formal, historical, missing, duplicate, invalid and contradictory
fields, then run coordination validation and affected regression tests.

## Escalation Rules

Record unresolved independent-review, integration and platform limitations.
