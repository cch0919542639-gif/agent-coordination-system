# PR #23 合併後驗證與後續安排

基準：2026-12-09 GitHub main `434b0fca7ec7bd61c6af26208d8b811bec70edff`，
PR #23 已合併，`review-decision-validation-01` 已 DONE。此文件是後續計畫；
尚未派工、改變其他任務決策或啟動外部服務。

## 既有證據與邊界

- 合併後在 Windows 以精確 main 執行 validator、profile、local-loop 與
  parallel-runtime 相關測試：120 項通過；coordination validation 與
  stdlib-only `web.api` 匯入通過，工作樹乾淨。
- 合併前的 22 檔 Windows team／recovery／handoff／console 回歸為
  224 項通過、1 項跳過；該結果不是最終 main 的 22 檔重跑結果，
  也不能把跳過項目視為通過。
- GitHub main 目前沒有 check runs；沒有 CI 執行不能算 CI 通過。
- `2026-12-07-team-closeout-validation.md` 仍為 OPEN，記錄包含已修復及
  仍待判定事項；舊日誌的狀態須結合後續證據，不可直接當現況。
- 相同 Windows 帳號的原生程序可能讀取該帳號憑證。工作樹與任務範圍
  規則不是 OS 或憑證沙箱，合成測試不能證明隔離。

## 執行順序

1. **對帳 incident 和七張 REVIEW 卡。** 以該精確 main 或開始時重新核對的
   main SHA，逐張讀取任務卡、delivery、獨立審查和對應版本。更新證據矩陣，
   把已解決、缺少證據與不適用分開；釐清 22 檔回歸的一個 skip 原因及是否
   影響其卡片。各卡依其權責另做決策；不得由 PR #23 的 DONE 推論其他卡
   accepted，也不因舊 incident 的部分事項修復就直接關閉 incident。
2. **準備重複驗證。** 將 main 的 120 項測試、coordination validator 和
   stdlib-only 匯入整理為可重現命令，評估現有 GitHub Actions 設定及 Windows
   runner 的成本、依賴、權限和秘密需求；在本機先準備可審查的 CI 候選，
   未獲外部啟用授權前不啟動或變更儲存庫設定。若第一步確認 22 檔的 skip
   屬實際驗收缺口，再針對精確 main 在隔離環境補測並保存結果。
3. **另訂安全邊界需求。** 將 OS 與憑證隔離作為設計／威脅模型工作：先列
   身分、跨程序存取、憑證可見性及預期拒絕情境，再選擇具相應隔離能力的
   測試環境和驗收方法；不可把同帳號工作樹或成功執行測試視為隔離證明。
4. **僅在有明確用途及授權時安排 live provider。** 先寫明供應商、資料、
   用量／費用上限、憑證處理、執行與停止條件，準備可審查範圍後才取得
   啟動授權。合成測試、過往版本 live 結果與新 main 的 live 結果分開記錄。

## 完成判準

- incident 的每個未決項目均有證據或明確後續責任與狀態；七張卡分別依
  任務權責作出決策或記錄具體阻礙。
- CI 候選可重現且經審查；是否啟用由儲存庫授權者決定。
- 涉及隔離或 live provider 的結果只在明確範圍與版本內作出結論。
