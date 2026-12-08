import argparse
import os
from pathlib import Path
import shutil
import subprocess


ALLOWED_LABELS = {"LEFT", "RIGHT", "L", "R"}


def inspect_png(png: bytes) -> tuple[str, str, str]:
    executable = os.getenv("TESSERACT_CMD") or shutil.which("tesseract")
    if not executable:
        installed = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR/tesseract.exe"
        executable = str(installed) if installed.is_file() else "tesseract"
    try:
        result = subprocess.run(
            [executable, "stdin", "stdout", "-l", "eng", "--psm", "11"],
            input=png,
            capture_output=True,
            check=True,
            timeout=10,
        )
        text = result.stdout.decode("utf-8").strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return "", "REVIEW", "ocr_error"

    if all(word.upper() in ALLOWED_LABELS for word in text.split()):
        reason = "allowed_labels" if text else "no_text_detected"
        return text, "ALLOW", reason
    return text, "REVIEW", "unlisted_text"


def check_image(image_path):
    text, decision, _ = inspect_png(Path(image_path).read_bytes())
    return text, decision


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path, nargs="?", default=Path("ct_lung.png"))
    print(check_image(parser.parse_args().image))
