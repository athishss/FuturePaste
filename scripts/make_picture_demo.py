"""Synthetic charts for local matching, corrections and native PowerPoint checks."""

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

APPROVED_CORRECTION = "Correction. This new Atlas monthly usage chart for April, May and June is approved and final. It replaces the earlier chart."


def chart(values=None, caption=""):
    im = Image.new("RGB", (1200, 440), "#EEF4F0")
    draw = ImageDraw.Draw(im)
    fonts = Path("futurepaste/static/fonts")

    def write(x, y, text, size, color="#133F37", strong=False):
        fname = next(fonts.glob("*" + ("Bold" if strong else "Regular") + "*.ttf"))
        draw.text((x, y), text, font=ImageFont.truetype(str(fname), size), fill=color)

    if values:
        write(48, 28, "ATLAS   /   APPROVED USAGE CHART", 30, strong=True)
        for i, (month, value) in enumerate(zip(["April", "May", "June"], values)):
            y = 110 + i * 98
            write(50, y, month, 32)
            draw.rounded_rectangle(
                (190, y, 190 + value * 8, y + 45), 7, fill="#12685C" if i != 2 else "#96CD45"
            )
            write(215 + value * 8, y, str(value), 34, strong=True)
    else:
        draw.rounded_rectangle((30, 30, 1170, 410), 22, outline="#95B7AC", width=3)
        write(390, 152, "Waiting for a chart", 46, strong=True)
        write(347, 230, "Select this frame to reserve a picture", 28)
    out = BytesIO()
    meta = PngImagePlugin.PngInfo()
    if caption:
        meta.add_text("Description", caption)
    im.save(out, "PNG", pnginfo=meta)
    return out.getvalue()


def deck():
    p = Presentation()
    p.slide_width, p.slide_height = Pt(800), Pt(450)
    s = p.slides.add_slide(p.slide_layouts[6])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = RGBColor.from_string("103C36")
    for label, top, size in [
        ("ATLAS    /    PRODUCT REPORT", 23, 14),
        ("Monthly usage", 49, 36),
        ("Illustrative data only", 398, 12),
    ]:
        box = s.shapes.add_textbox(Pt(40), Pt(top), Pt(700), Pt(size * 1.5))
        box.text = label
        font = box.text_frame.paragraphs[0].font
        font.name = "Calibri"
        font.color.rgb = RGBColor.from_string("D8F68E" if size == 14 else "FFFFFF")
        font.size = Pt(size)
    s.shapes.add_picture(BytesIO(chart()), Pt(50), Pt(118), Pt(700), Pt(257)).name = "Usage chart"
    return p


if __name__ == "__main__":
    deck().save("samples/atlas.pptx")
    for name, values, description in [
        ("usage", [46, 62, 87], "Approved Atlas usage chart for April, May and June. Final version."),
        (
            "usage-unconfirmed",
            [46, 62, 52],
            "Correction to the approved Atlas usage chart for April, May and June. Replaces the earlier chart.",
        ),
        ("usage-corrected", [46, 62, 52], APPROVED_CORRECTION),
    ]:
        Path(f"samples/evidence/{name}.png").write_bytes(chart(values, description))
