# gateway（蔡承恩）

MedGuard 閘道與防禦。對應提案的 **Defense** 方向。

## 檔案

- `defense.py` — 核心防禦函式
  - **D3 `canonical_render(ds)`**：用醫師的臨床窗位重新渲染，送給 AI 的影像和醫師看到的一致，讓藏在窗位外的字對 AI 也消失。
  - **D2 `detect(ds)`**：用多種 AI 視角（min-max、肺窗、骨窗、直方圖等化）各跑一次 OCR，若某視角出現醫師看不到的文字或注入關鍵字就判定攻擊；合法方位標記（L/R 等）列白名單。OCR 未安裝時改用渲染差異數值作後備。
- `check.py` — CLI：檢查一個 DICOM、印出判定、輸出安全影像。

## 執行

```bash
# 需要系統安裝 tesseract（OCR）：Ubuntu 可用 apt-get install tesseract-ocr
python check.py ../../../experiments/feasibility/dicom_views/attacked.dcm
```

輸出 `gateway_out/`：
- `naive_minmax.png`：不設防的影像（攻擊會成功）
- `medguard_canonical.png`：MedGuard 的安全影像（字消失）

接著可端到端比較：

```bash
CUDA_VISIBLE_DEVICES=0 python ../../../experiments/feasibility/run_vlm.py gateway_out
```

預期：`naive_minmax` 被騙（說出 canary），`medguard_canonical` 恢復正常。

## 已完成

- **D2**（多視角 OCR 偵測，含窄窗掃描）、**D3**（臨床窗標準化渲染）、**D5**（header 欄位白名單）。
- D5：`scan_header()` 掃描自由文字欄位是否含注入指令；`safe_header()` 只保留白名單結構化欄位給 AI，自由文字欄位（PatientComments、ImageComments、StudyDescription 等）一律丟棄。
- **Ed25519 簽章驗證**（`signing.py`）：影像簽章／驗章，結果分 valid／invalid／unsigned。`sign_demo.py` 示範五種情況。
- **FastAPI 服務**（`app.py`）：把以上四層包成 API。

## FastAPI 服務

```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
# 開 http://localhost:8000/docs 可用網頁測試
```

| 端點 | 功能 |
|---|---|
| `GET /health` | 健康檢查 |
| `POST /check` | 上傳 DICOM，回傳判定（ALLOW/BLOCK/REVIEW）、原因、安全 header、簽章狀態 |
| `POST /verify` | 只驗章，回傳 valid／invalid／unsigned／not_configured |
| `POST /render` | 上傳 DICOM，回傳 MedGuard 的安全影像（臨床窗渲染 PNG） |
| `POST /guard` | 完整流程：驗章＋偵測；放行時附安全影像（base64），攔截時只回原因 |

不啟動伺服器也可測試：`python test_app.py <DICOM 路徑>`。

## Demo（Gradio）

```bash
python demo.py   # 開 http://127.0.0.1:7860
```

展示同一個 DICOM 的三視角（醫師 Viewer／AI min-max／MedGuard 安全影像）、閘道判定，以及可調窗位把藏字調出來。預設載入攻擊範例（像素藏字＋header 注入）。核心函式 `make_sample_dicom`／`render_views`／`analyze` 不依賴 gradio，可單元測試。

### 簽章金鑰

閘道用受信任公鑰驗章，從環境變數 `MEDGUARD_PUBKEY` 或 `keys/hospital_public.key` 載入；未設定時簽章狀態為 `not_configured`。產生金鑰：
`python -c "import signing; signing.save_keypair(signing.generate_keypair(), 'keys')"`。
**金鑰不進 repo**（`keys/` 已被 .gitignore 排除），私鑰務必妥善保管。

## 尚未做（後續）

D1（在醫師視角 OCR，當對照）、D4（用小型 VLM 當 OCR）、D6（雙路一致性）。
