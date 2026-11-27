---
description: 開工：同步 repo、讀取兩人進度，報告今天該做的事
---

請依 CLAUDE.md 的「每次開工」流程執行：

1. `git pull --rebase`，然後 `git log --oneline -15` 看最近的變更。
2. 讀 `docs/status/chen.md`、`docs/status/tsai.md`，以及 `docs/decisions.md` 最上面三條。
3. 若 `gh` 可用：列出指派給我的 Issues、標籤為 `blocked` 的 Issues，以及最近 2 天有更新的 Issues。
4. 對照 `docs/research_plan.md` 第 8 章的逐日時程，判斷今天大約是 D 幾。

最後用 5–10 行中文報告：對方最新進度、我今天該做的 Issue（依優先順序）、有沒有在等對方的東西。不要開始寫程式，先等我確認。
