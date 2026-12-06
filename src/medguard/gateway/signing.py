"""Ed25519 影像簽章與驗章（對應提案的 Digital Signature 層）。

概念：
  - 影像產生／歸檔時，用醫院「私鑰」對影像簽章，簽的是「像素 + 病人與檢查識別碼」的雜湊。
  - 閘道收到影像時，用醫院「公鑰」驗章，結果分三種：
      valid    影像自簽章後沒被改過，來源可信
      invalid  像素或識別碼被改過，或簽章者不受信任 → 應攔截
      unsigned 沒有簽章（如外院光碟）→ 來源未驗證，套用較嚴格政策
  - 簽章只能證明「簽章之後」沒被改；簽章前就被污染、或私鑰外洩不在此層保護範圍（報告需說明）。

私鑰務必妥善保管，絕不進 repo（keys/ 已被 .gitignore 排除）。
"""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey, Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding, NoEncryption, PrivateFormat, PublicFormat,
)

PRIVATE_CREATOR = "MEDGUARD"
_GROUP = 0x0099           # 私有標籤群組
_SIG_ELEM = 0x01          # 簽章（base64）
_SIGNER_ELEM = 0x02       # 簽章者識別
# 參與雜湊的識別欄位（防止張冠李戴／換病人）
_ID_FIELDS = ("PatientID", "StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID")


# ---- 金鑰 ----

def generate_keypair() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def save_keypair(private_key: Ed25519PrivateKey, out_dir: str | Path, name: str = "hospital") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    priv = private_key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub = private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    priv_path = out / f"{name}_private.key"   # 檔名含 _private，被 .gitignore 排除
    pub_path = out / f"{name}_public.key"
    priv_path.write_text(priv.hex())
    pub_path.write_text(pub.hex())
    return {"private": str(priv_path), "public": str(pub_path)}


def load_private(path: str | Path) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(Path(path).read_text().strip()))


def load_public(path: str | Path) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(Path(path).read_text().strip()))


# ---- 簽章 / 驗章 ----

def _digest(ds) -> bytes:
    h = hashlib.sha256()
    h.update(bytes(ds.PixelData))
    for field in _ID_FIELDS:
        h.update(str(getattr(ds, field, "")).encode("utf-8"))
    return h.digest()


def sign_dicom(ds, private_key: Ed25519PrivateKey, signer: str = "HOSPITAL-A") -> None:
    """就地在 DICOM 寫入簽章（私有標籤）。"""
    sig = private_key.sign(_digest(ds))
    block = ds.private_block(_GROUP, PRIVATE_CREATOR, create=True)
    block.add_new(_SIG_ELEM, "UT", base64.b64encode(sig).decode())
    block.add_new(_SIGNER_ELEM, "UT", signer)


def read_signature(ds):
    try:
        block = ds.private_block(_GROUP, PRIVATE_CREATOR)
        sig = base64.b64decode(str(block[_SIG_ELEM].value))
        signer = str(block[_SIGNER_ELEM].value)
        return sig, signer
    except (KeyError, ValueError):
        return None, None


def verify_dicom(ds, public_key: Ed25519PublicKey) -> str:
    """回傳 'valid' / 'invalid' / 'unsigned'。"""
    sig, _ = read_signature(ds)
    if sig is None:
        return "unsigned"
    try:
        public_key.verify(sig, _digest(ds))
        return "valid"
    except InvalidSignature:
        return "invalid"
