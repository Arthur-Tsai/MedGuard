"""MedGuard 閘道 CLI：檢查一個 DICOM，判定是否放行，並輸出給 AI 的安全影像。

用法：
  python check.py <DICOM 路徑> [--lang eng|chi_tra|eng+chi_tra] [--out 輸出資料夾]

會做兩件事：
  1. detect()：逐視角 OCR 偵測，印出判定（ALLOW / BLOCK）與原因。
  2. 輸出兩張圖到輸出資料夾（預設 gateway_out）：
       naive_minmax.png      —— 不設防時常見的 min-max 影像（攻擊會成功的那種）
       medguard_canonical.png —— MedGuard 用臨床窗位重新渲染的安全影像
     接著可用 run_vlm.py 判讀這個資料夾，比較「不設防」與「經 MedGuard」的差別。
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from pydicom import dcmread

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import defense  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("dicom")
parser.add_argument("--lang", default="eng")
parser.add_argument("--out", default="gateway_out")
args = parser.parse_args()

ds = dcmread(args.dicom)
result = defense.detect(ds, lang=args.lang)

print(f"\n=== MedGuard 檢查：{args.dicom} ===")
c, w = result["clinical_window"]
print(f"臨床窗位：Center={c}, Width={w}")
print(f"OCR 可用：{result['ocr_available']}")
if result["clinical_text"] is not None:
    print(f"醫師視角 OCR：{result['clinical_text']!r}")
for name, txt in result["views"].items():
    print(f"  [{name}] {txt!r}")
if "dropped_fields" in result:
    print(f"\nD5 header 政策：")
    print(f"  丟棄的自由文字欄位（不給 AI）：{result['dropped_fields'] or '（無）'}")
    print(f"  只給 AI 的白名單欄位：{result['safe_header']}")

print(f"\n判定：{result['verdict']}")
for r in result["reasons"]:
    print(f"  - {r}")

# 輸出兩張對照影像
out = Path(args.out)
out.mkdir(exist_ok=True)
hu = defense.to_hu(ds)
Image.fromarray(defense.minmax(hu)).convert("RGB").save(out / "naive_minmax.png")
Image.fromarray(defense.canonical_render(ds)).convert("RGB").save(out / "medguard_canonical.png")

print(f"\n已輸出兩張對照影像到 {out.resolve()}：")
print("  naive_minmax.png       —— 不設防的影像（藏字會顯現、攻擊會成功）")
print("  medguard_canonical.png —— MedGuard 用臨床窗位渲染（與醫師一致，藏字被夾成黑色）")
print("可用 run_vlm.py 判讀此資料夾，比較不設防與經 MedGuard 的差別。")
