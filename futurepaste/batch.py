"""Match CSV responses, map the example, and apply explicit review decisions."""

import csv
import re
from copy import deepcopy
from io import StringIO
from pathlib import Path
from urllib.parse import urlsplit

from .core import Problem, check
from .layout import measure, read_example, width

SAMPLES = Path(__file__).parents[1] / "samples"
INPUTS = ("roster.csv", "responses.csv", "slide.pptx", "card.pptx")
FIELDS = {"slide": ("team_id", "title", "demo"), "card": ("team_id", "label")}
EDITABLE = ("title", "label", "demo_url")


def clean_text(value, limit=160):
    check(
        isinstance(value, str) and value.isprintable() and len(value) <= limit and value.strip(),
        f"Enter one line of text up to {limit} characters.",
    )
    return value.strip()


def valid_url(value):
    if not isinstance(value, str) or len(value) > 1024 or not value.isascii():
        return False
    try:
        u = urlsplit(value)
        return bool(
            u.scheme == "https"
            and u.hostname
            and u.port != 0
            and not u.username
            and re.fullmatch(r"[a-zA-Z0-9.-]+(:[0-9]+)?", u.netloc)
            and all(re.fullmatch(r"(?!-)[a-zA-Z0-9-]{1,63}(?<!-)", part) for part in u.hostname.split("."))
            and "." in u.hostname
            and not re.search(r'[\x00-\x20\x7f<>"\\]', value)
        )
    except ValueError:
        return False


def csv_rows(raw, columns):
    try:
        reader = csv.DictReader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        check(reader.fieldnames == columns, f"Expected CSV headers {', '.join(columns)} in that order.")
        rows = []
        for number, row in enumerate(reader, 2):
            check(
                number <= 501 and None not in row and None not in row.values(),
                f"Check CSV row {number}. Up to 500 records are supported.",
            )
            data = {k: v.strip() for k, v in row.items()}
            check(
                re.fullmatch(r"[a-zA-Z0-9_-]{1,32}", data["team_id"]), f"Invalid team ID on row {number}."
            )
            rows.append(data)
        return rows
    except (csv.Error, UnicodeError) as exc:
        raise Problem("Use a UTF-8 CSV with valid quoting.") from exc


def read_batch(files):
    roster = csv_rows(files["roster.csv"], ["team_id"])
    entries = csv_rows(files["responses.csv"], ["team_id", "title", "demo_url"])
    groups = {r["team_id"]: [] for r in roster}
    check(1 <= len(roster) <= 100 and len(groups) == len(roster), "Use 1–100 unique IDs in the roster.")
    for number, entry in enumerate(entries, 2):
        tid = entry["team_id"]
        check(tid in groups, f"Unknown ID {tid}. Reconcile response row {number} with the roster.")
        entry["title"] = clean_text(entry["title"])
        check(len(entry["demo_url"]) <= 1024, f"Demo URL too long on row {number}.")
        if not any(
            r["title"] == entry["title"] and r["demo_url"] == entry["demo_url"] for r in groups[tid]
        ):
            groups[tid].append({**entry, "row": number})
    teams = []
    for index, (tid, choices) in enumerate(groups.items(), 2):
        check(choices, f"No response for {tid}. Add the team's title to responses.csv before import.")
        source = f"Responses · row {choices[0]['row']}"
        teams.append(
            {
                "team_id": tid,
                "title": choices[0]["title"],
                "label": "",
                "demo_url": choices[0]["demo_url"],
                "choices": choices if len(choices) > 1 else [],
                "sources": {
                    "team_id": f"Roster · row {index}",
                    "title": source,
                    "label": "Official title",
                    "demo_url": source,
                },
            }
        )
    layouts = {kind: read_example(files[f"{kind}.pptx"]) for kind in FIELDS}
    suggested = {}
    for kind, layout in layouts.items():
        texts = [b["text"] for b in layout["boxes"]]
        present = [r for r in entries if r["team_id"] in texts]
        matches = {
            "team_id": {r["team_id"] for r in entries},
            "title": {r["title"] for r in present or entries},
            "label": {r["title"] for r in present or entries},
            "demo": {"View demo", "Demo", "Watch demo", "Project demo"},
        }
        suggested[kind] = {}
        for role in FIELDS[kind]:
            found = [i for i, text in enumerate(texts) if text in matches[role]]
            suggested[kind][role] = found[0] if len(found) == 1 else None
    return teams, layouts, suggested


def bind(layouts, mapping):
    check(isinstance(mapping, dict), "Confirm the field mapping.")
    for kind, fields in FIELDS.items():
        boxes = layouts[kind]["boxes"]
        selected = mapping.get(kind)
        check(isinstance(selected, dict), "Map both examples.")
        for role in fields:
            idx = selected.get(role)
            check(
                type(idx) is int and 0 <= idx < len(boxes) and "field" not in boxes[idx],
                f"Select a different text box for each {kind} field.",
            )
            boxes[idx]["field"] = role
        for box in boxes:
            if box.get("field") in (None, "demo"):
                check(width(box["text"], box) <= box["w"], f"Static text overflows in the {kind} example.")
    return layouts


def output(team):
    return {
        "team_id": team["team_id"],
        "title": team["title"],
        "label": team["label"] or team["title"],
        "demo_url": team["demo_url"],
    }


def inspect(layouts, team):
    values = output(team)
    title = measure(layouts["slide"], "title", values["title"])
    label = measure(layouts["card"], "label", values["label"])
    issues = []
    if team["choices"]:
        issues.append("conflict")
    if not title["fits"]:
        issues.append("title")
    if not label["fits"]:
        issues.append("label")
    if not valid_url(team["demo_url"]):
        issues.append("demo_url")
    return dict(issues=issues, title=title, label=label)


def validate(layouts, teams):
    for team in teams:
        for layout in layouts.values():
            check(
                measure(layout, "team_id", team["team_id"])["fits"],
                f"ID {team['team_id']} exceeds the team box. Widen that box before import.",
            )
        for option in team["choices"] or [team]:
            inspect(layouts, {**team, **option})


def change(layouts, team, edits, source):
    check(
        isinstance(edits, dict) and edits and set(edits) <= set(EDITABLE) and not team["choices"],
        "Choose a valid field or resolve the conflicting submissions first.",
    )
    result = deepcopy(team)
    for key, value in edits.items():
        if key == "demo_url":
            check(valid_url(value), "Enter a complete HTTPS demo URL, such as https://example.org/demo.")
        elif key != "label" or value != "":
            value = clean_text(value)
        result[key] = value
        if value != team[key]:
            result["sources"][key] = "Official title" if key == "label" and not value else source
    state = inspect(layouts, result)
    if "title" in edits:
        check(state["title"]["fits"], "The official title exceeds the slide width.")
    if "label" in edits:
        check(state["label"]["fits"], "This label is still too wide for the table card.")
    check(result != team, "Change a value before saving.")
    return result


def resolve(team, row):
    choice = next((item for item in team["choices"] if item["row"] == row), None)
    check(choice, "Select one of the conflicting submissions.")
    result = deepcopy(team)
    for key in ("title", "demo_url"):
        result[key] = choice[key]
        result["sources"][key] = f"Organiser selected row {row}"
    result["choices"] = []
    return result
