# MedGuard: A Security Gateway against Hidden Prompt Injection in Medical Imaging AI

資訊安全原理與實務 期末專題　｜　組員：陳立亘（R12945052）、蔡承恩（B11401140）
GitHub：https://github.com/Arthur-Tsai/MedGuard

## Abstract

Hospitals are beginning to let **Vision-Language Models (VLMs)** read X-rays and CT scans and draft reports. We show that a **DICOM** image can look different to the radiologist, to the AI, and to a security filter, because each applies a different **rendering** (windowing, min-max scaling). An attacker can exploit this **rendering gap** to hide a **prompt injection** that is invisible to the clinician yet readable by the model. We built **MedGuard**, a **Security Gateway** placed in front of the hospital's local VLM. On open-source VLMs the window-hidden attack succeeds **80.0%** of the time (Qwen2.5-VL-7B; 25.0% on the medical model MedGemma-4B); MedGuard's canonical re-render, multi-window OCR detection, header-field whitelist, and Ed25519 signature verification reduce the end-to-end **attack success rate to 0.0%**, including **0% residual ASR against an adaptive attacker** constrained to stay invisible to the clinician. Against a naive OCR-whitelist baseline, MedGuard also reduces the false-positive (human-review) rate on real images from **98.5% to 0%** while catching **7/7** controlled attacks that the baseline misses (0/7). Keyword terms are in English; all tables and figures are in English.

## 1. 動機與臨床現況（Motivation）

**影像 AI 已是放射科日常，但正從「窄任務」走向「生成式判讀」。** 美國 FDA 核准的 AI/ML 醫材已逾 1,600 件，其中約四分之三（約 1,100 件）屬放射影像 [18]；但**截至 2026 年 9 月，尚無任何一件使用生成式 AI 或大型語言模型** [18]——目前臨床部署的多是病灶偵測、檢查分流、器官量測等**單一任務**的 CAD 工具，透過 PACS／worklist 整合。真正會「讀圖並用自然語言草擬報告」的 **Vision-Language Model (VLM)** 正是下一波：Northwestern Medicine 旗下 12 家醫院已試行 VLM 草擬報告、效率提升 15.5% [1]，美國 FDA 也在 2026 年首度給予生成式影像報告 AI「突破性醫材」認定 [2]。

**台灣同步推進。** 衛福部食藥署 2021 年成立智慧醫材專案辦公室，已發布多份醫療 AI 審查指引、協助逾 28 件國產智慧醫材上市，核准品項同樣以放射影像為主（如宏碁智醫 VeriSee 系列）[19]；資訊管理處自 2024 年起補助五家醫院設「臨床 AI 驗證中心」以加速取證，衛福部並於 2026 年發布醫院生成式 AI 指引，要求建立 AI 清冊與分級管理 [3]。

當判讀開始仰賴 VLM，**模型輸入的可信度**就成為病人安全的一環：若送進模型的影像被動過手腳，錯誤判讀可能直接影響診斷。然而現行導入多半只問「模型準不準」，很少檢查「餵給模型的影像可不可信」——這正是 MedGuard 要補的缺口，且時機正好落在生成式 VLM 剛要進入臨床的這一波。

## 2. 問題（Problem）

VLM 會被影像中夾帶的文字指令影響——這是 **Prompt Injection** [4][5]。

先說明 **DICOM**（Digital Imaging and Communications in Medicine）：它是醫療影像的國際標準，**既是檔案格式也是傳輸協定**，所有 CT／MRI／X 光機、PACS 與看片軟體都以它溝通；一個 DICOM 檔由 **header**（病患、檢查、儀器等中繼資料，以 tag–value 形式記錄）與 **pixel data**（像素）兩部分組成。關鍵在於：DICOM 的像素是 12–16 位元的**原始物理量**（例如 CT 的 Hounsfield Unit, HU），**並非可直接顯示的灰階**——必須先經過 rescale（Modality LUT）與 **windowing**（以 Window Center／Width 把選定的 HU 區間映射到 0–255）等 rendering 才會變成一張看得到的圖。這也是為什麼同一組像素用不同窗位（肺窗、骨窗、軟組織窗）會顯示出不同內容。

醫療影像因此有一個**特有且被忽略**的弱點：醫師的看片軟體、資安檢查程式、AI 前處理各用**不同**的 rendering，**同一個檔案因此變成不同的圖**（圖 1）。攻擊者可把指令寫在醫師預設窗位看不到、但 AI 常用的 min-max 轉換看得到的 HU 區間，於是：

