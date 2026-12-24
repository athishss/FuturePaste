"""Synthetic regressions for local source revisions, review and linked file updates."""

import json
import os
from io import BytesIO
from unittest.mock import patch

import pytest
from docx import Document
from watchdog.events import FileModifiedEvent

from futurepaste.core import Problem, database
from futurepaste.documents import PowerPoint
from tests.test_discovery import reserve
from tests.test_engine import Pilot, evidence
from tests.test_late import act, ready
from tests.test_linked import WORD, export, upload, word
from tests.test_refresh import mapping, save, upload_latest


def test_unrenderable_single_slide_cannot_record_approval(tmp_path):
    f = ready(tmp_path, approved=False)
    before = f.download()
    with patch.object(PowerPoint, "render", side_effect=Problem("Synthetic", 409)):
        f.review([1], status=409)
    assert f.download() == before
    assert not f.state()["history"]
    assert f.state()["matches"][0]["state"] == "ready"


def test_quote_spanning_different_objects_is_held_even_in_saved_reviews(tmp_path):
    f = Pilot(tmp_path)
    f.reserve(["Pending"], "What is the confirmed launch date of Atlas?")
    f.settings()
    f.put(
        json.dumps(
            [
                {"product": "Atlas", "status": "pending"},
                {"product": "Borealis", "confirmed_launch_date": "May 8"},
            ]
        ),
        "records.json",
    )
    assert f.state()["matches"][0]["state"] == "uncertain"
    # Earlier builds could join selected lines and save the result as a real quote.
    quote = '"product": "Atlas",\n    "confirmed_launch_date": "May 8"'
    with database(f.path, True) as db:
        db.execute(
            "UPDATE matches SET state='ready', quotes=?,changes=?",
            (json.dumps([quote]), json.dumps({f.ids["Pending"]: "May 8"})),
        )
    f.restart()
    item = f.state()["matches"][0]
    assert item["state"] == "uncertain" and not item["changes"] and not item["quotes"]
    assert "original_text" not in item and "text" not in item
    f.review([1], status=409)
    assert not f.state()["doc"]["overlay"]


def test_ready_duplicate_can_take_over_if_its_source_disappears(tmp_path):
    f = ready(tmp_path, approved=False)
    f.put(evidence("first"), "duplicate.txt")
    assert f.state()["pendingTotal"] == 1
    (f.inbox / "incoming.txt").unlink()
    f.ws.source.reconcile()
    f.restart()
    f.work()
    pending = [m for m in f.state()["matches"] if m["state"] == "ready"]
    assert len(pending) == 1 and pending[0]["name"] == "duplicate.txt"
    f.review([pending[0]["id"]])
    assert f.state()["doc"]["overlay"][f.ids["Pending"]] == "94%"


@pytest.mark.parametrize("decision", ["decline", "undo"])
def test_removing_a_duplicate_cannot_revive_dismissed_or_undone_edits(tmp_path, decision):
    f = ready(tmp_path, approved=False)
    f.put(evidence("first"), "duplicate.txt")
    if decision == "undo":
        f.review([1])
        f.review(action="undo")
    else:
        f.review(action="decline", id=1)
    (f.inbox / "incoming.txt").unlink()
    f.ws.source.reconcile()
    f.restart()
    f.work()
    assert f.state()["pendingTotal"] == 0 and len(f.ai.calls) == 2


def test_skipped_duplicate_cannot_hide_return_to_previous_value(tmp_path):
    f = ready(tmp_path)
    f.put(evidence("first"), "duplicate.txt")
    f.put(evidence("correction"))
    f.review([f.state()["matches"][0]["id"]])
    f.put(evidence("first"))
    recent = f.state()["matches"][0]
    assert recent["state"] == "ready" and recent["changes"][f.ids["Pending"]] == "94%"
    assert f.state()["doc"]["overlay"][f.ids["Pending"]] == "89%"


def test_watcher_handles_same_size_overwrite_with_preserved_timestamp(tmp_path):
    f = ready(tmp_path)
    p = f.inbox / "incoming.txt"
    before = p.stat()
    p.write_text(evidence("first").replace("94%", "89%"), encoding="utf8")
    os.utime(p, ns=(before.st_atime_ns, before.st_mtime_ns))
    f.ws.source.on_any_event(FileModifiedEvent(str(p)))
    f.ws.source.reconcile()
    f.work()
    assert f.state()["matches"][0]["changes"][f.ids["Pending"]] == "89%"


def test_refresh_must_not_suggest_a_different_subject_in_the_same_cell(tmp_path):
    f = ready(tmp_path)
    upload(f)
    act(f)
    incoming = Document(BytesIO(WORD))
    incoming.tables[0].cell(2, 0).text = "Model C"
    raw = save(incoming)
    preview = upload_latest(f, raw)
    cell = next(r for r in preview["rows"] if r["key"] == "b3/r2c1")
    assert cell["suggested"] is None and "Model B" in cell["label"]
    assert any("Model C" in opt["label"] for opt in preview["options"] if opt["key"] == "b3/r2c1")
    upload_latest(f, raw, mapping(preview), status=400)
    assert Document(BytesIO(export(f))).tables[0].cell(2, 0).text == "Model B"


