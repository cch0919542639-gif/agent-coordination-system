# Team supervision candidate

Authenticated team updates are queued with idempotent request IDs and visible
states. After initial work, the planner may assign each update to a ready direct
text model. Original assignment results and update responses are kept separately.
Updates cannot modify running native work or persist across console restarts.

While workers run, a failed direct text task with HTTP 408, 429, 500, 502, 503
or 504 may be reassigned once to an idle, already-completed direct worker from
a different provider. Failures, partial results and the actual reassignee remain
visible. Native work, authentication failures and unrecognized errors are not
automatically repeated. Cross-provider data transfer and costs are disclosed.
The team is a bounded rules-based coordinator, not a continuously reasoning
supervisor; model responses are not verification that the requested work is done.

Independent review and fixes are recorded in the linked review. Live provider
verification, truly concurrent updates, native reassignment with preserved
effects, and durable restart recovery remain outstanding. Candidate code is not
committed, merged, published or installed.

Regression: the supervision, model-team, team UI, native-worker and credential
tests reported 58 passed and 1 skipped. A subsequently added focused test for
not reassigning native or authentication failures passed separately. All used
synthetic providers; the skipped test is the opt-in real OpenCode probe.
