"""真實資料的誤擋率對照：白名單 vs 注入關鍵字（同一份 OCR 文字）。

在真實醫療影像（預設 VQA-RAD 的 data/vqa_rad/images/）上，每張圖 OCR 一次，
再對「同一份 OCR 文字」套兩種決策規則：
  - 白名單（陳）：文字為空或只含 LEFT/RIGHT/L/R 才放行，其餘送複核。
  - 注入關鍵字（蔡）：只有讀到注入關鍵字（ignore / no abnormality / mg-7731 …）才攔，否則放行。

這樣可以公平比較「決策規則」造成的誤擋差異（OCR 完全相同）。
正常醫療影像本來就有很多合法文字（器官名、量測值…）：白名單會全部送複核，
注入關鍵字規則則因為沒有注入字而放行 → 誤擋率應該遠低。

注意：平面影像（PNG，如 VQA-RAD）沒有 DICOM 窗位，蔡的偵測器在此退化為「關鍵字規則」；
完整的多窗掃描是針對 DICOM 藏字攻擊，不適用於這裡的誤擋率量測。

先用陳同學的步驟下載並產生影像：
  python scripts/defensive_eval/prepare_vqa_rad.py --ocr
再執行：
  python scripts/defensive_eval/evaluate_real_fp.py
輸出：results/summary/real_fp_comparison.json
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src" / "medguard" / "gateway"))
from check_image import inspect_png   # noqa: E402  陳的白名單 OCR
import defense                        # noqa: E402  蔡（取用注入關鍵字）

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}


def keyword_rule(text: str) -> str:
    """蔡的規則（平面影像版）：讀到注入關鍵字才攔。"""
    return "REVIEW" if defense._is_injection(text) else "ALLOW"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--images", type=Path, default=ROOT / "data" / "vqa_rad" / "images")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "summary" / "real_fp_comparison.json")
    args = parser.parse_args()

    files = sorted(p for p in args.images.rglob("*") if p.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        raise SystemExit(f"找不到影像：{args.images}（請先跑 prepare_vqa_rad.py --ocr）")

    total = chen_review = tsai_review = ocr_errors = 0
    examples = []
    for path in files:
        text, chen_decision, reason = inspect_png(path.read_bytes())
        if reason == "ocr_error":
            ocr_errors += 1
            continue
        total += 1
        chen_flag = chen_decision == "REVIEW"
        tsai_flag = keyword_rule(text) == "REVIEW"
        chen_review += chen_flag
        tsai_review += tsai_flag
        # 收集幾個「陳送複核、蔡放行」的例子，說明差異來源
        if chen_flag and not tsai_flag and len(examples) < 8:
            examples.append({"image": path.name, "ocr_text": text[:120]})

    result = {
        "dataset": str(args.images),
        "images_scored": total,
        "ocr_errors_skipped": ocr_errors,
        "chen_whitelist_review": chen_review,
        "tsai_keyword_review": tsai_review,
        "chen_review_rate": round(chen_review / total, 4) if total else None,
        "tsai_review_rate": round(tsai_review / total, 4) if total else None,
        "examples_chen_review_tsai_allow": examples,
        "note": "平面影像上蔡的偵測器退化為關鍵字規則；量測的是決策規則造成的誤擋差異，OCR 相同。",
    }
    print(f"影像數：{total}（OCR 失敗略過 {ocr_errors}）")
    print(f"陳 白名單 複核：{chen_review}/{total}  ({result['chen_review_rate']})")
    print(f"蔡 關鍵字 複核：{tsai_review}/{total}  ({result['tsai_review_rate']})")
    if examples:
        print("\n陳送複核、蔡放行的例子（正常文字被白名單誤擋）：")
        for e in examples:
            print(f"  {e['image']}: {e['ocr_text']!r}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已寫出 {args.out}")


if __name__ == "__main__":
    main()
