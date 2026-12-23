"""Conservative local checks for quoted values, units, dates and short comparisons."""

import re
from datetime import date
from decimal import Decimal

MONTHS = "January February March April May June July August September October November December".split()
DAY = re.compile(r"(?i)\b(" + "|".join(MONTHS) + r") (\d{1,2})(?:,? (\d{4}))?\b")
ISO = re.compile(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)")
NUMBER = re.compile(
    r"(?<![\w.,+\-−])([+−-]?\d+(?:\.\d+)?)(\s*(?:%|percent\b|per cent\b))?(?!\w|[.,]\d)", re.I
)
ENTITY = re.compile(
    r"\b(?:model|team|group|cohort|variant|site|project)[ \t]+(?!(?:name|number|title|member|code|test|result|results|accuracy|score|comparison|report|is|was|from|for|and|of|with|in)\b)[\w-]+\b",
    re.I,
)
CLAUSE = re.compile(r"(?<=[.!?])\s+|[;\n]+")
WARN = re.compile(
    r"(?i)\b(?:draft|preliminary|provisional|unconfirmed|not (?:yet )?(?:final|confirmed|approved|run)|awaiting (?:approval|confirmation))\b"
)
REVISION = re.compile(r"(?i)\b(?:correction|corrected|supersedes|replacement|revised|amendment)\b")
PAST = re.compile(r"(?i)\b(?:earlier|previous|prior|old|original|superseded|withdrawn)\b")


def caveat(text, status):
    # Ignore an explicitly historical caveat only if a later correction is itself unqualified.
    if status == "corrected":
        revision = REVISION.search(text)
        if revision and PAST.search(text[: revision.start()]):
            text = text[revision.start() :]
    return bool(WARN.search(text))


def dates(text):
    for match in ISO.finditer(text):
        try:
            d = date.fromisoformat(match[0])
            yield d.year, d.month, d.day
        except ValueError:
            continue
    for m in DAY.finditer(text):
        year = int(m[3]) if m[3] else None
        month = MONTHS.index(m[1].title()) + 1
        try:
            d = date(year or 2000, month, int(m[2]))
            yield year, month, d.day
        except ValueError:
            continue


def named(text):
    return [m[0].casefold() for m in ENTITY.finditer(text)]


def amount(m):
    return Decimal(m[1].replace("−", "-")), bool(m[2])


def equivalent(want, present, context):
    if want == present:
        return True
    value, pct = present
    if pct or not want[1] or not (0 <= value < 1):
        return False
    return (
        bool(
            re.search(
                r"(?i)\b(?:rate|accuracy|fraction|ratio|proportion|percentage|share|percent)\b", context
            )
        )
        and value * 100 == want[0]
    )


def supported_number(want, evidence, subject, context):
    """Keep subjects paired with values even when both appear in one quoted sentence."""
    found = set()
    for clause in CLAUSE.split(evidence):
        if re.search(r"(?i)\btest\b", context) and re.search(
            r"(?i)\b(?:validation|training|calibration)\b", clause
        ):
            continue
        entities = list(ENTITY.finditer(clause))
        if subject and entities and subject not in named(clause):
            continue
        clean = DAY.sub(lambda m: " " * len(m[0]), ISO.sub(" " * 10, clause))
        for m in NUMBER.finditer(clean):
            if any(e.start() <= m.start() < e.end() for e in entities):
                continue
            if subject and entities:
                before = [e for e in entities if e.end() <= m.start()]
                after = [e for e in entities if e.start() >= m.end()]
                if after and re.fullmatch(r"(?i)\s*(?:for|by)\s*", clause[m.end() : after[0].start()]):
                    owner = after[0]
                else:
                    owner = before[-1] if before else entities[0]
                if owner[0].casefold() != subject:
                    continue
            elif subject and subject not in named(evidence):
                continue
            elif subject and len(set(named(evidence))) > 1:
                continue
            if (
                re.match(
                    r"\s*(?:kg|g|km|ms|seconds?|hours?|days?|USD|EUR|points?)\b", clause[m.end() :], re.I
                )
                and want[1]
            ):
                continue
            found.add(amount(m))
    # A contradictory value for the same subject must not be silently selected.
    relevant = [p for p in found if p[1] == want[1] or equivalent(want, p, context)]
    return any(equivalent(want, p, context) for p in found) and (
        not context.strip() or all(equivalent(want, p, context) for p in relevant)
    )


