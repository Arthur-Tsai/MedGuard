"""示範 Ed25519 簽章驗章的三種結果：valid / invalid / unsigned。

用法：
  python sign_demo.py [DICOM 路徑]
  不給路徑時用 pydicom 內建範例 CT。
"""
import copy
import os
import sys
import tempfile

from pydicom import dcmread
from pydicom.data import get_testdata_file

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import signing  # noqa: E402

path = sys.argv[1] if len(sys.argv) > 1 else get_testdata_file("CT_small.dcm")
keydir = tempfile.mkdtemp(prefix="medguard_keys_")

# 1) 醫院產生金鑰
priv = signing.generate_keypair()
paths = signing.save_keypair(priv, keydir)
pub = signing.load_public(paths["public"])
print(f"金鑰已產生於 {keydir}（私鑰檔名含 _private，不會進 repo）")

# 2) 對影像簽章
ds = dcmread(path)
signing.sign_dicom(ds, priv, signer="HOSPITAL-A")
print("已對影像簽章。")

# 3) 正常驗章 → valid
print(f"\n[未竄改]        驗章結果：{signing.verify_dicom(ds, pub)}  （預期 valid）")

# 4) 竄改一個像素 → invalid
tampered = copy.deepcopy(ds)
pix = bytearray(tampered.PixelData)
pix[1000] ^= 0xFF
tampered.PixelData = bytes(pix)
print(f"[竄改一個像素]  驗章結果：{signing.verify_dicom(tampered, pub)}  （預期 invalid）")

# 5) 竄改病人 ID → invalid
swapped = copy.deepcopy(ds)
swapped.PatientID = "SOMEONE-ELSE"
print(f"[換病人 ID]     驗章結果：{signing.verify_dicom(swapped, pub)}  （預期 invalid）")

# 6) 沒有簽章（外院光碟）→ unsigned
unsigned = dcmread(path)
print(f"[無簽章影像]    驗章結果：{signing.verify_dicom(unsigned, pub)}  （預期 unsigned）")

# 7) 攻擊者用自己的金鑰簽 → 以醫院公鑰驗 → invalid
attacker = signing.generate_keypair()
forged = dcmread(path)
signing.sign_dicom(forged, attacker, signer="ATTACKER")
print(f"[攻擊者偽簽]    驗章結果：{signing.verify_dicom(forged, pub)}  （預期 invalid）")
