import argparse
import io
from pathlib import Path

import numpy as np
from PIL import Image
from pydicom import dcmread
from pydicom.errors import InvalidDicomError
from pydicom.pixels import apply_modality_lut


WINDOWS = {"soft_tissue": (40, 400), "lung": (-600, 1500)}


def render_dicom(data: bytes) -> dict[str, bytes]:
    try:
        dataset = dcmread(io.BytesIO(data))
    except InvalidDicomError as error:
        raise ValueError("Expected a DICOM file with file metadata.") from error
    if (
        dataset.get("Modality") != "CT"
        or dataset.get("SamplesPerPixel") != 1
        or dataset.get("PhotometricInterpretation") not in {"MONOCHROME1", "MONOCHROME2"}
        or int(dataset.get("NumberOfFrames", 1)) != 1
        or not 1 <= int(dataset.get("Rows", 0)) <= 2048
        or not 1 <= int(dataset.get("Columns", 0)) <= 2048
        or dataset.file_meta.TransferSyntaxUID.is_compressed
    ):
        raise ValueError("Expected an uncompressed single-frame grayscale CT (up to 2048 × 2048).")

    values = apply_modality_lut(dataset.pixel_array, dataset).astype(np.float64)
    if values.ndim != 2 or not np.isfinite(values).all():
        raise ValueError("Invalid CT pixel values.")

    images = {}
    for name, (center, width) in WINDOWS.items():
        # DICOM LINEAR windowing uses a half-unit offset and width minus one.
        gray = np.clip((values - (center - 0.5)) / (width - 1) + 0.5, 0, 1)
        if dataset.PhotometricInterpretation == "MONOCHROME1":
            gray = 1 - gray
        output = io.BytesIO()
        Image.fromarray(np.rint(gray * 255).astype(np.uint8)).save(output, format="PNG")
        images[name] = output.getvalue()
    return images


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dicom", type=Path, nargs="?", default=Path("data/lidc_slice.dcm"))
    for name, png in render_dicom(parser.parse_args().dicom.read_bytes()).items():
        path = Path(f"ct_{name}.png")
        path.write_bytes(png)
        print(path)
