"""Create an ordinary Word report for offline cross-document tests."""

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


def report():
    d = Document()
    s = d.sections[0]
    s.left_margin = s.right_margin = Inches(0.95)
    s.top_margin = Inches(1)
    s.bottom_margin = Inches(0.85)
    d.core_properties.author = "FuturePaste"
    d.core_properties.title = "Evaluation report"
    for style, size, tone in [
        ("Normal", 12, "26423D"),
        ("Title", 34, "123D35"),
        ("Heading 1", 17, "144E43"),
    ]:
        font = d.styles[style].font
        font.name = "Calibri"
        font.size = Pt(size)
        font.color.rgb = RGBColor.from_string(tone)
    s.header.paragraphs[
        0
    ].text = "FUTUREPASTE     /     RESEARCH                                         01"
    s.footer.paragraphs[0].text = "Illustrative test data     •     Internal example"
    d.add_paragraph("Evaluation report", "Title")
    d.add_paragraph(
        "We compared two models on the same held-out test set. Validation results are tracked separately."
    )
    d.add_heading("Results", 1)
    table = d.add_table(rows=3, cols=2)
    table.style = "Table Grid"
    for i, row in enumerate(
        [("Model", "Test accuracy"), ("Model A", "91%"), ("Model B", "Awaiting result")]
    ):
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(7)
            p.paragraph_format.space_before = Pt(7)
            run = p.add_run(value)
            run.font.bold = i != 1
            run.font.color.rgb = RGBColor.from_string("FFFFFF" if i == 0 else "143A31")
            bg = OxmlElement("w:shd")
            bg.set(qn("w:fill"), ["153F37", "F3F7F4", "E4F5BD"][i])
            cell._tc.get_or_add_tcPr().append(bg)
    d.add_heading("Conclusion", 1)
    d.add_paragraph("Waiting for the final comparison.")
    d.add_heading("Method", 1)
    p = d.add_paragraph()
    p.add_run("Scope. ").bold = True
    p.add_run("This report uses synthetic results for testing linked document updates.")
    return d


if __name__ == "__main__":
    report().save("samples/report.docx")