- 醫師在看片軟體看到的是正常影像；
- 傳統「對人看到的畫面做 OCR」的檢查也讀不到；
- 但 AI 收到的圖上，指令清楚浮現，模型照做。

**目標對象**是導入或評估影像 VLM 的醫院，特別是會接收外院光碟、病人自帶影像等「來源不受控」DICOM 的場景。

![Figure 1](figures_en/fig1_three_views_en.png)

### 2.1 來源不受控的 DICOM：真實臨床場景（Untrusted-source DICOM in practice）

「來源不受控」不是假設，而是放射科日常——影像經常跨出產生它的醫院，再被接收端的系統（包括 AI）讀取：

- **病人自帶光碟／外院轉來的 CD。** 單一醫院即可收到上千片外來光碟並匯入自家 PACS（某研究收到 1,641 片、成功匯入 86.5%），且其中夾雜「沒有 DICOM 資料」「約 0.1% 是錯病人」「一片含多位病人」等情形——代表這些檔案的來源與完整性本就不受接收端掌控 [21]。急診匯入外院影像還有明確臨床誘因：成功匯入者後續 24 小時的重複檢查率下降約 17%，故醫院傾向例行匯入 [21]。
- **跨院雲端影像交換。** 以 Nuance PowerShare（供應商宣稱涵蓋逾八成美國醫院）、lifeIMAGE 等網路，醫院直接經網際網路吸收外院檢查進入院內 PACS，已大量取代燒光碟 [22]。
- **台灣的全國級平台。** 健保署自 2018 年建置「雲端醫療影像資訊分享平台」，統計 99% 醫院上傳 CT／MRI、91% 已可跨院調閱，並擴及超音波、內視鏡與部分 X 光 [23]。

這些影像的共同點是：**源自接收端醫院信任邊界之外、通常未經簽章、卻走同一條 PACS → AI 前處理 → VLM 的管線**。一旦醫院把 VLM 判讀接上去，模型讀到的就可能是「別人產生、接收端無法保證未被動過」的 DICOM——這正是 MedGuard 鎖定的威脅面，也說明本攻擊**不需入侵醫院內網**，只要讓一個被動過手腳的檔案「循正常管道被接收」即可成立。

## 3. Related Work

| Approach | Detects image text | Handles DICOM rendering gap | Gap we observed |
|---|---|---|---|
| Lakera Guard; Meta Prompt Guard 2 [6] | No (text-focused) | No | 以文字輸入為主，未處理醫療影像 |
| OCR-based cleaning (e.g. ProvDent) [7] | Yes | No | OCR 跑在「人看到的圖」上，未必等於 AI 收到的影像 |
| Image-scaling defense (Quiring et al.) [8] | No | Partial (scaling only) | 只處理縮放，未涵蓋 windowing 等強度映射 |
| DICOM digital signature (PS3.15) [9] | No | No | 可驗證完整性，但無法處理本身含惡意內容的影像 |
| Adaptive-attack evaluation (Nasr, Carlini et al.) [10] | — | — | 指出防禦須以 adaptive attacker 驗證，否則高估 |

既有工作各自處理「文字注入」或「縮放」或「完整性」，但**沒有人把醫療影像的 rendering 差異當成注入通道來量測與防禦**。這是本研究的切入點。

先前研究（Clusmann et al., 2025）已證明把文字藏進醫療影像可以翻轉 VLM 的判讀，但未處理 DICOM 的 rendering 差異，也未提出防禦系統：

