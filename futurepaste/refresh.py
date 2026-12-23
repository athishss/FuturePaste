"""Review a replacement file locally, then commit the exact reviewed mapping atomically."""

import json
from collections import defaultdict
from pathlib import Path

from . import engine
from .core import check, now
from .documents import ADAPTERS, targets
from .sources import fingerprint


def describe(item, text):
    prefix = f"Slide {item['slide']} · " if "slide" in item else ""
    summary = text if isinstance(text, str) else "Picture"
    return f"{prefix}{item['name']} · {summary or item['kind']}"


def signature(item, value):
    # A matching position alone can refer to a different paragraph or cell after edits.
    if item["kind"] == "Picture":
        return (
            ("Picture", fingerprint(item["picture"].encode()))
            if item.get("picture") and not isinstance(value, dict)
            else None
        )
    if not value.strip():
        return None
    return item["kind"], value.strip()


def identity(item):
    # Cell and line offsets can shift even when the parent shape is stable.
    if item.get("paragraphId"):
        return ("paragraph", item["paragraphId"])
    if item.get("shape") and "row" not in item and "line" not in item:
        return ("shape", item["anchor"])
    return None


def inspect(db, did, filename, raw, decision=None):
    doc = engine.document(db, did)
    check(
        raw and Path(filename).suffix.lower() == "." + doc["adapter"],
        "Choose a new version of the same file type.",
    )
    structure = ADAPTERS[doc["adapter"]].inspect(raw)
    incoming = targets(structure)
    current = targets(doc["structure"])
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
    for req in requests:
        req["targets"] = json.loads(req["targets"])
        for dest in req["targets"]:
            d, local = engine.destination(dest, req["doc"])
            members.add(d)
            if d == did:
                required[local] = req
    versions = {d: engine.document(db, d, include_structure=False)["version"] for d in sorted(members)}
    digest = fingerprint(raw)
    review = fingerprint(json.dumps([did, versions, requests, filename, digest], sort_keys=True).encode())
    if decision is None:
        by_value = defaultdict(list)
        old_counts = defaultdict(int)
        by_id = defaultdict(list)
        old_ids = defaultdict(int)
        for k, item in incoming.items():
            by_value[signature(item, item["text"])].append(k)
            by_id[identity(item)].append(k)
        for k, item in current.items():
            old_counts[signature(item, doc["overlay"].get(k, item["text"]))] += 1
            old_ids[identity(item)] += 1
        rows = []
        for key, req in required.items():
            item = current[key]
            value = doc["overlay"].get(key, item["text"])
            sig = signature(item, value)
            choices = by_value.get(sig, [])
            match = choices[0] if sig and len(choices) == old_counts[sig] == 1 else None
            stable = identity(item)
            if stable and by_id.get(stable):
                # If the ID survived but the content changed, do not chase the old text elsewhere.
                same = by_id[stable]
                match = (
                    same[0] if sig and len(same) == old_ids[stable] == 1 and same[0] in choices else None
                )
            rows.append(
                dict(
                    key=key,
                    instruction=req["instruction"],
                    label=describe(item, value),
                    suggested=match,
                    picture=item["kind"] == "Picture",
                    preview=item.get("picture") if not isinstance(value, dict) else None,
                    digest=value["picture"] if isinstance(value, dict) else None,
                )
            )
        return dict(
            review=review,
            rows=rows,
            version=doc["version"],
            options=[
                dict(
                    key=k,
                    label=describe(item, item["text"]),
                    picture=item["kind"] == "Picture",
                    preview=item.get("picture"),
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
    taken = set()
    for old, new in mapping.items():
        check(
            isinstance(new, str) and new in incoming and new not in taken,
            "Choose distinct, editable destinations.",
        )
        check(
            (current[old]["kind"] == "Picture") == (incoming[new]["kind"] == "Picture"),
            "Match pictures to pictures and text to text.",
        )
        taken.add(new)

    old_name, backup = engine.working_copy(db, did)
    db.execute(
        "INSERT INTO backups(doc,version,name,content,created) VALUES(?,?,?,?,?)",
        (did, doc["version"], old_name, backup, now()),
    )
    db.execute(
        "UPDATE changesets SET sealed=1 WHERE batch IN (SELECT batch FROM changesets WHERE doc=?)", (did,)
    )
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
        """UPDATE documents SET name=?,original=?,digest=?,structure=?,overlay='{}',version=version+1
                  WHERE id=?""",
        (Path(filename).name, raw, digest, json.dumps(structure), did),
    )
    return dict(id=did, version=doc["version"] + 1)
