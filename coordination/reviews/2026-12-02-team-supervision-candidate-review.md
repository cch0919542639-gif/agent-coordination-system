# Independent review: native update and recovery candidate

The reviewer independently tested ACP cancel authorization handling, native
update partial-result preservation, encrypted history owner separation,
write-ahead and failure paths, UI stale-session isolation, empty history and
repeated cleanup. The final limited independent suite reported 39 passed.

The original worktree-transfer prototype was vulnerable to destination
replacement and source hardlink/reparse races; it was replaced with a refusal
before reads or writes. This preserves data but does not implement handoff.
The review does not accept actual OpenCode ACP cancellation, native work
reassignment, restart-and-resume, live provider calls or physical power loss.
History is view-only and limited to the latest 100. The run is limited to 104
non-cleanup operations. No release or real console verification is implied.
