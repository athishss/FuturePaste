"""Document-independent reservations, source revisions and reversible approval batches."""

import json
from pathlib import Path

from . import dependencies, late
from .core import Problem, check, database, now
from .documents import ADAPTERS, targets
from .evidence import check_value, date_conflict, genuine_quotes, picture_approval
from .intelligence import COMMAND, SENSITIVE, output_slots
from .sources import authorize, fingerprint, recover_duplicates

SCHEMA = """
CREATE TABLE IF NOT EXISTS privacy (
    id INTEGER PRIMARY KEY, cloud INTEGER DEFAULT 0, budget INTEGER DEFAULT 4000, epoch INTEGER DEFAULT 0,
    provider TEXT, model TEXT);
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY, path TEXT UNIQUE, enabled INTEGER DEFAULT 1, cloud INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS pictures (
    digest TEXT PRIMARY KEY, content BLOB NOT NULL, preview TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, name TEXT, adapter TEXT, original BLOB, digest TEXT, structure TEXT,
    overlay TEXT DEFAULT '{}', version INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY, doc INTEGER, instruction TEXT, targets TEXT, plan TEXT,
    error TEXT DEFAULT '', active INTEGER DEFAULT 1, created INTEGER);
CREATE TABLE IF NOT EXISTS reservation_docs (
    reservation INTEGER NOT NULL, doc INTEGER NOT NULL, PRIMARY KEY(reservation,doc));
CREATE INDEX IF NOT EXISTS reservations_for_doc ON reservation_docs(doc,reservation);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, folder INTEGER, name TEXT, digest TEXT, text TEXT, error TEXT, seen INTEGER, active INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS live_source ON sources(folder,name) WHERE active=1;
CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY, reservation INTEGER, source INTEGER, state TEXT, reason TEXT, quotes TEXT,
    changes TEXT, evidence_type TEXT, created INTEGER, UNIQUE(reservation,source));
CREATE TABLE IF NOT EXISTS changesets (
    id INTEGER PRIMARY KEY, doc INTEGER, version INTEGER, before TEXT, after TEXT,
    approvals TEXT, created INTEGER, undone INTEGER);
CREATE TABLE IF NOT EXISTS backups (
    id INTEGER PRIMARY KEY, doc INTEGER, version INTEGER, name TEXT, content BLOB, created INTEGER,
    UNIQUE(doc,version));
CREATE TABLE IF NOT EXISTS refresh_origins (
    doc INTEGER, anchor TEXT, original TEXT, approved TEXT, PRIMARY KEY(doc,anchor));
CREATE TABLE IF NOT EXISTS manual_edits (
    proposal INTEGER PRIMARY KEY, previous_state TEXT, previous_changes TEXT, previous_reason TEXT,
    previous_type TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS ai_log (
    id INTEGER PRIMARY KEY, provider TEXT, model TEXT, reservation INTEGER, source INTEGER, sent INTEGER,
    operation TEXT, payload TEXT, outcome TEXT);
"""


