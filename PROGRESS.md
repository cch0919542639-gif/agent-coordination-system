## Agent delivery evidence closeout (2026-12-11)

Completed the user-directed visibility improvement and recorded independent
security acceptance within its stated scope. Final candidate dfa5760 passed
122 Windows affected tests with one opt-in real OpenCode probe skipped; board
validation, JavaScript syntax and diff checks passed. No GitHub CI checks were
configured on that candidate. This direct assignment has no separate task card;
the existing workspace-drift card remains IN_PROGRESS and its incident OPEN.
OS/credential isolation, visual browser interaction and live-provider behavior
remain unverified. PR #24 publication and merge state are authoritative on GitHub.

## Agent delivery evidence candidate (2026-12-10)

Implemented controller workspace observation states and explicit unverified
worker/summary labels on the user-directed follow-up. Current workspace snapshots
are scoped observations, not tests or isolation evidence. Windows affected
regression passed 122 tests with one opt-in real OpenCode probe skipped; the final
UI/evidence/cleanup subset passed 8 after later display-only fixes. Independent
security review accepted that limited scope and independently passed 8 tests.
The existing workspace-drift card and OPEN incident remain unchanged. Delivery
and limitations: `coordination/delivery/agent-delivery-evidence-20261210.md`.

## Agent delivery evidence planning (2026-12-10)

Prioritized a minimal, read-only distinction between controller-collected team
workspace snapshots and unverified agent claims. Existing worktree detection,
local-loop checker and parallel-controller logic remain distinct; the known
workspace deviation and missing OS/credential confinement remain open.
Security analysis, acceptance steps and exclusions are in
`docs/roadmap/agent-delivery-evidence-plan.md`. Planning only: no task dispatched,
feature implemented, provider activated or task/incident accepted.

## Supervised console text pilot (2026-12-10)

Using console source main 434b0fc, a fresh private state and the existing
configured repository root (at 77394cb), ran one bounded text-only analysis of
three user-supplied documents through the console HTTP API. OpenRouter ZDR direct
mode returned a response with gpt-5.4-mini; an earlier free-model attempt returned
no response. No native Agent, file or command tool was given to the model. The
session was stopped and logged out, and the temporary console was stopped. This
tests the API flow, not browser interaction or native worker isolation; the model
may have incurred cost. The user-owned private state retains the evaluation and
result without copying source text or credentials into this repository.

## PR #23 post-merge follow-up plan (2026-12-09)

PR #23 is merged at main 434b0fc. Final-main Windows validator/profile/local-loop/
parallel-runtime regression passed 120 tests; board validation and stdlib-only
import passed. Follow-up priorities and evidence boundaries are recorded in
`docs/roadmap/pr23-post-merge-validation-plan.md`: reconcile the OPEN incident
and seven REVIEW cards, prepare repeatable CI, define actual isolation needs,
and scope any separately authorized live-provider test. This is planning only;
no other task decisions, external activation or deployment occurred.

## PR #23 task closure (2026-12-09)

`review-decision-validation-01` is accepted and moved from REVIEW to DONE after
the independent validator and parallel-runtime reviews. The original review
criteria and the user-authorized runtime follow-up are covered by the recorded
Windows regressions and review reports. The task closure changes coordination
records only. As of the pre-closure PR head de6ff80, GitHub reports no check
runs or commit status contexts; absence of CI is not a CI pass. Live providers,
OS confinement and credential isolation remain unverified. The PR remains
unmerged; its final GitHub state is authoritative for publication status.

## PR #23 parallel dependency repair (2026-12-09)

At the user's direction, parallel runtime now checks the same review metadata
rules and section boundary as the board validator, against the bytes already
read by the board. A contradictory historical and accepted record cannot admit
a dependent task. Code commit 9e7f174 passed 119 Windows validator, profile,
local-loop and parallel-runtime tests; a separate 12-test dependency run covered
the additional admission regression. The independent reviewer accepted the fix,
with 12 focused tests passed and 53 deselected, board validation and diff checks.
The reviewer found and rechecked stdlib-only imports and section-boundary fixes.
No real provider, live service or operating-system isolation was tested. The
original task card remains in REVIEW.

## PR #23 Windows continuation (2026-12-09)

On the PR head, native Windows validation exposed an interaction between
historical notes and the local loop's substring-based acceptance check. The
validator rejects the ambiguous literal; an integration regression reproduces
the unsafe result when validation is bypassed and verifies rejection otherwise.
The updated validator/profile/parallel runtime run passed 77 tests; the final
review-decision suite including the integration regression passed 21 tests.
The 22-file Windows team/recovery/handoff/console regression passed 224 tests
with one skip, without synthetic Linux platform substitutes. Live providers,
OS confinement and credential isolation remain unverified. The task remains in
REVIEW; the later independent review outcome is recorded below.

Independent review found and reproduced an additional false-acceptance case in
non-accepted formal reviews and a Markdown section-boundary gap. Repairs passed
84 Windows validator/profile/local-loop tests and board validation at 2312c9d.
The independent reviewer re-ran 30 focused tests and accepted the validator
scope after ATX and Setext section-boundary repairs. The reviewer
also reproduced an existing parallel-runtime bypass: an invalid historical review
with a top-level accepted decision can satisfy a DONE dependency because that
runtime does not invoke the validator. That path is outside this task's runtime
scope and requires separate repair; the validator does not enforce it.

## OpenCode workspace deviation investigation (2026-11-30)

OpenCode worked in an older worktree despite an assigned f9b05b1 worktree;
the installed console cannot prove the scope of external native operations.
A limited, privacy-safe warning candidate recognizes certain synthetic ACP
event forms and displays unverified scope. It is not an OS sandbox or a proven
fix for the live deviation. Independent review found and rechecked race fixes.
Regression after final implementation: 116 passed, 2 skipped. Candidate is not
published; live formal-version verification and containment remain pending.
Do not claim complete containment or live verification from synthetic tests.

## Team base and summary candidate (2026-11-29)

