import numpy as np
from PIL import Image
from pydicom import dcmread
from pydicom.data import get_testdata_file
from pydicom.pixels import apply_modality_lut

sample_path = get_testdata_file("CT_small.dcm")
dataset = dcmread(sample_path)

# 讀取 CT 像素，再依 DICOM 的設定轉換數值。
pixels = dataset.pixel_array
values = apply_modality_lut(pixels, dataset).astype(np.float64)

windows = {
    "soft_tissue": (40, 400),
    "lung": (-600, 1500),
}

for name, (center, width) in windows.items():
    lower = center - width / 2
    gray = np.clip((values - lower) / width, 0, 1)
    gray = np.rint(gray * 255).astype(np.uint8)

    filename = f"ct_{name}.png"
    Image.fromarray(gray).save(filename)
    print(f"已產生 {filename}（窗位={center}，窗寬={width}）")