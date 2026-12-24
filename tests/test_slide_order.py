"""A slide's display order can differ from its original ZIP part number."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Pt

from futurepaste.documents import PowerPoint, targets
from tests.test_pictures import image_bytes, save


def reordered_deck():
    deck = Presentation()
    for name in ("North", "South"):
        shapes = deck.slides.add_slide(deck.slide_layouts[6]).shapes
        shapes.add_textbox(Pt(5), Pt(5), Pt(80), Pt(22)).text = name
        shapes.add_textbox(Pt(5), Pt(50), Pt(80), Pt(22)).text = "Pending"
        shapes.add_picture(BytesIO(image_bytes("red")), Pt(90), Pt(90), Pt(60), Pt(60))
        shapes.add_table(1, 1, Pt(5), Pt(180), Pt(80), Pt(22)).table.cell(0, 0).text = "Pending"
    buf = BytesIO()
    with ZipFile(BytesIO(save(deck))) as source, ZipFile(buf, "w") as out:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == "ppt/presentation.xml":
                root = etree.fromstring(data)
                slides = root.find(qn("p:sldIdLst"))
                slides.insert(0, slides[-1])
                data = etree.tostring(root)
            out.writestr(info, data)
    return buf.getvalue()


@pytest.mark.parametrize("legacy", [False, True])
def test_edits_follow_the_selected_slide_even_with_identical_placeholders(legacy):
    raw = reordered_deck()
    adapter = PowerPoint()
    index = adapter.inspect(raw)
    if legacy:
        index.pop("originalParts", None)
        for slide in index["slides"]:
            slide["part"] = f"ppt/slides/slide{slide['number']}.xml"
    items = targets(index)
    edits = {
        k: image_bytes("blue") if v["kind"] == "Picture" else "94%"
        for k, v in items.items()
        if v["slide"] == 1 and (v["kind"] == "Picture" or v["text"] == "Pending")
    }
    assert len(edits) == 3
    updated = adapter.render(raw, index, edits)
    south, north = Presentation(BytesIO(updated)).slides
    assert south.shapes[0].text == "South" and north.shapes[0].text == "North"
    assert (south.shapes[1].text, north.shapes[1].text) == ("94%", "Pending")
    assert south.shapes[3].table.cell(0, 0).text == "94%"
    assert north.shapes[3].table.cell(0, 0).text == "Pending"
    assert south.shapes[2].image.blob != north.shapes[2].image.blob
    with ZipFile(BytesIO(raw)) as old, ZipFile(BytesIO(updated)) as new:
        assert {p for p in old.namelist() if old.read(p) != new.read(p)} == {
            "ppt/slides/slide2.xml",
            "ppt/slides/_rels/slide2.xml.rels",
        }
