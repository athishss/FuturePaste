"""A project snapshot and its link capabilities are updated in one SQLite transaction."""

import hashlib
import json
import secrets
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from .batch import (
    INPUTS,
    SAMPLES,
    bind,
    change,
    inspect,
    output,
    read_batch,
    resolve,
    validate,
)
from .core import check, database, now
from .layout import deck, proof


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def initialise(path):
    with database(path, True) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, sample INTEGER, layouts TEXT, state TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS links (
            hash TEXT PRIMARY KEY, project INTEGER, team TEXT, field TEXT, expires INTEGER,
            UNIQUE(project,team))""")
        db.execute("""CREATE TABLE IF NOT EXISTS exports (
            id INTEGER PRIMARY KEY, project INTEGER, version INTEGER, created INTEGER,
            count INTEGER, archive BLOB)""")
        if not db.execute("SELECT 1 FROM projects LIMIT 1").fetchone():
            add_sample(db)


def add_sample(db):
    teams, layouts, mapping = read_batch({k: (SAMPLES / k).read_bytes() for k in INPUTS})
    return create(db, "Campus Showcase", True, teams, bind(layouts, mapping))


def create(db, name, sample, teams, layouts):
    validate(layouts, teams)
    state = dict(
        revision=1,
        version=1,
        history=[],
        teams={t["team_id"]: dict(data=t, revision=1, proposal=None) for t in teams},
    )
    return db.execute(
        "INSERT INTO projects(name,sample,layouts,state) VALUES (?,?,?,?)",
        (name, sample, json.dumps(layouts), json.dumps(state)),
    ).lastrowid


def load(db, pid):
    row = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    check(row, "Batch not found.", 404)
    return json.loads(row["layouts"]), json.loads(row["state"])


def save(db, pid, state):
    state["revision"] += 1
    db.execute("UPDATE projects SET state=? WHERE id=?", (json.dumps(state), pid))


def event(state, title, tid, **extra):
    state["history"].insert(0, dict(title=title, team_id=tid, time=now(), **extra))


def view(db, pid):
    projects = [dict(row) for row in db.execute("SELECT id,name,sample FROM projects ORDER BY id DESC")]
    pid = pid or projects[0]["id"]
    layouts, state = load(db, pid)
    links = {
        row["team"]: dict(row)
        for row in db.execute(
            "SELECT team,field,expires FROM links WHERE project=? AND expires>?", (pid, now())
        )
    }
    exports = [
        dict(row)
        for row in db.execute(
            "SELECT id,version,created,count FROM exports WHERE project=? ORDER BY id DESC", (pid,)
        )
    ]
    teams = []
    for tid, entry in state["teams"].items():
        data = entry["data"]
        teams.append(
            dict(
                **data,
                checks=inspect(layouts, data),
                revision=entry["revision"],
                link=links.get(tid),
                proposal=entry["proposal"],
            )
        )
    return {
        **state,
        "id": pid,
        "projects": projects,
        "layouts": layouts,
        "teams": teams,
        "exports": exports,
    }


def issue(db, pid, tid, field):
    token = secrets.token_urlsafe(32)
    expires = now() + 86400
    db.execute("INSERT INTO links VALUES (?,?,?,?,?)", (digest(token), pid, tid, field, expires))
    return dict(token=token, expires=expires)


def modify(db, pid, tid, body):
    layouts, state = load(db, pid)
    entry = state["teams"].get(tid)
    check(entry, "Unknown team.", 404)
    check(body.get("revision") == entry["revision"], "This team changed. Refresh and review again.", 409)
    old = entry["data"]
    action = body.get("action")
    pending = entry["proposal"]
    check(not pending or action in ("accept", "decline"), "Review the pending response first.", 409)
    new, response = None, {}
    db.execute("DELETE FROM links WHERE project=? AND team=?", (pid, tid))
    if action == "request":
        issues = inspect(layouts, old)["issues"]
        field = body.get("field")
        check(
            not old["choices"] and field in ("label", "demo_url") and (not issues or field in issues),
            "Select a field that needs a correction.",
        )
        response = issue(db, pid, tid, field)
        event(
            state,
            "Created a card label request" if field == "label" else "Created a demo link request",
            tid,
        )
    elif action == "revoke":
        event(state, "Revoked request", tid)
    elif action == "edit":
        new = change(layouts, old, body.get("edits"), "Organiser edit")
        title = "Edited team details"
    elif action == "resolve":
        new = resolve(old, body.get("row"))
        title = "Resolved conflicting responses"
    elif action == "undo":
        item = next((e for e in state["history"] if e["team_id"] == tid and e.get("undoable")), None)
        check(item and item["after"] == old, "Nothing to undo.", 409)
        new = item["before"]
        item["undoable"] = False
        title = "Undid a change"
    else:
        check(pending and action in ("accept", "decline"), "No pending response to review.")
        if action == "accept":
            new = change(layouts, old, pending, "Contributor · approved")
            title = "Approved a correction"
        else:
            event(state, "Declined a correction", tid, proposed=pending)
        entry["proposal"] = None
    if new:
        state["version"] += 1
        event(state, title, tid, before=old, after=new, undoable=action != "undo")
        entry["data"] = new
    entry["revision"] += 1
    save(db, pid, state)
    return response


def contribute(db, token, body):
    row = db.execute("SELECT * FROM links WHERE hash=? AND expires>?", (digest(token), now())).fetchone()
    check(row, "This link has expired, was replaced or has already been used.", 410)
    pid, tid, field = row["project"], row["team"], row["field"]
    layouts, state = load(db, pid)
    entry = state["teams"][tid]
    team = entry["data"]
    kind = "card" if field == "label" else "slide"
    if body is None:
        # Only share the relevant layout and the values it displays. Remove example texts.
        layout = layouts[kind]
        for box in layout["boxes"]:
            if box.get("field") in ("title", "label", "team_id"):
                box["text"] = ""
        result = dict(team_id=tid, title=team["title"], field=field, expires=row["expires"], layout=layout)
        if field == "label" and team["label"]:
            result["label"] = team["label"]
        return result
    check(set(body) == {"value"}, "Only the requested field can be submitted.")
    check(body["value"] != "", "Enter a value.")
    proposed = change(layouts, team, {field: body["value"]}, "Contributor")
    entry["proposal"] = {field: proposed[field]}
    entry["revision"] += 1
    db.execute("DELETE FROM links WHERE hash=?", (row["hash"],))
    event(state, "Received a correction", tid, proposed=entry["proposal"])
    save(db, pid, state)
    return {"submitted": True}


def export(db, pid, version):
    layouts, state = load(db, pid)
    check(version == state["version"], "This batch changed. Check the new ready count.", 409)
    records = [
        output(t["data"]) for t in state["teams"].values() if not inspect(layouts, t["data"])["issues"]
    ]
    check(records, "Resolve at least one team before exporting.")
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for kind, layout in layouts.items():
            archive.writestr(f"{kind}s.pptx", deck(layout, records))
            archive.writestr(f"{kind}s.pdf", proof(layout, records))
        archive.writestr("included-teams.txt", "\n".join(r["team_id"] for r in records))
    eid = db.execute(
        "INSERT INTO exports(project,version,created,count,archive) VALUES (?,?,?,?,?)",
        (pid, version, now(), len(records), stream.getvalue()),
    ).lastrowid
    event(state, f"Exported {len(records)} ready teams", None)
    save(db, pid, state)
    return eid
