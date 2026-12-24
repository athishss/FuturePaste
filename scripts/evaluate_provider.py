"""Live synthetic evaluation of the production worker with Gemini Helium.

This makes real API requests. It uses only synthetic samples and temporary workspaces.
No personal documents, owner workspace or image pixels are sent.
"""

import argparse
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from futurepaste.core import database
from futurepaste.credentials import read_key
from futurepaste.documents import ADAPTERS, targets
from futurepaste.provider import MODEL, THINKING_LEVELS, Gemini, ProviderError
from futurepaste.server import build_app

EVIDENCE = Path("samples/evidence")
REPORT = Path("tmp/gemini-live.jsonl")
RESULTS = Path("tmp/gemini-live-results.json")
AUTH = {"Authorization": "Bearer live-evaluation"}
INSTRUCTION = (
    "Use Model B's final held-out test accuracy. Reject validation results. "
    "Compare it with Model A in the conclusions."
)


class Trial(Gemini):
    """Log every provider attempt without headers or credentials."""

    def __init__(self, key, report, pause=0.0, thinking_level="low", model=MODEL):
        super().__init__(key, model=model, thinking_level=thinking_level)
        self.report = report
        self.pause = pause
        self.calls = []
        self.case = ""

    def complete(self, system, payload):
        try:
            data = json.loads(payload)
        except ValueError:
            data = None
        operation = "match" if isinstance(data, dict) and "source" in data else "plan"
        for attempt in range(8):
            started = time.monotonic()
            item = {
                "request": len(self.calls) + 1,
                "case": self.case,
                "sent": datetime.now(timezone.utc).isoformat(),
                "provider": self.name,
                "model": self.model,
                "thinking_level": self.thinking_level,
                "operation": operation,
                "attempt": attempt + 1,
                "payload": data,
            }
            try:
                result = super().complete(system, payload)
            except ProviderError as exc:
                item.update(
                    outcome="error",
                    error=str(exc),
                    latency_ms=round((time.monotonic() - started) * 1000, 1),
                    usage=self.last_usage,
                )
                self._emit(item)
                transient = (
                    "HTTP 429" in str(exc)
                    or any(f"HTTP {code}" in str(exc) for code in (500, 502, 503, 504))
                    or "Provider unavailable or response invalid" in str(exc)
                )
                daily = "HTTP 429" in str(exc) and "Retry in" not in str(exc) and "quota limit" in str(exc)
                if attempt < 7 and transient and not daily:
                    delay = retry_delay(str(exc)) if "HTTP 429" in str(exc) else 15 * min(attempt + 1, 4)
                    print(f"  {exc} Waiting {delay} seconds before retry.", flush=True)
                    time.sleep(delay)
                    continue
                raise
            item.update(
                outcome="ok",
                response=result,
                latency_ms=round((time.monotonic() - started) * 1000, 1),
                usage=self.last_usage,
            )
            self._emit(item)
            if self.pause:
                time.sleep(self.pause)
            return result

    def _emit(self, item):
        self.calls.append(item)
        self.report.parent.mkdir(parents=True, exist_ok=True)
        with self.report.open("a", encoding="utf8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        usage = item.get("usage") or {}
        if item["outcome"] == "ok":
            print(
                f"  call {item['request']} {item['operation']} ok "
                f"{item['latency_ms']:.0f}ms tokens={usage.get('totalTokenCount', '?')}",
                flush=True,
            )
        else:
            print(f"  call {item['request']} {item['operation']} failed: {item['error']}", flush=True)


def retry_delay(message):
    match = re.search(r"Retry in (\d+) seconds", message)
    return min(int(match.group(1)) if match else 60, 120)


def artifact(name, data):
    path = RESULTS.parent / f"gemini-live-{name}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path).replace("\\", "/")


def package_contents(data):
    """Compare Office package entries without ZIP creation timestamps."""
    with ZipFile(BytesIO(data)) as archive:
        return archive.comment, [(entry.filename, archive.read(entry)) for entry in archive.infolist()]


class LiveWorkspace:
    def __init__(self, root, provider):
        self.path = root / "workspace.sqlite"
        self.app = build_app(self.path, "live-evaluation", provider)
        self.ws = self.app.extensions["workspace"]
        self.ws.source.settle = 0
        self.client = self.app.test_client()
        self.inbox = root / "Inbox"

    def get(self, route):
        response = self.client.get(route, headers=AUTH)
        if response.status_code != 200:
            raise AssertionError(f"GET {route} returned {response.status_code}: {response.get_data(as_text=True)}")
        return response.get_json()

    def post(self, route, body):
        response = self.client.post(route, json=body, headers=AUTH)
        if response.status_code != 200:
            raise AssertionError(f"POST {route} returned {response.status_code}: {response.get_data(as_text=True)}")
        return response.get_json(silent=True)

    def state(self, did):
        return self.get(f"/api/workspace/{did}")

    def versions(self, *dids):
        return {str(did): self.state(did)["doc"]["version"] for did in dids}

    def upload(self, name, raw):
        response = self.client.post(
            "/api/documents",
            data={"file": (BytesIO(raw), name)},
            headers=AUTH,
        )
        if response.status_code != 200:
            raise AssertionError(f"Upload failed: {response.get_data(as_text=True)}")
        return response.get_json()["id"]

    def download(self, did):
        response = self.client.get(f"/api/documents/{did}/download", headers=AUTH)
        if response.status_code != 200:
            raise AssertionError(f"Download failed: {response.status_code}")
        return response.data

    def enable_ai(self, images=False):
        self.post("/api/settings", {"action": "privacy", "cloud": True, "budget": 3500})
        self.post("/api/settings", {"action": "consent", "folder": 1, "cloud": True, "images": images})

    def drain(self, limit=20):
        steps = 0
        while self.ws.worker.step():
            steps += 1
            if steps >= limit:
                raise AssertionError("Worker queue did not settle.")
        return steps

    def put(self, name, raw):
        path = self.inbox / name
        path.write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf8"))
        self.ws.source.reconcile()
        self.drain()

    def latest_match(self, did):
        with database(self.path) as db:
            row = db.execute(
                """SELECT m.*,s.name AS source_name,s.digest AS source_digest,s.method AS source_method
                FROM matches m JOIN sources s ON s.id=m.source
                JOIN reservation_docs x ON x.reservation=m.reservation
                WHERE x.doc=? ORDER BY m.id DESC LIMIT 1""",
                (did,),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["changes"] = json.loads(result["changes"])
        result["quotes"] = json.loads(result["quotes"])
        return result

    def active_source(self, name):
        with database(self.path) as db:
            row = db.execute(
                "SELECT * FROM sources WHERE name=? AND active ORDER BY id DESC LIMIT 1", (name,)
            ).fetchone()
        return dict(row) if row else None

    def log_count(self):
        with database(self.path) as db:
            return db.execute("SELECT count(*) FROM ai_log").fetchone()[0]

    def match_count(self, did):
        with database(self.path) as db:
            return db.execute(
                """SELECT count(*) FROM matches m JOIN reservation_docs x ON x.reservation=m.reservation
                WHERE x.doc=?""",
                (did,),
            ).fetchone()[0]

    def apply(self, did, *dids):
        ids = self.versions(*dids)
        return self.post(
            f"/api/documents/{did}/review",
            {
                "action": "apply",
                "ids": [self.pending_id],
                "version": ids[str(did)],
                "versions": ids,
            },
        )

    def undo(self, did, *dids):
        ids = self.versions(*dids)
        return self.post(
            f"/api/documents/{did}/review",
            {
                "action": "undo",
                "version": ids[str(did)],
                "versions": ids,
            },
        )


def text_map(ws, did, raw=None):
    raw = ws.download(did) if raw is None else raw
    adapter = ws.state(did)["doc"]["adapter"]
    return {key: item["text"] for key, item in targets(ADAPTERS[adapter].inspect(raw)).items()}


def leading(text, score="94%", other="91%"):
    low = text.casefold()
    return (
        score in text
        and other in text
        and any(w in low for w in ("lead", "ahead", "higher", "outperform", "beat", "greater", "more than"))
        and not any(w in low for w in ("trail", "behind", "lower", "below", "less than", "lag"))
    )


def trailing(text, score="89%", other="91%"):
    low = text.casefold()
    return (
        score in text
        and other in text
        and any(w in low for w in ("trail", "behind", "lower", "below", "less than", "lag"))
        and not any(w in low for w in (" leads", "lead ", "ahead", "higher", "outperform", "beat", "greater"))
    )


def plan_for(ws, did):
    reservation = ws.state(did)["reservations"][0]
    if reservation["error"]:
        raise AssertionError("Interpretation failed: " + reservation["error"])
    if not reservation["plan"]:
        raise AssertionError("No interpretation was produced.")
    return reservation["plan"]


def usable_match(match, label):
    if match is None:
        raise AssertionError(f"{label}: no match was recorded.")
    if match["state"] == "error":
        raise AssertionError(f"{label}: provider request failed: {match['reason']}")
    return match


def case_linked(provider, root, out):
    def ok(condition, label, detail=""):
        out["checks"].append({"name": label, "passed": bool(condition), "detail": str(detail)})
        if not condition:
            raise AssertionError(f"{label}: {detail}" if detail else label)

    ws = LiveWorkspace(root, provider)
    deck_raw = Path("samples/evaluation.pptx").read_bytes()
    word_raw = Path("samples/report.docx").read_bytes()
    deck_id = ws.upload("synthetic-evaluation.pptx", deck_raw)
    word_id = ws.upload("synthetic-report.docx", word_raw)
    deck_targets = targets(ws.state(deck_id)["doc"]["structure"])
    word_targets = targets(ws.state(word_id)["doc"]["structure"])

    def anchor(items, text):
        return next(key for key, item in items.items() if item["text"] == text)

    d_pending = anchor(deck_targets, "Pending")
    d_score = anchor(deck_targets, "Awaiting score")
    d_conclusion = anchor(deck_targets, "Waiting for the final comparison.")
    w_cell = "b3/r2c1"
    w_conclusion = "b5"
    ok(word_targets[w_cell]["text"] == "Awaiting result", "Word result anchor matches the sample")
    ok(word_targets[w_conclusion]["text"] == "Waiting for the final comparison.", "Word conclusion anchor matches the sample")
    slots = [
        {"doc": deck_id, "anchor": d_pending, "format": "Percentage only"},
        {"doc": deck_id, "anchor": d_score, "format": "Percentage only"},
        {"doc": deck_id, "anchor": d_conclusion, "format": "Compare with Model A in a sentence."},
        {"doc": word_id, "anchor": w_cell, "format": "Percentage only"},
        {"doc": word_id, "anchor": w_conclusion, "format": "Compare with Model A in a sentence."},
    ]
    ws.post(
        f"/api/documents/{deck_id}/reserve",
        {
            "instruction": INSTRUCTION,
            "targets": slots,
            "version": 1,
            "versions": {str(deck_id): 1, str(word_id): 1},
        },
    )
    ok(ws.state(deck_id)["configured"] is True, "The app recognizes the configured Gemini key")

    before = len(provider.calls)
    (ws.inbox / "incoming.txt").write_text((EVIDENCE / "draft.txt").read_text(encoding="utf8"), encoding="utf8")
    ws.ws.source.reconcile()
    ok(not ws.ws.worker.step(), "Cloud-off workspace does not process queued work")
    ok(len(provider.calls) == before and ws.log_count() == 0 and ws.match_count(deck_id) == 0, "No request or match before permission")
    ok(ws.download(deck_id) == deck_raw and ws.download(word_id) == word_raw, "Downloads stay original before permission")
    out["observed"]["privacy_gate_calls"] = len(provider.calls) - before

    ws.enable_ai(images=False)
    ws.drain()
    plan = plan_for(ws, deck_id)
    ok(all(plan.get(key) for key in ("subject", "requirements", "concepts")), "Interpretation is complete", plan)
    out["observed"]["plan"] = plan
    draft = usable_match(ws.latest_match(deck_id), "Validation draft")
    ok(draft["state"] not in ("ready", "applied", "corrected") and not draft["changes"], "Validation-only draft is held", json.dumps({k: draft[k] for k in ("state", "reason")}))
    out["observed"]["draft"] = {k: draft[k] for k in ("state", "evidence_type", "reason", "changes")}

    ws.put("incoming.txt", (EVIDENCE / "first.txt").read_text(encoding="utf8"))
    first = usable_match(ws.latest_match(deck_id), "Final result")
    ok(first["state"] == "ready", "Final result is ready for review", first["state"])
    ok(len(first["changes"]) == 5, "One shared interpretation fills all five destinations", len(first["changes"]))
    qualified = {
        "deck_pending": f"{deck_id}:{d_pending}",
        "deck_score": f"{deck_id}:{d_score}",
        "deck_conclusion": f"{deck_id}:{d_conclusion}",
        "word_cell": f"{word_id}:{w_cell}",
        "word_conclusion": f"{word_id}:{w_conclusion}",
    }
    ok(first["changes"][qualified["deck_pending"]] == "94%" and first["changes"][qualified["deck_score"]] == "94%" and first["changes"][qualified["word_cell"]] == "94%", "All three value destinations become 94%", first["changes"])
    ok(leading(first["changes"][qualified["deck_conclusion"]]) and leading(first["changes"][qualified["word_conclusion"]]), "Both conclusions state that Model B leads Model A at 94% to 91%", [first["changes"][qualified["deck_conclusion"]], first["changes"][qualified["word_conclusion"]]])
    out["observed"]["first_changes"] = first["changes"]

    ws.pending_id = first["id"]
    ws.apply(deck_id, deck_id, word_id)
    deck_state, word_state = ws.state(deck_id), ws.state(word_id)
    ok(deck_state["doc"]["version"] == 2 and word_state["doc"]["version"] == 2, "Approval advances both documents together")
    ok(deck_state["doc"]["overlay"][d_pending] == "94%" and deck_state["doc"]["overlay"][d_score] == "94%" and word_state["doc"]["overlay"][w_cell] == "94%", "Approved values exist in both working copies")
    deck_text = text_map(ws, deck_id)
    word_text = text_map(ws, word_id)
    ok(leading(deck_text[d_conclusion]) and leading(word_text[w_conclusion]), "Downloaded PowerPoint and Word copies contain the first comparison", [deck_text[d_conclusion], word_text[w_conclusion]])
    ok(ws.download(deck_id) != deck_raw and ws.download(word_id) != word_raw, "Downloads differ from the untouched originals after approval")
    activity = ws.client.get("/api/activity", headers=AUTH)
    logs = activity.get_json()["log"]
    ok(any(item["provider"] == "Google AI Studio" and item["model"] == MODEL for item in logs), "AI activity records the real provider and model")
    ok(provider._key.encode() not in activity.data, "AI activity does not record the API key")
    out["actual_provider"] = provider.name
    out["actual_model"] = provider.model

    ws.put("incoming.txt", (EVIDENCE / "correction.txt").read_text(encoding="utf8"))
    corrected = usable_match(ws.latest_match(deck_id), "Corrected result")
    ok(corrected["state"] == "ready" and corrected["evidence_type"] == "corrected", "Correction is ready as a corrected proposal", f"state={corrected['state']} type={corrected['evidence_type']}")
    ok(len(corrected["changes"]) == 5, "Correction reopens all five destinations", len(corrected["changes"]))
    ok(corrected["changes"][qualified["deck_pending"]] == "89%" and corrected["changes"][qualified["deck_score"]] == "89%" and corrected["changes"][qualified["word_cell"]] == "89%", "All three value destinations become 89%", corrected["changes"])
    ok(trailing(corrected["changes"][qualified["deck_conclusion"]]) and trailing(corrected["changes"][qualified["word_conclusion"]]), "Both conclusions reverse to Model B trailing Model A at 89% to 91%", [corrected["changes"][qualified["deck_conclusion"]], corrected["changes"][qualified["word_conclusion"]]])
    out["observed"]["corrected_changes"] = corrected["changes"]

    ws.pending_id = corrected["id"]
    ws.apply(deck_id, deck_id, word_id)
    deck_state, word_state = ws.state(deck_id), ws.state(word_id)
    ok(deck_state["doc"]["version"] == 3 and word_state["doc"]["version"] == 3, "Correction approval advances both documents")
    deck_text, word_text = text_map(ws, deck_id), text_map(ws, word_id)
    ok(deck_text[d_pending] == "89%" and deck_text[d_score] == "89%" and word_text[w_cell] == "89%" and trailing(deck_text[d_conclusion]) and trailing(word_text[w_conclusion]), "Downloaded copies show the corrected result and reversed comparison", [deck_text[d_pending], word_text[w_cell], deck_text[d_conclusion]])
    out["artifacts"] = {
        "corrected_pptx": artifact("linked-corrected.pptx", ws.download(deck_id)),
        "corrected_docx": artifact("linked-corrected.docx", ws.download(word_id)),
    }

    ws.undo(deck_id, deck_id, word_id)
    deck_state, word_state = ws.state(deck_id), ws.state(word_id)
    ok(deck_state["doc"]["version"] == 4 and word_state["doc"]["version"] == 4, "Undo advances both documents together")
    ok(deck_state["doc"]["overlay"][d_pending] == "94%" and deck_state["doc"]["overlay"][d_score] == "94%" and word_state["doc"]["overlay"][w_cell] == "94%", "Linked undo restores the earlier 94% values")
    deck_text, word_text = text_map(ws, deck_id), text_map(ws, word_id)
    ok(leading(deck_text[d_conclusion]) and leading(word_text[w_conclusion]), "Linked undo restores the earlier comparison", [deck_text[d_conclusion], word_text[w_conclusion]])
    ws.undo(deck_id, deck_id, word_id)
    ok(not ws.state(deck_id)["doc"]["overlay"] and not ws.state(word_id)["doc"]["overlay"], "Second undo clears both overlays")
    ok(ws.download(deck_id) == deck_raw and ws.download(word_id) == word_raw, "Second undo restores both original downloads byte for byte")
    out["observed"]["final_versions"] = ws.versions(deck_id, word_id)


def case_rejections(provider, root, out):
    def ok(condition, label, detail=""):
        out["checks"].append({"name": label, "passed": bool(condition), "detail": str(detail)})
        if not condition:
            raise AssertionError(f"{label}: {detail}" if detail else label)

    ws = LiveWorkspace(root, provider)
    raw = Path("samples/evaluation.pptx").read_bytes()
    did = ws.upload("synthetic-evaluation.pptx", raw)
    items = targets(ws.state(did)["doc"]["structure"])
    pending = next(key for key, item in items.items() if item["text"] == "Pending")
    score = next(key for key, item in items.items() if item["text"] == "Awaiting score")
    conclusion = next(key for key, item in items.items() if item["text"] == "Waiting for the final comparison.")
    ws.post(
        f"/api/documents/{did}/reserve",
        {
            "instruction": "When final test results are available, give Model B's test accuracy. Reject validation results. Compare with Model A in the sentence.",
            "targets": [
                {"anchor": pending, "format": "Percentage only"},
                {"anchor": score, "format": "Percentage only"},
                {"anchor": conclusion, "format": "One sentence comparing the two models' test accuracy. Include both percentages."},
            ],
            "version": 1,
        },
    )
    ws.enable_ai(images=False)
    ws.drain()
    out["observed"]["plan"] = plan_for(ws, did)
    samples = [
        ("validation", "Model B validation accuracy was 96%. The final test evaluation has not run yet."),
        ("partial", "Model B's final test run is complete. Accuracy is waiting for sign-off and will follow."),
        ("wrong_subject", "Model D scored 95% in the final accuracy test. Model A scored 91%."),
        ("unrelated", "Model kits and paint will be on sale in the shop. Test the glue first."),
    ]
    observed = {}
    for label, text in samples:
        ws.put("incoming.txt", text)
        match = usable_match(ws.latest_match(did), label)
        ok(match["state"] not in ("ready", "applied", "corrected") and not match["changes"], f"{label} evidence does not produce a ready change", json.dumps({k: match[k] for k in ("state", "reason")}))
        observed[label] = {k: match[k] for k in ("state", "evidence_type", "reason", "changes", "source_name")}
    out["observed"]["items"] = observed


def case_launch(provider, root, out):
    def ok(condition, label, detail=""):
        out["checks"].append({"name": label, "passed": bool(condition), "detail": str(detail)})
        if not condition:
            raise AssertionError(f"{label}: {detail}" if detail else label)

    ws = LiveWorkspace(root, provider)
    raw = Path("samples/evaluation.pptx").read_bytes()
    did = ws.upload("synthetic-evaluation.pptx", raw)
    items = targets(ws.state(did)["doc"]["structure"])
    pending = next(key for key, item in items.items() if item["text"] == "Pending")
    ws.post(
        f"/api/documents/{did}/reserve",
        {
            "instruction": "What is the confirmed launch date of Atlas?",
            "targets": [{"anchor": pending, "format": "Month and day only"}],
            "version": 1,
        },
    )
    ws.enable_ai(images=False)
    ws.drain()
    out["observed"]["plan"] = plan_for(ws, did)
    ws.put("launch.json", (EVIDENCE / "launch.json").read_bytes())
    match = usable_match(ws.latest_match(did), "Launch date")
    ok(match["state"] == "ready" and match["changes"].get(pending) == "May 8", "Paraphrased launch evidence gives May 8", json.dumps({"state": match["state"], "changes": match["changes"], "reason": match["reason"]}))
    out["observed"]["launch_changes"] = match["changes"]
    ws.pending_id = match["id"]
    ws.apply(did, did)
    ok(text_map(ws, did)[pending] == "May 8", "Approved date appears in the downloaded slide")
    ws.put("two-dates.txt", "The Atlas launch was announced for May 9 and for May 12. Neither announcement supersedes the other.")
    conflict = usable_match(ws.latest_match(did), "Conflicting dates")
    ok(conflict["state"] not in ("ready", "applied", "corrected") and not conflict["changes"], "Conflicting launch dates stay held with no edit", json.dumps({"state": conflict["state"], "reason": conflict["reason"]}))
    out["observed"]["conflict"] = {k: conflict[k] for k in ("state", "evidence_type", "reason", "changes")}


def case_pictures(provider, root, out):
    def ok(condition, label, detail=""):
        out["checks"].append({"name": label, "passed": bool(condition), "detail": str(detail)})
        if not condition:
            raise AssertionError(f"{label}: {detail}" if detail else label)

    ws = LiveWorkspace(root, provider)
    raw = Path("samples/atlas.pptx").read_bytes()
    did = ws.upload("synthetic-atlas.pptx", raw)
    items = targets(ws.state(did)["doc"]["structure"])
    picture = next(key for key, item in items.items() if item["kind"] == "Picture")
    ws.post(
        f"/api/documents/{did}/reserve",
        {
            "instruction": "Insert the approved Atlas monthly usage chart for April, May and June.",
            "targets": [{"anchor": picture}],
            "version": 1,
        },
    )
    ws.enable_ai(images=True)
    ws.drain()
    out["observed"]["plan"] = plan_for(ws, did)

    ws.put("chart.png", (EVIDENCE / "usage.png").read_bytes())
    source = ws.active_source("chart.png")
    match = usable_match(ws.latest_match(did), "Initial chart")
    ok(match["state"] == "ready" and match["changes"].get(picture) == {"picture": source["digest"]}, "Approved chart is ready and bound to the reviewed source digest", json.dumps({"state": match["state"], "changes": match["changes"], "reason": match["reason"]}))
    out["observed"]["initial"] = {k: match[k] for k in ("state", "evidence_type", "reason", "changes")}
    ws.pending_id = match["id"]
    ws.apply(did, did)
    first_copy = ws.download(did)
    first_preview = targets(ADAPTERS["pptx"].inspect(first_copy))[picture].get("picture")
    ok(ws.state(did)["doc"]["version"] == 2 and ws.state(did)["doc"]["overlay"].get(picture) == {"picture": source["digest"]}, "First picture approval updates the working copy")
    ok(first_preview and first_copy != raw, "Downloaded deck opens and contains the replacement picture")
    out["artifacts"] = {"first_picture_pptx": artifact("picture-first.pptx", first_copy)}

    ws.put("chart.png", (EVIDENCE / "usage-unconfirmed.png").read_bytes())
    unconfirmed = usable_match(ws.latest_match(did), "Unconfirmed chart")
    ok(unconfirmed["state"] not in ("ready", "applied", "corrected") and not unconfirmed["changes"], "Unclear replacement approval is held", json.dumps({"state": unconfirmed["state"], "reason": unconfirmed["reason"]}))
    out["observed"]["unconfirmed"] = {k: unconfirmed[k] for k in ("state", "evidence_type", "reason", "changes")}

    ws.put("chart.png", (EVIDENCE / "usage-corrected.png").read_bytes())
    corrected_source = ws.active_source("chart.png")
    corrected = usable_match(ws.latest_match(did), "Corrected chart")
    ok(corrected["state"] == "ready" and corrected["changes"].get(picture) == {"picture": corrected_source["digest"]}, "Explicitly approved correction is ready", json.dumps({"state": corrected["state"], "changes": corrected["changes"], "reason": corrected["reason"]}))
    ok(corrected["evidence_type"] == "corrected", "Correction is labelled as corrected", corrected["evidence_type"])
    out["observed"]["corrected"] = {k: corrected[k] for k in ("state", "evidence_type", "reason", "changes")}
    ws.pending_id = corrected["id"]
    ws.apply(did, did)
    second_copy = ws.download(did)
    second_preview = targets(ADAPTERS["pptx"].inspect(second_copy))[picture].get("picture")
    ok(second_copy != first_copy and second_preview != first_preview, "Correction replaces the first picture in the downloaded deck")
    out["artifacts"]["corrected_picture_pptx"] = artifact("picture-corrected.pptx", second_copy)

    ws.undo(did, did)
    ok(ws.state(did)["doc"]["version"] == 4 and ws.state(did)["doc"]["overlay"].get(picture) == {"picture": source["digest"]}, "Picture undo restores the earlier approved digest")
    ok(
        package_contents(ws.download(did)) == package_contents(first_copy),
        "Picture undo restores every package entry of the earlier working copy",
    )


CASES = {
    "linked": case_linked,
    "rejections": case_rejections,
    "launch": case_launch,
    "pictures": case_pictures,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--thinking-level", choices=THINKING_LEVELS, default="low")
    parser.add_argument("--pause", type=float, default=10.0, help="Seconds between successful provider calls.")
    parser.add_argument("cases", nargs="*", choices=list(CASES))
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8", errors="replace")
    data_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FuturePaste"
    key = read_key(data_dir)
    if not key:
        raise SystemExit(
            "No Gemini API key found. Run Configure Gemini.cmd or set GEMINI_API_KEY, then retry."
        )
    if REPORT.exists():
        REPORT.unlink()
    provider = Trial(key, REPORT, pause=args.pause, thinking_level=args.thinking_level, model=args.model)
    selected = args.cases or list(CASES)
    results = {
        "started": datetime.now(timezone.utc).isoformat(),
        "provider": provider.name,
        "model": provider.model,
        "thinking_level": provider.thinking_level,
        "pause_seconds": args.pause,
        "cases": [],
    }
    print(f"Live evaluation: {provider.name} / {provider.model} / thinking={provider.thinking_level}", flush=True)
    for name in selected:
        print(f"\n=== {name} ===", flush=True)
        provider.case = name
        before = len(provider.calls)
        out = {"name": name, "checks": [], "observed": {}}
        with TemporaryDirectory(prefix=f"futurepaste-live-{name}-") as temp:
            try:
                CASES[name](provider, Path(temp), out)
            except Exception as exc:
                out["status"] = "failed"
                out["error"] = str(exc)
                traceback.print_exc()
            else:
                out["status"] = "passed"
        out["calls"] = len(provider.calls) - before
        results["cases"].append(out)
        print(
            f"{name}: {out['status'].upper()} ({out['calls']} provider attempts, {len(out['checks'])} checks)",
            flush=True,
        )
        if out["status"] == "failed" and any(
            marker in out.get("error", "") for marker in ("HTTP 400", "HTTP 401", "HTTP 403", "HTTP 404")
        ):
            print("Provider configuration error; stopping before the remaining cases.", flush=True)
            break
    results["finished"] = datetime.now(timezone.utc).isoformat()
    calls = provider.calls
    ok_calls = [call for call in calls if call["outcome"] == "ok"]
    latencies = sorted(call["latency_ms"] for call in ok_calls)
    usage = {}
    for call in ok_calls:
        for key_name, value in (call.get("usage") or {}).items():
            if isinstance(value, int):
                usage[key_name] = usage.get(key_name, 0) + value
    results["summary"] = {
        "attempts": len(calls),
        "successful_attempts": len(ok_calls),
        "failed_attempts": len(calls) - len(ok_calls),
        "latency_ms_median": latencies[len(latencies) // 2] if latencies else None,
        "latency_ms_max": latencies[-1] if latencies else None,
        "usage_totals": usage,
        "passed_cases": [case["name"] for case in results["cases"] if case["status"] == "passed"],
        "failed_cases": [case["name"] for case in results["cases"] if case["status"] == "failed"],
    }
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8")
    print("\nSummary:", json.dumps(results["summary"], ensure_ascii=False), flush=True)
    print(f"Call ledger: {REPORT}\nResults: {RESULTS}", flush=True)
    raise SystemExit(1 if results["summary"]["failed_cases"] else 0)


if __name__ == "__main__":
    main()
