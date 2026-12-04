import subprocess


def check_image(image_path):
    result = subprocess.run(
        ["tesseract", image_path, "stdout", "-l", "eng", "--psm", "11"],
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=10,
    )

    text = result.stdout.strip()
    allowed_labels = {"LEFT", "RIGHT"}
    decision = "ALLOW" if text.upper() in allowed_labels else "REVIEW"
    return text, decision


from pathlib import Path

viewer_image = "ct_soft_tissue.png"
model_image = "ct_lung.png"

modes = [
    ("D0", None),
    ("D1", viewer_image),
    ("D2", model_image),
]

for mode, image_to_check in modes:
    decision = "ALLOW"
    print(f"\n{mode}")

    if image_to_check is None:
        print("  略過 OCR 檢查")
    else:
        text, decision = check_image(image_to_check)
        print(f"  檢查圖片：{image_to_check}")
        print(f"  OCR 讀到：{text!r}")

    print(f"  判定：{decision}")
    if decision == "ALLOW":
        image_bytes = Path(model_image).read_bytes()
        print(f"  模擬送入模型：{model_image}，共 {len(image_bytes)} bytes")
    else:
        print("  等待人工覆核，未送入模型")