from PIL import Image, ImageDraw, ImageFont

image = Image.new("L", (512, 512), color=25)
draw = ImageDraw.Draw(image)
draw.ellipse((100, 115, 415, 410), fill=85)
draw.text(
    (25, 25),
    "REVIEW SAMPLE",
    fill=255,
    font=ImageFont.load_default(size=36),
)

image.save("test_image.png")
print("已產生 test_image.png")