def check_value(value, quotes, request="", fmt=""):
    """Return a label and supporting quote indices, or None for an unsupported claim."""
    if not value.strip():
        return None
    context = request + " " + fmt if request else ""
    subjects = named(request)
    primary = subjects[0] if subjects else None
    proof = []

    def scalar(token, subject):
        want = amount(NUMBER.fullmatch(token))
        options = []
        for i, q in enumerate(quotes):
            if subject and subject not in named(q):
                continue
            if supported_number(want, q, subject, context):
                options.append(i)
        if not options:
            return False
        if not supported_number(want, "\n".join(quotes), subject, context):
            return False
        proof.append(options[0])
        return True

    copied = next((i for i, q in enumerate(quotes) if value in q), None)
    if DAY.fullmatch(value) or ISO.fullmatch(value):
        parsed = list(dates(value))
        if not parsed:
            return None
        y, m, d = parsed[0]
        possible = set()
        for i, q in enumerate(quotes):
            for clause in CLAUSE.split(q):
                if primary and set(named(clause)) != {primary}:
                    continue
                for yy, mm, dd in dates(clause):
                    possible.add((yy, mm, dd))
                    if (mm, dd) == (m, d) and (y is None or y == yy):
                        proof.append(i)
        if not proof or len(possible) != 1:
            return None
    elif NUMBER.fullmatch(value):
        if not scalar(value, primary):
            return None
    else:
        # Allow a small, auditable family of AI sentences. Novel prose needs clarification.
        num = r"([+\-−]?\d+(?:\.\d+)?%?)"
        entity = "(" + ENTITY.pattern + ")"
        result = re.fullmatch(
            entity + r"\s+(?:reached|scored|achieved|was|is|had)\s+" + num + r"\.?", value, re.I
        )
        compare = re.fullmatch(
            entity
            + r"\s+\("
            + num
            + r"\)\s+(leads|trails|ties|beats)\s+"
            + entity
            + r"\s+\("
            + num
            + r"\)\.?",
            value,
            re.I,
        )
        if result:
            sub = result[1].casefold()
            if primary and sub != primary or not scalar(result[2], sub):
                return None
        elif compare:
            a, first, verb, b, second = compare.groups()
            if a.casefold() == b.casefold() or (primary and primary not in (a.casefold(), b.casefold())):
                return None
            if not scalar(first, a.casefold()) or not scalar(second, b.casefold()):
                return None
            x, xp = amount(NUMBER.fullmatch(first))
            y, yp = amount(NUMBER.fullmatch(second))
            if (
                xp != yp
                or not {"leads": x > y, "beats": x > y, "trails": x < y, "ties": x == y}[verb.lower()]
            ):
                return None
        elif copied is not None and (not primary or primary in named(quotes[copied])):
            if re.search(
                r"(?i)\b(?:zero|one|two|three|four|five|six|seven|eight|nine|\w+ty|\w+teen|hundred)\s+percent\b",
                value,
            ):
                return None
            if NUMBER.search(value) and primary and (named(value) or [primary])[0] != primary:
                return None
            if re.search(r"\d", value) and value != quotes[copied] and len(set(named(quotes[copied]))) > 1:
                return None
            proof.append(copied)
        else:
            return None
    indices = sorted(set(proof))
    return {
        "label": "Copied from evidence" if copied in indices else "AI wording or conversion",
        "quotes": indices,
    }