Explicit HEAD or local origin/main selection and SHA confirmation replace the
implicit HEAD-only team base. Summary requests are concise with one length-only
retry; provider finish reasons are classified accurately. Independent review
found an empty-response diagnostic issue, fixed and re-reviewed; additional
base authorization and ref-movement checks passed. Integrated regression:
145 passed, 2 skipped. Live candidate UI selected local origin/main f252905;
DeepSeek, Agnes and OpenCode completed and summary succeeded. Independently
checked native workspace SHA and test-file bytes; original HEAD remains 77394cb.
The live run did not exercise the retry, covered by synthetic tests. The old
live finish reason is unknown; the previous length label alone is not proof.

## Team summary diagnostics independent review (2026-11-28)

Independent backend and transport reviews found and re-reviewed fixes for
cancelled summaries, reserved failure text, unavailable-planner attribution and
preservation of safe OpenRouter 404 reasons. Final focused regression passed 34;
broader Agent/team/credential/console regression passed 157 with two skips.
No real credentials or transcripts were used. The reduced candidate awaits
integration; the original failure's underlying provider cause remains unknown.

## Team summary diagnostics (2026-11-28)

The original live three-worker summary failure's exact provider cause cannot be
recovered: the prior handler discarded it and the later run replaced the in-memory
team. The shorter later run succeeded. A candidate fixes the diagnostic loss:
safe HTTP, timeout, transport, refusal and output-limit categories are displayed
without raw provider text, while worker results remain available. No automatic
retry or privacy downgrade was added. Focused regression passed 28 tests; broader
Agent/team/direct regression passed 106 with two skips. Independent review and
installation are pending; see team-summary-original-failure-01.

## Local provider credential independent review (2026-11-28)

Independent backend and UI review identified UI races during key saving,
polling, provider synchronization and stalled requests. Repairs add single-page
single-flight controls, stale-result invalidation, a 15-second wait bound and a
status check that does not disclose key contents. Re-review found no remaining
reproducible blocking issue. Focused final tests passed 15; the broader
Agent/team/console regression passed 144 with two skips. The candidate is not
merged or installed; same-Windows-account native agents may access credentials.

## Local provider credential candidate (2026-11-26)

Added optional Windows Credential Manager storage for direct and team API keys,
scoped to console user, project and exact provider endpoint. The console API
returns status only; it never returns the key. Synthetic tests cover Windows
cross-process persistence and deletion, authorization, endpoint scoping, direct
and team usage and UI submission. Focused final regression passed 15 tests;
broader Agent/team/console regression passed 143 tests with two skips. Native agents run as the same Windows user and
are not isolated from that user's credentials. The candidate has not been
independently reviewed or installed; no real user key was accessed in testing.

## Native model teams independent review (2026-11-25)

Two independent reviewers assessed candidate 41523d4 and the repair diff.
Fixes cover staged changes, nonblocking cancellation during provisioning, stale
model IDs, task-length feedback, outdated polling and explicit source root/SHA
confirmation. Both reviewers reported no remaining reproducible blocking
findings in scope. Hermes v0.23.3 repair is deferred by the operator and its
unverified gateway remains blocked. The reviewed candidate awaits merge and
publication; the installed console and live multi-provider team test remain
untouched. See review-team-workspaces-independent-01 for evidence.
Final focused team and UI regression: 21 passed, one opt-in probe skipped.
Final Agent, provider, console and monitor regression: 165 passed, one skipped.

## Parallel direct-model independent review (2026-11-25)

Independent backend and UI review identified cross-login stale responses,
lost partial results, unconfirmed cleanup, misleading UI errors, missing model
removal and incomplete cross-provider disclosure. Repairs were independently
re-reviewed without new reproducible blocking findings. Six affected suites
passed 148 tests with one skip, including synthetic provider subprocesses.
The candidate awaits merge and release; live team calls and visual browser
verification remain pending. No user keys or live sessions were used.

## Parallel direct-model task candidate (2026-11-25)

The user chose automatic task decomposition. A local text-only candidate supports
2–4 separately configured direct model sessions: the first plans, all perform
independent subtasks concurrently, and the first summarizes. User-visible state
includes each assignment, result and failure. Cancellation closes owned sessions;
keys are not stored. Isolated tests cover authorization, parallel execution,
invalid plans, cancellation and UI submission. Independent review, real provider
validation, integration into the installed console and publication are pending.
This does not grant filesystem or command execution to direct models.

## Multi-provider independent review and monitor repair (2026-11-24)

Independent review identified stale-page provider/session confusion and a
missing total request deadline; the candidate now binds direct operations to
the displayed session and provider and bounds individual prompts. Independent
re-review found no new blocking issue, with 52 isolated tests passing.
Two monitor startup timeouts came from Windows venv launcher and server PIDs
differing; health proof now verifies the actual PID against the owned Job.
Transient session-file sharing errors are retried with a bound. Independent
monitor review found no new actionable issue; 19 monitor tests passed.
Combined direct, Agent, console and monitor regression: 138 passed, one skipped.
No real provider key, live user monitor or installed console was used. The
candidate awaits merge and publication; cross-machine testing remains deferred.

## Multi-provider direct model (2026-11-24)

Added OpenRouter, DeepSeek, Agnes AI and custom HTTPS OpenAI-compatible endpoints.
Provider and endpoint are bound to each session; OpenRouter remains the sole
provider with enforced ZDR routing. Other providers disclose that their retention
policy is not verified by the console. Key changes are not persisted.
The direct, web-console and agent-control suites passed 118 tests with one skip;
isolated browser fixture verified provider selection and custom endpoint display.
An expanded run had two monitor startup failures; both also failed on the unchanged
installed baseline, with a Windows sharing error and startup timeout observed.
No live DeepSeek, Agnes or custom API credential was used. Review remains pending.

## Safe direct-model 404 explanations (2026-11-24)

Provider 404 bodies are read with a size limit and mapped only from recognized
messages to fixed privacy, model, endpoint, region or price explanations. Unknown
or unsafe text is never shown; generic guidance is retained. Isolated affected
suites passed 117 tests with one skip after independent review fixes. Deeply
nested or incomplete errors fall back safely; slow error bodies have a bounded
wait and one reader slot. Independent re-review passed 75 tests with one skip.
The current running console has not been interrupted or updated.

