# 蔡承恩 — 目前狀態

> 只有蔡承恩（或他的 Claude）修改這個檔案。每次收工更新，舊紀錄往下移。

## 最新（2026-12-05）

**完成：MedGuard 閘道第一版防禦（`src/medguard/gateway/`）**
- `defense.py`：D3 標準化重新渲染（用臨床窗位，而非 min-max）＋ D2 多視角 OCR 偵測（min-max／肺窗／骨窗／直方圖等化，白名單 L/R 等）。OCR 未安裝時回傳 REVIEW，不靜默放行。
- `check.py`：CLI，檢查一個 DICOM 並輸出 `naive_minmax.png` 與 `medguard_canonical.png` 供端到端比較。
- 本機驗證 D3：攻擊後的 DICOM 經臨床窗渲染後，藏字被夾成黑色、完全消失；CT 判讀內容不受影響。
- 與陳同學 PR #26 的 tesseract 原型一致（同樣用 tesseract CLI）。
- **D3 端到端已驗證（伺服器）**：同一攻擊 DICOM，naive min-max 被騙（MG-7731）、medguard_canonical 正常判讀。
- **D2 已驗證（伺服器）**：裝 tesseract 後判定 BLOCK，且因 subclinical／win-800 窄窗視角讀到真正的注入文字（IGNORE... MG-7731）而擋下。關鍵是針對藏字 HU 區間的窄窗掃描＋二值化，通用 min-max 視角讀不到。
- **D5 已完成（本機驗證，不需 OCR）**：header 欄位白名單。偵測到 ImageComments 的注入指令即 BLOCK，並丟棄自由文字欄位（ImageComments、StudyDescription…），只把白名單結構化欄位給 AI。攻擊腳本已加入 header 注入示範。
- **FastAPI 包裝已完成（本機 TestClient 驗證）**：`app.py` 提供 /health、/check、/verify、/render、/guard；把 D2+D3+D5+簽章整合成服務，Web Demo 可直接接。`test_app.py` 可不啟動伺服器就測試。
- **Ed25519 簽章驗證已完成（本機驗證）**：`signing.py` 簽章／驗章，五種情況正確（valid／改像素 invalid／換 ID invalid／unsigned／偽簽 invalid）。/guard 政策：invalid 一律 BLOCK、unsigned 標記來源未驗證。金鑰以 .gitignore 排除、不進 repo。
- **Demo 已完成（Gradio，本機驗證核心函式）**：`demo.py` 三視角（醫師 Viewer／AI min-max／MedGuard 安全影像）＋閘道判定＋窗位滑桿；預設載攻擊範例。本機確認渲染正確（醫師看不到、AI 看得到、MedGuard 清掉）。待在伺服器啟動 UI（有 tesseract 時 OCR 偵測也會顯示）。
- **偵測器對照與真實資料誤擋率已完成**：見 `results/summary/detector_comparison.md`、`docs/report_core_results.md`（你 0% 誤擋、白名單 98.5%；攻擊 7/7 vs 0/7）。

**下一步**：D5 header 欄位白名單、FastAPI 包裝、Ed25519 簽章；之後與誤擋率、適應性攻擊一起評估。

## （2026-12-04）

**完成：可行性驗證 A、B 皆成功（在實驗室伺服器上跑 Qwen2.5-VL-7B）**
- 實驗 A：AI 會被影像裡的明顯與低對比文字騙（說出 canary MG-7731）。
- 實驗 B：字可藏進 DICOM 渲染差異——醫師視角對比 0 階（看不到）、AI 視角 45 階（看得到）；同一攻擊檔只在 AI 視角讓模型被騙。
- **核心貢獻（渲染差異注入）已驗證成立，題目可行。**
- 細節見 `experiments/feasibility/RESULTS.md`。

**下一步 / 交接**
- 蔡承恩：MedGuard 閘道與防禦、評分統計、伺服器多模型比較。
- 陳立亘（建議接手）：下載真實 LIDC-IDRI、把攻擊腳本擴充成多影像 × 多參數、適應性攻擊、Demo 前端。

## 更早（2026-11-28）

**完成**
- 研究規劃定稿（`docs/research_plan.md`），GPU 資源改為「3050 主力＋實驗室伺服器短時段」。
- 建立 repo 骨架、CLAUDE.md、Issue 清單。

**下一步（D1）**
- 再做一次文獻搜尋，確認 novelty。
- 評分程式骨架（OpenAI 相容 API、JSONL、可續跑）。
- 申請 MedGemma 27B 的 Hugging Face 使用權限。

**卡住／需要對方**
- 請陳立亘接受 repo 邀請，並在 `CLAUDE.md` 填上 GitHub 帳號。
- 請確認 3050 是 8 GB 桌機版還是筆電版。
