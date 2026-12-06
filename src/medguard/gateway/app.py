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

app = FastAPI(title="MedGuard Gateway", version="0.1")


def _read_ds(data: bytes):
    return dcmread(io.BytesIO(data))


def _png_bytes(u8: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(u8).convert("L").save(buf, format="PNG")
    return buf.getvalue()


@app.get("/health")
def health():
    return {"status": "ok", "service": "MedGuard Gateway"}


@app.post("/check")
async def check(file: UploadFile = File(...), lang: str = "eng"):
    """只做偵測，回傳判定與原因（JSON）。"""
    ds = _read_ds(await file.read())
    return JSONResponse(defense.detect(ds, lang=lang))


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
    result = defense.detect(ds, lang=lang)
    if result["verdict"] == "ALLOW":
        png = _png_bytes(defense.canonical_render(ds))
        result["safe_image_png_base64"] = base64.b64encode(png).decode()
    else:
        result["safe_image_png_base64"] = None
    return JSONResponse(result)
