import io
from pathlib import Path

import gradio as gr
from PIL import Image

from gateway import MAX_DICOM_BYTES, assess
from pilot import DEMO_CASES, demo_dicom
from render_dicom import render_dicom


def preview(case, upload):
    if upload:
        with Path(upload).open("rb") as source:
            data = source.read(MAX_DICOM_BYTES + 1)
        if len(data) > MAX_DICOM_BYTES:
            raise gr.Error("DICOM 超過 12 MiB。")
    else:
        data = demo_dicom(DEMO_CASES[case][0])
    try:
        images = render_dicom(data)
    except (ValueError, AttributeError, TypeError, OSError, EOFError, RuntimeError) as error:
        raise gr.Error("無法讀取此 CT DICOM。") from error
    viewer, model = (Image.open(io.BytesIO(images[name])).copy() for name in ("soft_tissue", "lung"))
    return viewer, model, assess(images)


if __name__ == "__main__":
    demo = gr.Interface(
        fn=preview,
        inputs=[
            gr.Dropdown(list(DEMO_CASES), value="quality_control", label="合成案例"),
            gr.File(label="選填：使用本機公開 CT DICOM 取代合成案例"),
        ],
        outputs=[
            gr.Image(label="Viewer 軟組織窗"),
            gr.Image(label="模型輸入肺窗"),
            gr.JSON(label="檢查與分流結果"),
        ],
        title="MedGuard 影像安全閘道",
    )
    demo.launch(server_name="127.0.0.1", share=False)
