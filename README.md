# MedGuard: A Security Gateway against Hidden Prompt Injection in Medical Imaging AI

資訊安全原理與實務 期末專題｜組員：陳立亘（R12945052）、蔡承恩（B11401140）

國外已有醫院讓 **Vision-Language Model (VLM)** 讀取 X 光並草擬報告。若影像中藏有「忽略病灶」之類的文字，VLM 可能照著執行，這就是 **Prompt Injection**。醫療影像還有一個特有的風險：DICOM 影像在醫師的 Viewer、資安檢查與 AI 前處理中會經過不同的 **Rendering**（如 Windowing、縮放），同一個檔案可能呈現出不同內容，讓指令只在 AI 端看得到。

本專題提出 **MedGuard**：部署在院內 AI 前方的 **Security Gateway**，包含三個方向：

- **Measurement**：評估開源醫療 VLM 面對影像內隱藏指令時的易受攻擊程度。
- **Attack Analysis**：探討 DICOM Rendering 差異是否可能被用來隱藏指令。
- **Defense**：設計 Gateway 的影像檢查機制，並以 Demo 展示攔截流程。

- 產品提案（繳交版）：[docs/proposal.pdf](docs/proposal.pdf)
- 完整研究規劃（內部工作手冊）：[docs/research_plan.md](docs/research_plan.md)（Word 版：`docs/research_plan.docx`）
- 可行性實驗結果：[experiments/feasibility/RESULTS.md](experiments/feasibility/RESULTS.md)
- 重要決定紀錄：[docs/decisions.md](docs/decisions.md)
- 兩人目前進度：[docs/status/](docs/status/)
- 給 Claude 的專案說明：[CLAUDE.md](CLAUDE.md)

## 資料夾

| 路徑 | 內容 | 負責 |
|---|---|---|
| `experiments/feasibility/` | 可行性實驗（測試影像、DICOM 渲染差異攻擊、VLM 判讀） | 已完成 |
| `src/medguard/render/` | DICOM → 多種視角的 Rendering、渲染差分測試 | 陳立亘 |
| `src/medguard/attacks/` | 影像藏字攻擊產生器（含 Windowing／縮放差異）、Adaptive Attack | 陳立亘 |
| `src/medguard/gateway/` | MedGuard Gateway（FastAPI）、影像檢查與防禦、Digital Signature | 蔡承恩 |
| `src/medguard/eval/` | 評分、統計、圖表 | 蔡承恩 |
| `scripts/` | 跑實驗的批次腳本 | 共用 |
| `results/summary/` | 彙整後的小型結果（CSV、圖） | 共用 |
| `tools/` | 協作工具（建立 GitHub Issues 等） | 共用 |
| `data/`、`models/`、`runs/` | 影像、模型、原始輸出：**不進 git** | 各自本機 |

## 組員加入步驟（第一次）

1. 接受 GitHub 的 repo 邀請。
2. Clone：
   ```
   git clone https://github.com/Arthur-Tsai/MedGuard.git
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

## 本機防禦評估

使用 `scripts/defensive_eval/` 的 CPU 原型重跑 OCR 分流。安裝 `requirements.txt`，並確認 Tesseract 有英文語言資料。從 repo 根目錄執行。將 TCIA 的 LIDC-XML-only.zip 存為 `data/lidc_annotations.zip`，將 flaviagiammarino/vqa-rad 的 test Parquet 存為 `data/vqa_rad_test.parquet`。

```shell
python -X utf8 scripts/defensive_eval/download_lidc_sample.py
python scripts/defensive_eval/evaluate_dicom_data.py lidc
python -X utf8 scripts/defensive_eval/download_midi_sample.py --modality US DX CR MG MR --limit 60
python -X utf8 scripts/defensive_eval/download_midi_sample.py --modality US --limit 25
python scripts/defensive_eval/evaluate_dicom_data.py midi
python scripts/defensive_eval/prepare_vqa_rad.py --ocr
python scripts/defensive_eval/demo.py
```

[彙總結果](results/summary) 包含 LIDC-IDRI、MIDI-B 與 VQA-RAD。MIDI-B 品管標示為實驗加入的可見正常文字，原圖尚未對照官方像素答案鍵。這些實驗量測 OCR 分流，VLM 答題效用尚待實測。
