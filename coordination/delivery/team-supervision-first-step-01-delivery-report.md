# Team supervision: first step

The candidate permits 2–6 workers in both UI and API. Synthetic coverage checks
six workers execute concurrently, seven are rejected, and the UI limit agrees.
Planner failure reports safe HTTP/quota or other recognized categories without
passing raw provider text; invalid plans report the specific plan failure.
Summary input includes the safe category of a failed worker, while successful
worker results remain available. This is still a one-shot plan and summary.

Validation: `python -m pytest tests/scripts/test_model_team.py
tests/scripts/test_model_team_ui_review.py tests/scripts/test_team_native.py
tests/scripts/test_console_credentials.py -q` with an isolated basetemp:
50 passed, 1 skipped. The first attempt could not access pytest's pre-existing
default temporary directory and did not run the affected tests. The rerun used
a new directory. Tests use synthetic providers; no six-provider live run was
made. Independent review, integration and publication remain pending.

Not implemented: persistent supervisor, real-time follow-up instructions,
selective retry or reassignment, quota-aware provider selection, durable
recovery after restart, and verification of work beyond worker reports. Native
worktrees are not OS sandboxes. The task remains in progress.
