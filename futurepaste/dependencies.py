"""Discover local repetitions of one fact. No file names, excerpts or document labels leave this module."""

import re
from collections import defaultdict

from .documents import targets
from .evidence import DAY, ENTITY, ISO, METRIC, NUMBER, check_value, primary_subject

WORDS = re.compile(r"[^\W_]+")
FILLER = set(
    "a an as at and are by can confirmed current display do file final for from give has have here in is it latest me new of on only our please put report result results s show that the this to update use value was when will with arrives arrival correct corrected available percentage percent put insert".split()
)
PENDING = re.compile(r"(?i)(?:pending|tbd|tbc|awaiting(?: [\w-]+){0,3}|\[.*?\]|[?—–-]+)")
FIELD = re.compile(
    r"(?i)^(.{2,100}?)(\s*:\s*|\s+(?:is|was|reached|scored|equals)\s+)([^:;!?\n]{1,100}?)([.]?)$"
)
SIMPLE_NUMBER = re.compile(r"(?i)^(.{2,100}?)(\s+)([+-]?\d+(?:\.\d+)?%?)(\.?)$")
COMPARISON = re.compile(
    r"(?i)(?:waiting for (?:the )?|awaiting |pending )?(?:final )?comparison(?: pending)?\.?"
)


def tokens(text):
    return set(WORDS.findall(text.casefold())) - FILLER


def frame(text):
    """An explicit label has a replaceable payload. Never rewrite an arbitrary sentence."""
    m = FIELD.fullmatch(text) or SIMPLE_NUMBER.fullmatch(text)
    if not m:
        return None
    label, separator, value, end = m.groups()
    if len(value.split()) > 6 or re.search(r"(?i)\b(and|but|or|versus|because|compared|than)\b|[.]\s", value):
        return None
    if NUMBER.search(value) and value_shape(value) == "text":
        return None
    return label, [label + separator, end], value


def cell_position(key):
    m = re.fullmatch(r"(.+)/r(\d+)c(\d+)", key)
    return (m[1], int(m[2]), int(m[3])) if m else None


def cell_labels(values, key):
    cell = cell_position(key)
    if not cell:
        return ()
    table, row, col = cell
    if not row or not col:
        return ()
    return tuple(values.get(k, "").strip() for k in (f"{table}/r{row}c0", f"{table}/r0c{col}"))


def comparison_score(values, comparison):
    """Recover a unique peer score from the current working copy, never the old preview."""
    subject, peer, _ = comparison
    scores = []
    for key in values:
        labels = cell_labels(values, key)
        if not labels or labels[0].casefold() != subject.casefold() or "accuracy" not in tokens(labels[1]):
            continue
        table, row, col = cell_position(key)
        other = 3 - row
        if row not in (1, 2) or f"{table}/r3c0" in values:
            continue
        if values.get(f"{table}/r{other}c0", "").strip().casefold() == peer.casefold():
            scores.append(values.get(f"{table}/r{other}c{col}", "").strip())
    return scores[0] if len(scores) == 1 and value_shape(scores[0]) == "percent" else ""


def labels(items, values):
    """Use row and column headings, explicit labels, or the closest aligned slide caption."""
    slides = defaultdict(list)
    rows = defaultdict(dict)
    slide_context = defaultdict(set)
    for k, item in items.items():
        if item["kind"] == "Picture":
            continue
        cell = cell_position(k)
        if cell:
            table, r, c = cell
            rows[table][r, c] = values[k].strip()
        elif item.get("rect") and item.get("slide"):
            slides[item["slide"]].append(k)
            slide_context[item["slide"]].update(tokens(values[k]))

    for k, item in items.items():
        if item["kind"] == "Picture":
            continue
        text = values[k]
        cell = cell_position(k)
        if cell:
            table, r, c = cell
            cells = rows[table]
            if r and c and (r, 0) in cells and (0, c) in cells:
                yield k, cells[r, 0], cells[0, c], None, text, cells
            continue
        match = frame(text)
        if match:
            label, bounds, value = match
            yield k, label, "", bounds, value, None
        elif item.get("rect") and item.get("slide") and len(text) < 80:
            x, y, w, h = item["rect"]
            nearby = []
            for other in slides[item["slide"]]:
                left, top, width, height = items[other]["rect"]
                gap = y - top - height
                if (
                    -2 <= gap <= 36
                    and abs(x + w / 2 - left - width / 2) < min(w, width) * 0.28
                    and other != k
                ):
                    nearby.append((gap, other))
            if nearby:
                label = values[min(nearby)[1]]
                if 2 <= len(label) <= 90:
                    scope = slide_context[item["slide"]]
                    qualifiers = scope & {"test", "validation", "training", "calibration"}
                    metrics = {w for w in scope if METRIC.fullmatch(w)}
                    if len(metrics) > 1 or len(qualifiers) > 1:
                        continue
                    if ENTITY.fullmatch(label):
                        label = " ".join([label, *sorted(qualifiers), *metrics])
                    yield k, label, "", None, text, None


def value_shape(text):
    if not text.strip() or PENDING.fullmatch(text.strip()):
        return "empty"
    if NUMBER.fullmatch(text.strip()):
        return "percent" if NUMBER.fullmatch(text.strip())[2] else "number"
    if DAY.fullmatch(text.strip()) or ISO.fullmatch(text.strip()):
        return "date"
    return "text"


