# Workspace drift: human notification and acknowledgement plan

Status: local persistent alert and authenticated owner acknowledgement implemented in the candidate; external delivery remains unimplemented. No messages have been sent.

## Goal and boundary

When a supported signal suggests workspace drift, record a durable alert and
make it visible to the responsible human, including whether the affected
worker's stop is confirmed. Acknowledgement is a human's review action, not
proof that the incident is resolved, work is safe, or every deviation was seen.

## Minimal design

1. Persist an alert with a random event ID, team and worker references, UTC
   creation time, fixed signal category, and stop status (`pending`,
   `confirmed`, or `unconfirmed`). Do not persist raw paths, prompts, file
   contents, model output, or credentials in the alert payload. Preserve the
   underlying workspace and existing evidence separately.
2. Use an atomic write and existing team-store concurrency/lease mechanisms;
   make creation idempotent per worker and incident, and update stop status
   without replacing or losing the alert. On failure to persist, surface an
   explicit degraded state and block automatic continuation of the affected
   worker. Define and test the crash window between observation and recording;
   no design can promise delivery if the process dies before durable recording.
3. Display an outstanding alert prominently on login and in the relevant team
   view, including uncertain stop status. Keep it visible after restart. A
   browser-visible alert is not evidence that anybody saw it.
4. Bind an acknowledgement to the authenticated team-starting administrator,
   event ID, observed stop state and timestamp. Use the existing role and CSRF controls.
   A stop-state change after acknowledgement makes the alert outstanding again;
   prior acknowledgement events are retained.
   Record the acknowledgement separately and preserve its audit history. A
   separate deliberate resolution action must not imply a worktree is safe or
   automatically restart the worker.
5. As a later optional increment, route a minimal notification to an explicitly
   configured and verified recipient/channel. Record queued, attempted,
   provider-accepted, delivery-confirmed (only if supported), and human-
   acknowledged as distinct facts. Retain pending state and visible errors on
   failure; use bounded retries and event-ID deduplication. Do not turn on an
   external service or send messages without an authorized destination.

## Verification and rollout gates

Test event deduplication and concurrent persistence, crashes before and after
recording, restart recovery, stop-confirmation failures, access control, CSRF,
identity binding, acknowledgements against stale/wrong IDs, privacy-safe
payloads, retry/delivery ambiguity and absence of automatic worker restart.
Independent review is required before release. Select a recipient and external
channel before implementing routing; the implemented alert is an on-screen
notification to the team owner and does not prove the person saw it.
