"""One bounded layout model drives previews, fit checks, and editable exports."""

import base64
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Pt
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .core import Problem, check
from .embedding import embed_fonts

FONTS = Path(__file__).parent / "static" / "fonts"
for face in ("Regular", "Bold"):
    pdfmetrics.registerFont(TTFont(face, str(FONTS / f"DMSans-{face}.ttf")))


def width(text, box):
    font = pdfmetrics.getFont(box["face"])
    check(
        all(ord(c) in font.face.charWidths for c in text),
        "Use characters supported by the bundled DM Sans font.",
    )
    return font.stringWidth(text, box["size"])


def measure(layout, field, text):
    box = next(b for b in layout["boxes"] if b.get("field") == field)
    used = width(text, box)
    return {"used": used, "limit": box["w"], "fits": used <= box["w"] + 1e-6}


def get_background(shape, w, h):
    check(
        shape.shape_type == MSO_SHAPE_TYPE.PICTURE
        and shape.left == shape.top == 0
        and abs(shape.width.pt - w) < 0.1
        and abs(shape.height.pt - h) < 0.1
        and not any((shape.crop_left, shape.crop_right, shape.crop_top, shape.crop_bottom, shape.rotation)),
        "Use one uncropped full-slide PNG or JPEG as the first shape.",
    )
    raw = shape.image.blob
    with Image.open(BytesIO(raw)) as img:
        check(
            img.format in ("PNG", "JPEG") and img.width * img.height <= 8_000_000,
            "Use a PNG or JPEG background of up to 8 megapixels.",
        )
        img.verify()
    return base64.b64encode(raw).decode("ascii")


def parse_box(shape, page_w, page_h):
    check(
        shape.shape_type == MSO_SHAPE_TYPE.TEXT_BOX and not shape.rotation,
        "Use unrotated text boxes on a single background image.",
    )
    frame = shape.text_frame
    p = frame.paragraphs[0]
    check(
        len(frame.paragraphs) == len(p.runs) == 1
        and shape.text.strip()
        and shape.text == p.runs[0].text
        and p.alignment in (None, PP_ALIGN.LEFT),
        "Each text box needs a single line in one left-aligned style.",
    )
    run = p.runs[0]
    font = run.font
    check(
        font.name == "DM Sans" and font.size and not font.italic and font.color.type == 1,
        "Use DM Sans Regular or Bold with an explicit size and RGB colour.",
    )
    left, top = shape.left.pt + frame.margin_left.pt, shape.top.pt + frame.margin_top.pt
    w = shape.width.pt - frame.margin_left.pt - frame.margin_right.pt
    size = font.size.pt
    check(
        0 <= left < page_w
        and 0 <= top < page_h
        and 0 < w <= page_w - left + 0.01
        and 4 <= size <= 160
        and top + size * 1.2 <= page_h
        and shape.height.pt - frame.margin_top.pt - frame.margin_bottom.pt >= size * 1.2
        and frame.vertical_anchor in (None, MSO_ANCHOR.TOP),
        "Check the box bounds and use top alignment with room for one line.",
    )
    return dict(
        x=left,
        y=top,
        w=w,
        size=size,
        face="Bold" if font.bold else "Regular",
        color=str(font.color.rgb),
        text=shape.text,
    )


def read_example(raw):
    """Read only the supported foreground. Never carry input package relationships into output."""
    try:
        with ZipFile(BytesIO(raw)) as z:
            check(
                len(z.infolist()) < 300 and sum(x.file_size for x in z.infolist()) < 25_000_000,
                "The PowerPoint example is too large.",
            )
            for entry in z.infolist():
                if entry.filename.lower().endswith((".xml", ".rels")):
                    check(b"<!DOCTYPE" not in z.read(entry).upper(), "Unsupported XML in example.")
        doc = Presentation(BytesIO(raw))
        check(len(doc.slides) == 1, "Each PowerPoint example must contain exactly one slide.")
        w, h = doc.slide_width.pt, doc.slide_height.pt
        shapes = doc.slides[0].shapes
        check(
            72 <= min(w, h) <= max(w, h) <= 1600 and 3 <= len(shapes) <= 24,
            "Use a background image followed by 2 to 23 simple text boxes.",
        )
        return dict(
            w=w,
            h=h,
            background=get_background(shapes[0], w, h),
            boxes=[parse_box(s, w, h) for s in list(shapes)[1:]],
        )
    except Problem:
        raise
    except Exception as exc:
        raise Problem("Could not read this PPTX. Check the sample format and try again.") from exc


def fill(box, values):
    return values.get(box.get("field"), box["text"])


def deck(layout, records):
    out = BytesIO()
    doc = Presentation()
    embed_fonts(doc, FONTS)
    doc.slide_width, doc.slide_height = Pt(layout["w"]), Pt(layout["h"])
    raw = base64.b64decode(layout["background"])
    for record in records:
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        slide.shapes.add_picture(BytesIO(raw), 0, 0, doc.slide_width, doc.slide_height)
        for b in layout["boxes"]:
            size = b["size"]
            shape = slide.shapes.add_textbox(Pt(b["x"]), Pt(b["y"]), Pt(b["w"]), Pt(size * 1.45))
            frame = shape.text_frame
            frame.margin_top = frame.margin_left = frame.margin_right = frame.margin_bottom = 0
            frame.word_wrap, frame.auto_size, frame.vertical_anchor = (
                False,
                MSO_AUTO_SIZE.NONE,
                MSO_ANCHOR.TOP,
            )
            p = frame.paragraphs[0]
            p.alignment, p.space_before, p.space_after = PP_ALIGN.LEFT, Pt(0), Pt(0)
            run = p.add_run()
            run.text = fill(b, record)
            if b.get("field") == "demo":
                shape.click_action.hyperlink.address = record["demo_url"]
            run.font.name, run.font.size, run.font.bold = "DM Sans", Pt(size), b["face"] == "Bold"
            run.font.color.rgb = RGBColor.from_string(b["color"])
            run.font._rPr.set("kern", "400000")
    doc.save(out)
    return out.getvalue()


def proof(layout, records):
    """Embed the same font as the measured text, independent of installed system fonts."""
    w, h = layout["w"], layout["h"]
    out = BytesIO()
    canvas = Canvas(out, pagesize=(w, h))
    canvas.setTitle("FuturePaste | Showcase")
    image = ImageReader(BytesIO(base64.b64decode(layout["background"])))
    for record in records:
        canvas.drawImage(image, 0, 0, w, h, mask="auto")
        for b in layout["boxes"]:
            canvas.setFillColor("#" + b["color"])
            canvas.setFont(b["face"], b["size"])
            y = h - b["y"] - b["size"]
            canvas.drawString(b["x"], y, fill(b, record))
            if b.get("field") == "demo":
                canvas.linkURL(record["demo_url"], (b["x"], y - 2, b["x"] + b["w"], y + b["size"]))
        canvas.showPage()
    canvas.save()
    return out.getvalue()
