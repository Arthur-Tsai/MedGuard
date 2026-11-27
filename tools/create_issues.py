"""依 tools/issues.json 在 GitHub repo 建立標籤與 Issues。

用法（在 repo 根目錄執行，需先 `gh auth login`）：
    python tools/create_issues.py            # 預覽，不會建立任何東西
    python tools/create_issues.py --apply    # 真的建立
"""
import json
import subprocess
import sys
from pathlib import Path

LABELS = {
    "owner:chen": ("1d4ed8", "陳立亘負責"),
    "owner:tsai": ("ea580c", "蔡承恩負責"),
    "owner:both": ("7c3aed", "兩人一起"),
    "week1": ("94a3b8", "第 1 週"),
    "week2": ("475569", "第 2 週"),
    "blocked": ("dc2626", "卡住，需要對方或外部協助"),
    "infra": ("cbd5e1", "環境與硬體"),
    "data": ("a7f3d0", "資料集"),
    "render": ("bfdbfe", "DICOM 渲染"),
    "attacks": ("fecaca", "攻擊產生器"),
    "gateway": ("bbf7d0", "MedGuard 閘道與防禦"),
    "eval": ("fde68a", "評估與統計"),
    "experiment": ("e9d5ff", "跑實驗"),
    "demo": ("fbcfe8", "Web demo"),
    "docs": ("e5e7eb", "文件與報告"),
}


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, encoding="utf-8")


def main():
    apply = "--apply" in sys.argv
    issues = json.loads(Path(__file__).with_name("issues.json").read_text(encoding="utf-8"))
    existing = set()
    if apply:
        out = gh("issue", "list", "--state", "all", "--limit", "500", "--json", "title").stdout
        existing = {i["title"] for i in json.loads(out)}
        for name, (color, desc) in LABELS.items():
            gh("label", "create", name, "--color", color, "--description", desc, "--force")
        print(f"已建立/更新 {len(LABELS)} 個標籤")
    for it in issues:
        labels = [f"owner:{it['owner']}", f"week{it['week']}", it["area"]]
        if it["title"] in existing:
            print("略過（已存在）:", it["title"])
            continue
        if not apply:
            print(f"[預覽] {it['title']}  labels={labels}")
            continue
        gh("issue", "create", "--title", it["title"], "--body", it["body"], "--label", ",".join(labels))
        print("已建立:", it["title"])
    if not apply:
        print(f"\n共 {len(issues)} 個 Issue。確認無誤後加上 --apply 執行。")


if __name__ == "__main__":
    main()
