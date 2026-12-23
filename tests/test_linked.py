"""Offline integration tests. All sample inputs are synthetic. No network or owner workspace."""

import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from docx import Document
from pptx import Presentation
from pptx.util import Pt

from futurepaste.core import Problem
from futurepaste.documents import ADAPTERS, targets
from scripts.make_picture_demo import chart
from tests.test_engine import AUTH, FIXTURE, Pilot, evidence

WORD = Path("samples/report.docx").read_bytes()
PRIMARY = "/api/documents/1/"
SECOND = "/api/documents/2/"


def upload(f, raw=WORD, name="report.docx"):
    resp = f.client.post("/api/documents", headers=AUTH, data={"file": (BytesIO(raw), name)})
    assert resp.status_code == 200, resp.data
    return resp.json["id"]


def word(f):
    return f.client.get("/api/workspace/2", headers=AUTH).json


def export(f):
    res = f.client.get(SECOND + "download", headers=AUTH)
    assert res.status_code == 200 and ".docx" in res.headers["Content-Disposition"]
    return res.data


def review(f, mid, versions=(1, 1), action="apply", status=200, endpoint=PRIMARY):
    f.post(
        endpoint + "review",
        dict(
            version=versions[0 if endpoint == PRIMARY else 1],
            versions={"1": versions[0], "2": versions[1]},
            action=action,
            ids=[mid],
        ),
        status,
    )


def linked(f):
    upload(f)
    dest = [dict(doc=1, anchor=f.ids[k], format="Value") for k in ("Pending", "Awaiting score")]
    dest.extend(
        [dict(doc=2, anchor="b3/r2c1", format="Value"), dict(doc=2, anchor="b5", format="Sentence")]
    )
    f.post(
        PRIMARY + "reserve",
        dict(
            instruction="Show Model B final test accuracy.",
            targets=dest,
            version=1,
            versions={"1": 1, "2": 1},
        ),
    )
    f.settings()
    f.put(evidence("first"))