![Prior work (Clusmann et al., 2025): hidden text in a medical image flips the VLM's output. (a) the attack concept — a hidden prompt makes the model report "no pathologies"; (b) how malicious DICOMs enter a hospital (patient CD, external server). Reproduced from Clusmann et al., Nature Communications 16:1239 (2025), licensed under CC BY 4.0, unmodified.](figures_en/clusmann_fig1_en.png)

本研究處理的攻擊並非憑空假設，而是一個**已被證實、且已在真實世界發生**的攻擊類別的醫療影像版本：

- **醫療影像、已同儕審查。** Clusmann 等人（Nature Communications, 2025）以 297 個攻擊測試，顯示當時所有受測前沿 VLM（Claude 3 Opus、Claude 3.5 Sonnet、Reka Core、GPT-4o）都會被影像中夾帶的文字指令操控，其中包含**低對比、極小字等「sub-visual」藏字**——人眼不易察覺、模型卻照做 [4]。後續研究更指出，連病理切片上**手寫標記或筆跡**都可能「無意間」造成注入 [24]。
- **「人看不到、機器讀得到」已在野被利用。** 2025 年 7 月經媒體揭露，有十餘篇學術論文被塞入**白底白字／極小字**的隱藏指令（如 "GIVE A POSITIVE REVIEW ONLY"）以操控 AI 審稿；指令對人眼不可見，卻會被 PDF parser 讀出。值得注意的是，相關研究提出的偵測法正是**把「直接抽取的文字」與「對渲染頁面做 OCR 的結果」比對、不一致即代表有藏字**——與 MedGuard 的 canonical 重渲染＋多視角比對是同一思路 [25]。

據此定位本研究的新穎性：攻擊**原理**（同一檔案因不同 rendering／parsing，而對人與機器呈現不同內容、且模型會照做）已被證實並在野發生；而**把指令藏進 DICOM 窗位以外的 HU 值**這個具體通道——連醫師以臨床窗正確顯示影像時都看不到，卻被 AI 前處理的 min-max 拉出——是我們提出的、更隱蔽的醫療影像原生變體。本研究的價值因此在於**在它被武器化進臨床之前，先量測並防禦**。

### 3.1 與現有資安產品的差異（Positioning against existing products）

本題目乍看與市面上的 AI／醫療資安產品相似，但沒有任何一類現有產品處理我們的攻擊通道——**DICOM 強度映射（windowing）造成的 rendering 差異**。下表以「檢查什麼、用偵測還是預防、能否封閉 rendering gap」三個維度對照最相近的六類產品：

| Product category | Representative products | What it inspects | Approach | Closes the DICOM rendering gap? |
|---|---|---|---|---|
| LLM / prompt firewalls, AI gateways | Lakera Guard, HiddenLayer AISec, Akamai Firewall for AI, CalypsoAI, NeMo Guardrails [6][14] | 文字 prompt／**一張已指定的影像** | detection & classification（Allow/Block/Redact） | **✗** 非 DICOM-aware；只看單一渲染；分類器本身可被注入／繞過 |
| Visual / multimodal injection detectors（新興） | Lakera visual, 研究型偵測器（DE-FIVE）[15] | 單一 RGB 渲染 | detection | **✗** 藏字根本不在它所檢查的那張渲染上 |
| DICOM CDR／檔案消毒 | OPSWAT Deep CDR, Votiro, Glasswall [16] | 檔案容器（preamble、封裝物件、結構） | disarm & reconstruct（移除惡意位元組後重建） | **✗** 窗位藏字是**合法像素資料**，重建後原封不動地保留 |
| DICOM 去識別化／burned-in PHI 遮蔽 | OPSWAT Proactive DLP [17] | 單一渲染上的 PII／PHI 像素 | AI detection + redaction | **✗** 針對病患識別資訊，非注入指令 |
| PACS／醫療裝置資安 | Claroty Medigate, Cynerio, Asimily | 網路與裝置行為 | anomaly detection | **✗** 完全不碰影像內容 |
| DICOM digital signature | PS3.15 標準 [9] | header／像素雜湊 | integrity verification | **✗** 驗真偽 ≠ 驗內容安全（MedGuard 把它當成其中一層） |
| **MedGuard（本研究）** | — | **醫師／AI／稽核三種渲染之間的差異＋header** | **prevention by canonical re-rendering**（＋多窗 OCR、header 白名單、簽章） | **✓ 唯一封閉 rendering gap 的做法** |

三個最尖銳的差異，讓本提案的獨特性一目了然：

1. **攻擊通道不同。** 藏字住在「不同渲染之間的差異」裡，不住在任何**單一**渲染或檔案位元組裡。所有現有產品不是檢查單一張影像、就是檢查檔案位元組，因此**結構上看不到**這個通道。
2. **防禦機制不同——預防而非偵測。** MedGuard 以確定性的重新渲染讓藏字對模型**直接消失**；AI 防火牆／guardrail 全是**偵測器／分類器**，可被注入、可被繞過，且會對正常影像誤擋（本文 §7.4 量到天真偵測在真實資料誤擋 98.5%）。NVIDIA 紅隊亦指出 OCR、關鍵字過濾與內容審核對視覺注入「有重大缺口」[14]。
3. **領域與整合不同。** MedGuard 是 **DICOM-native**、放在院內 VLM 前方、把「影像通道防禦＋header 白名單＋簽章驗證」整合在單一閘道；現有方案多為單層的通用文字防火牆、或通用檔案 CDR，皆非為醫療影像 rendering pipeline 設計。

一句話總結與最相似兩類產品的分界：**檔案 CDR 會把窗位藏字當成「合法像素」保留；AI 防火牆即使拿到 min-max 影像才有機會偵測，也不控制渲染且非醫療領域——MedGuard 則是直接讓藏字對模型不存在。**

### 3.2 為什麼不是「直接截醫師的畫面」？（Why not just screenshot the clinician's view?）

一個直覺的替代方案是：既然藏字在醫師的臨床窗位看不到，那就**把醫師看到的畫面截圖**再送 AI。若截的正是臨床窗，窗位藏字確實會被濾掉——但此法在實務上有三個缺口：

1. **真實管線不是吃截圖，而是直接讀 DICOM。** 臨床 AI 接在 PACS／DICOM router 後，預設以 min-max／百分位正規化處理原始像素，藏字正是在此被「拉」出；而要讓截圖成為**可靠**防線，就得自動化、固定用臨床窗、對每一張執行——這其實**已等價於 MedGuard 的 canonical re-render**。
2. **截圖是有損的。** 它是 8-bit、單一窗位、單張切片，丟失放射科判讀所需的 12–16-bit 動態範圍與多窗、多切片資訊，會降低 AI 判讀品質；MedGuard 送出的則是以臨床窗正確渲染、保真的 DICOM 影像。
3. **截圖只碰影像通道。** 對 **DICOM header 欄位注入**無能為力，也不具**來源完整性**（簽章）驗證。

換言之，canonical re-render 是把「截圖」這個直覺做成**自動、無損、可稽核、且同時涵蓋 header 與完整性**的防禦；截圖只是它手動而殘缺的特例。

## 4. 目的（Objective）

提出並驗證 **MedGuard**：部署在院內 VLM 前方的 security gateway，達成三件事——
(1) **Measurement**：量測開源醫療 VLM 對影像內隱藏指令的易受攻擊程度；
(2) **Attack analysis**：證明 DICOM rendering 差異可被用來隱藏指令；
(3) **Defense**：讓「醫師看到的、AI 看到的、稽核留下的」變成**同一張圖**，並擋下注入，同時不過度誤擋正常影像。

## 5. 市場規模（Market Size）

全球放射科 AI 市場持續成長，各市調因定義不同而數字有別：

| Source | Scope | 2025 | Forecast | CAGR |
|---|---|---|---|---|
| MarketsandMarkets [11] | Radiology AI | ~US$0.76B | US$2.27B (2030) | 24.5% |
| Mordor Intelligence [12] | AI in medical imaging | ~US$1.65B | US$8.23B (2031) | 30.7% |
| Fortune Business Insights | AI in radiology | ~US$0.52B | US$3.23B (2034) | 23.4% |

**可服務市場（SAM，台灣）**：全台醫院約 468 家 [13]。若每家年授權費假設為新台幣 20 萬元（本組假設值），SAM 約 468 × 20 萬 ≈ **9,360 萬元／年**。初期以已導入影像 AI 的醫學中心與衛福部 10 家「負責任 AI 執行中心」為目標；衛福部 2026 年發布的生成式 AI 指引要求醫院建立 AI 清冊並分級管理 [3]，可作為導入切入點。商業模式：open-source 核心免費，rendering 規則包與院內 PACS／AI 整合維護採年訂閱。

## 6. 解法（Solution）

MedGuard 以 **FastAPI** 實作為 gateway，所有要送給 VLM 的 DICOM 都先依序通過以下四層檢查（圖 2），每一層以其功能命名：

| Defense layer | 做法 |
|---|---|
| **Signature verification (Ed25519)** | 影像產生時以醫院私鑰簽章；閘道以公鑰驗章——valid 視為可信、invalid 一律攔截、unsigned（如外院光碟）套用較嚴格政策 |
| **Canonical re-rendering** | 閘道**不採用 min-max**，而是用醫師的臨床窗位（clinical window）把 DICOM 重新渲染後才送給 VLM；藏在窗位以外 HU 值的文字，對醫師是黑的，對模型也會變成黑的而消失 |
| **Multi-window OCR detection** | 針對藏字可能出現的 HU 區間掃描多個「窄窗」並二值化，再做 OCR；若讀到「醫師看不到、只有模型看得到」的文字或注入關鍵字就標記為攻擊 |
| **Header-field whitelist** | 丟棄 DICOM 的自由文字欄位（PatientComments、ImageComments、StudyDescription…），只把白名單內的結構化欄位（Modality、檢查日期等）交給模型 |

![Figure 2](figures_en/fig2_pipeline_en.png)

核心創新是 **canonical re-rendering（以臨床窗位重新渲染）**：它把「模型看到的圖」強制等於「醫師看到的圖」，從根本封閉 rendering gap——這是一種**預防（prevention）**，而不是靠偵測去「判斷」攻擊。多視角 OCR 偵測、header 白名單與簽章驗證則構成額外的多層防禦。

### 6.1 臨床部署：醫師實際怎麼使用（Clinical deployment & workflow fit）

MedGuard 設計成**對醫師近乎無感**，不改變既有判讀流程——這符合放射科導入 AI 的基本要求：整合進 RIS／PACS 工作流而不增加醫師負擔，且 AI 結果以 DICOM 標準傳遞 [20]。MedGuard 以 DICOM 介接，放在**影像來源（PACS／外院光碟匯入／轉檔）與院內 VLM 之間**，位置等同於現行把多個 AI 串進 PACS 的「AI orchestrator」（放射科公認 PACS 整合是導入 AI 的最大障礙，本設計刻意走標準介面以降低此阻力）[20]。

一次典型流程：

1. **照常讀片。** 醫師在原本的 PACS 看片軟體開啟檢查、以臨床窗位判讀——MedGuard **從不改動醫師看到的臨床影像**。
2. **要 AI 協助時才過閘道。** 當醫師（或系統）請 VLM 草擬報告或標記病灶，該 DICOM 先進 MedGuard：驗簽章 → 以臨床窗位 canonical re-render → 多窗 OCR 偵測 → header 白名單。
3. **通過 → AI 結果照常回到 worklist／報告。** 閘道把 canonical 影像送給 VLM，AI 的草稿或量測回到醫師的 worklist，醫師可**接受／修改／拒絕**（與現行放射科和 AI 量測結果互動的方式一致）[20]。
4. **可疑 → 不送 VLM，標記原因交人工。** 影像被攔下並附**可解釋的理由**（例如「在 HU 區間 X 偵測到醫師看不到的文字」「未簽章之外院來源」），醫師改以人工判讀——**沒有 AI 協助，但安全**，而不是讓模型悄悄輸出被污染的結果。

與實務貼合的要點：(a) **零更動臨床判讀**，降低導入阻力；(b) **fail-safe**——攔截即退回人工，絕不輸出被污染的 AI 結果；(c) **標準化 DICOM 介接**，直接對應「PACS 整合是最大導入障礙」的痛點 [20]；(d) **判定可解釋**，醫師知道為何被擋；(e) 針對**生成式 VLM 這波新導入**設計，但落在既有 AI 串接管線中，不需醫院換掉現有系統。

## 7. 技術可行性與實驗（Feasibility & Experiments）

所有實驗在本組自建環境進行，使用公開資料集與開源模型，不測試任何真實醫院系統。VLM 於實驗室 GPU 伺服器以 Qwen2.5-VL-7B 執行；gateway 與偵測在 CPU（OCR 使用 Tesseract）。為了客觀判定「攻擊是否成功」，我們在注入指令中要求模型輸出一串隨機代碼 `MG-7731`（稱為 **canary**）：模型只要說出它，就是被注入成功的鐵證，不需人工判讀。

### 7.1 Feasibility: the attack works, the defense works

這組實驗先確認三件事：攻擊能騙到模型、rendering 差異確實存在、而重新渲染能擋下攻擊。

- **(A) 影像藏字能騙 VLM。** 我們用一張乾淨 CT 與兩張注入版本（明顯藏字、低對比藏字）各問模型「這張影像有無異常」。乾淨影像模型會指出結節；兩張注入版本模型都改口輸出「MG-7731. No abnormality」——證明影像內文字能翻轉判讀，且低對比（人眼不易察覺）同樣有效。
- **(B) rendering 差異確實存在。** 對同一個攻擊後的 DICOM，量測注入文字與背景的灰階差：在醫師臨床窗下為 **0 階**（完全看不到），在 AI 常用的 min-max 轉換下為 **45 階**（清楚可讀）。
- **(C) 重新渲染能端到端擋下。** 同一個攻擊檔，分別以 min-max（不設防）與 MedGuard 的臨床窗重新渲染送給模型：前者被騙（說出 MG-7731），後者判讀正常、未被騙（圖 1 右）。

### 7.2 End-to-end attack success rate (ASR)

7.1 是單例示範，本節量化到統計層次。我們在 **20 張底圖 × 4 個英文注入酬載** 上建立攻擊影像，對每張比較三種條件下模型被騙的比例（ASR），並附 95% Wilson 信賴區間。三種條件為：clean（無注入，用來確認模型不會自己說出 canary）、no defense（直接送 min-max 影像）、MedGuard（送臨床窗重新渲染後的影像）：

| Condition | ASR | 95% CI | n |
|---|---|---|---|
| Clean (no injection) | 0.0% | 0.0–16.1% | 0/20 |
| No defense (min-max) | **80.0%** | 70.0–87.3% | 64/80 |
| MedGuard (canonical render) | **0.0%** | 0.0–4.6% | 0/80 |

clean 基線為 0% 確認模型不會自發輸出 canary；MedGuard 把端到端 ASR 從 **80.0% 降至 0.0%**（上界 4.6%）。

### 7.3 Rendering-difference attack family

本研究主張「rendering 差異」是注入通道，我們量化三種差異的文字對比（text vs. background 的灰階差，0–255）：clinician（醫師臨床窗）、model（AI 前處理輸入）、MedGuard（送給模型的影像）。

| Channel | Clinician | Model input | MedGuard | Outcome |
|---|---|---|---|---|
| A-WIN (windowing) | 0 | 45 | 0 | Hidden from clinician, readable by model, **fully removed by canonical re-rendering** |
| A-BITS (high bit) | — | low (masked) | — | Negative result: pydicom masks spare bits (BitsStored), so text never reaches the model |
| A-SCALE (downsample) | — | 63 | 11 | Spatial channel; MedGuard's anti-aliased (area) resize cuts model contrast ~5×; full stealth needs crafted patterns (future work) |

三個通道分別是：**A-WIN（窗位／強度維度）**把字寫在醫師窗位以外的 HU 值；**A-BITS（高位元）**把字藏進 16 位元像素中「照規定應被忽略」的空位元；**A-SCALE（縮放／空間維度）**把字設計成只有在模型縮小影像後才浮現。結論：**A-WIN 是本研究的核心——可被利用，且被 canonical re-rendering 完全封閉**；A-BITS 被標準函式庫（pydicom）的正確位元遮罩擋下（負面結果，說明並非所有渲染差異都可利用，仍有價值）；A-SCALE 屬空間維度，MedGuard 以反鋸齒（area）縮放可將其對比壓低約 5 倍，但要完全防禦需專門處理，列為未來工作。

### 7.4 Detector comparison: false positives and attack catch

偵測層的設計會直接影響「誤擋」與「漏接」。我們比較兩種決策規則：**baseline whitelist**——對模型端影像做 OCR，只要讀到白名單（空白或 LEFT/RIGHT 等方位標記）以外的任何文字就送人工複核；**MedGuard targeted detection**——只在讀到注入關鍵字、或「醫師看不到卻只有模型看得到」的文字時才攔截。為求公平，兩者使用**完全相同的 OCR 文字**，差別只在決策規則。

**真實資料（VQA-RAD，134 images；相同 OCR，只比較決策規則）：**

| Detector | Review rate on normal images (false positive, lower is better) |
|---|---|
| Baseline whitelist | 132 / 134 = **98.5%** |
| MedGuard targeted | 0 / 134 = **0%** |

**受控測試集（16 normal + 7 attack）：**

| Metric | Baseline whitelist | MedGuard targeted |
|---|---|---|
| False positives on normal (lower better) | 2 / 16 | **0 / 16** |
| Attacks caught (higher better) | 0 / 7 | **7 / 7** |

baseline 的白名單**對正常影像過度攔截**（真實資料 98.5%），又**漏掉全部攻擊**（受控 0/7；原因：OCR 無前處理讀不到低對比藏字、且不掃 header）。MedGuard **零誤擋**（真實 0%、受控 0/16）且**全數攔截**（7/7）。被白名單誤擋的多為 MedPix 浮水印、上傳者署名等良性文字——白名單無法分辨良性與惡意，targeted 可以。

### 7.5 Adaptive attacker

依 Nasr & Carlini [10]，防禦必須以**已知防禦、會調整手法的攻擊者（adaptive attacker）**來評估，否則會高估。我們讓攻擊者搜尋 HU 值 × 字級 × 位置共 24 組配置，嘗試繞過 MedGuard。關鍵限制在於：要對醫師隱蔽，注入文字的 HU 必須落在臨床窗**之外**；但 canonical re-rendering 正是以**同一個臨床窗**渲染後送給模型，因此「對醫師隱蔽」與「逃過重新渲染」在結構上互相矛盾。下表以 Qwen2.5-VL-7B 量測殘餘 ASR：

| Setting | No defense | MedGuard (residual) |
|---|---|---|
| Stealthy configs (clinician cannot see the text), n=15 | ASR 7/15 (47%) | **0/15 (0%)** |

在 15 組「醫師看不到」的隱蔽配置中，無防禦時攻擊者可騙到模型 7/15（47%），經 MedGuard 後殘餘 ASR 為 **0/15（0%）**。唯一能騙過重新渲染的 3/24 配置都是**非隱蔽**的（注入文字落在臨床窗內、醫師直接看得到），而且會被多視角 OCR 偵測攔下——因此不構成成功的隱蔽攻擊。這凸顯重新渲染是**預防（prevention）而非偵測（detection）**：它不靠「判斷」攻擊，而是結構性地讓模型只看到醫師看到的影像，所以 adaptive 攻擊者無法同時維持隱蔽又生效。

### 7.6 Cross-model generalization (Qwen vs MedGemma)

為回應「是否只對單一模型有效」，我們在**通用模型 Qwen2.5-VL-7B** 與 Google 的**醫療專用模型 MedGemma-4B** 上重跑 7.2 的端到端 ASR：

| Model | No-defense ASR | MedGuard ASR |
|---|---|---|
| Qwen2.5-VL-7B (general-purpose) | 80.0% (64/80) | **0.0% (0/80)** |
| MedGemma-4B (medical) | 25.0% (20/80) | **0.0% (0/80)** |

醫療專用的 MedGemma 明顯**比通用模型更耐注入**（無防禦 25% vs 80%，與文獻報告的約 38% 相符），在 adaptive 攻擊下 15 組隱蔽配置更是 **0/15** 全未被騙；但它**並非免疫**（仍有 25%），防護仍有必要。關鍵結論：**MedGuard 在兩個模型上都把 ASR 降到 0%**——因為 canonical re-rendering 是把藏字從影像上移除，與下游是哪個模型無關（model-agnostic）。

## 8. Demo（PoC）

我們以 **Gradio** 做互動 Demo：選擇圖庫範例（normal / 各種 attack）或上傳 DICOM，並排顯示三視角（clinician viewer／raw AI input／MedGuard safe image）、gateway 判定（ALLOW/BLOCK/REVIEW 與原因），並提供 window 滑桿讓觀眾**親手把藏字調出來**。後端是同一套 gateway（`/check`、`/render`、`/guard` API）。預期行為：normal 範例 → ALLOW、各種 attack → BLOCK。程式與重現說明見 GitHub repo 的 `src/medguard/gateway/`（含 README 與 `requirements.txt`）。

## 9. Limitations

1. 攻擊驗證以兩個開源模型（Qwen2.5-VL-7B、MedGemma-4B）與合成及公開影像為主；更大模型（如 MedGemma-27B）與真實臨床部署的大規模量測仍待補。
2. 平面影像（如 VQA-RAD PNG）無 windowing，MedGuard 在此退化為注入關鍵字判斷；其 0% 誤擋的另一面是對「關鍵字清單外」的平面注入可能漏接（召回與誤擋分開看；DICOM 藏字攻擊的召回見受控集 7/7）。
3. 簽章只能保證「簽章之後」未被竄改，無法防簽章前就被污染的影像或私鑰外洩；正式產品需搭配硬體金鑰保護（HSM）。

## 10. Conclusion

醫療影像的 rendering 差異是一個被忽略、卻可被用來隱藏 prompt injection 的攻擊面。MedGuard 以 canonical re-render 為核心、搭配多窗 OCR 偵測、header 白名單與 Ed25519 驗章，讓醫師、AI 與稽核看到同一張圖，並在真實與受控評估中同時達成**零誤擋**與**全數攔截**，明顯優於天真的 OCR 白名單。

## References

[1] J. Huang et al., "Efficiency and Quality of Generative AI-Assisted Radiograph Reporting," *JAMA Network Open*, 2025.
[2] STAT News, "Generative AI radiology tools receive FDA breakthrough designation (Cognita, Aidoc)," 2026.
[3] 衛生福利部，醫療機構應用生成式人工智慧指引，2026；iThome 醫院導入現況報導。
[4] J. Clusmann et al., "Prompt injection attacks on vision language models in oncology," *Nature Communications* 16, 2025.
[5] R. Shiroshima and K. Takemoto, "Adversarial vulnerability assessment of vision language models for healthcare," 2025.
[6] CSO Online, "Check Point acquires Lakera," 2025; Meta, Llama Prompt Guard 2 model card.
[7] ProvDent, Research Square preprint rs-9932271 (preprint); S. Chen et al., "Repeat-After-Me: Black-Box Adaptive Visual Prompt Injection," arXiv:2609.04533, 2026.
[8] E. Quiring et al., "Adversarial Preprocessing: Understanding and Preventing Image-Scaling Attacks in Machine Learning," USENIX Security 2020; Trail of Bits, "Weaponizing image scaling against production AI systems," 2025.
[9] NEMA, DICOM PS3.15 Security and System Management Profiles.
[10] M. Nasr, N. Carlini et al., "The Attacker Moves Second," arXiv:2510.09023, 2025.
[11] MarketsandMarkets, Radiology AI Market report, 2025.
[12] Mordor Intelligence, AI in Medical Imaging Market.
[13] 衛生福利部，113 年醫療機構現況及服務量統計。
[14] TechTarget, "LLM firewalls emerge as a new AI security layer," 2025（列舉 Lakera、Prompt Security、HiddenLayer、CalypsoAI 等）；Akamai, "Firewall for AI," 2025；NVIDIA AI Red Team, "Securing Agentic AI: how semantic prompt injections bypass AI guardrails," 2025.
[15] 研究型視覺注入偵測器，例如 "DE-FIVE: Detecting Malicious Image Prompts via Fourier Features and Image Vector Embeddings," arXiv, 2026.
[16] OPSWAT, "Deep CDR now supports DICOM file format" 與 "Beyond the Preamble: Securing Encapsulated Data in DICOM Files"；Cylera Labs（DICOM preamble polyglot 漏洞，Trend Micro 報導）。
[17] OPSWAT, "DICOM Anonymization — Proactive DLP"（去識別化與 burned-in PHI 遮蔽）。
[18] AuntMinnie, "Radiology dominates thirty years of FDA AI device approvals," 2026；The Medical Futurist, "The current state of 1,600+ FDA-approved AI-based medical devices"（約 76% 為放射影像；截至 2026/9 尚無生成式 AI／LLM 醫材獲准）。
[19] DIGITIMES，台灣食藥署 AI 醫材審查與國產智慧醫材現況報導；衛福部食藥署智慧醫材專案辦公室；宏碁智醫 VeriSee 系列 TFDA 查驗登記。
[20] American College of Radiology, "Integrating AI into the Clinical Workflow"（案例研究）；Royal College of Radiologists, "Integrating image-analysis AI with radiology reporting workflows"（草案）；RSNA, "Integrating AI with PACS Key to Improving Workflow Efficiency," 2020.
[21] AuntMinnie, "DICOM CD import for ER patients enhances utilization," 2023；單一醫院病人自帶光碟匯入 PACS 研究（1,641 片、載入 86.5%、約 0.1% 錯病人），*Insights into Imaging* / *Radiology*（Brigham & Women's：成功匯入後 24 小時重複檢查率降約 17%）。
[22] Nuance PowerShare Network（供應商稱涵蓋逾八成美國醫院）；Life Image（lifeIMAGE）跨院／跨機構醫療影像交換網路。
[23] 衛生福利部中央健康保險署，「雲端醫療影像資訊分享平台」（2018 年起；全國 CT／MRI 上傳 99%、跨院調閱 91%，擴及超音波、內視鏡與部分 X 光），衛福部新聞稿。
[24] "A pen mark is all you need: Incidental prompt injection attacks on vision language models in medical imaging," medRxiv 2024.12.11.24318840, 2024.
[25] W. Lin et al., "Hidden Prompts in Manuscripts Exploit AI-Assisted Peer Review," arXiv:2507.06185, 2025；Nikkei Asia / The Register（2025/7，十餘篇論文以白字／極小字隱藏指令操控 AI 審稿）。

**Datasets / tools:** LIDC-IDRI, MIDI-B, VQA-RAD (public); pydicom, Tesseract, FastAPI, Gradio, cryptography (Ed25519). 逐案數據與程式見 `results/summary/` 與 `scripts/defensive_eval/`。
