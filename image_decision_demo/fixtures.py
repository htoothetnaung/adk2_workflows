"""Deterministic synthetic test images; these are data fixtures, not mock judgments."""

import io

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FIXTURES = {
    "invoice": "Readable synthetic invoice",
    "blurred": "Unreadable synthetic invoice",
    "other": "Non-document image",
}


def png_fixture(kind: str) -> bytes:
    if kind not in FIXTURES:
        raise KeyError(kind)
    image = Image.new("RGB", (800, 1000), "#e8edf2")
    draw = ImageDraw.Draw(image)

    def font(size):
        try:
            return ImageFont.truetype("DejaVuSans.ttf", size)
        except OSError:
            return ImageFont.load_default(size=size)

    if kind == "other":
        draw.rectangle((0, 0, 800, 1000), fill="#bce4ef")
        draw.ellipse((560, 80, 700, 220), fill="#f8d06a")
        draw.polygon([(0, 680), (270, 250), (540, 680)], fill="#547975")
        draw.polygon([(300, 780), (600, 330), (800, 780)], fill="#709384")
        draw.rectangle((0, 780, 800, 1000), fill="#427e6c")
    else:
        draw.rounded_rectangle(
            (45, 40, 755, 960), radius=8, fill="white", outline="#94a3b8", width=2
        )
        draw.text((90, 95), "SYNTHETIC RESEARCH FIXTURE", font=font(22), fill="#64748b")
        draw.text((90, 170), "INVOICE", font=font(48), fill="#19374d")
        draw.text((90, 275), "Reference: INV-DEMO-104", font=font(28), fill="#1e293b")
        draw.text((90, 335), "Date: 03 Nov 2026", font=font(25), fill="#475569")
        draw.line((90, 420, 710, 420), fill="#b6c3cf", width=2)
        for y, text in [
            (465, "Research service        SGD 100.00"),
            (535, "Delivery                  SGD 15.00"),
            (605, "Tax                        SGD 8.45"),
        ]:
            draw.text((90, y), text, font=font(26), fill="#334155")
        draw.rectangle((75, 715, 725, 825), fill="#e7f3ef")
        draw.text((95, 745), "FINAL TOTAL: SGD 123.45", font=font(32), fill="#174e46")
        draw.text((90, 880), "No real customer or payment data", font=font(20), fill="#64748b")
        if kind == "blurred":
            image = image.filter(ImageFilter.GaussianBlur(18))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