def test_changed_table_baseline_blocks_a_stale_automatic_comparison(tmp_path):
    f = Pilot(tmp_path)
    upload(f)
    reserve(f)
    f.settings()
    f.put(evidence("first"))
    act(f)
    incoming = Document(BytesIO(export(f)))
    incoming.tables[0].cell(1, 1).text = "97%"
    raw = save(incoming)
    upload_latest(f, raw, mapping(upload_latest(f, raw)))
    f.put(evidence("correction"))
    item = word(f)["matches"][0]
    assert item["state"] == "uncertain" and not item["changes"]
    act(f, status=409)
    assert export(f) == raw


def test_refresh_does_not_recreate_summary_that_disagrees_with_new_table(tmp_path):
    f = ready(tmp_path)
    upload(f)
    act(f)
    incoming = Document(BytesIO(WORD))
    incoming.tables[0].cell(1, 1).text = "97%"
    raw = save(incoming)
    preview = upload_latest(f, raw)
    row = next(row for row in preview["rows"] if row["key"] == "b5")
    assert row["comparisonChanged"]
    picked = mapping(preview)
    upload_latest(f, raw, picked, status=400)
    picked["choices"] = {"b5": "incoming"}
    upload_latest(f, raw, picked)
    report = Document(BytesIO(export(f)))
    assert report.tables[0].cell(2, 1).text == "94%"
    assert report.paragraphs[4].text == "Waiting for the final comparison."


def test_a_separate_edit_to_the_peer_blocks_a_pending_comparison(tmp_path):
    f = Pilot(tmp_path)
    upload(f)
    reserve(f)
    f.settings()
    f.put(evidence("first"))
    assert word(f)["matches"][0]["state"] == "ready"
    # Reproduce the state after an independent request changed the Word baseline.
    with database(f.path, True) as db:
        db.execute(
            "UPDATE documents SET overlay=?, version=version+1 WHERE id=2", (json.dumps({"b3/r1c1": "97%"}),)
        )
    item = word(f)["matches"][0]
    assert item["state"] == "uncertain" and "table changed" in item["reason"]
    act(f, status=409)
    assert not f.state()["doc"]["overlay"]


def test_refreshed_later_copy_also_closes_parent_undo(tmp_path):
    f = ready(tmp_path)
    upload(f)
    act(f)
    raw = export(f)
    upload_latest(f, raw, mapping(upload_latest(f, raw)))
    assert word(f)["history"][0]["sealed"] and f.state()["history"][0]["sealed"]
    f.review(action="undo", status=409)


def test_new_file_distinguishes_a_held_comparison_from_an_approved_value(tmp_path):
    f = Pilot(tmp_path)
    reserve(f)
    f.settings()
    f.put("Model B final test accuracy 94%.")
    f.review([1])
    upload(f)
    m = word(f)["matches"][0]
    assert set(m["changes"]) == {"2:b3/r2c1"} and "Comparison held" in m["reason"]


def test_retry_targets_one_eligible_error_and_preserves_others(tmp_path):
    f = Pilot(tmp_path)
    f.reserve()
    f.settings()
    f.put("Model B test accuracy: api_key=synthetic", "one.txt")
    f.put("Model B test accuracy: password=example", "two.txt")
    assert [m["state"] for m in f.state()["matches"]] == ["error", "error"]
    retry = dict(action="retry", match=1)
    route = "/api/reservations/1"
    f.post("/api/settings", dict(action="consent", folder=1, cloud=False))
    f.post(route, retry, status=409)
    assert f.state()["pendingTotal"] == 2
    f.post("/api/settings", dict(action="consent", folder=1, cloud=True))
    f.post(route, retry)
    assert [m["name"] for m in f.state()["matches"]] == ["two.txt"]
    f.work()
    assert f.state()["pendingTotal"] == 2


def test_edit_an_opted_in_request_without_losing_later_discovery(tmp_path):
    f = Pilot(tmp_path)
    reserve(f)
    selected = f.state()["reservations"][0]["targets"]
    f.post(
        "/api/documents/1/reserve",
        dict(
            replaces=1,
            version=1,
            instruction="Show Model B test accuracy.",
            targets=[dict(anchor=t["anchor"]) for t in selected],
        ),
    )
    upload(f)
    assert len(word(f)["reservations"][0]["targets"]) == 5


def test_change_while_processing_must_not_offer_the_obsolete_result(tmp_path):
    f = Pilot(tmp_path)
    f.reserve()
    f.settings()

    def update_during_match(payload):
        if "source" in payload:
            (f.inbox / "incoming.txt").write_text(evidence("correction"), encoding="utf8")
        return f.ai.reply(payload)

    f.ai.override = update_during_match
    f.put(evidence("first"))
    assert not f.state()["pendingTotal"]
    f.ai.override = None
    f.ws.source.reconcile()
    f.work()
    assert f.state()["matches"][0]["changes"][f.ids["Pending"]] == "89%"
