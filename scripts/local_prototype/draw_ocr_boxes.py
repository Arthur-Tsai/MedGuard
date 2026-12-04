from pathlib import Path

from PIL import Image, ImageDraw

boxes = {
    "ct_soft_tissue.png": (0, 0, 53, 69),
    "ct_lung.png": (0, 0, 47, 62),
}

for filename, (left, top, width, height) in boxes.items():
    with Image.open(filename) as source:
        image = source.convert("RGB")

    draw = ImageDraw.Draw(image)
    draw.rectangle(
        (left, top, left + width - 1, top + height - 1),
        outline="red",
        width=2,
    )

    output = f"{Path(filename).stem}_box.png"
    image.save(output)
    print(f"已產生 {output}")