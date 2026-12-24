"""Add new destinations to an opted-in request without repeating inference or rewriting prior approvals."""

import json
from collections import defaultdict

from . import dependencies
from .core import check, now
from .documents import ADAPTERS, targets
from .sources import fingerprint

SCHEMA = """
CREATE TABLE IF NOT EXISTS extra_reviews(
 id INTEGER PRIMARY KEY, doc INTEGER, parent INTEGER, reservation INTEGER, state TEXT, created INTEGER,
 UNIQUE(doc,parent));
CREATE TABLE IF NOT EXISTS link_notes(
 doc INTEGER, anchor TEXT, message TEXT, PRIMARY KEY(doc,anchor));
"""


def revision(request):
    return fingerprint(request["targets"].encode())


def check_preview(body, mid, request):
    revisions = body.get("revisions")
    if revisions is not None or any(t.get("added") for t in json.loads(request["targets"])):
        check(
            isinstance(revisions, dict) and revisions.get(str(mid)) == revision(request),
            "More places were linked. Check the updated preview.",
            409,
        )


def related_match(db, rid):
    # Order by actual approval, not source creation time. Never look back past a newer decision.
    return db.execute(
        """SELECT m.*,s.digest,s.name,s.folder,s.method,s.seen,s.text,s.active AS live,
        f.enabled,f.path FROM changesets h JOIN json_each(h.approvals) a
        JOIN matches m ON m.id=a.value JOIN sources s ON s.id=m.source JOIN folders f ON f.id=s.folder
        WHERE m.reservation=? ORDER BY h.id DESC LIMIT 1""",
        (rid,),
    ).fetchone()


def expand(selected, changes, quotes, instruction):
    first = selected[0]
    fact = changes.get(first["anchor"])
    if fact is None:
        return None
    if first.get("kind") != "picture":
        fact = dependencies.raw_value(first, fact)
        if not fact:
            return None
    for t in selected[1:]:
        if not t.get("added"):
            continue
        if t.get("kind") == "picture":
            value = fact
        else:
            value, _ = dependencies.compose(t, fact, quotes, instruction)
        if value is None:
            if "comparison" in t:
                continue
            return None
        changes[t["anchor"]] = value
    return changes


def update_pending(db, rid, selected, request):
    from .engine import evidence_labels

    for m in db.execute(
        """SELECT m.*,s.text FROM matches m JOIN sources s ON m.source=s.id
        WHERE reservation=? AND state IN ('ready','conflict')""",
        (rid,),
    ).fetchall():
        quotes = json.loads(m["quotes"])
        keys = {t["anchor"] for t in selected}
        current = {k: v for k, v in json.loads(m["changes"]).items() if k in keys}
        changes = expand(selected, current, quotes, request)
        if changes and evidence_labels(selected, changes, quotes, request, m["text"]) is not None:
            db.execute("UPDATE matches SET changes=? WHERE id=?", (json.dumps(changes), m["id"]))
        else:
            db.execute(
                """UPDATE matches SET state='uncertain',changes='{}',
                reason='Check the wording for the new places.' WHERE id=?""",
                (m["id"],),
            )


