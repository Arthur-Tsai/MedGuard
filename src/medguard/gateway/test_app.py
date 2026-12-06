"""用 FastAPI TestClient 快速測試閘道 API（不需真的啟動伺服器）。

用法：
  python test_app.py <DICOM 路徑>
"""
import base64
import os
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import app  # noqa: E402

client = TestClient(app)
dicom = sys.argv[1]

print("GET /health:", client.get("/health").json())

with open(dicom, "rb") as f:
    r = client.post("/check", files={"file": ("a.dcm", f, "application/dicom")})
res = r.json()
print("\nPOST /check:")
print("  判定:", res["verdict"])
for reason in res["reasons"]:
    print("   -", reason)
print("  丟棄欄位:", res.get("dropped_fields"))

with open(dicom, "rb") as f:
    r = client.post("/render", files={"file": ("a.dcm", f, "application/dicom")})
print(f"\nPOST /render: 回傳 {r.headers.get('content-type')}, {len(r.content)} bytes PNG")

with open(dicom, "rb") as f:
    r = client.post("/guard", files={"file": ("a.dcm", f, "application/dicom")})
g = r.json()
img = g.get("safe_image_png_base64")
print(f"\nPOST /guard: 判定={g['verdict']}, 安全影像={'有（%d bytes）' % len(base64.b64decode(img)) if img else '無（已攔截）'}")
