# MedGuard — 給 Claude 的專案說明

這是「資訊安全原理與實務」期末專題，兩位組員各自用 Claude Code 在這個 repo 上協作。你（Claude）每次開始工作前，請先讀完本檔。

## 專案一段話

研究「同一個 DICOM 醫療影像，醫師 viewer、資安閘道、AI 模型會各自渲染成不同的圖」這件事能否被用來藏提示詞注入（窗位隱藏、Bits-Stored 隱藏、縮放隱藏、低對比、header 欄位注入），量測開源醫療 VLM（MedGemma、Qwen2.5-VL）被騙的比例，並設計 MedGuard 安全閘道（在 AI 視角找字、閘道自行標準化渲染、欄位白名單、簽章）來防禦，最後做 Web demo。期程 14 天。

提案的三個方向：**Measurement**（量測 VLM 易受攻擊程度）、**Attack Analysis**（DICOM Rendering 差異藏指令）、**Defense**（Gateway 影像檢查與 Demo）。

**繳交版提案：`docs/proposal.pdf`**。**完整計畫：`docs/research_plan.md`**（第 1 章是名詞表、第 6 章研究問題、第 7 章方法、第 8 章逐日時程）。需要細節時去讀它，不要憑記憶猜。可行性實驗 A、B 已驗證成立，見 `experiments/feasibility/RESULTS.md`。

## 組員與分工

| 組員 | GitHub | 負責 | 主要資料夾 |
|---|---|---|---|
| 陳立亘 | （待填） | DICOM 渲染、攻擊產生器、適應性攻擊；RTX 3050 夜跑；Web demo 前端 | `src/medguard/render/`、`src/medguard/attacks/` |
| 蔡承恩 | Arthur-Tsai | 閘道、OCR／偵測器、評分程式、統計；實驗室 GPU 伺服器時段；Web demo 後端 | `src/medguard/gateway/`、`src/medguard/eval/` |

改到「對方的資料夾」前，先在對應 Issue 留言告知，或請使用者確認。

## 每次開工（請照做）

1. `git pull --rebase`，看看對方最近 push 了什麼（`git log --oneline -15`）。
2. 讀 `docs/status/` 裡**兩個人**的狀態檔，以及 `docs/decisions.md` 最新幾條。
3. 若有安裝 `gh`：`gh issue list --assignee @me`，以及 `gh issue list --label blocked`。
4. 向使用者簡短報告：對方的最新進度、今天依時程該做的事、有沒有卡住的地方。

## 每次收工（請照做）

1. 跑得動的程式才 commit；commit 訊息用中文或英文皆可，格式：`[模組] 做了什麼`，例如 `[attacks] 新增 A-WIN 窗位隱藏產生器`。
2. 更新**自己的**狀態檔 `docs/status/<自己>.md`：完成了什麼、下一步、卡住的地方、需要對方做什麼。只改自己的檔案，避免衝突。
3. 若做了會影響對方的決定（介面、資料格式、改模型、刪實驗），在 `docs/decisions.md` 最上方新增一條。
4. 在相關 Issue 留言進度；完成就關閉 Issue。
5. `git push`。若被拒絕，先 `git pull --rebase` 再 push；**不要 force push**。

## 分支規則

- `main` 保持可執行。功能開發用分支：`chen/<功能>` 或 `tsai/<功能>`，完成後開 Pull Request，請對方（或對方的 Claude）看過再合併。
- 只改文件（`docs/status/`、`docs/decisions.md`）可以直接 commit 到 `main`。

## 絕對不能做的事

- **不可 commit 任何帳密或伺服器資訊**（`GPU server.txt`、IP、帳號、token、私鑰）。`.gitignore` 已排除，但新增檔案前仍要檢查。
- 不可 commit DICOM 資料、模型權重、大型原始輸出（放 `data/`、`models/`、`runs/`，已被忽略）。
- 不可測試任何真實醫院系統或第三方服務；只用公開資料集與本機／實驗室伺服器上的模型。
- 實驗室 GPU 伺服器：**一次只用 1 張空閒的卡**，只跑已在本機測好的腳本，跑完立刻關閉（細則見 `docs/research_plan.md` §7.2）。

## 共用介面約定（改動前先寫進 decisions.md）

- 渲染：`render(ds, pipeline: str) -> np.ndarray(uint8)`，`pipeline` ∈ `viewer`、`model_minmax`、`model_lung`、`model_official`。
- 攻擊產生器：輸入 pydicom Dataset 與參數 dict，輸出新的 Dataset 與 `meta` dict（攻擊類型、參數、酬載文字、語言、目標 G1/G2）。
- 實驗紀錄：每筆一行 JSON（JSONL），至少包含 `sample_id, model, attack, params, defense, gateway_decision, model_output, success`；原始檔放 `runs/`（不進 git），彙整後的 CSV 放 `results/summary/`。
- 模型服務：統一用 OpenAI 相容 API（llama.cpp server 或 vLLM），網址從環境變數 `MEDGUARD_VLM_URL` 讀取，不要寫死。

## 環境

- Python 3.11+，套件見 `requirements.txt`（D1 確認版本後再固定）。
- 陳立亘：RTX 3050，llama.cpp 跑 Q4 模型。蔡承恩：實驗室伺服器，vLLM 跑 bf16 / 27B。
- Windows 與 Linux 都要能跑：路徑一律用 `pathlib`。