def initialise(path, provider):
    path = Path(path)
    inbox = path.parent / "Inbox"
    inbox.mkdir(exist_ok=True)
    with database(path, True) as db:
        for sql in (SCHEMA + late.SCHEMA).split(";"):
            if sql.strip():
                db.execute(sql)
        db.execute("INSERT OR IGNORE INTO reservation_docs(reservation,doc) SELECT id,doc FROM reservations")
        if not any(c["name"] == "batch" for c in db.execute("PRAGMA table_info(changesets)")):
            db.execute("ALTER TABLE changesets ADD COLUMN batch INTEGER")
            db.execute("UPDATE changesets SET batch=id")
        db.execute("CREATE INDEX IF NOT EXISTS linked_history ON changesets(batch)")
        if not any(c["name"] == "archived" for c in db.execute("PRAGMA table_info(matches)")):
            db.execute("ALTER TABLE matches ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
        if not any(c["name"] == "generation" for c in db.execute("PRAGMA table_info(reservations)")):
            db.execute("ALTER TABLE reservations ADD COLUMN generation INTEGER NOT NULL DEFAULT 0")
        if not any(c["name"] == "method" for c in db.execute("PRAGMA table_info(sources)")):
            db.execute("ALTER TABLE sources ADD COLUMN method TEXT NOT NULL DEFAULT ''")
        previous_images = not any(
            c["name"] == "image_cloud" for c in db.execute("PRAGMA table_info(folders)")
        )
        if previous_images:
            db.execute("ALTER TABLE folders ADD COLUMN image_cloud INTEGER NOT NULL DEFAULT 0")
        previous_index = not any(c["name"] == "sealed" for c in db.execute("PRAGMA table_info(changesets)"))
        if previous_index:
            db.execute("ALTER TABLE changesets ADD COLUMN sealed INTEGER NOT NULL DEFAULT 0")
        revision = db.execute("PRAGMA user_version").fetchone()[0]
        if previous_index or previous_images or revision < 1:
            # Re-index existing files once. Preserve every previously addressable destination.
            for row in db.execute("SELECT id,adapter,structure,original FROM documents"):
                old = targets(json.loads(row["structure"]))
                try:
                    index = ADAPTERS[row["adapter"]].inspect(row["original"])
                except Problem:
                    continue
                updated = targets(index)
                if all(
                    k in updated and item["text"] == updated[k]["text"] and item["kind"] == updated[k]["kind"]
                    for k, item in old.items()
                ):
                    db.execute("UPDATE documents SET structure=? WHERE id=?", (json.dumps(index), row["id"]))
            db.execute("PRAGMA user_version=1")
        db.execute(
            "INSERT OR IGNORE INTO privacy(id,provider,model) VALUES(1,?,?)",
            (provider.name, provider.model),
        )
        settings = policy(db)
        if settings["provider"] != provider.name or settings["model"] != provider.model:
            db.execute(
                "UPDATE privacy SET provider=?,model=?,cloud=0,epoch=epoch+1",
                (provider.name, provider.model),
            )
            db.execute("UPDATE folders SET cloud=0,image_cloud=0")
        if not db.execute("SELECT 1 FROM folders").fetchone():
            authorize(db, str(inbox.resolve()))
        db.execute("UPDATE ai_log SET outcome='interrupted' WHERE outcome='sending'")
        recover_duplicates(db)


def policy(db):
    return dict(db.execute("SELECT * FROM privacy WHERE id=1").fetchone())


def configure(db, body, provider):
    action = body.get("action")
    if action == "privacy":
        limit = body.get("budget")
        check(
            type(limit) is int and 500 <= limit <= 12000,
            "Choose a limit between 500 and 12,000 characters.",
        )
        on = body.get("cloud") is True
        check(not on or provider.configured, "Configure a provider key on this computer first.")
        db.execute("UPDATE privacy SET cloud=?,budget=?,epoch=epoch+1", (on, limit))
        if not on:
            db.execute("UPDATE folders SET cloud=0,image_cloud=0")
    elif action == "add":
        authorize(db, body.get("path"))
    else:
        fid = body.get("folder")
        folder = db.execute("SELECT * FROM folders WHERE id=?", (fid,)).fetchone()
        check(folder, "Unknown folder.")
        if action == "watch":
            db.execute(
                "UPDATE folders SET enabled=?,cloud=0,image_cloud=0 WHERE id=?",
                (body.get("enabled") is True, fid),
            )
        else:
            check(action == "consent", "Unknown setting.")
            on = body.get("cloud") is True
            check(
                not on or (folder["enabled"] and policy(db)["cloud"] and provider.configured),
                "Enable cloud AI and folder monitoring first.",
            )
            db.execute(
                "UPDATE folders SET cloud=?,image_cloud=? WHERE id=?",
                (on, on and body.get("images") is True, fid),
            )
        db.execute("UPDATE privacy SET epoch=epoch+1")


def add_document(db, name, raw, adapter=None, *, watcher=None):
    adapter = adapter or Path(name).suffix.lower().lstrip(".")
    check(
        adapter in ADAPTERS and name.lower().endswith("." + adapter) and raw,
        "Choose a PowerPoint .pptx or Word .docx file.",
    )
    index = ADAPTERS[adapter].inspect(raw)
    did = db.execute(
        "INSERT INTO documents(name,adapter,original,digest,structure) VALUES(?,?,?,?,?)",
        (Path(name).name, adapter, raw, fingerprint(raw), json.dumps(index)),
    ).lastrowid
    if watcher is not None:
        late.on_import(db, did, watcher)
    return did


def document(db, did, *, include_structure=True):
    column = "structure" if include_structure else "NULL AS structure"
    row = db.execute(
        f"SELECT id,adapter,name,digest,{column},overlay,version FROM documents WHERE id=?", (did,)
    ).fetchone()
    check(row, "Unknown document.", 404)
    return {
        **row,
        "structure": json.loads(row["structure"]) if include_structure else None,
        "overlay": json.loads(row["overlay"]),
    }


def working_copy(db, did):
    doc = document(db, did)
    raw = db.execute("SELECT original FROM documents WHERE id=?", (did,)).fetchone()[0]
    edits = doc["overlay"].copy()
    for key, value in edits.items():
        if isinstance(value, dict):
            asset = db.execute("SELECT content FROM pictures WHERE digest=?", (value["picture"],)).fetchone()
            check(asset, "The saved image is unavailable.", 409)
            edits[key] = asset["content"]
    return doc["name"], ADAPTERS[doc["adapter"]].render(raw, doc["structure"], edits)


def current_values(doc):
    return {k: doc["overlay"].get(k, v["text"]) for k, v in targets(doc["structure"]).items()}


def destination(target, primary):
    """Read either a new document-qualified slot or a legacy local anchor."""
    return target.get("doc", primary), target.get("local", target["anchor"])


def reservation_values(db, request):
    documents = {}
    values = {}
    for target in json.loads(request["targets"]):
        did, key = destination(target, request["doc"])
        if did not in documents:
            documents[did] = current_values(document(db, did))
        values[target["anchor"]] = documents[did][key]
    return values


def check_version(body, doc, active):
    versions = body.get("versions", {})
    check(isinstance(versions, dict), "Expected a document version map.")
    v = versions.get(str(doc["id"]), body.get("version") if doc["id"] == active else None)
    check(
        type(v) is int and v == doc["version"] and (doc["id"] != active or body.get("version") == v),
        f"{doc['name']} changed. Review the latest versions together.",
        409,
    )


def occupied_targets(db):
    return {
        destination(t, row["doc"])
        for row in db.execute("SELECT doc,targets FROM reservations WHERE active")
        for t in json.loads(row["targets"])
    }


def find_related(db, docs, did, seed, instruction, occupied):
    check(
        isinstance(seed, str) and seed in targets(docs[did]["structure"]),
        "Unknown or read-only destination.",
    )
    check(
        isinstance(instruction, str) and 0 < len(instruction.strip()) <= 1200,
        "Describe the future information.",
    )
    for row in db.execute("SELECT id FROM documents WHERE id!=? ORDER BY id", (did,)):
        docs[row["id"]] = document(db, row["id"])
    return dependencies.discover(docs, did, seed, instruction, occupied)


def discover_preview(db, did, body):
    docs = {did: document(db, did)}
    check_version(body, docs[did], did)
    related = find_related(db, docs, did, body.get("anchor"), body.get("instruction"), occupied_targets(db))
    items = {}
    links = []
    for (d, k), meta in related.items():
        if "reason" not in meta:
            continue
        if d not in items:
            items[d] = targets(docs[d]["structure"])
        item = items[d][k]
        links.append(
            dict(
                id=f"{d}:{k}",
                doc=d,
                name=docs[d]["name"],
                location=item["name"],
                slide=item.get("slide"),
                reason=meta["reason"],
            )
        )
    return dict(links=links)


def reserve(db, did, body):
    instruction = body.get("instruction")
    check(
        isinstance(instruction, str) and instruction.strip() and len(instruction) <= 1200,
        "Describe the future information in up to 1,200 characters.",
    )
    requested = body.get("targets")
    check(
        isinstance(requested, list)
        and requested
        and all(isinstance(t, dict) and type(t.get("doc", did)) is int for t in requested),
        "Choose at least one valid destination.",
    )
    members = {t.get("doc", did) for t in requested}
    check(did in members, "Save from a document with a selected destination.")
    docs = {d: document(db, d) for d in members}
    for doc in docs.values():
        check_version(body, doc, did)
    templates = {}
    continue_discovery = False
    if body.get("replaces") is not None:
        rid = body["replaces"]
        check(
            type(rid) is int
            and db.execute(
                """SELECT 1 FROM reservation_docs x JOIN reservations r ON r.id=x.reservation
                WHERE r.id=? AND x.doc=? AND r.active""",
                (rid, body.get("editingFrom", did)),
            ).fetchone(),
            "This reservation changed. Reload first.",
            409,
        )
        old = db.execute("SELECT doc,targets FROM reservations WHERE id=?", (rid,)).fetchone()
        previous = json.loads(old["targets"])
        same_seed = destination(previous[0], old["doc"]) == (
            requested[0].get("doc", did),
            requested[0].get("anchor"),
        )
        continue_discovery = (
            same_seed and previous[0].get("discover") and body.get("continueDiscovery", True) is True
        )
        for t in previous:
            if "frame" in t or t.get("reason"):
                templates[destination(t, old["doc"])] = {
                    k: t[k]
                    for k in ("frame", "comparison", "reason", "added")
                    if k in t and (k not in ("comparison", "added") or same_seed)
                }
        cancel(db, rid)
    occupied = occupied_targets(db)
    if body.get("discover") is True and len(requested) == 1:
        first = requested[0]
        seed = first.get("anchor")
        templates = find_related(db, docs, did, seed, instruction, occupied)
        excluded = body.get("exclude", [])
        check(isinstance(excluded, list) and all(isinstance(k, str) for k in excluded), "Invalid exclusions.")
        for d, k in list(templates):
            if (d, k) != (did, seed) and f"{d}:{k}" in excluded:
                del templates[d, k]
        requested = requested + [
            dict(doc=d, anchor=k, format=first.get("format", ""))
            for d, k in templates
            if (d, k) != (did, seed)
        ]
        members = {t.get("doc", did) for t in requested}
        for d in members - {did}:
            check_version(body, docs[d], did)
    elements = {}
    for d in members:
        elements[d] = targets(docs[d]["structure"])
    saved = []
    for item in requested:
        d = item.get("doc", did)
        key = item.get("anchor")
        fmt = item.get("format", "")
        check(isinstance(key, str) and key in elements[d], "Unknown or read-only destination.")
        check((d, key) not in occupied, "A selected destination already has a reservation.", 409)
        check(isinstance(fmt, str) and len(fmt) <= 240, "Keep format instructions under 240 characters.")
        slot = {"anchor": key, "format": fmt.strip()}
        slot.update(templates.get((d, key), {}))
        if "comparison" in slot and not saved:
            slot.pop("comparison")
        if slot.get("reason") and body.get("discover") is True:
            slot["reuse"] = True
        if len(members) > 1:
            slot.update(doc=d, local=key, anchor=f"{d}:{key}")
        if elements[d][key]["kind"] == "Picture":
            slot.update(kind="picture", format="Use the matching picture")
        elif item.get("share") is True:
            slot["context"] = docs[d]["overlay"].get(key, elements[d][key]["text"])[:300]
        saved.append(slot)
        occupied.add((d, key))
    if continue_discovery or (body.get("discover") is True and len(body["targets"]) == 1):
        saved[0]["discover"] = True
    check(
        len(set(output_slots(saved))) <= 12,
        "Use up to 12 distinct output formats and contexts. Repeated outputs can share a format.",
    )
    rid = db.execute(
        "INSERT INTO reservations(doc,instruction,targets,created) VALUES(?,?,?,?)",
        (did, instruction.strip(), json.dumps(saved), now()),
    ).lastrowid
    db.executemany("INSERT INTO reservation_docs(reservation,doc) VALUES(?,?)", [(rid, d) for d in members])
    return rid


def cancel(db, rid):
    check(
        db.execute("UPDATE reservations SET active=0 WHERE id=? AND active", (rid,)).rowcount,
        "Unknown reservation.",
    )
    db.execute(
        """UPDATE matches SET state='stale' WHERE reservation=? AND state NOT IN
                ('applied','undone','declined','ignored')""",
        (rid,),
    )


def evidence_labels(selected, changes, quotes, request, source):
    """Reconstruct local edits and verify the source before display and approval."""
    if not quotes or not genuine_quotes(quotes, source) or date_conflict(quotes, source):
        return None
    if any(t.get("kind") == "picture" for t in selected) and not picture_approval(request, quotes, source):
        return None
    labels = {}
    checked = {}
    main = None
    for t in selected:
        key = t["anchor"]
        if t.get("kind") == "picture":
            if key not in changes:
                return None
            continue
        text = changes.get(key)
        if t.get("reuse") or "comparison" in t:
            value = main
        elif isinstance(text, str):
            value = dependencies.raw_value(t, text)
        else:
            return None
        if not value:
            return None
        if main is None:
            main = value
        output, peer = dependencies.compose(t, value, quotes, request)
        if output is None and "comparison" in t and key not in changes:
            continue
        if text != output or output is None:
            return None
        lookup = (value, t["format"])
        if lookup not in checked:
            checked[lookup] = check_value(value, quotes, request, t["format"])
        if not checked[lookup]:
            return None
        proof = checked[lookup]
        if peer or "frame" in t:
            proof = dict(
                label="Assembled locally",
                quotes=sorted(set(proof["quotes"] + (peer["quotes"] if peer else []))),
            )
        labels[key] = proof
    return labels


def comparison_current(db, primary, selected, changes, *, working=None):
    """Check the table again if another request edited the peer after discovery."""
    for target in selected:
        if "comparison" not in target or target["anchor"] not in changes:
            continue
        did, _ = destination(target, primary)
        doc = working[did] if working is not None else document(db, did)
        expected = target["comparison"]
        if not expected[2] or dependencies.comparison_score(current_values(doc), expected) != expected[2]:
            return False
    return True


def manual_groups(selected):
    """One entry for identical outputs. Local comparison sentences can be typed separately."""
    groups = {}
    for t, slot in zip(selected, output_slots(selected)):
        if t.get("kind") == "picture":
            return []
        group = slot, tuple(t.get("comparison", []))
        groups.setdefault(group, []).append(t["anchor"])
    return list(groups.values())


def proposals(db, did):
    rows = db.execute(
        """SELECT m.*,s.digest,s.name,s.folder,s.method,s.seen,s.active AS live,r.active AS watching,r.instruction,r.targets,r.doc AS primary_doc,
                       CASE WHEN m.state IN ('ready','conflict','uncertain','draft','partial') THEN s.text END AS original_text,
                       f.enabled FROM matches m JOIN reservations r ON r.id=m.reservation
                       JOIN sources s ON s.id=m.source JOIN folders f ON s.folder=f.id
                       JOIN reservation_docs x ON x.reservation=r.id WHERE x.doc=? AND m.state!='ignored' ORDER BY m.id DESC""",
        (did,),
    )
    results = []
    for row in rows:
        r = dict(row)
        primary = r.pop("primary_doc")
        source = r.pop("original_text")
        request = r.pop("instruction")
        selected = json.loads(r.pop("targets"))
        r["revision"] = fingerprint(row["targets"].encode())
        r["changes"] = json.loads(r["changes"])
        r["quotes"] = json.loads(r["quotes"])
        r["labels"] = {}
        if source is not None and not genuine_quotes(r["quotes"], source):
            r.update(
                state="uncertain",
                changes={},
                quotes=[],
                reason="The saved quote no longer matches the source.",
            )
        if r["state"] in ("ready", "conflict") and r["changes"]:
            support = evidence_labels(selected, r["changes"], r["quotes"], request, source)
            if support is None:
                # Older builds could accept proposals that no longer pass the current checks.
                r.update(state="uncertain", changes={}, reason="This value needs clearer evidence.")
            elif not comparison_current(db, primary, selected, r["changes"]):
                r.update(
                    state="uncertain",
                    changes={},
                    reason="The comparison table changed. Check both values before applying.",
                )
            else:
                r["labels"] = support
        if r["quotes"] and r["state"] in ("ready", "uncertain", "draft", "partial", "conflict"):
            r["editableGroups"] = manual_groups(selected)
        results.append(r)
    return results


def typed_review(db, did, body, adapter):
    """One source, two separate actions. Preview never mutates the original proposal."""
    mid = body.get("id")
    check(type(mid) is int and not body.get("ids"), "Review a single proposal.")
    row = db.execute(
        """SELECT m.*,r.targets,r.doc,r.active AS watching,s.name,s.digest,s.active,s.text,f.enabled,f.path
        FROM matches m JOIN reservations r ON m.reservation=r.id JOIN reservation_docs x ON x.reservation=r.id
        JOIN sources s ON s.id=m.source JOIN folders f ON s.folder=f.id WHERE m.id=? AND x.doc=?""",
        (mid, did),
    ).fetchone()
    check(
        row
        and row["watching"]
        and row["active"]
        and row["enabled"]
        and row["state"] in ("ready", "uncertain", "draft", "partial", "conflict")
        and json.loads(row["quotes"])
        and genuine_quotes(json.loads(row["quotes"]), row["text"])
        and adapter.current(row),
        "Check the latest source and proposal before typing.",
        409,
    )
    selected = json.loads(row["targets"])
    groups = manual_groups(selected)
    values = body.get("values")
    check(
        groups and isinstance(values, list) and len(values) == len(groups),
        "Enter a value for each text output.",
    )
    entries = {}
    for keys, value in zip(groups, values):
        check(
            isinstance(value, str)
            and value.strip()
            and value.isprintable()
            and len(value) <= 400
            and not COMMAND.search(value)
            and not SENSITIVE.search(value),
            "Use 1–400 printable characters without commands, paths or credentials.",
        )
        entries.update({k: value.strip() for k in keys})
    changes = {}
    versions = {}
    for t in selected:
        d, _ = destination(t, row["doc"])
        if d not in versions:
            doc = document(db, d, include_structure=False)
            check_version(body, doc, did)
            versions[d] = doc["version"]
        prefix, suffix = t.get("frame", ["", ""])
        changes[t["anchor"]] = prefix + entries[t["anchor"]] + suffix
    stamp = fingerprint(
        json.dumps(
            [mid, row["state"], row["digest"], row["quotes"], changes, versions], sort_keys=True
        ).encode()
    )
    if body["action"] == "preview-typed":
        return dict(changes=changes, review=stamp)
    check(
        body.get("review") == stamp and body.get("readQuote") is True,
        "Read the quote and preview these exact changes first.",
        409,
    )
    db.execute(
        "INSERT INTO manual_edits VALUES(?,?,?,?,?,?)",
        (mid, row["state"], row["changes"], row["reason"], row["evidence_type"], now()),
    )
    db.execute(
        """UPDATE matches SET changes=?,evidence_type='typed',reason='Typed by you',state='ready' WHERE id=?""",
        (json.dumps(changes), mid),
    )
    apply(db, did, dict(body, ids=[mid]), adapter, typed=mid)
    return dict(saved=True)


def apply(db, did, body, adapter, *, typed=None):
    ids = body.get("ids")
    check(
        isinstance(ids, list) and ids and all(type(i) is int for i in ids) and len(set(ids)) == len(ids),
        "Select the exact proposals to apply.",
    )
    docs = {}
    original = {}
    used = set()
    approvals = []
    for mid in ids:
        row = db.execute(
            """SELECT m.*,s.name,s.digest,s.active,s.text,f.path,f.enabled,r.targets,r.doc,r.instruction,r.active AS watching
                FROM matches m JOIN sources s ON m.source=s.id JOIN folders f ON f.id=s.folder
                JOIN reservations r ON r.id=m.reservation JOIN reservation_docs x ON x.reservation=r.id
                WHERE m.id=? AND x.doc=?""",
            (mid, did),
        ).fetchone()
        check(
            row
            and row["watching"]
            and row["active"]
            and row["enabled"]
            and row["state"] in ("ready", "conflict"),
            "A source, request or review changed. Review the latest evidence.",
            409,
        )
        check(
            row["state"] != "conflict" or body.get("resolve") is True,
            "Confirm the conflicting version to use.",
            409,
        )
        edits = json.loads(row["changes"])
        late.check_preview(body, mid, row)
        selected = json.loads(row["targets"])
        check(
            edits and set(edits) <= {t["anchor"] for t in selected}, "A complete proposal is required.", 409
        )
        check(
            (
                typed == mid
                and len(ids) == 1
                and row["evidence_type"] == "typed"
                and len(edits) == len(selected)
            )
            or (
                row["evidence_type"] != "typed"
                and evidence_labels(
                    selected, edits, json.loads(row["quotes"]), row["instruction"], row["text"]
                )
                is not None
            ),
            "This value needs clearer evidence. Review the source again.",
            409,
        )
        for t in selected:
            d, key = destination(t, row["doc"])
            if d not in docs:
                doc = document(db, d)
                check_version(body, doc, did)
                docs[d] = dict(doc, before=doc["overlay"].copy())
                original[d] = targets(doc["structure"])
            check(
                (d, key) not in used and key in original[d],
                "A destination is repeated or unavailable.",
                409,
            )
            used.add((d, key))
            if t["anchor"] not in edits:
                current = docs[d]["overlay"].get(key, original[d][key]["text"])
                check(
                    isinstance(current, str) and dependencies.COMPARISON.fullmatch(current.strip()),
                    "An existing comparison needs review.",
                    409,
                )
                continue
            value = edits[t["anchor"]]
            element = original[d][key]
            if element["kind"] == "Picture":
                check(
                    value == {"picture": row["digest"]}
                    and db.execute("SELECT 1 FROM pictures WHERE digest=?", (row["digest"],)).fetchone(),
                    "The proposed image must be the reviewed source.",
                    409,
                )
            else:
                check(isinstance(value, str) and value.isprintable(), "Invalid text change.", 409)
            if (
                value == element["text"]
                and not db.execute(
                    "SELECT 1 FROM refresh_origins WHERE doc=? AND anchor=?", (d, key)
                ).fetchone()
            ):
                docs[d]["overlay"].pop(key, None)
            else:
                docs[d]["overlay"][key] = value
        approvals.append(row)
    for row in approvals:
        check(
            typed == row["id"]
            or comparison_current(
                db, row["doc"], json.loads(row["targets"]), json.loads(row["changes"]), working=docs
            ),
            "The comparison table changed. Check both values before applying.",
            409,
        )
    # A single SQLite write transaction wraps validation, rendering and the entire commit.
    batch = None
    for d, doc in docs.items():
        version = doc["version"] + 1
        after = json.dumps(doc["overlay"])
        db.execute("UPDATE documents SET version=?,overlay=? WHERE id=?", (version, after, d))
        working_copy(db, d)
        rowid = db.execute(
            """INSERT INTO changesets(doc,version,before,after,approvals,created,batch)
                        VALUES(?,?,?,?,?,?,?)""",
            (d, version, json.dumps(doc["before"]), after, json.dumps(ids), now(), batch),
        ).lastrowid
        if batch is None:
            batch = rowid
            db.execute("UPDATE changesets SET batch=? WHERE id=?", (batch, rowid))
    for row in approvals:
        check(adapter.current(row), "The file changed or was removed. Wait for a new scan.", 409)
        db.execute("UPDATE matches SET state='applied' WHERE id=?", (row["id"],))
        db.execute(
            """UPDATE matches SET state='superseded' WHERE reservation=? AND state IN ('ready','conflict')
                    AND id!=?""",
            (row["reservation"], row["id"]),
        )


def latest(db, did):
    return db.execute(
        "SELECT * FROM changesets WHERE doc=? AND undone IS NULL ORDER BY id DESC LIMIT 1", (did,)
    ).fetchone()


def undo(db, did, body):
    if type(body) is int:
        body = {"version": body}
    last = latest(db, did)
    check(last, "There is no matching version to undo.", 409)
    check(not last["sealed"], "A refreshed file closed this undo history. Use its saved copy.", 409)
    rows = db.execute("SELECT * FROM changesets WHERE batch=?", (last["batch"],)).fetchall()
    for mid in json.loads(last["approvals"]):
        check(
            not db.execute(
                "SELECT 1 FROM extra_reviews WHERE parent=? AND state='applied'", (mid,)
            ).fetchone(),
            "Undo the dependent update in the newer file first.",
            409,
        )
    for step in rows:
        d = step["doc"]
        doc = document(db, d, include_structure=False)
        check_version(body, doc, did)
        check(
            latest(db, d)["id"] == step["id"] and doc["overlay"] == json.loads(step["after"]),
            f"Undo the newer change in {doc['name']} first.",
            409,
        )
    for step in rows:
        db.execute(
            "UPDATE documents SET version=version+1,overlay=? WHERE id=?", (step["before"], step["doc"])
        )
    db.execute("UPDATE changesets SET undone=? WHERE batch=?", (now(), last["batch"]))
    for mid in json.loads(last["approvals"]):
        if mid < 0:
            db.execute("UPDATE extra_reviews SET state='undone' WHERE id=?", (-mid,))
            continue
        db.execute("UPDATE matches SET state='undone' WHERE id=?", (mid,))
        db.execute(
            """UPDATE matches SET state='conflict',reason='The previous document change was undone. Check this replacement.'
          WHERE reservation=(SELECT reservation FROM matches WHERE id=?) AND state='ready'""",
            (mid,),
        )


def state(db, did, provider, watcher, *, include_structure=True):
    docs = [
        dict(r)
        for r in db.execute("""SELECT d.id,d.name,d.version,
        (SELECT count(*) FROM reservations r JOIN matches m ON m.reservation=r.id
         JOIN sources s ON s.id=m.source JOIN reservation_docs x ON x.reservation=r.id WHERE x.doc=d.id AND r.active AND s.active
         AND m.state IN ('ready','conflict','uncertain','partial','draft','error')) AS pending
        FROM documents d ORDER BY d.id DESC""")
    ]
    folders = [dict(r) for r in db.execute("SELECT * FROM folders ORDER BY id")]
    sources = [
        dict(r)
        for r in db.execute(
            "SELECT id,folder,name,digest,seen,error,active,method FROM sources ORDER BY id DESC LIMIT 150"
        )
    ]
    base = dict(
        documents=docs,
        skipped=[
            dict(r)
            for r in db.execute("""
            SELECT m.id,m.reason,m.created,s.name,s.digest,r.instruction
            FROM matches m JOIN reservations r ON m.reservation=r.id JOIN sources s ON m.source=s.id
            WHERE r.active AND s.active AND m.state='ignored'
            ORDER BY m.id DESC LIMIT 100""")
        ],
        pendingTotal=db.execute("""SELECT count(*) FROM matches m JOIN sources s ON s.id=m.source
            JOIN reservations r ON r.id=m.reservation WHERE r.active AND s.active
            AND m.state IN ('ready','conflict','uncertain','partial','draft','error')""").fetchone()[0],
        folders=folders,
        sources=sources,
        privacy=policy(db),
        configured=provider.configured,
        watcherError=watcher.error,
    )
    if not docs:
        return base
    did = did or docs[0]["id"]
    extra = late.pending(db, watcher)
    base["pendingTotal"] += len(extra)
    for d in docs:
        d["pending"] += sum(m["doc"] == d["id"] for m in extra)
    requests = [
        {
            **r,
            "revision": late.revision(r),
            "targets": json.loads(r["targets"]),
            "plan": json.loads(r["plan"] or "null"),
        }
        for r in db.execute(
            """SELECT r.* FROM reservations r JOIN reservation_docs x ON x.reservation=r.id
                      WHERE x.doc=? ORDER BY r.id DESC""",
            (did,),
        )
    ]
    history = [
        {**r, "members": json.loads(r["members"])}
        for r in db.execute(
            """SELECT id,version,approvals,created,undone,batch,sealed,
            (SELECT json_group_array(doc) FROM changesets b WHERE b.batch=h.batch) AS members
            FROM changesets h WHERE h.doc=? ORDER BY id DESC""",
            (did,),
        )
    ]
    linked = {t["doc"] for r in requests for t in r["targets"] if "doc" in t} - {did}
    linked.update(r["doc"] for r in requests if r["doc"] != did)
    return {
        "related": [document(db, d, include_structure=include_structure) for d in sorted(linked)],
        **base,
        "doc": document(db, did, include_structure=include_structure),
        "backups": [
            dict(b)
            for b in db.execute(
                "SELECT id,name,version,created FROM backups WHERE doc=? ORDER BY id DESC", (did,)
            )
        ],
        "reservations": requests,
        "linkNotes": [r["message"] for r in db.execute("SELECT message FROM link_notes WHERE doc=?", (did,))],
        "matches": [m for m in extra if m["doc"] == did] + proposals(db, did),
        "history": history,
    }
