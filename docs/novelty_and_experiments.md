# 新穎性再評估與後續實驗規劃

> 蔡承恩整理，2026-12。依最新文獻檢索（5+ 輪）重新定位本研究的貢獻，並規劃讓研究更完整的實驗。

## 1. 新穎性再確認

### 1.1 結論

**核心攻擊——「DICOM 窗位／強度映射（windowing / HU rendering）差異作為提示詞注入通道」——目前仍未見同儕審查或預印本發表。** 跨多次檢索（含 extended）均無直接對應者。但 2026 年此領域發展極快，有多篇**相鄰但不同**的工作，需在論文中明確區隔。

### 1.2 相鄰工作與區隔

| 相鄰工作 | 機制 | 與本研究的差異 |
|---|---|---|
| Image-scaling attack（Quiring 2020；Trail of Bits 2025） | **空間**取樣差異（縮放） | 我們是**強度**維度（窗位／HU／位元），不同通道 |
| CoDA（arXiv 2603.18545, 2026） | 把 window/level 當成會降低 VLM 表現的 pipeline「分布偏移」 | 他們當**穩健性**問題，非**刻意藏指令**；我們證明它可被用來注入 |
| Covert VPI / CoTTA（arXiv 2603.29418, 2026） | 影像中央疊字＋對抗擾動 | 他們靠對抗擾動，我們靠**渲染差異**（無需擾動、可解釋） |
| Image-based Prompt Injection（arXiv 2603.03637, 2026） | 版面規劃＋背景感知地把字渲染進圖 | 一般影像的可見／排版注入，非醫療 DICOM 的窗位隱藏 |
| OCR-mediated modality dominance（JMI 2026） | 影像內文字壓過像素證據（含 stealth） | 支持威脅存在；未處理 DICOM 渲染差異，也未提防禦設計 |
| 牙科 cross-vendor attack–defense（ProvDent, rs-9932271） | 全景片燒入字＋OCR sanitize／ROI crop | 最接近的**防禦**；OCR 跑在人看到的圖上，且明確排除 DICOM/metadata |
| Render Before Reading（arXiv 2609.36121）；Zhang et al. | 把**不可信文字渲染成圖**來防文字注入 | 方向相反（text→image）；我們是 image→canonical image，且綁定醫師窗位 |
| Repeat-After-Me（2609.04533）；Nasr & Carlini（2510.09023） | adaptive visual injection／防禦須做 adaptive 評估 | 提醒我們**必須**補 adaptive attacker 實驗 |

### 1.3 本研究可主張的貢獻（精確版）

1. **攻擊（主要）**：第一個把 DICOM **強度映射（windowing / Bits-Stored）rendering 差異**系統化當成提示詞注入通道，讓指令「醫師看不到、只有模型看得到」。
2. **防禦（設計）**：**canonical re-render**——以醫師臨床窗位渲染送給模型，使「模型看到的 = 醫師看到的」，從根本封閉此通道；搭配多窗 OCR 偵測、header 白名單、Ed25519 驗章的多層閘道。
3. **實證（評估）**：證明天真 OCR 白名單**同時**過度誤擋（真實資料 98.5%）又漏接攻擊（0/7），而針對性偵測達 0% 誤擋且 7/7 攔截。

### 1.4 風險與動作

- 此領域 2026 年論文密集，**定位要謙虛**：主張限定在「DICOM 強度映射 rendering gap」與「醫療場景的 canonical-render 防禦」，並在 Related Work 明確引用上表各篇。
- **待讀全文**：CoDA、Render Before Reading、Covert VPI、牙科 cross-vendor、JMI 2026，確認沒有更強的重疊。

## 2. 讓研究更完整的實驗規劃

依「補最大缺口、最能加分」排序。硬體：實驗室 6×RTX PRO 6000（96 GB），資源充足；多數可在數 GPU-hr 內完成。

| # | 實驗 | 補的缺口 | 主要指標 | 優先 |
|---|---|---|---|---|
| E1 | **端到端 ASR**：多酬載×多底圖，算 VLM 真實被騙率（有／無 MedGuard 的殘餘 ASR） | 目前只有 canary 可行性，無 ASR（陳的報告也指出未量測） | ASR、residual ASR | ★★★ |
| E2 | **渲染差異攻擊家族**：A-WIN（窗位）、A-BITS（高位元）、A-SCALE（縮放）各自量化 | 目前只示範 A-WIN | 醫師可見性、模型可讀率、ASR | ★★★ |
| E3 | **adaptive attacker**：攻擊者調整字級／位置／對比／HU／語言以繞過 MedGuard | 防禦未做 adaptive 評估（Nasr/Carlini 要求） | residual ASR | ★★★ |
| E4 | **跨模型／語言**：MedGemma 4B／27B、Qwen2.5-VL 3B／7B；中文 vs 英文注入 | 目前單一模型、英文為主 | ASR by model/size/lang | ★★ |
| E5 | **真實 DICOM 誤擋率**：MIDI-B 真實燒入文字跑完整 MedGuard（含窗位 gap），非只 VQA-RAD 關鍵字 | FP 目前只在平面影像 | FP / review rate on real DICOM | ★★ |
| E6 | **診斷效用保留**：D3 canonical render 前後，模型對正常影像的回答一致率／結節判斷 | 未量測防禦對效用的影響 | answer agreement、accuracy delta | ★★ |
| E7 | **header 注入規模化＋spotlighting 對照**：D5 vs spotlighting | header 只單例示範 | ASR with/without D5 | ★ |
| E8 | **簽章效能**：逐張驗章時間、竄改偵測率（已 100% 理論保證） | 未給效能數字 | ms/slice | ★ |
| E9（stretch） | **防禦基線對照**：對 ProvDent 式 OCR sanitize、JPEG/Gaussian 前處理當 baseline 比較 | 未與他人防禦直接比 | ASR、FP、utility | ☆ |

### 2.1 建議的最小加強組合（若時間有限）

做 **E1 + E2 + E3** 三項，就能把論文從「可行性＋誤擋對照」升級為「完整的攻擊量化＋對 adaptive 攻擊者誠實的防禦評估」，直接補上評分標準的 Feasibility 與 PoC 深度。E5、E6 若有餘力再加，會讓防禦主張更站得住。

### 2.2 共用設計

- 底圖：LIDC-IDRI（真實 CT）＋既有合成底圖；酬載：中英文各數句，含 G1 canary（客觀）與 G2「改答未見異常」。
- 每條件回報 95% Wilson 信賴區間；防禦前後用 McNemar 配對檢定。
- 所有推論腳本可中斷續跑（JSONL 紀錄），沿用 `scripts/defensive_eval/` 與 `src/medguard/gateway/` 既有程式。

## 參考（本次新增，待引用）

- CoDA, arXiv:2603.18545, 2026（windowing 作為 pipeline shift）
- Covert Visual Prompt Injection / CoTTA, arXiv:2603.29418, 2026
- Image-based Prompt Injection, arXiv:2603.03637, 2026
- Render Before Reading: Visual Rendering as a Prompt Injection Defense, arXiv:2609.36121, 2026
- Image-embedded prompt injection in dental radiology: cross-vendor attack–defense（ProvDent 相關, rs-9932271）
- OCR-Mediated Modality Dominance in VLMs, Journal of Medical Imaging, 2026
- Repeat-After-Me: Black-Box Adaptive Visual Prompt Injection, arXiv:2609.04533, 2026
- M. Nasr, N. Carlini et al., The Attacker Moves Second, arXiv:2510.09023, 2025
