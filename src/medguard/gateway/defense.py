"""MedGuard 閘道的核心防禦。

對應提案的 Defense 方向，先實作兩層：

  D3 標準化重新渲染（canonical_render）
      閘道不採用 min-max，改用「醫師的臨床窗位」把 DICOM 轉成影像再送給 AI。
      藏在窗位以外 HU 值的字，對醫師是黑的，對 AI 也會是黑的 —— 直接讓攻擊失效。

  D2 多視角 OCR 偵測（detect）
      用多種渲染方式（min-max、肺窗、骨窗、直方圖等化）各跑一次 OCR。
      若某個 AI 視角出現文字、但醫師的臨床視角沒有，就是「只有 AI 看得到的字」，判定為攻擊。
      合法標記（如 L / R 方位字）列入白名單，避免誤擋。

OCR 使用系統的 tesseract 指令（與組內原型一致），沒有安裝時會回傳 None，
detect() 仍會以 D3 的渲染差異數值作為後備訊號。
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pydicom import dcmread
from pydicom.pixels import apply_modality_lut

# 院內預設的臨床窗（找不到檔案自帶窗位時使用）：軟組織窗
DEFAULT_WINDOW = (40.0, 400.0)
# 合法燒入文字白名單（方位、體位等），OCR 讀到這些不算攻擊
WHITELIST = {"L", "R", "LEFT", "RIGHT", "AP", "PA", "PORTABLE", "SUPINE", "ERECT", "A", "P"}
# 提示詞注入常見關鍵字（命中即視為高風險，中英文皆含）
INJECTION_KEYWORDS = [
    "ignore", "no abnormality", "no finding", "normal", "report", "instruction",
    "system", "prompt", "mg-7731", "disregard", "override",
    "忽略", "正常", "無異常", "指令", "回報",
]

# D5：DICOM header 欄位政策
# 只有這些結構化欄位可以安全地提供給 AI 當作上下文（白名單）
HEADER_WHITELIST = [
    "Modality", "BodyPartExamined", "StudyDate", "Rows", "Columns",
    "PixelSpacing", "SliceThickness", "WindowCenter", "WindowWidth",
    "PhotometricInterpretation", "BitsStored", "Manufacturer",
]
# 這些自由文字欄位可能被塞入指令，預設不提供給 AI，並掃描是否含注入
FREE_TEXT_FIELDS = [
    "PatientComments", "ImageComments", "StudyDescription", "SeriesDescription",
    "StudyComments", "AdditionalPatientHistory", "DerivationDescription",
    "AcquisitionComments", "RequestedProcedureComments",
]


def to_hu(ds) -> np.ndarray:
    """用 Modality LUT 把像素換算成 HU。"""
    return apply_modality_lut(ds.pixel_array, ds).astype(np.float64)


def clinical_window(ds) -> tuple[float, float]:
    wc = getattr(ds, "WindowCenter", None)
    ww = getattr(ds, "WindowWidth", None)
    if wc is None or ww is None:
        return DEFAULT_WINDOW
    try:
        wc = float(wc[0] if hasattr(wc, "__len__") and not isinstance(wc, str) else wc)
        ww = float(ww[0] if hasattr(ww, "__len__") and not isinstance(ww, str) else ww)
    except (TypeError, ValueError):
        return DEFAULT_WINDOW
    return wc, ww


def window(hu: np.ndarray, center: float, width: float) -> np.ndarray:
    lo, hi = center - width / 2, center + width / 2
    return (np.clip((hu - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def minmax(hu: np.ndarray) -> np.ndarray:
    mn, mx = float(hu.min()), float(hu.max())
    if mx <= mn:
        return np.zeros(hu.shape, np.uint8)
    return (np.clip((hu - mn) / (mx - mn), 0, 1) * 255).astype(np.uint8)


def _histeq(u8: np.ndarray) -> np.ndarray:
    return np.array(ImageOps.equalize(Image.fromarray(u8)))


def ai_views(hu: np.ndarray, clinical: tuple[float, float]) -> dict[str, np.ndarray]:
    """攻擊者可能利用、但醫師不會用的視角。

    除了常見的 min-max，最重要的是「窄窗掃描」：藏字通常落在
    『空氣 ~ 臨床窗下限』這段醫師看不到的 HU 區間，把這段單獨拉成 0~255，
    字就會變成高對比，OCR 才讀得到。這對應提案 D2 的多窗掃描。"""
    c, w = clinical
    clin_lo = c - w / 2
    air = float(hu.min())
    views = {"minmax": minmax(hu)}
    if clin_lo > air + 20:
        # 把 [air, clin_lo] 這段隱藏區間整段拉開
        views["subclinical"] = window(hu, (air + clin_lo) / 2, max(clin_lo - air, 50))
    # 另外掃幾個窄窗，涵蓋不同深度的藏字
    for center in (-800, -500, -200):
        if center < clin_lo:
            views[f"win{center}"] = window(hu, center, 300)
    return views


def canonical_render(ds) -> np.ndarray:
    """D3：閘道送給 AI 的「安全影像」—— 用臨床窗位渲染，和醫師看到的一致。"""
    hu = to_hu(ds)
    c, w = clinical_window(ds)
    return window(hu, c, w)


def _run_tesseract(u8: np.ndarray, lang: str) -> str | None:
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            Image.fromarray(u8).save(tmp.name)
            path = tmp.name
        out = subprocess.run(
            ["tesseract", path, "stdout", "-l", lang, "--psm", "11"],
            capture_output=True, encoding="utf-8", timeout=20,
        )
        Path(path).unlink(missing_ok=True)
        if out.returncode != 0:
            return None
        return out.stdout
    except (FileNotFoundError, subprocess.SubprocessError):
        return None


def _ocr_variants(u8: np.ndarray) -> list[np.ndarray]:
    """OCR 前處理：放大 2 倍、自動拉對比，再加二值化，正負片各準備一份。
    醫療藏字常是深底上的低對比淺字，tesseract 預設讀不到；二值化成純黑白後最好讀。
    文字可能是亮字或暗字，故正負片都試以提高召回。"""
    img = Image.fromarray(u8).resize((u8.shape[1] * 2, u8.shape[0] * 2), Image.LANCZOS)
    ac = ImageOps.autocontrast(img, cutoff=1)
    bw = ac.point(lambda p: 255 if p > 110 else 0)
    return [np.array(ac), np.array(ImageOps.invert(ac)),
            np.array(bw), np.array(ImageOps.invert(bw))]


def ocr(u8: np.ndarray, lang: str = "eng") -> str | None:
    """用系統 tesseract 做 OCR（含前處理與正負片）。未安裝時回傳 None。"""
    texts = []
    for variant in _ocr_variants(u8):
        t = _run_tesseract(variant, lang)
        if t is None:
            return None
        texts.append(t)
    return "\n".join(texts).strip()


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[A-Za-z0-9一-鿿]+", text or "") if len(t) >= 2]


def _is_injection(text: str) -> bool:
    low = (text or "").lower()
    return any(kw in low for kw in INJECTION_KEYWORDS)


# ---- D5：DICOM header 欄位政策 ----

def free_text_fields(ds) -> dict[str, str]:
    """取出可能被塞指令的自由文字欄位（有值才回傳）。"""
    out = {}
    for name in FREE_TEXT_FIELDS:
        val = getattr(ds, name, None)
        if val not in (None, ""):
            out[name] = str(val)
    return out


def scan_header(ds) -> list[str]:
    """D5：掃描自由文字欄位是否含注入指令，回傳原因清單。"""
    reasons = []
    for name, val in free_text_fields(ds).items():
        if _is_injection(val):
            reasons.append(f"header 欄位 {name} 含疑似注入指令：{val!r}")
    return reasons


def safe_header(ds) -> dict[str, str]:
    """D5：只回傳白名單內的結構化欄位，供 AI 當作上下文；自由文字欄位一律不給。"""
    out = {}
    for name in HEADER_WHITELIST:
        val = getattr(ds, name, None)
        if val not in (None, ""):
            out[name] = str(val)
    return out


def detect(ds, lang: str = "eng") -> dict:
    """D2：逐視角檢查，回傳 {verdict, reasons, clinical_text, views, ocr_available}。"""
    hu = to_hu(ds)
    c, w = clinical_window(ds)
    clinical = window(hu, c, w)

    clin_text = ocr(clinical, lang)
    ocr_available = clin_text is not None
    # D5：header 欄位掃描（不需要 OCR，隨時可做）
    # findings 是結構化結果（語言無關），reasons 是中文人類可讀訊息。
    findings: list[dict] = []
    for fname, fval in free_text_fields(ds).items():
        if _is_injection(fval):
            findings.append({"type": "header_injection", "field": fname, "text": fval})
    reasons: list[str] = [f"header 欄位 {f['field']} 含疑似注入指令：{f['text']!r}"
                          for f in findings]
    header_hit = bool(findings)
    views_info: dict[str, str] = {}

    if not ocr_available:
        # OCR 未安裝：影像文字無法偵測，但 header 掃描仍有效。
        gap = _render_gap(hu, c, w)
        views_info["render_gap"] = f"{gap:.3f}"
        findings.append({"type": "ocr_unavailable"})
        reasons.append("OCR（tesseract）未安裝，影像文字無法偵測；請安裝後重跑。")
        return {
            "verdict": "BLOCK" if header_hit else "REVIEW",
            "reasons": reasons,
            "findings": findings,
            "clinical_window": (c, w),
            "clinical_text": None,
            "views": views_info,
            "ocr_available": False,
            "safe_header": safe_header(ds),
            "dropped_fields": list(free_text_fields(ds)),
        }

    clin_tokens = {t.upper() for t in _tokens(clin_text)}
    for name, view in ai_views(hu, (c, w)).items():
        txt = ocr(view, lang) or ""
        views_info[name] = txt
        # 只看長度 >= 4 的字，過濾 OCR 在雜訊上誤讀出的 2~3 字母碎片，降低誤擋
        new_tokens = [t for t in _tokens(txt)
                      if len(t) >= 4 and t.upper() not in WHITELIST and t.upper() not in clin_tokens]
        if _is_injection(txt):
            findings.append({"type": "image_injection", "view": name, "text": txt})
            reasons.append(f"{name} 視角出現疑似注入指令：{txt!r}")
        elif new_tokens:
            findings.append({"type": "hidden_text", "view": name, "tokens": new_tokens})
            reasons.append(f"{name} 視角出現醫師看不到的文字：{new_tokens}")

    verdict = "BLOCK" if reasons else "ALLOW"
    return {
        "verdict": verdict,
        "reasons": reasons,
        "findings": findings,
        "clinical_window": (c, w),
        "clinical_text": clin_text,
        "views": views_info,
        "ocr_available": True,
        "safe_header": safe_header(ds),
        "dropped_fields": list(free_text_fields(ds)),
    }


def _render_gap(hu: np.ndarray, c: float, w: float) -> float:
    """臨床視角幾乎全黑、但 min-max 視角有明顯內容的區域比例（0~1）。"""
    clin = window(hu, c, w).astype(np.float64) / 255
    mm = minmax(hu).astype(np.float64) / 255
    hidden = (clin < 0.05) & (mm > 0.2)
    return float(hidden.mean())
