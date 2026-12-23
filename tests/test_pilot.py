import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from zipfile import ZipFile

import pytest
from pptx import Presentation

from futurepaste import store
from futurepaste.batch import INPUTS, SAMPLES, valid_url
from futurepaste.server import build_app

AUTH = {"Authorization": "Bearer test-key"}
PROJECT = "/api/projects/1"


@pytest.fixture
def app(tmp_path):
    server = build_app(tmp_path / "test.sqlite3", "test-key")
    server.testing = True
    return server


@pytest.fixture
def client(app):
    return app.test_client()


def project(c):
    return c.get(PROJECT, headers=AUTH).get_json()


def teams(c):
    return {t["team_id"]: t for t in project(c)["teams"]}


def change(c, tid, action, status=200, **fields):
    fields.setdefault("revision", teams(c)[tid]["revision"])
    result = c.post(f"{PROJECT}/teams/{tid}", json={"action": action, **fields}, headers=AUTH)
    assert result.status_code == status, result.data
    return result.get_json()


def link(c, tid="T04", field="label"):
    return {"X-Contribution": change(c, tid, "request", field=field)["token"]}


def submit(c, headers, value, status=200):
    response = c.post("/contribution", headers=headers, json={"value": value})
    assert response.status_code == status, response.data


def test_controlled_batch_and_exact_metrics(client):
    rows = teams(client)
    assert len(rows) == 30
    assert Counter(tuple(r["checks"]["issues"]) for r in rows.values()) == {
        (): 24,
        ("label",): 3,
        ("demo_url",): 2,
        ("conflict",): 1,
    }
    for tid, used, fits in [("T03", 137.168, True), ("T04", 173.568, False)]:
        row = rows[tid]
        assert len(row["title"]) == 18
        assert row["checks"]["label"] == {"used": pytest.approx(used), "limit": 160, "fits": fits}
        assert row["checks"]["title"] == {"used": pytest.approx(used), "limit": 320, "fits": True}


def test_no_organiser_or_cross_team_data_in_link(client):
    token = link(client)
    response = client.get("/contribution", headers=token)
    assert response.status_code == 200
    data = response.get_json()
    assert set(data) == {"team_id", "title", "field", "expires", "layout"}
    assert data["team_id"] == "T04"
    assert "T03" not in str(data["layout"]["boxes"]) and b"City Library Links" not in response.data
    assert client.get(PROJECT, headers=token).status_code == 401
    assert client.get("/api/files/1").status_code == 401
    assert client.post("/api/import").status_code == 401
    assert client.get(PROJECT, headers={**AUTH, "Host": "untrusted.example"}).status_code == 400
    for field in ("team_id", "label", "title", "demo_url"):
        assert (
            client.post("/contribution", headers=token, json={field: "T03", "value": "Short"}).status_code
            == 400
        )
    submit(client, token, "Another very long and oversized label", 400)
    submit(client, token, "Water Watch")
    submit(client, token, "Repeat", 410)
    assert teams(client)["T04"]["label"] == ""
    change(client, "T04", "edit", 409, edits={"title": "Other"})
    change(client, "T04", "decline")
    assert teams(client)["T04"]["proposal"] is None


def test_replacement_expiry_revocation_and_optimistic_concurrency(client, monkeypatch):
    first, second = link(client), link(client)
    submit(client, first, "Old", 410)
    change(client, "T04", "revoke")
    submit(client, second, "Revoked", 410)
    token = link(client)
    cutoff = teams(client)["T04"]["link"]["expires"]
    monkeypatch.setattr(store, "now", lambda: cutoff)
    submit(client, token, "Late", 410)
    assert teams(client)["T04"]["link"] is None
    fresh = link(client)
    change(client, "T04", "edit", edits={"label": "My edit"})
    submit(client, fresh, "Stale", 410)
    change(client, "T04", "edit", 409, revision=1, edits={"label": "Stale"})
    assert teams(client)["T04"]["label"] == "My edit"


def test_concurrent_replies_only_one_wins(app, client):
    token = link(client)

    def post(value):
        with app.test_client() as other:
            return other.post("/contribution", headers=token, json={"value": value}).status_code

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(post, ["Watch", "Water"])) == [200, 410]