## Explicit OpenRouter model picker (2026-11-24)

The user reported that the input suggestion list did not appear. An explicit
native model dropdown now populates from the privacy-specific catalogue and
fills the editable model ID. Switching privacy clears the prior list. Focused
direct-model tests passed six. The installed browser loaded 245 ZDR models and
selection filled the ID correctly. Independent review found two state mismatch
issues; repair `b16f1f3` was independently re-reviewed without new findings.
Affected suites passed 115 tests with one skip; independent checks passed 73 with
one skip. Installed runtime has not been updated with the repair.

## Privacy and lifetime independent review (2026-11-22)

Independent review of `1f4fb5a` found a cross-tab privacy race, orphaned-login
session exhaustion, and a stale release manifest. The candidate binds direct
prompts to the displayed session, model and privacy; adds explicit, authenticated
same-account session recovery; and prepares separate current source pins. No
automatic termination was restored. Independent re-review of `83c4a97` found all
three issues resolved and no new actionable issue; 74 tests passed, one skipped.

After the initial repair a six-suite regression passed 202 tests with one skip;
the final model-binding change was then checked by four affected suites: 130 passed,
one skipped. Three further tests passed, including real owned-process cleanup.
An earlier regression exposed one UI-message assertion failure, which was fixed.
No real provider request or private user session was used in these tests.

## Manual console and session lifetime (2026-11-22)

At the user's direction, both foreground console entry points default to manual
shutdown, and login plus Agent sessions no longer have 15-minute timers. Logout,
explicit Agent stop and server close still clean up owned sessions. Browser-session
cookies may require login again after closing the browser; one-use action plans
and individual network operations retain their bounded deadlines. Explicit finite
server durations remain supported. Six affected suites passed 201 tests with one
skip; final focused checks passed ten tests. No other running session was stopped.
The tested commit `8251798` was cloned to a separate local installation. The
existing user launcher was updated to use it without `--duration`; its foreground
process served the console on port 8766. The candidate is local and unpublished.

## Direct model privacy choice (2026-11-22)

The user chose an explicit ordinary mode alongside the default zero-data-retention
mode. The selected policy is bound to each direct-model session; ordinary mode
does not override stricter OpenRouter account rules and may permit retention or
training. The model catalogue filters for text chat and the selected policy.
The affected regression passed 128 tests with one skip; after a final UI-only
logout reset, the direct-model suite passed six tests. No real key or provider
message was used in automated tests. Local user verification is pending.

## PR9 publication evidence/status closeout (2026-10-27)

User-requested metadata fix bundles the accepted exact1d7b85b live transport/intake/
replay packet and updates current release status/verification summary/publication.
GitHub receipt verification is distinguished from receiver human-reported local
facts. Preserve original needs_fix review and historical failures. No product/test
change, new pilot, model call, runner/provider activation, draft transition or merge.
Fresh local autocrlf clone passed:73raw/blob pins,114cards,10published artifact
hashes,115product/test paths unchanged,37tested raw identities per suite,validator,
imports,twoCLIhelp and clean status. Results: coordination/evidence/
console-handoff-live-intake-01/publication-verification.json. That record identifies
the first metadata candidate; this final evidence-only commit adds the check record.
PR9 source publication and exact finalhead/GitHub download recheck follow; no merge.

## PR9 main整合驗證完成，保留雙機驗收關卡（2026-10-25）

固定085bb59正常merge mainc3682d3與featurea82c5a7，115product/test paths完全等於已接受父系聯集，5metadata衝突修正不新增產品邏輯。Core/legacy241pass/native0/191.969s、另handoff48pass/native0/258.703s，各300s上限；不是單次合併suite，也不冒稱全repo。37source+36accepted snapshots=73pins、114cards；保留兩邊21/30snapshot身份（18共用）。Freshlocalautocrlfclone73raw/blob pins、imports、兩CLIhelp、validator/clean通過。整合任務已acceptedDONE，準備FF發布PR9並retargetmain但保持draft。實際雙機同步/收件驗收仍pending，未啟用watch/runner/provider/排程或權限。本輪未新增外部模型呼叫，沿用既有獨立source審查加deterministic整合驗證。

## PR9整合main，產品維持已接受雙親聯集（2026-10-25）

console-handoff-main-integration-01以a82c5a7正常merge mainc3682d3，5個metadata衝突已整合，沒有重寫歷史或新增產品邏輯。保留main入口guard與feature1feeca7功能；目標37source+36accepted snapshots共73pins、114cards，兩邊舊snapshot身份保留。接著在固定merge候選做兩組有界回歸與freshclone。PR9保持draft，實際雙機同步／收件驗收未完成，無真實watch/runner/provider/排程或權限變更。

## PR6整合驗證接受，待精確head發布合併（2026-10-25）

console-main-readiness-01已acceptedDONE：單次8組241pass/native0/156.063秒，52pins/109cards/18舊snapshot完整；freshlocalautocrlfclone eb31273於9.64秒驗證raw/blob pins、isolatedimports、兩CLIhelp、validator及cleanstatus。最終此層僅補驗證／接受紀錄，產品／測試blobs與獨立已接受c3c6a38完全相同。來源審查沿用7份accepted快照及PR10OpenCode靜態審查；此任務是deterministic metadata/integration檢查，不冒稱新的獨立模型審查或新雙機／production驗收。準備nonforce快轉PR6來源分支並以精確head合併main；PR9未整合啟用。

## PR6整合候選回歸241pass，下載驗證中（2026-10-25）

PR10合併後source c3c6a38，無新增產品／測試邏輯。console-main-readiness-01更新發布metadata：31source+21accepted snapshots共52pins、109cards；保留18原snapshot及原失敗歷史。八組單次pytest241passed/native0/156.063秒（核心131+入口110），原始log/JUnit保留；24產品／測試／靜態檔blob完全等於c3c6a38，既有7份accepted審查快照核實。接續fresh local autocrlf clone／匯入／CLI與validator，完成後再精確head發布及PR6/main合併。這是deterministic integration驗證，未新增外部模型呼叫或冒稱新雙機驗收；PR9與真實watch/provider未啟用。

