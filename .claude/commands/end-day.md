---
description: 收工：commit、更新自己的狀態檔與 Issue、push
---

請依 CLAUDE.md 的「每次收工」流程執行：

1. `git status` 檢查變更。**先確認沒有帳密、伺服器資訊、DICOM、模型權重或大型輸出被加入**，有的話停下來問我。
2. 把能執行的程式 commit（訊息格式 `[模組] 做了什麼`）。
3. 問我是誰（陳立亘或蔡承恩），只更新自己的 `docs/status/<chen|tsai>.md`：完成、下一步、卡住／需要對方。
4. 若今天有影響對方的決定，在 `docs/decisions.md` 最上方新增一條。
5. 若 `gh` 可用，在相關 Issue 留言今天的進度；完成的 Issue 關閉。
6. `git pull --rebase` 後 `git push`。不要 force push；有衝突就停下來告訴我。

最後用 3–5 行報告推上去了什麼。