def test_resolve_all_keep_unrelated_rows_and_undo(client):
    before = teams(client)
    for tid, value in [
        ("T04", "Water Watch"),
        ("T11", "Solar Hub"),
        ("T19", "Grove"),
        ("T07", "https://example.org/t07"),
        ("T16", "https://example.org/t16"),
    ]:
        field = before[tid]["checks"]["issues"][0]
        headers = link(client, tid, field)
        submit(client, headers, value)
        pending = teams(client)[tid]
        assert pending["proposal"] == {field: value}
        assert pending[field] == before[tid][field]
        change(client, tid, "accept")
    assert sum(not t["checks"]["issues"] for t in teams(client).values()) == 29
    change(client, "T23", "request", 400, field="label")
    change(client, "T23", "resolve", 400, row=999)
    change(client, "T23", "resolve", row=32)
    after = teams(client)
    assert all(not t["checks"]["issues"] for t in after.values())
    assert after["T23"]["title"] == "Transit After Dark"
    assert after["T04"]["title"] == "Campus Water Watch" and after["T04"]["label"] == "Water Watch"
    for tid, orig in before.items():
        if not orig["checks"]["issues"]:
            assert orig == after[tid]
    change(client, "T23", "undo")
    assert teams(client)["T23"]["choices"] == before["T23"]["choices"]
    change(client, "T04", "undo")
    assert teams(client)["T04"]["checks"] == before["T04"]["checks"]


def test_late_change_preserves_override_history_and_export(client):
    change(client, "T04", "edit", edits={"label": "Water Watch"})
    change(client, "T04", "edit", edits={"title": "Campus Water Map"})
    assert teams(client)["T04"]["label"] == "Water Watch"
    assert client.post(PROJECT + "/export", headers=AUTH, json={"version": 1}).status_code == 409
    version = project(client)["version"]
    eid = client.post(PROJECT + "/export", headers=AUTH, json={"version": version}).json["id"]
    response = client.get(f"/api/files/{eid}", headers=AUTH)
    with ZipFile(BytesIO(response.data)) as archive:
        ids = archive.read("included-teams.txt").decode().splitlines()
        assert len(ids) == 25 and ids[3] == "T04" and "T23" not in ids
        for name, text in [("slides", "Campus Water Map"), ("cards", "Water Watch")]:
            blob = archive.read(name + ".pptx")
            with ZipFile(BytesIO(blob)) as ppt:
                assert len([k for k in ppt.namelist() if k.endswith(".fntdata")]) == 2
            deck = Presentation(BytesIO(blob))
            assert len(deck.slides) == 25
            assert deck.slides[3].shapes[3].text == text
            assert [slide.shapes[2].text for slide in deck.slides] == ids
            if name == "slides":
                assert (
                    deck.slides[3].shapes[4].click_action.hyperlink.address
                    == "https://example.org/demo/t04"
                )
            assert archive.read(name + ".pdf").startswith(b"%PDF")
    change(client, "T04", "undo")
    assert project(client)["exports"][0]["version"] < project(client)["version"]
    assert teams(client)["T04"]["label"] == "Water Watch"
    change(client, "T04", "undo")
    assert teams(client)["T04"]["label"] == ""
    change(client, "T04", "undo", 409)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://example.org",
        "https://",
        "https://a.example:99999",
        "https://u:p@example.org",
        "https://example.org/a b",
        "javascript:alert(1)",
        "https://x..org",
        "https://x.org\\demo",
    ],
)
def test_invalid_demo(url):
    assert not valid_url(url)


def upload(client, route, files, **params):
    inputs = {k: (BytesIO(v), k) for k, v in files.items()}
    return client.post("/api/" + route, data={**inputs, **params}, headers=AUTH)


def test_import_mapping_validation_and_mismatch(client):
    files = {k: (SAMPLES / k).read_bytes() for k in INPUTS}
    result = upload(client, "inspect", files).json
    assert result["mapping"]["card"] == {"label": 2, "team_id": 1}
    assert len(project(client)["projects"]) == 1
    mapping = result["mapping"]
    ok = upload(client, "import", files, name="Batch two", mapping=json.dumps(mapping))
    assert ok.json["id"] == 2
    mapping["card"]["label"] = 1
    assert upload(client, "import", files, name="Wrong", mapping=json.dumps(mapping)).status_code == 400
    for name, bad in [
        ("slide.pptx", b"bad file"),
        ("roster.csv", b"team_id\nT01\nT01\n"),
        ("responses.csv", b"team_id,title,demo_url\nT31,Test,\n"),
        ("responses.csv", b"team_id,title,demo_url\nT01,Test,\n"),
    ]:
        assert upload(client, "inspect", {**files, name: bad}).status_code == 400
    assert len(project(client)["projects"]) == 2


def test_late_request_keeps_current_output_until_accepted(client):
    current = project(client)["version"]
    token = link(client, "T03", "demo_url")
    submit(client, token, "http://invalid.example/test", 400)
    submit(client, token, "https://example.org/updated")
    assert project(client)["version"] == current
    assert teams(client)["T03"]["demo_url"] == "https://example.org/demo/t03"
    change(client, "T03", "accept")
    assert teams(client)["T03"]["demo_url"] == "https://example.org/updated"
    assert project(client)["version"] == current + 1
    change(client, "T03", "undo")
    assert teams(client)["T03"]["demo_url"] == "https://example.org/demo/t03"
