"""Real Office packages, isolated inboxes and fixed synthetic replies."""

from io import BytesIO
from pathlib import Path

import pytest
from docx import Document

from futurepaste.documents import ADAPTERS
from tests.test_discovery import REQUEST, reserve
from tests.test_engine import AUTH, Pilot, evidence
from tests.test_linked import PRIMARY, SECOND, WORD, export, upload, word
from tests.test_pictures import chart, save


@pytest.mark.parametrize("adapter,filename", [("docx", "report.docx"), ("pptx", "evaluation.pptx")])
def test_location_contract_and_round_trip(adapter, filename):
    raw = Path("samples", filename).read_bytes()
    adapter = ADAPTERS[adapter]
    index = adapter.inspect(raw)
    elements = adapter.targets(index)
    key = next(k for k, v in elements.items() if v["text"].startswith("Awaiting"))
    item = elements[key]
    assert adapter.label(item) in adapter.preview(item, item["text"])["label"]
    revised = adapter.render(raw, index, {key: "Fresh value"})
    incoming = adapter.targets(adapter.inspect(revised))
    original = {k: adapter.signature(v) for k, v in elements.items()}
    after = {k: adapter.signature(v) for k, v in incoming.items()}
    assert [k for k, v in original.items() if after[k] != v] == [key]
    assert adapter.remap(elements, incoming, after, original, after, False)[key] == key
    assert adapter.remap(elements, incoming, original, original, after, False)[key] is None


def act(f, action="apply", status=200, overrides=None):
    w = word(f)
    m = w["matches"][0]
    data = dict(
        action=action,
        version=w["doc"]["version"],
        versions={"1": f.state()["doc"]["version"]},
        ids=[m["id"]],
        id=m["id"],
        revisions={str(m["id"]): m["revision"]},
    )
    f.post(SECOND + "review", {**data, **(overrides or {})}, status)


def ready(tmp_path, approved=True):
    f = Pilot(tmp_path)
    reserve(f)
    f.settings()
    f.put(evidence("first"))
    if approved:
        f.review([1])
    return f


@pytest.mark.parametrize("evidence_first", [False, True])
def test_new_file_before_first_approval_expands_preview_without_new_calls(tmp_path, evidence_first):
    f = Pilot(tmp_path)
    reserve(f)
    f.settings()
    if evidence_first:
        f.put(evidence("first"))
        before = f.state()["matches"][0]["revision"]
    upload(f)
    if not evidence_first:
        f.put(evidence("first"))
    m = word(f)["matches"][0]
    assert len(m["changes"]) == 5 and m["id"] == 1
    if evidence_first:
        act(f, status=409, overrides={"revisions": {"1": before}})
    act(f, status=409, overrides={"revisions": {}})
    act(f)
    assert len(f.ai.calls) == 2
    assert len(word(f)["doc"]["overlay"]) == 2
    act(f, "undo")
    assert not f.state()["doc"]["overlay"] and export(f) == WORD


def test_new_file_after_approval_is_independent_until_group_correction(tmp_path):
    f = ready(tmp_path)
    deck = f.download()
    upload(f)
    f.restart()
    m = word(f)["matches"][0]
    assert set(m["changes"]) == {"2:b3/r2c1", "2:b5"} and m["evidence_type"] == "reused"
    assert export(f) == WORD
    act(f, status=409, overrides={"versions": {"1": 1}})
    act(f, status=400, overrides={"ids": [m["id"], 1]})
    act(f)
    assert f.download() == deck and len(f.state()["history"]) == 1 and len(f.ai.calls) == 2
    assert Document(BytesIO(export(f))).tables[0].cell(2, 1).text == "94%"
    f.review(action="undo", status=409)
    f.put(evidence("correction"))
    assert len(word(f)["matches"][0]["changes"]) == 5 and len(f.ai.calls) == 3
    act(f)
    assert set(word(f)["doc"]["overlay"].values()) == {"89%", "Model B (89%) vs Model A (91%)."}
    act(f, "undo")
    assert word(f)["doc"]["overlay"]["b3/r2c1"] == "94%"
    act(f, "undo")
    assert export(f) == WORD and f.download() == deck
    assert len(word(f)["reservations"][0]["targets"]) == 5
    f.review(action="undo")
    assert not f.state()["doc"]["overlay"]


