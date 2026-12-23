"""Milestone 0 is a separate optional workflow with its original HTTP contract."""

import json
from io import BytesIO
from zipfile import ZipFile

from flask import Blueprint, render_template, request, send_file

from . import store
from .batch import INPUTS, SAMPLES, bind, clean_text, read_batch
from .core import Problem, check


def showcase(path):
    app = Blueprint("showcase", __name__)
    ready = False

    @app.before_request
    def initialise_demo():
        nonlocal ready
        if not ready:
            store.initialise(path)
            ready = True

    def payload():
        body = request.get_json()
        check(isinstance(body, dict), "Provide an object.")
        return body

    @app.get("/showcase")
    @app.get("/contribute")
    def home():
        return render_template("index.html")

    @app.get("/api/projects/<int:pid>")
    def project(pid):
        with store.database(path) as db:
            return store.view(db, pid)

    @app.get("/api/projects/<int:pid>/revision")
    def revision(pid):
        with store.database(path) as db:
            row = db.execute(
                "SELECT json_extract(state,'$.revision') FROM projects WHERE id=?", (pid,)
            ).fetchone()
            check(row, "No such batch.", 404)
            return dict(revision=row[0])

    @app.post("/api/sample")
    def sample():
        with store.database(path, True) as db:
            return dict(id=store.add_sample(db))

    @app.get("/api/examples")
    def examples():
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            for filename in INPUTS:
                archive.write(SAMPLES / filename, filename)
        stream.seek(0)
        return send_file(stream, as_attachment=True, download_name="FuturePaste-sample.zip")

    @app.post("/api/inspect")
    @app.post("/api/import")
    def upload():
        request.max_content_length = 8_000_000
        files = {}
        for name in INPUTS:
            if name in request.files:
                files[name] = request.files[name].read()
            else:
                check(name.endswith(".pptx"), f"Choose {name}.")
                files[name] = (SAMPLES / name).read_bytes()
        teams, layouts, mapping = read_batch(files)
        if request.path == "/api/inspect":
            return dict(layouts=layouts, mapping=mapping, count=len(teams))
        try:
            bind(layouts, json.loads(request.form.get("mapping", "")))
        except json.JSONDecodeError as exc:
            raise Problem("Confirm the field mapping.") from exc
        name = clean_text(request.form.get("name"), 55)
        with store.database(path, True) as db:
            return dict(id=store.create(db, name, False, teams, layouts))

    @app.post("/api/projects/<int:pid>/teams/<tid>")
    def update(pid, tid):
        with store.database(path, True) as db:
            return store.modify(db, pid, tid, payload())

    @app.route("/contribution", methods=["GET", "POST"])
    def contribution():
        token = request.headers.get("X-Contribution", "")
        write = request.method == "POST"
        with store.database(path, write) as db:
            return store.contribute(db, token, payload() if write else None)

    @app.post("/api/projects/<int:pid>/export")
    def export(pid):
        with store.database(path, True) as db:
            return dict(id=store.export(db, pid, payload().get("version")))

    @app.get("/api/files/<int:eid>")
    def download(eid):
        with store.database(path) as db:
            row = db.execute("SELECT archive FROM exports WHERE id=?", (eid,)).fetchone()
            check(row, "Export not found.", 404)
            return send_file(BytesIO(row[0]), as_attachment=True, download_name=f"FuturePaste-{eid}.zip")

    return app
