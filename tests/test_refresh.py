import json
from io import BytesIO

from docx import Document
from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Inches

from futurepaste.documents import ADAPTERS, targets
from tests.test_linked import (
    AUTH,
    PRIMARY,
    SECOND,
    WORD,
    Pilot,
    evidence,
    export,
    linked,
    review,
    upload,
    word,
)


def upload_latest(f, raw, decision=None, status=200, route=SECOND, name="Latest.docx"):
    data = {"file": (BytesIO(raw), name)}
    if decision is not None:
        data["decision"] = json.dumps(decision)
    res = f.client.post(route + "refresh", data=data, headers=AUTH)
    assert res.status_code == status, res.data
    return res.json


def save(doc):
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_paragraph_id_corroborates_text_and_blocks_false_moves(tmp_path):
    f = Pilot(tmp_path)
    doc = Document()
    for n in range(2):
        p = doc.add_paragraph("Pending")
        p._p.set("{http://schemas.microsoft.com/office/word/2010/wordml}paraId", f"0000000{n + 1}")
    upload(f, save(doc))
    f.post(SECOND + "reserve", dict(instruction="Pending result", version=1, targets=[dict(anchor="b1")]))
    doc.paragraphs[0].insert_paragraph_before("Other")
    assert upload_latest(f, save(doc))["rows"][0]["suggested"] == "b2"
    doc.paragraphs[2].text = "Manually edited"
    assert upload_latest(f, save(doc))["rows"][0]["suggested"] is None


def revised(raw=WORD):
    doc = Document(BytesIO(raw))
    doc.paragraphs[0].insert_paragraph_before("Added externally")
    return save(doc)


def mapping(preview):
    return dict(review=preview["review"], mapping={r["key"]: r["suggested"] for r in preview["rows"]})


