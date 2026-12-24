"""Review a replacement file locally, then commit the exact reviewed mapping atomically."""

import json
from pathlib import Path

from . import dependencies, engine
from .core import check, now
from .documents import ADAPTERS
from .sources import fingerprint


def preview_location(adapter, item, value, headings):
    preview = adapter.preview(item, value)
    if headings:
        preview["label"] = " · ".join((*headings, preview["label"]))
    return preview


def inspect(db, did, filename, raw, decision=None):
    doc = engine.document(db, did)
    check(
        raw and Path(filename).suffix.lower() == "." + doc["adapter"],
        "Choose a new version of the same file type.",
    )
    adapter = ADAPTERS[doc["adapter"]]
    structure = adapter.inspect(raw)
    incoming = adapter.targets(structure)
    current = adapter.targets(doc["structure"])
    old_values = engine.current_values(doc)
    new_values = {key: item["text"] for key, item in incoming.items()}
    requests = [
        dict(r)
        for r in db.execute(
            """SELECT r.id,r.doc,r.targets,r.instruction FROM reservations r JOIN reservation_docs x
           ON r.id=x.reservation WHERE r.active AND x.doc=? ORDER BY r.id""",
            (did,),
        )
    ]
    members = {did}
    required = {}
    changed_comparisons = set()
    for req in requests:
        req["targets"] = json.loads(req["targets"])
        for dest in req["targets"]:
            d, local = engine.destination(dest, req["doc"])
            members.add(d)
            if d == did:
                required[local] = req
                if "comparison" in dest:
                    peer_score = dependencies.comparison_score(new_values, dest["comparison"])
                    if not peer_score or peer_score != dest["comparison"][2]:
                        changed_comparisons.add(local)
    # A refreshed file can already contain a flattened approval. Remember the
    # original even then, so a later import of an older draft cannot erase it.
    origins = {row["anchor"]: row for row in db.execute("SELECT * FROM refresh_origins WHERE doc=?", (did,))}
    approved = {k: json.loads(r["approved"]) for k, r in origins.items()}
    approved.update(doc["overlay"])
    for key in approved:
        required.setdefault(key, None)
    rendered = current
    backup = None
    if any(isinstance(v, dict) for v in doc["overlay"].values()):
        _, backup = engine.working_copy(db, did)
        rendered = adapter.targets(adapter.inspect(backup))
    incoming_sig = {k: adapter.signature(v) for k, v in incoming.items()}
    original_sig = {
        k: origins[k]["original"] if k in origins else adapter.signature(v) for k, v in current.items()
    }
    active_sig = {k: adapter.signature(rendered[k], approved.get(k)) for k in current}
    versions = {d: engine.document(db, d, include_structure=False)["version"] for d in sorted(members)}
    digest = fingerprint(raw)
    review = fingerprint(
        json.dumps(["three-way-v1", did, versions, requests, filename, digest], sort_keys=True).encode()
    )
    if decision is None:
        suggestions = adapter.remap(
            current, incoming, active_sig, original_sig, incoming_sig, digest == doc["digest"]
        )
        rows = []
        for key, req in required.items():
            item = current[key]
            value = approved.get(key, item["text"])
            headings = dependencies.cell_labels(old_values, key)
            suggested = suggestions[key]
            if suggested and headings != dependencies.cell_labels(new_values, suggested):
                suggested = None
            rows.append(
                dict(
                    key=key,
                    instruction=req["instruction"] if req else "Previously approved edit",
                    stopped=req is None,
                    **preview_location(adapter, item, value, headings),
                    suggested=suggested,
                    comparisonChanged=key in changed_comparisons,
                    digest=value["picture"] if isinstance(value, dict) else None,
                    original=original_sig[key],
                    approved=active_sig[key] if key in approved else None,
                )
            )
        return dict(
            review=review,
            rows=rows,
            version=doc["version"],
            options=[
                dict(
                    key=k,
                    **preview_location(adapter, item, item["text"], dependencies.cell_labels(new_values, k)),
                    signature=incoming_sig[k],
                )
                for k, item in incoming.items()
            ],
        )
    check(
        isinstance(decision, dict) and decision.get("review") == review,
        "This file or its linked requests changed. Preview the file again.",
        409,
    )
    mapping = decision.get("mapping")
    check(isinstance(mapping, dict) and set(mapping) == set(required), "Map every active destination.")
    choices = decision.get("choices", {})
    check(isinstance(choices, dict), "Choose how to resolve each conflict.")
    conflicts = set()
    kept = {}
    overlay = {}
    taken = set()
    for old, new in mapping.items():
        if new is None and required[old] is None:
            continue
        check(
            isinstance(new, str) and new in incoming and new not in taken,
            "Choose distinct, editable destinations.",
        )
        check(
            (current[old]["kind"] == "Picture") == (incoming[new]["kind"] == "Picture"),
            "Match pictures to pictures and text to text.",
        )
        taken.add(new)
        if old not in approved:
            continue
        received = incoming_sig[new]
        if old in changed_comparisons and received != active_sig[old]:
            conflicts.add(old)
            check(
                choices.get(old) == "incoming",
                "The comparison table changed. Keep the incoming text and review the next correction.",
            )
            continue
        if received not in (active_sig[old], original_sig[old]):
            conflicts.add(old)
            check(
                choices.get(old) in ("incoming", "approved"),
                "Choose the incoming edit or the approved value for each conflict.",
            )
            if choices[old] == "incoming":
                continue
        if received != active_sig[old]:
            overlay[new] = approved[old]
        kept[new] = (original_sig[old], json.dumps(approved[old]))
    check(set(choices) == conflicts, "Resolve only the conflicting values.")

    if backup is None:
        _, backup = engine.working_copy(db, did)
    old_name = doc["name"]
    db.execute("DELETE FROM refresh_origins WHERE doc=?", (did,))
    db.executemany(
        "INSERT INTO refresh_origins VALUES(?,?,?,?)", [(did, k, *record) for k, record in kept.items()]
    )
    db.execute(
        "INSERT INTO backups(doc,version,name,content,created) VALUES(?,?,?,?,?)",
        (did, doc["version"], old_name, backup, now()),
    )
    db.execute(
        "UPDATE changesets SET sealed=1 WHERE batch IN (SELECT batch FROM changesets WHERE doc=?)", (did,)
    )
    # A sealed new-file approval cannot be undone before its parent. Close
    # the parent's entire batch as well, including its other linked copies.
    db.execute(
        """UPDATE changesets SET sealed=1 WHERE batch IN (
            SELECT h.batch FROM changesets h JOIN json_each(h.approvals) a
            JOIN extra_reviews e ON e.parent=a.value
            WHERE e.doc=? AND e.state='applied' AND h.undone IS NULL
        )""",
        (did,),
    )
    refreshed = {**new_values, **overlay}
    for req in requests:
        shared = False
        for t in req["targets"]:
            d, key = engine.destination(t, req["doc"])
            if d != did:
                continue
            if "context" in t:
                # Never transfer permission to send a new paragraph's contents.
                del t["context"]
                shared = True
            new = mapping[key]
            if "comparison" in t:
                t["comparison"][2] = dependencies.comparison_score(refreshed, t["comparison"])
            if "frame" in t and new not in overlay:
                # Future revisions must preserve the reviewed label, even if it was edited outside the app.
                fresh = dependencies.frame(incoming[new]["text"])
                if fresh:
                    t["frame"] = fresh[1]
                else:
                    t.pop("frame")
            if t.get("reason") and (
                choices.get(key) == "incoming"
                or new != key
                or dependencies.cell_labels(old_values, key) != dependencies.cell_labels(new_values, new)
            ):
                t["reason"] = "Location reviewed during file refresh"
            if "local" in t:
                t.update(local=new, anchor=f"{did}:{new}")
            else:
                t["anchor"] = new
        db.execute(
            """UPDATE reservations SET targets=?,generation=generation+1,plan=CASE WHEN ? THEN NULL ELSE plan END
                      WHERE id=?""",
            (json.dumps(req["targets"]), shared, req["id"]),
        )
        db.execute(
            """UPDATE matches SET archived=1,state=CASE WHEN state IN
                      ('ready','draft','partial','conflict','uncertain','error') THEN 'stale' ELSE state END
                      WHERE reservation=?""",
            (req["id"],),
        )
    db.execute(
        """UPDATE documents SET name=?,original=?,digest=?,structure=?,overlay=?,version=version+1
                  WHERE id=?""",
        (Path(filename).name, raw, digest, json.dumps(structure), json.dumps(overlay), did),
    )
    if overlay:
        engine.working_copy(db, did)
    return dict(id=did, version=doc["version"] + 1, carried=len(overlay))
