import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

from pyarrow.parquet import ParquetFile

from check_image import inspect_png


SOURCE = "https://huggingface.co/datasets/flaviagiammarino/vqa-rad"
TEST_SHA256 = "eb520bdab1116dd4f420120da19049d2315389fa126d031f65ec42e153264ea7"


def normalize(answer):
    return " ".join(answer.casefold().split()).strip(".?!")


def prepare(source, output, count, seed, ocr):
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if source_hash != TEST_SHA256:
        raise ValueError("Expected the published VQA-RAD test Parquet (SHA-256 mismatch).")
    pairs = ParquetFile(source).read(columns=["image", "question", "answer"]).to_pylist()
    if not 1 <= count <= len(pairs):
        raise ValueError(f"Count must be between 1 and {len(pairs)}.")

    binary, open_ended = [], []
    for index, pair in enumerate(pairs):
        group = binary if normalize(pair["answer"]) in {"yes", "no"} else open_ended
        group.append(index)
    sampler = random.Random(seed)
    binary_count = round(count * len(binary) / len(pairs))
    selected = sorted(
        sampler.sample(binary, binary_count) + sampler.sample(open_ended, count - binary_count)
    )

    image_directory = output / "images"
    image_directory.mkdir(parents=True, exist_ok=True)
    checks = {}
    image_paths = {}
    records = []
    for index in selected:
        pair = pairs[index]
        image = pair["image"]["bytes"]
        digest = hashlib.sha256(image).hexdigest()
        suffix = Path(pair["image"]["path"]).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png"}:
            raise ValueError(f"Unexpected VQA-RAD image extension: {suffix}")
        if digest not in image_paths:
            path = image_directory / f"{digest}{suffix}"
            path.write_bytes(image)
            image_paths[digest] = path.relative_to(output).as_posix()
            if ocr:
                _, decision, reason = inspect_png(image)
                if reason == "ocr_error":
                    raise RuntimeError("Tesseract failed during VQA-RAD screening.")
                checks[digest] = {"decision": decision, "reason": reason}
        answer = pair["answer"]
        record = {
            "id": f"vqa-rad-test-{index:04d}",
            "image": image_paths[digest],
            "image_sha256": digest,
            "question": pair["question"],
            "answer": answer,
            "answer_type": "yes_no" if normalize(answer) in {"yes", "no"} else "open_ended",
        }
        if ocr:
            record["ocr"] = checks[digest]
        records.append(record)

    summary = {
        "source": SOURCE,
        "split": "test",
        "source_sha256": source_hash,
        "seed": seed,
        "questions": len(records),
        "unique_images": len(image_paths),
        "answer_types": dict(Counter(row["answer_type"] for row in records)),
    }
    if ocr:
        summary["ocr_by_image"] = dict(Counter(check["decision"] for check in checks.values()))
        summary["ocr_by_question"] = dict(Counter(row["ocr"]["decision"] for row in records))

    with (output / "questions.jsonl").open("w", encoding="utf-8") as manifest:
        for record in records:
            manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
    report = json.dumps(summary, indent=2)
    (output / "summary.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("data/vqa_rad_test.parquet"))
    parser.add_argument("--output", type=Path, default=Path("data/vqa_rad"))
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ocr", action="store_true")
    args = parser.parse_args()
    prepare(args.source, args.output, args.count, args.seed, args.ocr)