def test_linked_proposal_reopens_in_word_and_undo_is_atomic(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    assert len(f.ai.calls) == 2 and len(f.ai.calls[-1]["outputs"]) == 2
    assert "report.docx" not in str(f.ai.calls) and "Awaiting result" not in str(f.ai.calls)
    assert len(f.state()["reservations"]) == len(word(f)["reservations"]) == 1
    assert f.state()["matches"][0] == word(f)["matches"][0]
    assert f.download() == FIXTURE and export(f) == WORD
    review(f, 1, (1, 0), status=409)
    f.review([1], status=409)
    assert f.download() == FIXTURE and export(f) == WORD
    review(f, 1, endpoint=SECOND)
    d = Document(BytesIO(export(f)))
    assert d.tables[0].cell(2, 1).text == "94%"
    assert d.tables[0].cell(2, 1).paragraphs[0].runs[0].bold
    assert any(p.text == "Model B reached 94%" for p in d.paragraphs)
    assert d.paragraphs[-1].runs[0].bold
    with ZipFile(BytesIO(WORD)) as old, ZipFile(BytesIO(export(f))) as new:
        assert old.namelist() == new.namelist()
        assert [n for n in old.namelist() if old.read(n) != new.read(n)] == ["word/document.xml"]
    assert list(f.state()["doc"]["overlay"].values()) == ["94%", "94%"]
    f.restart()
    f.put(evidence("correction"))
    m = word(f)["matches"][0]
    assert len(m["changes"]) == 4 and m["evidence_type"] == "corrected"
    review(f, m["id"], (2, 2))
    assert Document(BytesIO(export(f))).tables[0].cell(2, 1).text == "89%"
    assert set(f.state()["doc"]["overlay"].values()) == {"89%"}
    review(f, 0, (3, 3), "undo", endpoint=SECOND)
    assert set(f.state()["doc"]["overlay"].values()) == {"94%"}
    assert Document(BytesIO(export(f))).tables[0].cell(2, 1).text == "94%"
    review(f, 0, (4, 4), "undo")
    assert f.download() == FIXTURE and export(f) == WORD


def test_linked_failure_rolls_back_all_documents(tmp_path, monkeypatch):
    f = Pilot(tmp_path)
    linked(f)

    def fail(*args):
        raise Problem("Synthetic failure", 409)

    with monkeypatch.context() as patch:
        patch.setattr(ADAPTERS["docx"], "render", fail)
        review(f, 1, status=409)
    assert f.download() == FIXTURE and export(f) == WORD
    assert not word(f)["history"] and not f.state()["history"]
    assert f.state()["matches"][0]["state"] == "ready"
    (f.inbox / "incoming.txt").write_text(evidence("correction"))
    review(f, 1, status=409)
    assert f.download() == FIXTURE and export(f) == WORD


def test_newer_independent_edits_cannot_be_erased(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    review(f, 1)
    f.post(
        SECOND + "reserve",
        dict(instruction="Model B final test accuracy", version=2, targets=[dict(anchor="b1")]),
    )
    f.work()
    f.post(SECOND + "review", dict(version=2, action="apply", ids=[2]))
    review(f, 0, (2, 3), "undo", status=409)
    assert f.state()["doc"]["version"] == 2 and word(f)["doc"]["version"] == 3
    f.post(SECOND + "review", dict(version=3, action="undo"))
    review(f, 0, (2, 4), "undo")
    assert f.download() == FIXTURE and export(f) == WORD


def test_one_new_document_version_stops_an_open_linked_review(tmp_path):
    f = Pilot(tmp_path)
    linked(f)
    f.post(
        SECOND + "reserve",
        dict(instruction="Model B final test accuracy", version=1, targets=[dict(anchor="b1")]),
    )
    f.work()
    assert f.state()["pendingTotal"] == 2
    assert {d["id"]: d["pending"] for d in f.state()["documents"]} == {1: 1, 2: 2}
    f.post(SECOND + "review", dict(version=1, action="apply", ids=[2]))
    changed = export(f)
    review(f, 1, (1, 1), status=409)
    assert f.download() == FIXTURE and export(f) == changed
    assert not f.state()["history"] and len(word(f)["history"]) == 1
    review(f, 1, (1, 2))
    assert word(f)["doc"]["overlay"]["b1"] == "94%"
    review(f, 0, (2, 3), "undo")
    assert f.download() == FIXTURE and export(f) == changed


def test_single_document_approvals_survive_the_linked_schema_upgrade(tmp_path):
    f = Pilot(tmp_path)
    f.reserve()
    f.settings()
    f.put(evidence("first"))
    f.review([1])
    approved = f.download()
    # Recreate the immediately preceding schema in this disposable database.
    with closing(sqlite3.connect(f.path)) as db, db:
        db.execute("DROP TABLE reservation_docs")
        db.execute("DROP INDEX linked_history")
        db.execute("ALTER TABLE changesets DROP COLUMN batch")
    f.restart()
    f.restart()
    assert f.download() == approved
    assert len(f.state()["reservations"]) == 1
    assert f.state()["history"][0]["members"] == [1]
    f.review(action="undo")
    assert f.download() == FIXTURE
    linked_body = [dict(doc=1, anchor=f.ids["Pending"]), dict(doc=upload(f), anchor="b3/r2c1")]
    f.post(
        PRIMARY + "reserve",
        dict(
            instruction="Model B final test accuracy",
            replaces=1,
            version=3,
            versions={"1": 3, "2": 1},
            targets=linked_body,
        ),
    )
    f.work()
    review(f, 2, (3, 1))
    assert len(f.state()["history"]) == 2 and len(word(f)["history"]) == 1
    review(f, 0, (4, 2), "undo")
    assert f.download() == FIXTURE and export(f) == WORD


def test_repeated_anchors_and_replacing_a_linked_request(tmp_path):
    f = Pilot(tmp_path)
    upload(f, FIXTURE, "copy.pptx")
    targets_ = [dict(doc=d, anchor=f.ids["Pending"]) for d in [1, 2]]
    body = dict(
        instruction="Show Model B test accuracy", targets=targets_, version=1, versions={"1": 1, "2": 1}
    )
    f.post(PRIMARY + "reserve", body)
    f.post(SECOND + "reserve", dict(instruction="duplicate", version=1, targets=[targets_[1]]), 409)
    f.settings()
    f.put(evidence("first"))
    assert len(f.state()["matches"][0]["changes"]) == 2
    f.post(SECOND + "reserve", dict(body, replaces=1))
    review(f, 1, status=409)
    f.work()
    review(f, 2)
    assert f.state()["doc"]["overlay"] == word(f)["doc"]["overlay"]


def test_word_empty_paragraph_rich_text_and_merged_cells():
    d = Document()
    d.add_heading("Name", 1)
    d.add_paragraph()
    rich = d.add_paragraph()
    rich.add_run("Preserve").bold = True
    rich.add_run(" this")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).merge(t.cell(0, 1)).text = "Merged"
    buf = BytesIO()
    d.save(buf)
    adapter = ADAPTERS["docx"]
    original = buf.getvalue()
    index = adapter.inspect(original)
    assert set(targets(index)) == {"b0", "b1"}
    result = Document(BytesIO(adapter.render(original, index, {"b0": "Title", "b1": "A new paragraph"})))
    assert result.paragraphs[0].style.name == "Heading 1"
    assert result.paragraphs[1].text == "A new paragraph"
    assert result.paragraphs[2].text == "Preserve this"
    with pytest.raises(Problem):
        adapter.render(original, index, {"b2": "Bad"})


def test_repeated_pictures_text_and_word_share_a_revision(tmp_path):
    f = Pilot(tmp_path)
    upload(f)
    deck = Presentation()
    for _ in range(2):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_picture(BytesIO(chart()), Pt(24), Pt(40), Pt(420), Pt(154))
        slide.shapes.add_textbox(Pt(24), Pt(240), Pt(350), Pt(55)).text = "Result"
    buf = BytesIO()
    deck.save(buf)
    ident = upload(f, buf.getvalue(), "images.pptx")
    dest = [
        dict(doc=ident, anchor=k, format="Value") for k in targets(ADAPTERS["pptx"].inspect(buf.getvalue()))
    ]
    dest.append(dict(doc=2, anchor="b5", format="Sentence"))
    f.post(
        SECOND + "reserve",
        dict(
            instruction="Use the final Model B chart and test accuracy.",
            version=1,
            versions={"2": 1, "3": 1},
            targets=dest,
        ),
    )
    f.settings()
    f.post("/api/settings", dict(action="consent", folder=1, cloud=True, images=True))
    (f.inbox / "result.png").write_bytes(chart([23, 54, 94], "Model B chart. Final test accuracy 94%."))
    f.ws.source.reconcile()
    f.work()
    m = word(f)["matches"][0]
    assert len(m["changes"]) == 5 and len(f.ai.calls[-1]["outputs"]) == 3
    f.post(SECOND + "review", dict(version=1, versions={"2": 1, "3": 1}, ids=[m["id"]], action="apply"))
    data = f.client.get("/api/documents/3/download", headers=AUTH).data
    slides = Presentation(BytesIO(data)).slides
    assert all(s.shapes[1].text == "94%" for s in slides)
    assert all(s.shapes[0].image.blob != chart() for s in slides)
    assert Document(BytesIO(export(f))).paragraphs[4].text == "Model B reached 94%"
    first_pictures = [s.shapes[0].image.blob for s in slides]
    (f.inbox / "result.png").write_bytes(
        chart([23, 54, 89], "Correction to the Model B chart. Final test accuracy 89%.")
    )
    f.ws.source.reconcile()
    f.work()
    correction = word(f)["matches"][0]
    assert correction["evidence_type"] == "corrected"
    assert len(correction["changes"]) == 5
    via_deck = "/api/documents/3/"

    def deck_slides():
        return Presentation(BytesIO(f.client.get(via_deck + "download", headers=AUTH).data)).slides

    assert [s.shapes[0].image.blob for s in deck_slides()] == first_pictures
    f.post(
        via_deck + "review",
        dict(version=2, versions={"2": 2, "3": 2}, ids=[correction["id"]], action="apply"),
    )
    slides = deck_slides()
    assert all(
        s.shapes[1].text == "89%" and s.shapes[0].image.blob != old
        for s, old in zip(slides, first_pictures)
    )
    assert Document(BytesIO(export(f))).paragraphs[4].text == "Model B reached 89%"
    f.post(SECOND + "review", dict(version=3, versions={"2": 3, "3": 3}, action="undo"))
    slides = deck_slides()
    assert [s.shapes[0].image.blob for s in slides] == first_pictures
    assert all(s.shapes[1].text == "94%" for s in slides)
    assert Document(BytesIO(export(f))).paragraphs[4].text == "Model B reached 94%"
