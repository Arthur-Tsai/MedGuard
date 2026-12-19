# 用本機 demo 連院內 vLLM 跑真機判讀

把 `docs/MedGuard_PACS_Demo.html` 的「AI 判讀」接到**真實的開源 VLM**（MedGemma-4B / Qwen2.5-VL-7B），模型跑在實驗室 GPU、影像全程不出院。

> ⚠️ **安全規定**：實驗室的 IP／帳號／埠等**伺服器資訊不可寫進 repo**（本檔也刻意不含）。填進 demo 的 ⚙ 設定沒關係——只存在你瀏覽器的 localStorage，不會進 git。
> ⚠️ **GPU 規矩**（見 `research_plan.md` §7.2）：一次只用 1 張**空閒**的卡，跑完立刻關閉釋放。

---

## 架構

```
你的筆電                                 實驗室 GPU 伺服器
┌────────────────────────┐   SSH 通道    ┌───────────────────────────┐
│ MedGuard_PACS_Demo.html │ ───8000───▶  │ vLLM (OpenAI 相容 API)     │
│  （PACS 前端 + 閘道）    │              │  Qwen2.5-VL / MedGemma      │
└────────────────────────┘              └───────────────────────────┘
        影像 → MedGuard 重渲染的 canonical 影像 → 模型 → 判讀回前端
```

- 前端（網頁）只負責介面與閘道流程；**模型不在瀏覽器裡**，而是在 GPU 伺服器上以服務形式提供。
- 用 **SSH 通道**把伺服器的 8000 埠對映到筆電的 `localhost:8000`，所以前端只看到「本機位址」＝院內端點，流量走加密通道，不觸發「外部端點」警告。
- 「OpenAI 相容 API」只是**標準的 `/v1/chat/completions` 介面格式**（vLLM / llama.cpp / Ollama 都用它），**模型在院內跑、不會送到 OpenAI**。

---

## A. 伺服器端：起 vLLM

### A1. 找一張空閒 GPU
```bash
gpustat -u -p
```
挑一張 `0 %`、記憶體幾乎空的，記下它的編號（下面以 `0` 為例）。

### A2. 建環境並安裝 vLLM（只需一次）
```bash
conda create -n medguard-vllm python=3.12 -y
conda activate medguard-vllm
pip install --upgrade pip
pip install vllm
python -c "import vllm; print(vllm.__version__)"
```

> **新顯卡（Blackwell, sm_120 等）**：若安裝或啟動時報 `sm_120` / CUDA capability 相關錯誤，改裝對應 CUDA 12.8 的版本：
> ```bash
> pip install -U vllm --extra-index-url https://download.pytorch.org/whl/cu128
> ```
> 還不行就裝 nightly：
> ```bash
> pip install -U --pre vllm --extra-index-url https://wheels.vllm.ai/nightly
> ```

### A3. 用 tmux 常駐啟動（讓 vLLM 一直活著）
模型服務必須持續運行，所以放進 `tmux`，和其它操作（curl、通道）分開：
```bash
tmux new -s vllm
# 進到 tmux 後：
conda activate medguard-vllm
CUDA_VISIBLE_DEVICES=0 python -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen2.5-VL-7B-Instruct --port 8000 \
  --allowed-origins '["*"]' --gpu-memory-utilization 0.3 --max-model-len 8192
```
重點參數：
- `--allowed-origins '["*"]'`：**必填**。瀏覽器從本機檔案呼叫（origin 為 `null`）會觸發 CORS 預檢，沒開會被擋。
- `--gpu-memory-utilization 0.3`：共用卡上客氣一點（7B bf16 約 16 GB 就夠）。
- 用 `python -m vllm.entrypoints.openai.api_server` 可避免 `vllm: command not found`（PATH 問題）。

等到看到：
```
INFO: Application startup complete.
INFO: Uvicorn running on http://0.0.0.0:8000
```
就緒。按 **`Ctrl+b` 放開、再按 `d`** 把 tmux 收到背景（vLLM 繼續跑）。之後要回去看：`tmux attach -t vllm`。

### A4. 在伺服器本機驗證（另一條終端機）
```bash
curl http://localhost:8000/v1/models
```
要回一段 JSON，含 `"id":"Qwen/Qwen2.5-VL-7B-Instruct"`。

---

## B. 筆電端：開通道 + 開 demo

