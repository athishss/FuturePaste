"""Authenticated document and inbox routes. Never expose source bytes or keys to the browser."""

import json
from io import BytesIO
from pathlib import Path
from threading import Thread

from flask import Blueprint, render_template, request, send_file

from . import engine, late, refresh
from .core import check, database
from .sources import LocalFolders
from .worker import Processor


class Workspace:
    def __init__(self, path, provider):
        self.path = path
        self.provider = provider
        engine.initialise(path, provider)
        self.source = LocalFolders(path)
        self.worker = Processor(path, provider, self.source)

    def start(self):
        self.threads = []
        for service in (self.source, self.worker):
            thread = Thread(target=service.run, daemon=True)
            thread.start()
            self.threads.append(thread)

    def stop(self):
        self.source.stop()
        self.worker.stop_event.set()
        for thread in self.threads:
            thread.join(3)


def routes(workspace):
    bp = Blueprint("workspace", __name__)
    path = workspace.path

    def body():
        data = request.get_json()
        check(isinstance(data, dict), "Expected an object.")
        return data

    @bp.get("/")
    def home():
        return render_template("workspace.html")

    @bp.get("/api/workspace/<int:did>")
    def details(did):
        with database(path) as db:
            # The slide map and embedded previews are immutable for the life of a document.
            result = engine.state(
                db,
                did,
                workspace.provider,
                workspace.source,
                include_structure=not did or request.args.get("poll") != "1",
            )
            result.update(processing=workspace.worker.busy, processorError=workspace.worker.error)
            return result

    @bp.get("/api/activity")
    def activity():
        with database(path) as db:
            return dict(
                log=[
                    dict(r)
                    for r in db.execute("""SELECT l.*,s.method FROM ai_log l
                                                    LEFT JOIN sources s ON s.id=l.source
                                                    ORDER BY l.id DESC LIMIT 200""")
                ]
            )

    @bp.get("/api/pictures/<digest>")
    def preview(digest):
        with database(path) as db:
            picture = db.execute("SELECT preview FROM pictures WHERE digest=?", (digest,)).fetchone()
            check(picture, "Unknown picture.", 404)
            return dict(preview=picture["preview"])

    @bp.post("/api/sources/<int:sid>/describe")
    def describe(sid):
        text = body().get("description")
        check(
            isinstance(text, str) and text.strip() and len(text) <= 1000,
            "Describe the image in up to 1,000 characters.",
        )
        with database(path, True) as db:
            row = db.execute(
                """SELECT s.*,f.path FROM sources s JOIN folders f ON f.id=s.folder
                    WHERE s.id=? AND s.method='Needs a description' AND s.active AND f.enabled""",
                (sid,),
            ).fetchone()
            check(row and workspace.source.current(row), "The image changed or was already described.", 409)
            db.execute(
                "UPDATE sources SET text=?,method='User description',error='' WHERE id=?",
                (text.strip(), sid),
            )
        return dict(saved=True)

    @bp.post("/api/documents")
    def upload():
        file = request.files.get("file")
        check(file and file.filename, "Choose a Word document or PowerPoint presentation.")
        with database(path, True) as db:
            return dict(id=engine.add_document(db, file.filename, file.read(), watcher=workspace.source))

    @bp.post("/api/documents/<int:did>/refresh")
    def replace_document(did):
        file = request.files.get("file")
        check(file and file.filename, "Choose the latest file.")
        raw = file.read()
        decision = None
        if "decision" in request.form:
            try:
                decision = json.loads(request.form["decision"])
            except ValueError:
                check(False, "Invalid mapping.")
            check(isinstance(decision, dict), "Invalid mapping.")
        with database(path, decision is not None) as db:
            return refresh.inspect(db, did, file.filename, raw, decision)

    @bp.get("/api/documents/<int:did>/backups/<int:bid>")
    def previous_copy(did, bid):
        with database(path) as db:
            row = db.execute("SELECT * FROM backups WHERE doc=? AND id=?", (did, bid)).fetchone()
            check(row, "Unknown backup.", 404)
        name = Path(row["name"])
        return send_file(
            BytesIO(row["content"]),
            as_attachment=True,
            download_name=f"{name.stem} - v{row['version']}{name.suffix}",
        )

    @bp.post("/api/example")
    def example():
        with database(path, True) as db:
            kind = body().get("kind")
            if kind == "word":
                raw = (Path(__file__).parents[1] / "samples" / "report.docx").read_bytes()
                return dict(
                    id=engine.add_document(
                        db, "Evaluation report · Example.docx", raw, watcher=workspace.source
                    )
                )
            picture = kind == "picture"
            source = "atlas.pptx" if picture else "evaluation.pptx"
            title = "Atlas chart" if picture else "Model evaluation"
            data = (Path(__file__).parents[1] / "samples" / source).read_bytes()
            return dict(id=engine.add_document(db, title + " · Example.pptx", data, watcher=workspace.source))

    @bp.post("/api/documents/<int:did>/discover")
    def discover(did):
        with database(path) as db:
            return engine.discover_preview(db, did, body())

    @bp.post("/api/documents/<int:did>/reserve")
    def reserve(did):
        with database(path, True) as db:
            return dict(id=engine.reserve(db, did, body()))

    @bp.post("/api/settings")
    def settings():
        with database(path, True) as db:
            engine.configure(db, body(), workspace.provider)
        workspace.source.wake.set()
        return {"saved": True}

    @bp.post("/api/reservations/<int:rid>")
    def manage(rid):
        action = body().get("action")
        with database(path, True) as db:
            if action == "cancel":
                engine.cancel(db, rid)
            elif action == "exclude":
                late.exclude(db, rid, body())
            else:
                check(action == "retry", "Unknown action.")
                mid = body().get("match")
                check(
                    engine.policy(db)["cloud"] and workspace.provider.configured,
                    "Processing is paused. The failed check has been kept.",
                    409,
                )
                if mid is None:
                    check(
                        db.execute(
                            "UPDATE reservations SET error='' WHERE id=? AND active AND error!=''", (rid,)
                        ).rowcount,
                        "Select the specific failed check to retry.",
                        409,
                    )
                else:
                    check(type(mid) is int, "Choose a failed check.")
                    row = db.execute(
                        """SELECT s.name,s.digest,f.path FROM matches m
                        JOIN reservations r ON r.id=m.reservation JOIN sources s ON s.id=m.source
                        JOIN folders f ON f.id=s.folder
                        WHERE m.id=? AND r.id=? AND r.active AND r.plan IS NOT NULL
                          AND m.state='error' AND s.active AND f.enabled AND f.cloud
                          AND (s.method='' OR f.image_cloud)""",
                        (mid, rid),
                    ).fetchone()
                    check(
                        row and workspace.source.current(row),
                        "Check the source and folder permissions. The failed check has been kept.",
                        409,
                    )
                    db.execute("DELETE FROM matches WHERE id=?", (mid,))
        return dict(saved=True)

    @bp.post("/api/documents/<int:did>/review")
    def review(did):
        data = body()
        with database(path, True) as db:
            action = data.get("action")
            ids = data.get("ids") if action == "apply" else [data.get("id")]
            if (
                action in ("apply", "decline")
                and isinstance(ids, list)
                and any(type(i) is int and i < 0 for i in ids)
            ):
                check(len(ids) == 1, "Review one new file at a time.")
                late.decide(db, did, data, workspace.source, ids[0])
            elif action == "apply":
                engine.apply(db, did, data, workspace.source)
            elif action in ("preview-typed", "apply-typed"):
                return engine.typed_review(db, did, data, workspace.source)
            elif action == "undo":
                engine.undo(db, did, data)
            else:
                check(action == "decline", "Unknown action.")
                check(
                    db.execute(
                        """UPDATE matches SET state='declined' WHERE id=?
                      AND reservation IN (SELECT reservation FROM reservation_docs WHERE doc=?)
                      AND state IN ('ready','conflict','draft','partial','uncertain','error')""",
                        (data.get("id"), did),
                    ).rowcount,
                    "Proposal changed.",
                    409,
                )
        return dict(saved=True)

    @bp.get("/api/documents/<int:did>/download")
    def download(did):
        with database(path) as db:
            name, raw = engine.working_copy(db, did)
        return send_file(
            BytesIO(raw),
            as_attachment=True,
            download_name=Path(name).stem + " - FuturePaste" + Path(name).suffix,
        )

    return bp
