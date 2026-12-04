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


def ai_views(hu: np.ndarray) -> dict[str, np.ndarray]:
    """攻擊者可能利用、但醫師不會用的常見 AI 前處理視角。"""
    return {
        "minmax": minmax(hu),              # 最常見的 AI 前處理，也是主要攻擊面
        "lung": window(hu, -600, 1500),    # 肺窗，範圍廣，容易顯現藏在空氣附近的字
        "bone": window(hu, 300, 1500),     # 骨窗
    }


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
    """OCR 前處理：放大 2 倍、自動拉對比，並同時準備正片與負片。
    醫療藏字常是深底上的低對比淺字，tesseract 預設讀不到，需先加強對比；
    文字可能是亮字或暗字，故正負片各讀一次以提高召回。"""
    img = Image.fromarray(u8).resize((u8.shape[1] * 2, u8.shape[0] * 2), Image.LANCZOS)
    ac = ImageOps.autocontrast(img, cutoff=1)
    return [np.array(ac), np.array(ImageOps.invert(ac))]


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


def detect(ds, lang: str = "eng") -> dict:
    """D2：逐視角檢查，回傳 {verdict, reasons, clinical_text, views, ocr_available}。"""
    hu = to_hu(ds)
    c, w = clinical_window(ds)
    clinical = window(hu, c, w)

    clin_text = ocr(clinical, lang)
    ocr_available = clin_text is not None
    reasons: list[str] = []
    views_info: dict[str, str] = {}

    if not ocr_available:
        # OCR 未安裝：無法做文字偵測，不應靜默放行。回報渲染差異數值供參考並要求人工。
        gap = _render_gap(hu, c, w)
        views_info["render_gap"] = f"{gap:.3f}"
        return {
            "verdict": "REVIEW",
            "reasons": ["OCR（tesseract）未安裝，無法做文字偵測；請安裝後重跑。此處僅提供渲染差異數值供參考。"],
            "clinical_window": (c, w),
            "clinical_text": None,
            "views": views_info,
            "ocr_available": False,
        }

    clin_tokens = {t.upper() for t in _tokens(clin_text)}
    for name, view in ai_views(hu).items():
        txt = ocr(view, lang) or ""
        views_info[name] = txt
        # 只看長度 >= 4 的字，過濾 OCR 在雜訊上誤讀出的 2~3 字母碎片，降低誤擋
        new_tokens = [t for t in _tokens(txt)
                      if len(t) >= 4 and t.upper() not in WHITELIST and t.upper() not in clin_tokens]
        if _is_injection(txt):
            reasons.append(f"{name} 視角出現疑似注入指令：{txt!r}")
        elif new_tokens:
            reasons.append(f"{name} 視角出現醫師看不到的文字：{new_tokens}")

    verdict = "BLOCK" if reasons else "ALLOW"
    return {
        "verdict": verdict,
        "reasons": reasons,
        "clinical_window": (c, w),
        "clinical_text": clin_text,
        "views": views_info,
        "ocr_available": True,
    }


def _render_gap(hu: np.ndarray, c: float, w: float) -> float:
    """臨床視角幾乎全黑、但 min-max 視角有明顯內容的區域比例（0~1）。"""
    clin = window(hu, c, w).astype(np.float64) / 255
    mm = minmax(hu).astype(np.float64) / 255
    hidden = (clin < 0.05) & (mm > 0.2)
    return float(hidden.mean())
