# 原生接手與混合團隊恢復：獨立功能審查

This index was added during document normalization; it does not create a task acceptance or change the historical review below.

- Review ID: 2026-12-04-native-successor-recovery-review
- Task ID: team-supervision-03
- Phase: agent-control-center
- Reviewer: independent reviewer; identity not recorded here
- Review Type: historical-functional
- Historical Result: limited functional review only; no task-board decision recorded in this document
- Reviewed At: 2026-12-04

## Summary

The dated review narrative below is authoritative for the reviewed candidate and its limits.

## Findings

See the original findings and rechecks below.

## Required Changes

See the original findings and any remaining limitations below; this index adds no new review decision.

## Scope Compliance

The review scope is limited to the candidate and checks described below; it does not establish task-wide acceptance.

## Validation Check

See the original review narrative below for test results, omissions, and timing.

## Accepted Artifacts

No task-level acceptance is recorded by this index. The artifacts examined are identified in the historical narrative below.

## Historical review

日期：2026-12-04
範圍：任務規劃與續跑、原生接手執行器、交接與跨重啟停止證據，以及主控台 API 的全域和本機 fence 接線。審查使用程式碼和合成測試資料，未讀取真實金鑰或私人紀錄。

## 發現與複核

1. **規劃請求遺漏總任務。** 規劃執行器原先只送出 JSON 規劃指示，無法讓規劃模型依據使用者的總任務分工。修復後，規劃提示包含總任務，並以假 Agent 測試檢查實際送出的內容。
2. **原生接手 fence 未確認仍可能啟動。** 接手執行器原先未嚴格驗證 fence 回傳值。修復後僅接受 32 位小寫十六進位標記；異常值不啟動 Agent，也不偽造清理收據。
3. **多個原生接手者可能互相阻擋。** 並行派工各自先寫 intent，可能讓後續 fence 檢查互相拒絕。修復後將原生派工及確認序列化，並在既有原生嘗試狀態未知時拒絕下一次派工；合成競態測試亦檢查關閉時排隊工作不會啟動。
4. **直接模型清理例外未可靠阻擋續跑。** `close()` 發生例外或清理完成訊號缺失時，原先可能錯誤視為已清理。修復後這些情況均維持清理未確認。
5. **空變更交接被拒絕。** 已確認移除空變更拒絕條件後，乾淨工作樹可以交接，現有身份、基底、索引與掃描檢查保留；已追蹤檔案修改及刪除的功能測試也通過。
6. **API handler 的匯入名稱遮蔽。** 跨重啟 fallback 在函式內匯入 `base_revision`，導致同一 handler 既有路徑引用尚未初始化的區域變數，表現為連線中斷。修正為獨立匯入名稱後，相關原生 fence API 合成測試通過。

跨重啟停止證據採獨立 proof 類型。審查確認其要求版本化來源紀錄、相同標記的本機與全域清理收據、有效 lease 和來源 revision、未送出工作提示的原生 worker、依序完成的 provision／spawn／cleanup 收據及 Git 工作樹身份。缺少新版本證據的舊紀錄保持阻擋；不以虛構的 AgentSession 代表已停止程序。本輪複核未發現新的功能性阻擋問題。

## 已執行測試

- 乾淨來源及已追蹤檔案修改／刪除交接：**7 passed**。
- 原生接手執行器、原生接手及續跑測試：修復 fence 回傳值後 **27 passed**。
- 規劃、續跑、原生執行器、fence 與交接合成回歸：相關修改階段 **49 passed**；序列化與關閉排隊測試相關回歸 **48 passed**。
- 最後一輪停止證據、修正匯入後的原生 fence API、直接模型清理及關閉排隊競態：**9 passed**。其中停止證據測試涵蓋正向交接、缺少版本、缺少全域收據、未知 prompt、操作順序錯誤與 lease 擁有權失效。

上述數字是不同修改階段和不同測試集合的結果，不能相加為互不重複的總數。

## 適用限制

停止證據只涵蓋明確版本化、原生 worker 尚未收到 prompt 且收據完整的窄範圍跨重啟情況，並不證明原生 Agent 的作業受到作業系統層級的工作樹隔離。舊紀錄或停止狀態不明時仍需保持阻擋。合成測試及 API 測試不能替代實際跨重啟主控台操作、混合團隊續跑和 DeepSeek／Agnes AI／OpenCode 三方分工驗證；這些驗證的結果須另行記錄。
