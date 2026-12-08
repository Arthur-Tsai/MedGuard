"""Evaluate MedGuard OCR on public LIDC-IDRI and MIDI-B data."""

import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pydicom import dcmread
from pydicom.pixels import apply_modality_lut, apply_voi_lut, pixel_array

from check_image import inspect_png
from render_dicom import render_dicom


def lidc_annotations(path):
    annotations = {}
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.lower().endswith(".xml"):
                continue
            root = ET.fromstring(archive.read(name))
            header = root.find("{*}ResponseHeader")
            if header is None or not root.findall("{*}readingSession"):
                continue
            series = header.findtext("{*}SeriesInstanceUid")
            if not series:
                continue
            positive, any_roi = annotations.setdefault(series, (set(), set()))
            for roi in root.findall(".//{*}unblindedReadNodule/{*}roi"):
                uid = roi.findtext("{*}imageSOP_UID")
                if uid:
                    any_roi.add(uid)
                    if roi.findtext("{*}inclusion", "").strip().upper() == "TRUE":
                        positive.add(uid)
    return annotations


def render_display(path, dataset):
    """Render the first frame of a public DICOM for the offline OCR comparison."""
    pixels = pixel_array(path, index=0)
    if dataset.SamplesPerPixel == 1:
        values = apply_voi_lut(apply_modality_lut(pixels, dataset), dataset).astype(float)
        if not np.isfinite(values).all():
            raise ValueError("Non-finite image pixels.")
        lower, upper = values.min(), values.max()
        gray = (values - lower) / (upper - lower) if upper > lower else np.zeros_like(values)
        inverted = dataset.PhotometricInterpretation == "MONOCHROME1"
        if dataset.get("PresentationLUTShape") == "INVERSE":
            inverted = True
        pixels = np.rint(255 * (1 - gray if inverted else gray)).astype(np.uint8)
    elif dataset.SamplesPerPixel != 3 or pixels.dtype != np.uint8:
        raise ValueError("Unsupported color DICOM.")
    output = io.BytesIO()
    Image.fromarray(pixels).save(output, format="PNG")
    return output.getvalue()


def ocr(png):
    start = perf_counter()
    _, decision, reason = inspect_png(png)
    if reason == "ocr_error":
        raise RuntimeError("Tesseract failed. Check the OCR installation or timeout.")
    return {"decision": decision, "reason": reason, "ocr_ms": round((perf_counter() - start) * 1000, 2)}


def inventory(root):
    seen = set()
    for path in sorted(root.rglob("*.dcm")):
        ds = dcmread(path, stop_before_pixels=True)
        uid = str(ds.SOPInstanceUID)
        if uid not in seen:
            seen.add(uid)
            yield path, ds


def choose_by_series(groups, quota):
    eligible = defaultdict(list)
    for path, ds in groups:
        eligible[str(ds.SeriesInstanceUID)].append((path, ds))
    for candidates in eligible.values():
        # Spread selected slices through each series using a repeatable UID order.
        candidates.sort(key=lambda pair: hashlib.sha256(str(pair[1].SOPInstanceUID).encode()).digest())
    picked = []
    while eligible and len(picked) < quota:
        for uid in sorted(eligible):
            candidates = eligible[uid]
            picked.append(candidates.pop())
            if not candidates:
                del eligible[uid]
            if len(picked) == quota:
                break
    return picked


def evaluate_lidc(root, annotation_path):
    annotations = lidc_annotations(annotation_path)
    positives, negatives, xrays = [], [], []
    for path, ds in inventory(root):
        series = str(ds.SeriesInstanceUID)
        if ds.Modality in {"CR", "DX"}:
            xrays.append((path, ds))
        elif ds.Modality == "CT" and series in annotations and not ds.file_meta.TransferSyntaxUID.is_compressed:
            positive, any_roi = annotations[series]
            uid = str(ds.SOPInstanceUID)
            if uid in positive:
                positives.append((path, ds))
            elif uid not in any_roi:
                negatives.append((path, ds))
    rows = []
    for group, candidates in (("annotated_nodule_roi", positives), ("no_annotated_nodule_roi", negatives)):
        for path, ds in choose_by_series(candidates, 25):
            images = render_dicom(path.read_bytes())
            checks = {name: ocr(png) for name, png in images.items()}
            rows.append(record(root, path, ds, group, checks))
    failures = Counter()
    for path, ds in xrays:
        try:
            png = render_display(path, ds)
        except (ValueError, RuntimeError, NotImplementedError, AttributeError) as error:
            failures[type(error).__name__] += 1
            continue
        rows.append(record(root, path, ds, "chest_radiograph", {"dicom_display": ocr(png)}))
        if sum(row["group"] == "chest_radiograph" for row in rows) == 30:
            break
    return summarize(rows, failures)


def record(root, path, ds, group, checks):
    return {
        "file": path.relative_to(root).as_posix(),
        "sop_uid": str(ds.SOPInstanceUID),
        "series_uid": str(ds.SeriesInstanceUID),
        "modality": str(ds.Modality),
        "group": group,
        "checks": checks,
    }


def summarize(rows, failures):
    grouped = defaultdict(Counter)
    for row in rows:
        for render, check in row["checks"].items():
            grouped[f"{row['group']}/{render}"][check["decision"]] += 1
    return {"counts": dict(grouped), "render_failures": dict(failures), "rows": rows}


def evaluate_midi(root):
    rows = []
    failures = Counter()
    candidates = [
        (path, ds) for path, ds in inventory(root)
        if ds.Modality in {"CR", "DX", "MG", "MR", "US"}
    ]
    # Represent each downloaded series before selecting the next image from it.
    for path, ds in choose_by_series(candidates, len(candidates)):
        try:
            png = render_display(path, ds)
        except (ValueError, RuntimeError, NotImplementedError, AttributeError) as error:
            failures[type(error).__name__] += 1
            continue
        tag = ds.get("BurnedInAnnotation", "").strip().upper()
        tag = tag if tag in {"YES", "NO"} else "UNSPECIFIED"
        checks = {"original": ocr(png), "quality_control_label": ocr(add_quality_label(png))}
        row = record(root, path, ds, "synthetic_validation", checks)
        row["burned_in_annotation_tag"] = tag
        rows.append(row)
        if len(rows) == 100:
            break
    report = summarize(rows, failures)
    report["burned_in_annotation_tags"] = dict(Counter(row["burned_in_annotation_tag"] for row in rows))
    report["modalities"] = dict(Counter(row["modality"] for row in rows))
    return report


def add_quality_label(png):
    with Image.open(io.BytesIO(png)) as image:
        rgb = image.convert("RGB")
    font = ImageFont.load_default(size=24)
    label = "QUALITY CONTROL"
    width = int(font.getlength(label)) + 24
    # Append a visible header so the control label never covers clinical pixels.
    canvas = Image.new("RGB", (max(width, rgb.width), rgb.height + 48), "black")
    canvas.paste(rgb, (0, 48))
    ImageDraw.Draw(canvas).text((12, 8), label, font=font, fill="white")
    output = io.BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", choices=["lidc", "midi"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--annotations", type=Path, default=Path("data/lidc_annotations.zip"))
    args = parser.parse_args()
    if args.dataset == "lidc":
        report = evaluate_lidc(args.root or Path("data/lidc-idri"), args.annotations)
    else:
        report = evaluate_midi(args.root or Path("data/midi-b"))
    path = Path(f"data/{args.dataset}_evaluation.json")
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))
