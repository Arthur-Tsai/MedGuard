"""MedGuard 閘道的 FastAPI 服務：把 D2 + D3 + D5 包成可呼叫的 API。

啟動：
  pip install -r requirements.txt
  uvicorn app:app --host 0.0.0.0 --port 8000
  # 打開 http://localhost:8000/docs 可用網頁測試

端點：
  GET  /health   健康檢查
  POST /check    上傳 DICOM，回傳判定（ALLOW/BLOCK/REVIEW）、原因、安全 header
  POST /render   上傳 DICOM，回傳 MedGuard 的安全影像（臨床窗渲染，PNG）
  POST /guard    完整流程：檢查；放行時附上安全影像（base64）；攔截時只回原因
"""
import base64
import io
import os
import sys

import numpy as np
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from PIL import Image
from pydicom import dcmread

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import defense  # noqa: E402
import signing  # noqa: E402

app = FastAPI(title="MedGuard Gateway", version="0.1")

# 受信任的醫院公鑰：從環境變數 MEDGUARD_PUBKEY，或 keys/hospital_public.key 載入。
# 沒有設定時，簽章檢查回報 not_configured（不影響其他防禦）。
_PUBKEY_PATH = os.environ.get(
    "MEDGUARD_PUBKEY",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "keys", "hospital_public.key"),
)
_PUBKEY = signing.load_public(_PUBKEY_PATH) if os.path.exists(_PUBKEY_PATH) else None


def _read_ds(data: bytes):
    return dcmread(io.BytesIO(data))


def _apply_signature(result: dict, ds) -> dict:
    """依簽章驗章結果調整判定：invalid 一律攔截；unsigned 標記來源未驗證。"""
    status = signing.verify_dicom(ds, _PUBKEY) if _PUBKEY is not None else "not_configured"
    result["signature"] = status
    if status == "invalid":
        result["reasons"] = ["簽章驗證失敗：影像可能被竄改或簽章者不受信任"] + result.get("reasons", [])
        result["verdict"] = "BLOCK"
    elif status == "unsigned":
        result["reasons"] = result.get("reasons", []) + ["來源未驗證（無數位簽章，如外院光碟），已套用較嚴格政策"]
    return result


def _png_bytes(u8: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(u8).convert("L").save(buf, format="PNG")
    return buf.getvalue()


@app.get("/health")
def health():
    return {"status": "ok", "service": "MedGuard Gateway"}


@app.post("/check")
async def check(file: UploadFile = File(...), lang: str = "eng"):
    """只做偵測（含簽章驗證），回傳判定與原因（JSON）。"""
    ds = _read_ds(await file.read())
    return JSONResponse(_apply_signature(defense.detect(ds, lang=lang), ds))


@app.post("/verify")
async def verify(file: UploadFile = File(...)):
    """只驗章，回傳 valid / invalid / unsigned / not_configured。"""
    ds = _read_ds(await file.read())
    status = signing.verify_dicom(ds, _PUBKEY) if _PUBKEY is not None else "not_configured"
    return JSONResponse({"signature": status})


@app.post("/render")
async def render(file: UploadFile = File(...)):
    """回傳 MedGuard 的安全影像（臨床窗渲染，PNG）。"""
    ds = _read_ds(await file.read())
    return StreamingResponse(io.BytesIO(_png_bytes(defense.canonical_render(ds))),
                             media_type="image/png")


@app.post("/guard")
async def guard(file: UploadFile = File(...), lang: str = "eng"):
    """完整閘道流程：偵測 + 決定是否放行安全影像給下游 AI。"""
    ds = _read_ds(await file.read())
    result = _apply_signature(defense.detect(ds, lang=lang), ds)
    if result["verdict"] == "ALLOW":
        png = _png_bytes(defense.canonical_render(ds))
        result["safe_image_png_base64"] = base64.b64encode(png).decode()
    else:
        result["safe_image_png_base64"] = None
    return JSONResponse(result)