def test_exclusion_rejects_stale_review_and_is_persistent(tmp_path):
    f = ready(tmp_path)
    upload(f)
    before = word(f)["matches"][0]
    f.post("/api/reservations/1", dict(action="exclude", anchor="2:b5", revision=before["revision"]))
    act(f, status=409, overrides={"revisions": {str(before["id"]): before["revision"]}})
    f.restart()
    act(f)
    assert word(f)["doc"]["overlay"] == {"b3/r2c1": "94%"}
    f.put(evidence("correction"))
    assert len(word(f)["matches"][0]["changes"]) == 4
    act(f)
    assert word(f)["doc"]["overlay"] == {"b3/r2c1": "89%"}


def test_changed_on_disk_blocks_extension_even_before_watcher_scan(tmp_path):
    f = ready(tmp_path)
    upload(f)
    m = word(f)["matches"][0]
    (f.inbox / "incoming.txt").write_text("Changed before watcher ran")
    f.post(
        SECOND + "review",
        dict(
            action="apply",
            version=1,
            versions={"1": 2},
            ids=[m["id"]],
            revisions={str(m["id"]): m["revision"]},
        ),
        409,
    )
    assert export(f) == WORD
    assert not any(m["id"] < 0 for m in word(f)["matches"])


@pytest.mark.parametrize("kind", ["typed", "undone", "declined", "missing", "paused"])
def test_never_replay_invalid_prior_decisions(tmp_path, kind):
    f = ready(tmp_path, approved=kind not in ("typed", "declined"))
    if kind == "undone":
        f.review(action="undo")
    if kind == "typed":
        req = dict(action="preview-typed", id=1, version=1, values=["95%", "Typed comparison"])
        prev = f.post(PRIMARY + "review", req)
        f.post(PRIMARY + "review", dict(req, action="apply-typed", readQuote=True, review=prev["review"]))
    if kind == "declined":
        f.post(PRIMARY + "review", dict(action="decline", id=1))
    if kind == "missing":
        (f.inbox / "incoming.txt").unlink()
    if kind == "paused":
        f.post("/api/settings", dict(action="watch", folder=1, enabled=False))
    upload(f)
    assert not any(m["id"] < 0 for m in word(f)["matches"]) and export(f) == WORD


def test_competition_is_visible_and_opt_out_respected(tmp_path):
    f = Pilot(tmp_path)
    f.reserve(["Pending"])
    upload(f)
    assert not word(f)["reservations"]
    doc = Document()
    doc.add_paragraph("Pending")
    doc.add_paragraph("Waiting")
    upload(f, save(doc))
    for key in ("b0", "b1"):
        f.post(
            "/api/documents/3/reserve",
            dict(
                version=1,
                instruction=REQUEST,
                targets=[dict(anchor=key)],
                discover=True,
                versions={"1": 1, "2": 1},
            ),
        )
    upload(f)
    state = f.client.get("/api/workspace/4", headers=AUTH).json
    assert not state["reservations"] and "matches 2 requests" in state["linkNotes"][0]


def test_late_picture_uses_verified_local_image(tmp_path):
    f = Pilot(tmp_path)
    raw = Path("samples/atlas.pptx").read_bytes()
    upload(f, raw, "atlas.pptx")
    adapter = ADAPTERS["pptx"]
    anchor = next(k for k, v in adapter.targets(adapter.inspect(raw)).items() if v["kind"] == "Picture")
    reserve(f, anchor, "Approved Atlas usage chart", SECOND)
    f.settings()
    f.post("/api/settings", dict(action="consent", folder=1, cloud=True, images=True))
    (f.inbox / "chart.png").write_bytes(chart([17, 24, 57], "Atlas approved usage chart"))
    f.ws.source.reconcile()
    f.work()
    f.post(SECOND + "review", dict(version=1, action="apply", ids=[1]))
    upload(f, raw, "later.pptx")
    route = "/api/documents/3/"
    m = f.client.get("/api/workspace/3", headers=AUTH).json["matches"][0]
    assert m["changes"] == {"3:" + anchor: {"picture": m["digest"]}}
    f.post(
        route + "review",
        dict(
            action="apply",
            ids=[m["id"]],
            version=1,
            versions={"2": 2},
            revisions={str(m["id"]): m["revision"]},
        ),
    )
    assert len(f.ai.calls) == 2
    final = f.client.get(route + "download", headers=AUTH).data
    assert (
        adapter.targets(adapter.inspect(raw))[anchor]["imageIdentity"]
        != adapter.targets(adapter.inspect(final))[anchor]["imageIdentity"]
    )