def matches(label, heading, request, subject, source_label):
    words = tokens(label + " " + heading)
    if not words or not words <= request:
        return False
    if subject and (
        not tokens(subject) <= words
        or ENTITY.fullmatch(subject)
        and subject not in (label + " " + heading).casefold()
    ):
        return False
    if source_label and not source_label <= words and not words <= source_label:
        return False
    # Distinguish a subject's metrics even when several are mentioned in an instruction.
    measures = {m[0].casefold() for m in METRIC.finditer(" ".join(request))}
    if measures and (not words & measures or len(measures) > 1):
        return False
    if heading and not tokens(heading):
        return False
    return len(words) >= 2 and (not subject or words != tokens(subject) or words == source_label)


def discover(docs, did, key, instruction, occupied):
    """Return trusted local templates keyed by (document, anchor). Caller saves the selection atomically."""
    origin = docs[did]
    seed = targets(origin["structure"])[key]
    output = {}
    seed_value = origin["overlay"].get(key, seed["text"])
    if seed["kind"] == "Picture":

        def image_id(doc, k, item):
            return (
                doc["overlay"].get(k, {}).get("picture") if k in doc["overlay"] else item.get("imageIdentity")
            )

        media = image_id(origin, key, seed)
        if media:
            for d, doc in docs.items():
                for k, item in targets(doc["structure"]).items():
                    if (
                        item["kind"] == "Picture"
                        and (d, k) not in occupied
                        and (d, k) != (did, key)
                        and (
                            image_id(doc, k, item) == media
                            or (
                                seed.get("imageIdentity")
                                and k not in doc["overlay"]
                                and item.get("imageIdentity") == seed["imageIdentity"]
                            )
                        )
                    ):
                        output[d, k] = {
                            "reason": "Same picture and crop"
                            if k not in doc["overlay"]
                            else "Same approved picture"
                        }
        return output
    positive = re.split(
        r"(?i)\b(?:reject|ignore|exclude|instead of|but not|do not|don’t|don't)\b", instruction
    )[0]
    subject = primary_subject(positive)
    request = tokens(positive)
    if not request:
        return output
    seed_label = set()
    primary_value = seed_value
    origin_items = targets(origin["structure"])
    origin_values = {k: origin["overlay"].get(k, v["text"]) for k, v in origin_items.items()}
    for k, label, heading, bounds, value, _ in labels(origin_items, origin_values):
        if k != key:
            continue
        words = tokens(label + " " + heading)
        if words and words <= request and (not subject or tokens(subject) <= words):
            seed_label = words
            primary_value = value
            if bounds and len(words) >= 2:
                output[did, key] = {"frame": bounds}
        elif heading or bounds or ENTITY.fullmatch(label):
            return output
    for d, doc in docs.items():
        items = targets(doc["structure"])
        values = {k: doc["overlay"].get(k, v["text"]) for k, v in items.items()}
        comparisons = []
        for k, label, heading, bounds, value, cells in labels(items, values):
            if (d, k) in occupied:
                continue
            if not matches(label, heading, request, subject, seed_label):
                continue
            shape = value_shape(value)
            if (
                shape != "empty"
                and value_shape(primary_value) != "empty"
                and shape != value_shape(primary_value)
            ):
                continue
            if shape == "text" and (not bounds and not heading or len(value.split()) > 6):
                continue
            if shape == "text" and (NUMBER.search(value) or any(c in value for c in ";?!")):
                continue
            if shape == "text" and METRIC.search(heading or label):
                continue
            if (d, k) != (did, key):
                detail = {"reason": "Matching row and column" if heading else "Matching field label"}
                detail["reason"] += " · " + label + (" · " + heading if heading else "")
                if bounds:
                    detail["frame"] = bounds
                output[d, k] = detail
            if (
                cells
                and subject == label.casefold()
                and ENTITY.fullmatch(label)
                and "accuracy" in tokens(heading)
            ):
                _, row, col = cell_position(k)
                peers = [
                    (v, cells.get((r, col), "")) for (r, c), v in cells.items() if c == 0 and r and r != row
                ]
                if len(peers) == 1:
                    peer, score = peers[0]
                    if (
                        ENTITY.fullmatch(peer)
                        and peer.casefold() != subject
                        and value_shape(score) == "percent"
                    ):
                        comparisons.append([label, peer, score])
        # A summary is eligible only for a single two-row comparison in this file.
        summaries = [
            k
            for k, v in values.items()
            if isinstance(v, str)
            and COMPARISON.fullmatch(v.strip())
            and ("pending" in v.lower() or v.lower().startswith(("waiting", "awaiting")))
        ]
        if len(comparisons) == len(summaries) == 1:
            k = summaries[0]
            if (d, k) not in occupied and (d, k) != (did, key):
                output[d, k] = {
                    "reason": "Comparison placeholder and one matching two-row accuracy table",
                    "comparison": comparisons[0],
                }
    return output


def raw_value(target, text):
    prefix, suffix = target.get("frame", ["", ""])
    if not text.startswith(prefix) or not text.endswith(suffix):
        return None
    return text[len(prefix) : len(text) - len(suffix)]


def compose(target, value, quotes, request):
    """Format a verified fact using local context. A missing comparison never invents a peer score."""
    if "comparison" in target:
        name, peer, baseline = target["comparison"]
        if not baseline:
            return None, None
        proof = check_value(baseline, quotes, peer + " test accuracy")
        if not proof or value_shape(value) != "percent":
            return None, None
        return f"{name} ({value}) vs {peer} ({baseline}).", proof
    prefix, suffix = target.get("frame", ["", ""])
    if prefix and (len(value.split()) > 6 or value.endswith((".", "?", "!"))):
        return None, None
    return prefix + value + suffix, None
