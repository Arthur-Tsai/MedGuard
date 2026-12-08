"""Download public LIDC-IDRI DICOM series for the MedGuard research sample."""

from pathlib import Path

from idc_index import IDCClient

from evaluate_dicom_data import lidc_annotations


if __name__ == "__main__":
    client = IDCClient()
    annotations = lidc_annotations(Path("data/lidc_annotations.zip"))
    candidates = client.sql_query(
        "SELECT SeriesInstanceUID FROM index WHERE collection_id = 'lidc_idri' "
        "AND Modality = 'CT' AND instanceCount BETWEEN 60 AND 160"
    )
    ranked = sorted(
        (uid for uid in candidates.SeriesInstanceUID if uid in annotations),
        key=lambda uid: (-len(annotations[uid][0]), uid),
    )
    xrays = client.sql_query(
        "SELECT SeriesInstanceUID FROM index WHERE collection_id = 'lidc_idri' "
        "AND Modality IN ('CR', 'DX') AND instanceCount = 1 "
        "ORDER BY SeriesInstanceUID LIMIT 36"
    )
    Path("data/lidc-idri").mkdir(parents=True, exist_ok=True)
    client.download_from_selection(
        seriesInstanceUID=ranked[:2] + xrays.SeriesInstanceUID.tolist(),
        downloadDir="data/lidc-idri",
    )