def test_refresh_relocates_reviewed_destinations_and_seals_linked_undo(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    review(f, 1)
    previous = export(f)
    deck = f.download()
    incoming = revised(previous)
    preview = upload_latest(f, incoming)
    assert export(f) == previous and not word(f)["backups"]
    picked = mapping(preview)
    assert picked["mapping"] == {"b3/r2c1": "b4/r2c1", "b5": "b6"}
    upload_latest(f, incoming, picked)
    assert export(f) == incoming and f.download() == deck
    assert word(f)["history"][0]["sealed"] and f.state()["history"][0]["sealed"]
    review(f, 0, (2, 3), "undo", 409)
    assert f.client.get(SECOND + "backups/1", headers=AUTH).data == previous
    assert f.client.get(PRIMARY + "backups/1", headers=AUTH).status_code == 404
    f.restart()
    f.put(evidence("correction"))
    proposal = word(f)["matches"][0]
    assert proposal["state"] == "ready" and proposal["evidence_type"] == "corrected"
    assert proposal["changes"]["2:b4/r2c1"] == "89%"
    review(f, proposal["id"], (2, 3))
    assert Document(BytesIO(export(f))).paragraphs[0].text == "Added externally"
    review(f, 0, (3, 4), "undo")
    assert export(f) == incoming and f.download() == deck
    review(f, 0, (4, 5), "undo", 409)


def test_refresh_requires_distinct_choices_exact_file_and_current_review(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    d = Document(BytesIO(WORD))
    d.add_paragraph(d.paragraphs[4].text)
    incoming = save(d)
    picked = mapping(upload_latest(f, incoming))
    assert picked["mapping"]["b5"] is None
    upload_latest(f, incoming, picked, 400)
    picked["mapping"]["b5"] = "b3/r2c1"
    upload_latest(f, incoming, picked, 400)
    picked["mapping"]["b5"] = "b5"
    upload_latest(f, WORD, picked, 409)
    assert not word(f)["backups"]
    review(f, 1)
    upload_latest(f, incoming, picked, 409)
    picked = mapping(upload_latest(f, incoming))
    picked["mapping"].update({"b5": "b5", "b3/r2c1": "b3/r2c1"})
    upload_latest(f, incoming, picked)
    assert Document(BytesIO(export(f))).tables[0].cell(2, 1).text == "94%"
    assert Document(BytesIO(export(f))).paragraphs[-1].text == d.paragraphs[-1].text


def test_original_after_approved_and_flattened_file_carries_forward(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    review(f, 1)
    before = export(f)
    for incoming in [before, WORD, revised(), WORD]:
        preview = upload_latest(f, incoming)
        saved = upload_latest(f, incoming, mapping(preview))
        assert saved["carried"] == (0 if incoming == before else 2)
        doc = Document(BytesIO(export(f)))
        assert doc.tables[0].cell(2, 1).text == "94%"
        assert "Model B reached 94%" in [p.text for p in doc.paragraphs]
        f.restart()


def test_divergent_edit_requires_explicit_conflict_resolution(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    review(f, 1)
    original = export(f)
    doc = Document(BytesIO(WORD))
    doc.tables[0].cell(2, 1).text = "77%"
    doc.paragraphs[4].text = "I wrote this."
    incoming = save(doc)
    decision = mapping(upload_latest(f, incoming))
    decision["mapping"].update({"b3/r2c1": "b3/r2c1", "b5": "b5"})
    upload_latest(f, incoming, decision, 400)
    assert export(f) == original and not word(f)["backups"]
    decision["choices"] = {"b3/r2c1": "approved", "b5": "incoming"}
    upload_latest(f, incoming, decision)
    updated = Document(BytesIO(export(f)))
    assert updated.tables[0].cell(2, 1).text == "94%"
    assert updated.paragraphs[4].text == "I wrote this."


def test_stopped_reservation_retains_approved_edits(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    review(f, 1)
    f.post("/api/reservations/1", dict(action="cancel"))
    preview = upload_latest(f, WORD)
    assert all(r["stopped"] for r in preview["rows"])
    picked = mapping(preview)
    picked["mapping"]["b5"] = None
    upload_latest(f, WORD, picked)
    assert word(f)["doc"]["overlay"] == {"b3/r2c1": "94%"}


def test_refresh_invalidates_pending_and_discards_old_context(tmp_path):
    f = Pilot(tmp_path)
    f.reserve(["Pending"], share=True)
    f.settings()
    f.put(evidence("first"))
    deck = Presentation(BytesIO(f.download()))
    deck.slides.add_slide(deck.slide_layouts[6])
    raw = save(deck)

    def refresh(action=None):
        return upload_latest(f, raw, action, route=PRIMARY, name="Latest.pptx")

    picked = mapping(refresh())
    refresh(picked)
    s = f.state()
    assert s["matches"][0]["state"] == "stale"
    assert "context" not in s["reservations"][0]["targets"][0]
    f.review([1], status=409)
    assert f.download() == raw


def test_individual_powerpoint_bullets_soft_breaks_and_equal_runs():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(4))
    frame = shape.text_frame
    frame.text = "First\nSecond\nThird"
    for p in frame.paragraphs:
        etree.SubElement(p._p.get_or_add_pPr(), qn("a:buChar"), char="•")
    p = frame.paragraphs[1]
    p.add_run().text = " phrase"
    p.add_line_break()
    p.add_run().text = "More"
    frame.paragraphs[2].add_run().font.bold = True
    raw = save(deck)
    adapter = ADAPTERS["pptx"]
    idx = adapter.inspect(raw)
    ids = {t["text"]: k for k, t in targets(idx).items()}
    assert set(ids) == {"First", "Second phrase", "More"}
    new = adapter.render(raw, idx, {ids["Second phrase"]: "Changed", ids["More"]: "Extra"})
    ps = Presentation(BytesIO(new)).slides[0].shapes[0].text_frame.paragraphs
    assert [p.text for p in ps] == ["First", "Changed\vExtra", "Third"]
    assert all(p._p.find(".//" + qn("a:buChar")) is not None for p in ps)
    assert ps[2].runs[-1].font.bold


def test_word_same_format_runs_proofing_and_bookmarks():
    from docx.oxml import OxmlElement

    d = Document()
    p = d.add_paragraph("First ")
    p.add_run("phrase")
    p._p.insert(0, OxmlElement("w:bookmarkStart"))
    p._p.insert(2, OxmlElement("w:proofErr"))
    p._p.append(OxmlElement("w:bookmarkEnd"))
    raw = save(d)
    adapter = ADAPTERS["docx"]
    idx = adapter.inspect(raw)
    assert targets(idx)["b0"]["text"] == "First phrase"
    result = Document(BytesIO(adapter.render(raw, idx, {"b0": "Changed"})))
    assert result.paragraphs[0].text == "Changed"
    assert "bookmarkStart" in result.paragraphs[0]._p.xml


def test_proofing_only_flags_allow_replacement_but_real_style_changes_do_not():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    frame = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(4)).text_frame
    frame.text = "Bullet\nMixed"
    for i, p in enumerate(frame.paragraphs):
        more = p.add_run()
        more.text = " text"
        props = more._r.get_or_add_rPr()
        props.set("err", "1")
        props.set("dirty", "0")
        if i:
            props.set("b", "1")
    raw = save(deck)
    adapter = ADAPTERS["pptx"]
    structure = adapter.inspect(raw)
    ids = list(targets(structure))
    assert len(ids) == 1
    copy = Presentation(BytesIO(adapter.render(raw, structure, {ids[0]: "Done"})))
    assert copy.slides[0].shapes[0].text == "Done\nMixed text"
