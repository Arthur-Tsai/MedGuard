# render（陳立亘）

DICOM → 三種視角：`viewer`（DCMTK 標準渲染）、`model_*`（AI 前處理）、`gateway`。
另含渲染差分測試：比較 pydicom / SimpleITK / DCMTK / MedGemma 官方前處理對 Window、Bits Stored、MONOCHROME1 的處理差異。
介面見 CLAUDE.md「共用介面約定」。
