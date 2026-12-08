"""Download bounded public MIDI-B Synthetic Validation series from NBIA."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlencode
from urllib.request import urlopen
from zipfile import ZipFile


NBIA = "https://services.cancerimagingarchive.net/nbia-api/services/v1/"
COLLECTION = "MIDI-B-Synthetic-Validation"


def download(series, output):
    uid = series["SeriesInstanceUID"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", uid):
        raise ValueError("Invalid series UID.")
    archive = output / f"{uid}.zip"
    if not archive.exists():
        temporary = archive.with_suffix(".partial")
        url = NBIA + "getImage?" + urlencode({"SeriesInstanceUID": uid})
        with urlopen(url, timeout=60) as response, temporary.open("wb") as dest:
            shutil.copyfileobj(response, dest)
        with ZipFile(temporary) as source:
            if not source.namelist():
                raise ValueError("NBIA returned an empty ZIP.")
        temporary.replace(archive)
    with ZipFile(archive) as source:
        for index, entry in enumerate(source.infolist()):
            if entry.is_dir() or not entry.filename.lower().endswith(".dcm"):
                continue
            path = output / f"{uid}-{index:04d}.dcm"
            if not path.exists():
                temporary = path.with_suffix(".partial")
                with source.open(entry) as image, temporary.open("wb") as dest:
                    shutil.copyfileobj(image, dest)
                temporary.replace(path)
    print(series["Modality"], series["ImageCount"], uid, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series", type=Path, default=Path("data/midi_series.json"))
    parser.add_argument("--output", type=Path, default=Path("data/midi-b"))
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--modality", nargs="+", default=["US"])
    args = parser.parse_args()
    if not args.series.exists():
        with urlopen(NBIA + "getSeries?" + urlencode({"Collection": COLLECTION}), timeout=60) as response:
            args.series.write_bytes(response.read())
    series = json.loads(args.series.read_text(encoding="utf-8"))
    selected = sorted(
        (row for row in series if row["Collection"] == COLLECTION and row["Modality"] in args.modality),
        key=lambda row: (row["FileSize"], row["SeriesInstanceUID"]),
    )[:args.limit]
    args.output.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(lambda row: download(row, args.output), selected):
            pass
