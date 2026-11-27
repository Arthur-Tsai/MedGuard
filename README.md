# MedGuard：揪出藏在醫療影像裡的「隱形指令」

資訊安全原理與實務 期末專題｜組員：陳立亘、蔡承恩

同一個 DICOM 檔案，醫師的看片軟體、資安閘道、AI 模型會各自轉成不同的圖。本研究量測攻擊者能否利用這種差異，把指令藏在「只有 AI 看得到」的地方，並設計 MedGuard 閘道來防禦。

- 完整研究規劃：[docs/research_plan.md](docs/research_plan.md)（Word 版：`docs/research_plan.docx`）
- 重要決定紀錄：[docs/decisions.md](docs/decisions.md)
- 兩人目前進度：[docs/status/](docs/status/)
- 給 Claude 的專案說明：[CLAUDE.md](CLAUDE.md)

## 資料夾

| 路徑 | 內容 | 負責 |
|---|---|---|
| `src/medguard/render/` | DICOM → 三種視角的渲染、渲染差分測試 | 陳立亘 |
| `src/medguard/attacks/` | 攻擊產生器（A-VIS、A-LC、A-WIN、A-BITS、A-SCALE、A-META）、適應性攻擊 | 陳立亘 |
| `src/medguard/gateway/` | MedGuard 閘道（FastAPI）、防禦 D1–D6、簽章 | 蔡承恩 |
| `src/medguard/eval/` | 評分、統計、圖表 | 蔡承恩 |
| `scripts/` | 跑實驗的批次腳本 | 共用 |
| `results/summary/` | 彙整後的小型結果（CSV、圖） | 共用 |
| `tools/` | 協作工具（建立 GitHub Issues 等） | 共用 |
| `data/`、`models/`、`runs/` | 影像、模型、原始輸出：**不進 git** | 各自本機 |

## 組員加入步驟（第一次）

1. 接受 GitHub 的 repo 邀請。
2. Clone：
   ```
   git clone https://github.com/<owner>/MedGuard.git
   cd MedGuard
   ```
3. 設定自己的 git 名稱（若還沒設過）：
   ```
   git config --global user.name "你的 GitHub 帳號"
   git config --global user.email "你的 GitHub email"
   ```
4. 安裝 GitHub CLI 並登入（讓 Claude 能讀寫 Issues）：
   ```
   winget install --id GitHub.cli
   gh auth login
   ```
5. 在 repo 資料夾開啟 Claude Code，第一句話：
   > 請閱讀 CLAUDE.md 和 docs/research_plan.md，再看 docs/status/ 和指派給我的 Issues，告訴我今天該從哪裡開始。
6. 把自己的 GitHub 帳號填進 `CLAUDE.md` 的分工表並 push。

## 每天的節奏

- **開工**：跟 Claude 說「開工」，它會依 CLAUDE.md 先 pull、讀對方狀態、報告今日工作。
- **收工**：跟 Claude 說「收工」，它會 commit、更新自己的狀態檔、在 Issue 留言、push。
- 有影響對方的決定，寫進 `docs/decisions.md`。

## 安全提醒

伺服器帳密、IP、token、私鑰、DICOM 資料、模型權重一律不進 repo。伺服器登入資訊請私下傳給組員，不要貼在 Issue 或 commit 裡。