def on_import(db, did, watcher):
    from .engine import destination, document, occupied_targets

    incoming = document(db, did)
    places = targets(incoming["structure"])
    proposals = defaultdict(list)
    requests = {}
    occupied = occupied_targets(db)
    for r in db.execute(
        """SELECT * FROM reservations WHERE active AND json_extract(targets,'$[0].discover')=1 ORDER BY id"""
    ):
        selected = json.loads(r["targets"])
        seed = selected[0]
        d, key = destination(seed, r["doc"])
        origin = document(db, d)
        links = dependencies.discover({d: origin, did: incoming}, d, key, r["instruction"], occupied)
        requests[r["id"]] = (r, selected)
        for (doc, k), meta in links.items():
            if doc == did:
                proposals[k].append((r["id"], meta))
    additions = defaultdict(list)
    for key, claims in proposals.items():
        if len(claims) != 1:
            label = ADAPTERS[incoming["adapter"]].label(places[key])
            db.execute(
                "INSERT INTO link_notes VALUES(?,?,?)",
                (did, key, f"{label} matches {len(claims)} requests. Left unlinked."),
            )
            continue
        rid, meta = claims[0]
        seed = requests[rid][1][0]
        slot = dict(
            doc=did, local=key, anchor=f"{did}:{key}", format=seed["format"], reuse=True, added=True, **meta
        )
        if seed.get("kind") == "picture":
            slot["kind"] = "picture"
        additions[rid].append(slot)
    for rid, extra in additions.items():
        r, previous = requests[rid]
        selected = previous + extra
        db.execute("INSERT INTO reservation_docs VALUES(?,?)", (rid, did))
        db.execute(
            "UPDATE reservations SET targets=?,generation=generation+1 WHERE id=?",
            (json.dumps(selected), rid),
        )
        update_pending(db, rid, selected, r["instruction"])
        parent = related_match(db, rid)
        if parent is None:
            continue
        if db.execute(
            "SELECT 1 FROM matches WHERE reservation=? AND state IN ('ready','conflict')", (rid,)
        ).fetchone():
            continue
        if not replay(db, rid, did, parent["id"], watcher):
            db.execute(
                "INSERT INTO link_notes VALUES(?,?,?)",
                (
                    did,
                    extra[0]["local"],
                    "Linked for future corrections. No verified change is available for this file.",
                ),
            )
            continue
        db.execute(
            "INSERT INTO extra_reviews(doc,parent,reservation,state,created) VALUES(?,?,?,'ready',?)",
            (did, parent["id"], rid, now()),
        )


def replay(db, rid, did, parent_id, watcher):
    """Rebuild a local proposal only from a current, still-approved primary answer."""
    from .engine import comparison_current, current_values, destination, document, evidence_labels

    parent = related_match(db, rid)
    if (
        not parent
        or parent["id"] != parent_id
        or parent["state"] != "applied"
        or parent["archived"]
        or parent["evidence_type"] == "typed"
    ):
        return None
    if not parent["live"] or not parent["enabled"] or not watcher.current(parent):
        return None
    if db.execute(
        """SELECT 1 FROM matches m JOIN sources s ON s.id=m.source WHERE m.reservation=? AND s.active
        AND (m.state IN ('ready','conflict') OR (m.id>? AND m.state IN ('undone','declined','uncertain','partial','draft','error')))""",
        (rid, parent_id),
    ).fetchone():
        return None
    req = db.execute("SELECT * FROM reservations WHERE id=? AND active", (rid,)).fetchone()
    if not req:
        return None
    selected = json.loads(req["targets"])
    extra = [t for t in selected if t.get("added") and t["doc"] == did]
    if not extra:
        return None
    old = json.loads(parent["changes"])
    base = [t for t in selected if t["anchor"] in old]
    if not base or selected[0] not in base:
        return None
    documents = {}
    for t in base:
        d, k = destination(t, req["doc"])
        if d not in documents:
            documents[d] = current_values(document(db, d))
        if documents[d].get(k) != old[t["anchor"]]:
            return None
    quotes = json.loads(parent["quotes"])
    changes = expand(base + extra, old, quotes, req["instruction"])
    if not changes:
        return None
    labels = evidence_labels(base + extra, changes, quotes, req["instruction"], parent["text"])
    if labels is None or not comparison_current(db, req["doc"], base + extra, changes):
        return None
    existing = current_values(document(db, did))
    if any(
        t["anchor"] not in changes and not dependencies.COMPARISON.fullmatch(existing[t["local"]].strip())
        for t in extra
    ):
        return None
    held = any(t["anchor"] not in changes for t in extra)
    changes = {
        t["anchor"]: changes[t["anchor"]]
        for t in extra
        if t["anchor"] in changes and existing[t["local"]] != changes[t["anchor"]]
    }
    if not changes:
        return None
    return dict(
        changes=changes,
        labels={k: v for k, v in labels.items() if k in changes},
        quotes=quotes,
        reservation=rid,
        source=parent["source"],
        name=parent["name"],
        method=parent["method"],
        seen=parent["seen"],
        digest=parent["digest"],
        folder=parent["folder"],
        live=True,
        enabled=True,
        watching=True,
        state="ready",
        evidence_type="reused",
        revision=revision(req),
        reason="Previously approved evidence. Only new places in this file will change."
        + (" Comparison held. The source did not confirm both percentages." if held else ""),
    )