## PR10獨立審查通過，準備分支內合併（2026-10-25）

使用者授權單次OpenCode模型資料傳輸及先審查再合併。固定來源311dc1f之OpenCode/deepseek-v4.1-flash-free獨立靜態審查建議accepted、無blocking findings，native0/54.531秒、owned tree停止；未執行工具或另跑測試。Orchestrator核對110JUnit/native0、來源映射及實際caller，確認讀取delivery無前置寫入、acceptance_checks僅run_loop內使用、resolver早退仍在inbox/ACK前拒絕。保留preflight非原子鎖、symlink/relative registry未另測等限制；不把模型review冒稱GitHub APPROVED。console-entry-guards-01已accepted DONE；這層只加入審查證據／狀態，不改來源或測試。下一步依授權核對精確head後將PR10合併至codex/console-bootstrap-01，尚不代表PR6/main或PR9已通過。

## 入口修補提交審查與發布授權（2026-10-25）

使用者已在110項通過後明確授權完整時commit/push。console-entry-guards-01記錄為REVIEW，來源仍是同一受測兩檔；準備發布獨立codex/console-entry-guards-01並建立以codex/console-bootstrap-01為base的草稿PR，PR6/PR9及main不變。新卡與交付並非自行接受。確切提交及遠端狀態以Git/PR讀回為準；下方「尚未commit/push」是測試完成時快照。

## 入口防護修補完成：110項通過（2026-10-25）

使用者明確要求修補入口並重驗原失敗案例。獨立工作樹C:/Users/angel/.codex/worktrees/console-entry-guards/codex work以92e1248為基底，僅改scripts/local_agent_loop.py與scripts/worker_poller.py：run_loop/launch_worker及registered project真正root加既有require_serial檢查，在launch/inbox/ACK副作用前拒絕Parallel Mode marker。原3fail皆通過，正常無marker收件/ACK亦通過；單次parallel_runtime/worker_activation/worker_poller/local_agent_loop共110pass/native0、99.938秒，原失敗log保留。validator與diff-check0、原47pins不變；未冒稱重跑核心131或新發布版本。修補尚未commit/push，PR6/PR9與main未變，無真實provider/watch/排程啟用。證據coordination/evidence/console-entry-guards-20261025/已保留於修補及權威integration工作樹；易讀報告D:/codex work/output/entry-guards-20261025/repair.md。

# Progress

## Current State

- Central monitor and owner-strict routing are active for the local
  `agent-usage-collector` project.
- Phase 14 local activation is accepted: a worker payload is durably written
  to a local inbox before acknowledgement and resolves the real task-card path.
- Phase 14 branch-aware monitoring is accepted: the configured worker branch
  for `usage-mvp-01` produced a `review_submitted` orchestrator delivery.
- `phase14-local-03` is accepted: the worker branch was pushed, the monitor
  detected `review_submitted`, 72 focused tests and coordination validation
  passed, and the status-projector delivery is recorded on the task board.
- `phase14-runtime-adapter-01` is accepted: its deterministic, read-only
  OpenCode/MiMo preflight is integrated with the status projector on `main`.
- Phase 14.5 contract and dry-run-only preflight are accepted, integrated on
  `main`, and pushed; no runtime launch was performed or authorized.

## Active Work

- `phase14.5-summary-01` is compiling the accepted and integrated Phase 14.5
  evidence in the project plan.
- `phase14.5-04` is ready but depends on that summary; it is restricted to a
  supervised-launch design and cannot implement or invoke a runtime.

## Blockers And Risks

- The focused branch-aware pytest suite exceeded the bounded local verification
  window; the accepted compatibility runner and real monitor demonstration are
  retained as evidence, with a provisioned full-suite rerun still desirable.
- Same-machine runtime state is Git-ignored by design; cross-machine delivery
  is deferred.
- OpenCode/provider credentials, model behavior, and supervised one-shot
  execution remain unverified and unapproved.

## Next Action

Finish independent verification of the Phase 14.5 summary before beginning
the documentation-only `phase14.5-04` supervised-launch design task.

## Local Completion Loop Publication

The phase14-local-loop-01 implementation is accepted with real bounded recovery,
automatic reporting, follow-up dispatch and zero-launch replay. Failed historical
pilots remain cancelled with evidence. The earlier local suite passed90 tests.
The publication branch adds portable Python discovery and a fresh-download
preparation command. GitHub clone verification is governed by
phase14-loop-publication-01; exact results are in its delivery report.
No original registry, inbox, ACKs, credentials or private transcripts are shipped.

## GitHub Fresh-Download Verification (2026-10-12)

phase14-loop-publication-01 is accepted DONE. Source ca7cdf1 is published on
codex/local-agent-completion-loop. A clean GitHub clone matched12 runtime source
files, created fresh local registrations/tasks without old ACKs, passed97
focused tests, and completed actual OpenCode repair -> Hermes21 -> OpenCode
completion. One provider HTTP400 required bounded same-ACK resume; completed
replay launched zero workers. Both full coordination validators passed.
Evidence/docs publication follows without changing tested runtime source.
This was verified on the same physical Windows machine with existing providers;
another machine still needs Python, installed agents and local provider setup.
main remains unmerged; use the named branch and the download guide.

## Main Integration Preparation

phase14-main-integration-01 resolves current main conflicts and preserves
launcher-dry-run, status projection and the accepted validation foundation.
The existing2026-07-21 clean-gate policy authorizes integration after clean
validation and independent accepted review. No main update has occurred yet.

## Main Integration Validation (2026-10-12)