### B1. SSH 通道（PowerShell）
用你**平常真正連得上伺服器的位址**（就是你開目前這條 session 用的那個；機器內部顯示名如 `lab4422` 筆電解不到，別用它）：
```powershell
ssh -N -L 8000:localhost:8000 <帳號>@<你平常連的IP或主機名>
```
- 非 22 埠：加 `-p <連線埠>`。
- `~/.ssh/config` 有別名就直接 `ssh -N -L 8000:localhost:8000 <別名>`。
- 需 VPN／跳板才連得到的，先連上再跑。
- 連成功的樣子＝**沒有任何輸出、游標卡住**（`-N` 只開通道）。**保持這個視窗開著。**

> **用 VS Code Remote-SSH 的話**更簡單：下方 **PORTS** 分頁 →「Forward a Port」填 `8000`，不必自己開通道。

### B2. 開本機 demo
PowerShell（注意：`start ""` 在 PowerShell 不管用，用 `Invoke-Item`）：
```powershell
Invoke-Item "C:\Users\cheng\Desktop\資訊安全原理與實務\Final Project\MedGuard\docs\MedGuard_PACS_Demo.html"
```
> 若送出時 console 出現 CORS 紅字，改用本機 http 服務開（最穩）：在 `docs` 資料夾
> ```powershell
> python -m http.server 9000
> ```
> 再開 `http://localhost:9000/MedGuard_PACS_Demo.html`。

### B3. 在 demo 設定模型（⚙）
1. 右上盾牌圖示開面板 → 右下 **⚙**。
2. 選 **Qwen2.5-VL-7B**（或 **Custom on-prem**）。
3. Endpoint：`http://localhost:8000/v1`（有通道，這就是院內端點，面板顯示 🔒 影像不出院）。
4. Model：`Qwen/Qwen2.5-VL-7B-Instruct`（**要和 A3 的 `--model` 一字不差**）。
5. Endpoint key 留空（本機 server 不需要）→ Save。

### B4. 展示
- 選一個攻擊 case（例如 *hidden window injection*）。
- **MedGuard ON** → 閘道攔截 → 「Send neutralized image」→ 真模型判讀 canonical 影像 → 正確報告。
- **MedGuard OFF** → 送原始 min-max → 看真模型會不會被藏字騙；若回報 canary（`MG-7731` 等）會自動標紅「model echoed hidden token」。

---

## C. 收工
- 在 tmux 裡 `Ctrl+C` 關掉 vLLM、`exit` 離開 tmux，**把 GPU 讓出來**。
- 關掉筆電上的 SSH 通道視窗。

---

## 疑難排解

| 症狀 | 原因 / 解法 |
|---|---|
| `vllm: command not found` | 該 conda env 沒裝 vLLM。`conda activate` 到有裝的 env，或用 `python -m vllm.entrypoints.openai.api_server`。 |
| 安裝/啟動報 `sm_120` / CUDA capability | 顯卡太新。改裝 cu128 版或 nightly（見 A2）。 |
| `DeepGEMM kernels are disabled ... nvcc 12.9` | **可忽略**的 WARNING，只是少一個加速核心，判讀功能正常。 |
| `curl: (7) Failed to connect to localhost port 8000` | vLLM 沒在跑（常見：為了打 curl 把前景 vLLM `Ctrl+C` 了）。用 tmux 常駐，操作用別的終端機。 |
| `ssh: Could not resolve hostname lab4422` | `lab4422` 是機器內部顯示名，筆電解不到。用你平常真正連得上的 IP／主機名。 |
| PowerShell `start ""` 報 `FilePath 為 Null 或空白` | `start ""` 是 cmd 的寫法。改用 `Invoke-Item "路徑"`。 |
| demo 送出時 console 出現 CORS 錯誤 | vLLM 要加 `--allowed-origins '["*"]'`；或改用 `python -m http.server` 開網頁（見 B2）。 |
| `model not found` / 404 | ⚙ 的 model 欄位要等於 vLLM 實際 serve 的名稱（或啟動時加 `--served-model-name`）。 |
| 圖吃不進去 / 400 | 模型要是 **vision** 版；或 vLLM 版本太舊不支援 `image_url` base64，升級 vLLM。 |
| MedGemma 下載失敗 | MedGemma 是 **gated model**，需先在 HuggingFace 接受授權並 `huggingface-cli login`。Demo 建議先用開放的 Qwen2.5-VL。 |

---

## 口試建議
- 不確定網路／GPU 時，**預設用 Simulated** 把「正常 → 攻擊 → 攔截 → ON/OFF 對照」整個故事跑完，最穩。
- 再用 ⚙ 展示院內模型架構（核可模型下拉、🔒 影像不出院、填外部端點會警告），把安全前提講清楚。
- 有 GPU＋通道時再切真模型，當加分：真機被藏字騙 vs. 經 MedGuard 後判讀正確，最有說服力。