def pending(db, watcher):
    results = []
    for row in db.execute("SELECT * FROM extra_reviews WHERE state='ready'"):
        item = replay(db, row["reservation"], row["doc"], row["parent"], watcher)
        if item:
            results.append(dict(item, id=-row["id"], doc=row["doc"], created=row["created"]))
    return results


def decide(db, did, body, watcher, mid):
    from .engine import check_version, document, working_copy

    row = db.execute(
        "SELECT * FROM extra_reviews WHERE id=? AND doc=? AND state='ready'", (-mid, did)
    ).fetchone()
    check(row, "This review has changed.", 409)
    if body["action"] == "decline":
        db.execute("UPDATE extra_reviews SET state='declined' WHERE id=?", (-mid,))
        return
    item = replay(db, row["reservation"], did, row["parent"], watcher)
    check(
        item
        and isinstance(body.get("revisions"), dict)
        and body["revisions"].get(str(mid)) == item["revision"],
        "The approved value, source or linked places changed. Review the latest version.",
        409,
    )
    req = db.execute("SELECT * FROM reservations WHERE id=?", (row["reservation"],)).fetchone()
    for member in db.execute("SELECT doc FROM reservation_docs WHERE reservation=?", (row["reservation"],)):
        check_version(body, document(db, member["doc"], include_structure=False), did)
    doc = document(db, did)
    before = json.dumps(doc["overlay"])
    for t in json.loads(req["targets"]):
        if t["anchor"] not in item["changes"]:
            continue
        value = item["changes"][t["anchor"]]
        check(
            t.get("added")
            and t["doc"] == did
            and (
                value == {"picture": item["digest"]}
                if t.get("kind") == "picture"
                else isinstance(value, str) and value.isprintable()
            ),
            "Invalid destination for previously approved evidence.",
            409,
        )
        doc["overlay"][t["local"]] = value
    after = json.dumps(doc["overlay"])
    db.execute("UPDATE documents SET version=version+1, overlay=? WHERE id=?", (after, did))
    working_copy(db, did)
    check(
        watcher.current(related_match(db, row["reservation"])),
        "Source changed while preparing this copy.",
        409,
    )
    batch = db.execute(
        "INSERT INTO changesets(doc,version,before,after,approvals,created) VALUES(?,?,?,?,?,?)",
        (did, doc["version"] + 1, before, after, json.dumps([mid]), now()),
    ).lastrowid
    db.execute("UPDATE changesets SET batch=? WHERE id=?", (batch, batch))
    db.execute("UPDATE extra_reviews SET state='applied' WHERE id=?", (-mid,))


def exclude(db, rid, body):
    from .engine import destination

    req = db.execute("SELECT * FROM reservations WHERE id=? AND active", (rid,)).fetchone()
    check(req and body.get("revision") == revision(req), "Check the latest links first.", 409)
    selected = json.loads(req["targets"])
    remove = next((t for t in selected if t.get("added") and t["anchor"] == body.get("anchor")), None)
    check(remove, "Choose an automatically added place.")
    selected.remove(remove)
    did = remove["doc"]
    if not any(destination(t, req["doc"])[0] == did for t in selected):
        db.execute("DELETE FROM reservation_docs WHERE reservation=? AND doc=?", (rid, did))
        db.execute(
            "UPDATE extra_reviews SET state='declined' WHERE doc=? AND reservation=? AND state='ready'",
            (did, rid),
        )
    db.execute(
        "UPDATE reservations SET targets=?,generation=generation+1 WHERE id=?", (json.dumps(selected), rid)
    )
    update_pending(db, rid, selected, req["instruction"])