The main-based candidate passed412 script tests with2 explained historical
fixture skips, compilation, coordination validation and diff checks. Independent
OpenCode review phase14-main-review-01 is accepted; its scope violations were
empty and additional29 focused tests passed. Controller/worker source matches
the actual provider-tested publication; main status and launcher-dry-run remain
intact. The candidate is prepared for the authorized clean-gate main merge.
Advisory status-projector legacy progress mismatch alerts remain unchanged.

## Main Integration Complete (2026-10-12)

phase14-main-integration-01 is accepted DONE. [PR #3](https://github.com/cch0919542639-gif/agent-coordination-system/pull/3) merged reviewed candidate c6fd925 into
main at bd5c388.412 scripts tests passed with2 explained historical fixture
skips, accepted independent OpenCode review, compilation and full validators.
A fresh GitHub main clone matched the reviewed tree and passed fresh local
bootstrap/preview; worker/controller source remains provider-tested. Earlier
PRs1/2 are closed as superseded, with all heads included and branches preserved.
All schedules remain disabled; credentials/runtime state remain local.

## Session Handoff Publication (2026-10-12)

handoff.md records the accepted main integration,412 passing script tests with2
explained historical skips, independent review, fresh-main download checks,
runtime/scheduler limits and the exact clean checkout for resuming work. The
original D:\codex work directory remains on its earlier source branch with
pre-existing dirty/untracked work; it must not be broadly staged or reset.
The user explicitly authorized this handoff commit/push. Only handoff.md and
this progress section are included; runtime source and other local work are
unchanged. Publication baseline is8a531ed; the new documentation commit is
identified by Git history. No new implementation task or model run is started.
## Native agents in model teams (2026-11-25)

The candidate adds owned OpenCode and supported Hermes workers alongside direct
models, each native worker in its own detached worktree at the selected repo's
committed HEAD. Dirty source changes are not copied and results are not merged.
The UI discloses that Git worktrees are not OS sandboxes, displays results and
changes, and routes Hermes approvals to the correct worker. Real OpenCode made
the requested synthetic change in a disposable worktree without touching the
source, and its owned process was cleaned up. Focused regression passed 82 tests
with two skips; console/monitor regression passed 98 tests.

This machine's Hermes v0.23.3 uses a shared gateway outside the existing guard.
An experimental owned adapter reached the initial handshake but protected
session creation timed out; it was not enabled. The existing fail-closed check
remains. See the incident; independent review, a working current-Hermes adapter,
release and installed-console verification remain pending.

## OpenCode workspace containment investigation (2026-12-01)

The limited workspace-deviation warning candidate received an independent final
review with no reproducible blocking issue in that limited scope (91 passed,
2 skipped); it is not an OS sandbox. Windows Home lacks Windows Sandbox here.
An AppContainer synthetic test was blocked before execution by automatic policy
review. WSL basic namespaces worked, but the private mount probe timed out and
default Windows drive access makes WSL alone insufficient. Strict containment,
its independent review, and production three-agent validation remain open; see
the workspace-deviation incident and delivery report for evidence and limits.

## Team supervision priority (2026-12-01)

The user prioritized reliable delegation, monitoring, updates and recovery for
four to six agents. The first candidate raises the team limit to six, exposes
safe planner failures and gives the summarizer safe worker error categories.
Synthetic regression: 50 passed, 1 skipped, using an isolated pytest basetemp.
This remains a one-shot workflow: supervisor-driven updates, reassignment and
recovery are not implemented. Independent review, integration and live six-way
verification remain pending. See team-supervision-first-step-01 delivery.

## Team supervision candidate (2026-12-01)

Added authenticated queued text-task updates and bounded reassignment of direct
text tasks after selected transient HTTP failures, retaining partial results and
disclosing cross-provider transmission. Independent review found and verified
repairs for concurrency, length, visibility and cancellation issues; its final
synthetic supervision run passed 8 tests. This remains a bounded rules-based
coordinator: updates wait for initial work, native work is not automatically
reassigned, restart recovery and live provider verification remain open. Final
related regression passed 58 with 1 skip; an additional native/auth no-retry
test passed separately. See team-supervision-02 review and delivery; nothing is
merged or installed.

## Live supervision increment (2026-12-01)

Queued text updates can be assigned to completed idle workers while other team
work continues. A separate update thread and worker reservations permit
transient-failure reassignment while update planning waits. Independent review
reproduced and verified fixes for two reservation/scheduling races; its two
concurrency tests passed. Related regression passed 62 tests with one opt-in
real OpenCode probe skipped. Native work reassignment, applying a change to an
already-running native prompt, durable interrupted-run recovery and live console
validation remain incomplete. See team-supervision-recovery-gap incident and
team-supervision-03 review. Changes are uncommitted and not installed.

## Native updates and encrypted history candidate (2026-12-02)

The candidate can request cancellation of a running native turn and continue an
explicitly targeted update only after a confirmed cancellation or natural end;
the bridge rejects permission requests while cancellation is pending. It also
stores encrypted owner/project-bound history and marks unconfirmed work unknown.
Independent synthetic review reported 39 passed; related regression reported
219 passed and 2 skipped. Review verified fixes for several
race, cleanup, and privacy-boundary failures. The worktree handoff currently
refuses all transfer after a source-path race was reproduced. Restarted work
cannot be resumed, real OpenCode/provider calls and a crash were not verified,
and the candidate has not been merged, released or installed. History retains
only a discoverable latest 100, and runs cap non-cleanup operations at 104.
See the team-supervision candidate review and recovery-gap incident.

## Direct recovery and native handoff research (2026-12-02)

Candidate direct-only resume now includes a non-inheritable OS lease, durable
claim/attempt receipts, saved-key execution, and console controls; unfinished
native work remains blocked and legacy runs without leases are refused. A
separate native handoff prototype handles only restricted new untracked files
and is not integrated. An independent reviewer turn was rejected by automatic
policy review as possible cybersecurity risk, so the requested independent
security review and actual three-way console validation remain incomplete. See
the recovery-gap incident and team-supervision-resume candidate delivery. Related
non-handoff regression: 232 passed, 2 skipped; later focused tests: 7 passed.
No changes have been released or installed.

The next candidate iteration adds a separately journaled summary after the
selected direct attempts have receipts, while retaining unresolved native and
update work as explicit gaps. Reattachment dispatches only pending attempts;
an independent functional review reported 7 synthetic tests passing. This is
not the previously blocked security review or a live provider verification.
The subsequent related non-handoff regression reported 243 passed, 2 skipped.

## Tracked handoff and mixed-status summary (2026-12-03)

The unintegrated native handoff research candidate now supports tracked edits,
deletions and additions to a fresh worktree in limited ordinary cases, including
explicit CRLF checkout and the machine's core.autocrlf=true setting. The source
and any failed target are retained. An independent ordinary-function review
reported 6 synthetic tests passing; the
previously blocked security review remains incomplete. A separate independent
test set (3 passed) verified summary-only recovery when every direct worker is
complete while native work remains blocked. Real mixed-team recovery and actual
three-party provider/console validation remain unverified; nothing is installed.
The related non-handoff regression reported 246 passed and 2 skipped; a later
focused UI and summary-only check reported 4 passed.

## Native handoff core and environment reduction (2026-12-03)

The resume core records native handoff intent and receipt when supplied with a
confirmed-stopped original owned session; native-only claim mode survives
reattachment. No production caller is wired and no replacement native agent is
launched; cross-process unknown work remains blocked. The bridge now filters
common sensitive environment variable names for native subprocesses, with an
explicit provider-authentication impact and no same-account isolation claim.
Independent ordinary-function checks covered nested paths and claim reattachment;
related synthetic regression reported 92 passed. Prior security-review rejection,
real-provider validation and full mixed-team recovery remain open. See the native
handoff core candidate delivery. Nothing was installed or published.
## Native handoff console candidate (2026-12-03)

The candidate API and UI can prepare a native worker handoff against the
original owned session and team; the server chooses the source rather than
accepting a client path. An independent functional review passed 9 synthetic
checks and identified a misleading summary status, now corrected with a UI
regression and rechecked. Broader regression: 101 passed, 1 skipped; the final
wording also passed its focused UI regression. Preparation does not start the replacement or complete mixed-team
recovery. Same-account native agents can still access saved credentials;
environment filtering is not credential isolation. Do not use real provider
keys for a native team validation on this candidate until isolation is
implemented and verified. No installation, merge, release, or live three-way
validation was performed. See the native handoff candidate delivery report.

## Native successor candidate and isolation investigation (2026-12-03)

Durable native successor intents and receipts now have synthetic executor
coverage, mixed direct/native summary coordination, and cleanup failure fencing
within the running process. A reviewed cleaned-error state retains an unknown
result without automatically resending it. No real isolated executor exists;
the console supplies none. Cross-restart global fencing and unfinished update
recovery are still missing. Separate Windows user isolation with an independent
Git copy is a potential design, not yet implemented or verified. Functional
review: 37 synthetic tests passed; broad regression before the final error fix:
111 passed, 1 skipped; final focused regression: 41 passed. No real three-way
validation, install, merge, or release. See native successor delivery report.

## Recovery fence and queued updates candidate (2026-12-04)

Newer consoles on the same Windows user share a private native-cleanup fence
across state directories. General native teams and manually launched agents
record an intent before launch; confirmed cleanup records completion. Older
consoles and external processes are not covered, and previously unknown records
from other stores are not imported. There is no verified manual unblock flow.
The production native successor factory remains disabled. Provably unsent,
untargeted text updates can be resumed in order with durable intents and
receipts; unknown and native-targeted updates remain for inspection. The
independent functional review reported 48 passing synthetic tests; broader
regression reported 203 passed and one skipped. See the 2026-12-04 recovery
review. This is an unmerged candidate. An isolated candidate console was
started for the user's requested three-way validation; login and live provider
calls have not yet occurred.

## Candidate three-way live validation (2026-12-04)

The user logged in to the candidate console and supplied saved provider keys.
DeepSeek, Agnes AI and OpenCode received the three intended subtasks. On the
first run Agnes and OpenCode responded, but DeepSeek's worker response hit its
length limit and was marked failed; the summary correctly reported an
incomplete task. The reported native test file was independently read and its
Git worktree status and base commit were checked.

A second, concise task produced responses from all three workers and a summary
that disclosed missing independent verification and alignment. The second
native test file contained the requested synthetic marker, was untracked, and
the worktree HEAD matched f9b05b1e8c8909fbe148f75fba311800173805ce. This
validates the observed delegation and file in the assigned worktree, not OS
confinement, interrupted recovery, or real resumed task updates. The candidate
remains unmerged and is not the installed production console.

## Pre-plan update recovery fix (2026-12-04)

A live candidate test stopped a mixed team while its planner request was
unconfirmed; an unsent general text update was preserved as paused but its
recovery was refused because no worker had a subtask yet. The candidate now
allows a narrow native-mode, empty-worker claim for the first eligible paused
text update when no worker has a subtask. It does not resend the unknown plan,
complete blocked workers, or start a native successor; its permanent empty
selection is disclosed in the UI. Independent functional review reported
46 synthetic checks passed, and integrated regression passed 63. A second live
attempt reached the planner output limit before assigning work, also leaving a
paused update. The candidate console has been restarted for live revalidation;
the user must log in again. No recovery result has yet been claimed.

Live revalidation after restart: the original synthetic mixed-team record was
selected in the candidate console with native work retained for review and an
empty worker selection. The previously paused text update was dispatched to
DeepSeek and returned a text response; the update receipt changed to
`responded`, the three original workers remained blocked, and summary remained
pending. After closing and reattaching the same claim, the response and receipt
were unchanged and no new pending update was shown. The recovery session was
then closed with cleanup confirmed. This verifies the observed update-only
path, not native successor execution or full mixed-team recovery; provider-side
request accounting was not inspected. The candidate remains unmerged.

## Native successor and replanning candidate (2026-12-04)

The candidate now journals explicitly acknowledged replanning and starts a
native successor against a prepared worktree using owned process cleanup and
local/shared fences. Native attempts are serialized and unknown outcomes do not
replay. For new versioned source records, cross-restart handoff is limited to a
native worker with no sent prompt, strictly ordered complete source receipts,
matching local/shared fence receipts, retained lease and verified worktree
identity. Older or uncertain sources stay blocked. Independent functional
review found and rechecked six issues; an earlier broad synthetic run reported
96 passed, and a later focused run 60 passed. See the native successor recovery
review for scope. The candidate console has been restarted for live validation;
the real successor and cross-restart workflow are not yet verified. This is not
OS or key isolation, and the candidate is not released or merged.

Live cross-restart validation (2026-12-05): a new synthetic three-worker run
was stopped during planning, after the OpenCode workspace, spawn and cleanup
receipts were recorded and before any native prompt. After restarting the
candidate console, the user logged in and the same record was explicitly
replanned. DeepSeek and Agnes returned their text assignments; the operator
prepared the native handoff in the UI, and OpenCode ran in the fresh target
`team-26bb0090fb9a313f8c6ca834-2`. All three attempts and the summary returned
responses; cleanup was confirmed and the recovery session was closed. An
independent local check found the target at base
`f9b05b1e8c8909fbe148f75fba311800173805ce`, with only the untracked test file
`resume-native-live.txt`; its bytes equal `RECOVERY-NATIVE-LIVE-20261205` plus
one LF. The summary correctly qualified its conclusions as worker reports.
The UI still reports `requires_review`, and preparing the native handoff requires
an explicit operator action. This validates the narrow unsent-native scenario,
not automatic recovery of unknown native work or operating-system isolation.
An earlier stopped test had unknown worker prompts and was retained without
replay. No merge or release was performed.

## Automatic native handoff candidate (2026-12-05)

After acknowledged replanning, eligible unsent native workers are handed off
and dispatched serially using the existing durable stop proof and fences.
Reattachment resumes prepared or unattempted workers; unknown native outcomes
block further automatic dispatch. The UI distinguishes active processing,
unknown outcomes, unfinished work and received summaries. Independent review
found two reattachment and manual scheduling races; both were fixed and the
reviewer reported 16 synthetic checks passing. The integrated regression passed
51 tests; a subsequent focused UI/queue run passed 3. The initial test run was
blocked by access to the default pytest temporary directory; fresh dedicated
temporary directories worked. The prior manual cross-restart live run does not
validate this new automatic path. No merge, release, or OS isolation is claimed.

Live validation of the automatic path (2026-12-05): the candidate console stopped
a new synthetic DeepSeek/Agnes/OpenCode team during planning, with an unsent
native task and complete stop receipts. In the same console session, explicitly
acknowledged replanning and native recovery started; without pressing the manual
handoff button, the console prepared a fresh worktree and launched OpenCode.
Both direct workers and the native successor returned, the summary returned,
and the recovery session closed with cleanup confirmed. An independent local
check verified target `team-8d1ea1a46177e0842829ab9d-2` has base
`f9b05b1e8c8909fbe148f75fba311800173805ce`, only the untracked file
`auto-handoff-live.txt`, and exact bytes `AUTO-HANDOFF-20261205`. The summary
correctly distinguished worker claims from its own verification. Agnes suggested
example handoff fields which this test did not establish as an actual schema;
the summary called their values missing. This run did not restart the console
between stop and automatic recovery; cross-restart was previously verified using
the manual handoff path. The candidate remains unmerged and unreleased.

Cross-restart automatic validation (2026-12-05): a fresh synthetic mixed team
was stopped during planning with no native prompt and complete native stop
receipts; the candidate console was then restarted. After the user's login,
explicit replanning and native recovery automatically prepared and launched the
OpenCode successor without the manual handoff control. DeepSeek, Agnes and
OpenCode all responded, followed by a summary that distinguished reports from
independent verification. Recovery closed with cleanup confirmed. A separate
local check verified target `team-fd54f845f29976a589fab4fc-2` at base
`f9b05b1e8c8909fbe148f75fba311800173805ce`, only the untracked test file
`restart-auto-test.txt`, with exact bytes `RESTART-AUTO-20261205`. This proves
the observed unsent-native path, not recovery of unknown native effects or OS
isolation. The candidate and other pre-existing changes remain uncommitted;
no merge or release was performed.

Release preparation: the 381-test candidate regression reported 378 passed,
2 skipped and one failure in an adversarial test's outdated `_child` wrapper
signature. The wrapper was updated to forward the existing `edit` argument;
no production logic was changed. The related handoff, tracked-file and durable
stop-evidence regression then passed 32 tests. The earlier failed result is
retained here and is not represented as a clean full-suite pass.

## Team closeout validation on Linux (2026-12-07)

At checkout `e7600df`, Git history includes recovery commit `ebdaddf`. The
coordination validator reported 235 existing format findings across 24 files;
no task card was accepted or moved. A separate Linux virtual environment ran
22 related test files: 102 passed, 62 skipped, 61 failed. Windows-only leases
and native handoff explain some failures, including 503 fence refusals, but
the remaining failures were not individually resolved. This is not a clean
regression or Windows validation. `node --check web/static/app.js` passed.
See `coordination/incidents/2026-12-07-team-closeout-validation.md` for the
blockers and local log locations. No live provider, credential or native agent
was used. The test command was:

```sh
python -m pytest -q --basetemp=/tmp/coord-validation-pytest \
  tests/scripts/test_auto_handoff_1205.py tests/scripts/test_console_credentials.py \
  tests/scripts/test_console_monitor.py tests/scripts/test_direct_model.py \
  tests/scripts/test_model_team.py tests/scripts/test_model_team_ui_review.py \
  tests/scripts/test_team_live_review.py tests/scripts/test_team_native.py \
  tests/scripts/test_team_native_handoff.py tests/scripts/test_team_native_successor.py \
  tests/scripts/test_team_native_update.py tests/scripts/test_team_recovery_independent.py \
  tests/scripts/test_team_recovery_integration.py tests/scripts/test_team_recovery_store.py \
  tests/scripts/test_team_resume.py tests/scripts/test_team_resume_api.py \
  tests/scripts/test_team_resume_runner.py tests/scripts/test_team_supervision.py \
  tests/scripts/test_team_handoff_api.py tests/scripts/test_native_handoff_independent.py \
  tests/scripts/test_handoff_tracked_functional_review.py \
  tests/scripts/test_direct_cleanup_independent_1204.py
```

## Coordination document and review evidence reconciliation (2026-12-07)

Normalized 24 existing coordination documents, preserving historical narratives
and task states; `python scripts/orchestrate.py validate` now passes. A seven-task
evidence inventory is in `coordination/delivery/team-closeout-evidence-2026-12-07.md`.
No task was accepted or moved. The historic review indexes explicitly do not
create formal task decisions.

On Linux with the explicitly loaded synthetic POSIX lease and AES-GCM test
adapter in `coordination/evidence/team-closeout-2026-12-07/posix_test_plugin.py`,
two separate pytest runs reported 91 passed, 8 skipped and 31 passed, 53 skipped.
The first used `test_model_team.py`, `test_model_team_ui_review.py`,
`test_team_live_review.py`, `test_team_supervision.py`,
`test_console_credentials.py`, `test_direct_model.py`, `test_auto_handoff_1205.py`,
`test_team_resume_runner.py`, and `test_team_handoff_api.py`. The second used
`test_team_recovery_independent.py`, `test_team_recovery_integration.py`,
`test_team_recovery_store.py`, `test_team_resume.py`, `test_team_resume_api.py`,
`test_team_native_successor.py`, `test_direct_cleanup_independent_1204.py`, and
`test_console_monitor.py`; all paths are under `tests/scripts/`. Use
`PYTHONPATH=coordination/evidence/team-closeout-2026-12-07 python -m pytest -q
-p posix_test_plugin` with those paths and a fresh external `--basetemp`.
These substitutions do not verify Windows locking, DPAPI, Credential Manager,
native handle operations or OS isolation. The prior unmodified-platform run
and the initial incomplete substitution run remain documented in the incident
and delivery report; neither was a clean run. No real agent or provider was used.

Follow-up: the validator's review-label substring check accepts indented
descriptive decision labels without checking a top-level decision. The nine
historical indexes contain no formal task decision; validator success is not
evidence of one. The issue and scoped next action are recorded in the 2026-12-07
team-closeout incident. No task state was changed.

## Review decision validator repair (2026-12-07)

`review-decision-validation-01` is submitted for independent review. The
validator requires one canonical top-level formal decision, recognizes explicitly
marked historical functional notes without task decisions, and rejects duplicate,
misplaced, invalid and contradictory metadata. Nine historical notes use the
marker; no pending task was accepted. Focused validator/profile checks passed
50 tests and board validation passed. An expanded Linux suite reported 57 passed,
18 failed; the resource sampler is Windows-only and the original output is
preserved in `coordination/evidence/review-decision-validation-01/`. The runtime
dependency test confirms a historical note cannot substitute for acceptance.
Independent review and Windows-native verification remain pending; see the
delivery report and closeout incident for limits.

Follow-up on 2026-12-08 Asia/Taipei: a synthetic healthy resource sample on
Linux yielded 22 passed, 3 failed and 1 deselected in the parallel runtime
suite. The remaining three test the Windows-only native mock launcher; the
substitution does not verify real resource sampling or Windows Jobs. The test
adapter and complete output are retained in the validation task's evidence.
GitHub PR #23 remains draft with no recorded independent review or CI status.

## Workspace drift follow-up (2026-12-11)

The task remains IN_PROGRESS. On Windows 11 Home with OpenCode CLI 2.2.0, a
disposable same-account negative control confirmed that a working directory
does not prevent external file access or child-process writes. Regression cases
were added for supported explicit warning forms and non-matching text; this is
not evidence of actual incident detection or OS isolation. See
`coordination/delivery/opencode-workspace-drift-2026-12-11.md` for scope,
evidence, the earlier policy rejection, independent review, and remaining
acceptance work. The final scoped synthetic suite passed 126 tests with 2
skipped using a fresh pytest temporary directory.

Later on 2026-12-11, the user selected a lightweight warning-and-stop workflow
without requiring a sandbox. A candidate also detects explicitly reported ACP
locations lexically outside the assigned workspace, attempts to stop the
affected worker, and distinguishes unconfirmed cleanup in the console. It
does not provide complete monitoring or confirmed notification to a named
human; independent review and live verification limits are recorded in the
delivery report. The task and incident remain open.
After review fixes, the scoped synthetic suite reported 131 passed and 2 skipped.

Further opt-in tests used OpenCode 2.2.0 with an isolated synthetic model
provider: an actual outside-location ACP update was detected in progress and
the owned Job reached zero active processes. A separate injected-event probe
also passed. These do not prove pre-operation prevention, no external process
or credential access, or reproduction of the original worktree incident. An
independently reviewed human-notification and acknowledgement proposal is in
`coordination/delivery/workspace-drift-human-notification-plan-2026-12-11.md`;
it is not implemented. The task and incident remain open.
The final scoped Windows regression, with the two opt-in real-process tests
enabled, reported 133 passed and 2 skipped.

The subsequent alert candidate records supported deviation events and stop
status in the private team recovery store, and lets the team-starting
administrator acknowledge a specific stop state. An independent security
review identified and prompted fixes for startup, acknowledgement and display
races; see `coordination/delivery/workspace-drift-alerts-2026-12-11.md`.
No external delivery is implemented. The underlying workspace incident and
broader task remain open.
The scoped Windows regression reported 175 passed and 2 skipped; after final
alert-store changes, the affected tests passed 11 cases and were independently
repeated.

PR #25 scoped acceptance rechecked the exact candidate and found an alert UI
refresh dependency on unrelated page requests. The alert now has an independent
login-bound polling loop, reviewed separately with logout and stale-response
tests. See `coordination/delivery/workspace-drift-pr25-closeout-2026-12-11.md`.
The local alert feature is complete within its stated scope; the broader
workspace-drift task and original incident remain open.
