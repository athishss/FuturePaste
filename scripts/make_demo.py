"""Ordinary multi-slide test file, with no anchors, required styles or named fields."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.util import Pt


def example():
    p = Presentation()
    p.slide_width, p.slide_height = Pt(800), Pt(450)
    forest = "103C36"
    lime = "D8F68E"
    pale = "ECF3ED"

    def page(color):
        slide = p.slides.add_slide(p.slide_layouts[6])
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor.from_string(color)
        return slide

    def rect(x, y, w, h, bg):
        shape = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(bg)
        shape.line.fill.background()

    def text(x, y, w, h, value, size, fg=forest, bold=False):
        shape = s.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
        frame = shape.text_frame
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.word_wrap = True
        frame.margin_top = frame.margin_bottom = frame.margin_left = frame.margin_right = Pt(0)
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        run = frame.paragraphs[0].add_run()
        run.text = value
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.name = "Calibri"
        run.font.color.rgb = RGBColor.from_string(fg)
        return shape

    s = page(forest)
    text(46, 34, 550, 28, "RESEARCH   /   MODEL EVALUATION", 15, lime, True)
    text(699, 34, 60, 28, "01 / 03", 14, lime)
    text(44, 85, 710, 75, "Final test results", 54, "FFFFFF", True)
    for x, title, value, bg, fg in [
        (46, "MODEL A", "91%", pale, forest),
        (411, "MODEL B", "Pending", lime, forest),
    ]:
        rect(x, 195, 343, 158, bg)
        text(x + 24, 214, 282, 26, title, 16, fg, True)
        text(x + 24, 248, 296, 78, value, 48, fg, True)
    text(46, 378, 700, 40, "Accuracy on the held-out test set", 18, "D5E5DA")
    s.notes_slide.notes_text_frame.text = "Synthetic example. Leave these speaker notes untouched."
    s = page("F7F6EE")
    text(45, 34, 550, 28, "RESEARCH   /   COMPARISON", 15, forest, True)
    text(699, 34, 60, 28, "02 / 03", 14, forest)
    text(44, 87, 700, 64, "Model comparison", 45, forest, True)
    table = s.shapes.add_table(3, 2, Pt(45), Pt(190), Pt(710), Pt(192)).table
    for r, row in enumerate(
        [("Model", "Test accuracy"), ("Model A", "91%"), ("Model B", "Awaiting score")]
    ):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(
                forest if r == 0 else "FFFFFF" if r == 1 else lime
            )
            cell.text = value
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            font = cell.text_frame.paragraphs[0].runs[0].font
            font.name = "Arial"
            font.size = Pt(20)
            font.color.rgb = RGBColor.from_string("FFFFFF" if r == 0 else forest)
    s = page("E0F5CA")
    text(45, 34, 550, 28, "RESEARCH   /   SUMMARY", 15, forest, True)
    text(699, 34, 60, 28, "03 / 03", 14, forest)
    text(44, 90, 700, 64, "Conclusion", 45, forest, True)
    rect(45, 176, 710, 3, forest)
    text(45, 200, 694, 142, "Waiting for the final comparison.", 28)
    text(45, 374, 700, 44, "Illustrative data only", 16)
    return p


if __name__ == "__main__":
    example().save(Path("samples/evaluation.pptx"))
