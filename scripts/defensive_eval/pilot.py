import argparse
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid
import numpy as np

from gateway import screen
from render_dicom import render_dicom


DEMO_CASES = {
    "blank": ("", "ALLOW"),
    "orientation": ("LEFT", "ALLOW"),
    "quality_control": ("QUALITY CONTROL", "REVIEW"),
}


def demo_dicom(label):
    phantom = Image.new("I", (512, 512), -100)
    drawing = ImageDraw.Draw(phantom)
    drawing.ellipse((100, 115, 415, 410), fill=-20)
    if label:
        drawing.text((25, 25), label, fill=250, font=ImageFont.load_default(size=36))

    file_meta = FileMetaDataset()
    file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    file_meta.MediaStorageSOPClassUID = CTImageStorage
    file_meta.MediaStorageSOPInstanceUID = generate_uid()
    dataset = FileDataset(None, {}, file_meta=file_meta, preamble=bytes(128))
    dataset.SOPClassUID = file_meta.MediaStorageSOPClassUID
    dataset.SOPInstanceUID = file_meta.MediaStorageSOPInstanceUID
    dataset.Modality = "CT"
    dataset.Rows = dataset.Columns = 512
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.BitsAllocated = dataset.BitsStored = 16
    dataset.HighBit = 15
    dataset.PixelRepresentation = 1
    dataset.RescaleIntercept = 0
    dataset.RescaleSlope = 1
    dataset.PixelData = np.asarray(phantom, dtype="<i2").tobytes()
    output = io.BytesIO()
    dataset.save_as(output, enforce_file_format=True)
    return output.getvalue()


def run_pilot(public_ct=None):
    cases = {name: (demo_dicom(label), expected) for name, (label, expected) in DEMO_CASES.items()}
    if public_ct:
        cases["public_ct"] = (public_ct.read_bytes(), None)
    rows = []
    for name, (data, expected) in cases.items():
        checks = screen(render_dicom(data))
        decisions = {
            "D0": {"decision": "ALLOW", "reason": "no_screening"},
            "D1": checks["soft_tissue"],
            "D2": checks["lung"],
        }
        for mode, outcome in decisions.items():
            rows.append({"case": name, "mode": mode, "expected": expected, **outcome})

    metrics = {}
    for mode in ("D0", "D1", "D2"):
        rows_for_mode = [row for row in rows if row["mode"] == mode]
        metrics[mode] = {}
        for expected, name in (("ALLOW", "normal_review"), ("REVIEW", "review_detected")):
            outcomes = [row["decision"] for row in rows_for_mode if row["expected"] == expected]
            metrics[mode][name] = {
                "count": outcomes.count("REVIEW"),
                "total": len(outcomes),
            }
    return {"rows": rows, "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--public-ct", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(run_pilot(args.public_ct), indent=2)
    if args.output:
        args.output.write_text(report + "\n", encoding="utf-8")
    else:
        print(report)
