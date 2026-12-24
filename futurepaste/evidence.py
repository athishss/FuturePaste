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


COMPARATOR = re.compile(
    r"(?i)\b(?:compare(?:d)?"
    r"(?:\s+(?:it|them|this|that|these|those|the\s+(?:models?|results?|scores?|values?)))?"
    r"\s+(?:to|with|against)|versus|vs\.?|relative to|against|in comparison (?:to|with))\s+(?:the\s+)?$"
)
METRIC = re.compile(
    r"(?i)\b(?:accuracy|precision|recall|sensitivity|specificity|loss|latency|throughput|revenue|profit|revenue growth|cost|margin)\b"
)
DENIAL = re.compile(
    r"(?i)\b(?:did(?:n't| not)|does(?:n't| not)|never|has(?:n't| not)|haven't|cannot|failed to|fell short of|wasn't|isn't|was not|is not|not yet|no longer|not (?:reach|achieve|score|submitted|available|launch|scheduled|on|approved|confirmed)|won't|will not|(?:ignore|disregard|discard|retract) (?:this|that|the (?:previous|above)) (?:value|result|score|figure|number)|incorrect|invalid|retracted)\b"
)
NAME = re.compile(r"\b[A-Z][a-z]{1,}\b")
NAME_STOP = set(
    "report update show display give use when after before for the as insert find include return what accuracy percentage date final score result latest get confirmed launch event team model group project test compare compared validation rate name title release".split()
) | {m.lower() for m in MONTHS}


def primary_subject(request):
    mentions = list(ENTITY.finditer(request))
    if not mentions:
        mentions = [
            m
            for m in NAME.finditer(request)
            if m[0].lower() not in NAME_STOP
            and (
                re.match(
                    r"(?i)(?:['’]s\b|\s+(?:score|accuracy|result|grade|date|launch|release|ship|deadline)\b)",
                    request[m.end() :],
                )
                or re.search(r"(?i)\b(?:for|by|about|of|report|show|give|update)\s+$", request[: m.start()])
            )
        ]
    main = {m[0].casefold() for m in mentions if not COMPARATOR.search(request[: m.start()])}
    if len(main) == 1:
        return next(iter(main))
    if len(mentions) == 1:
        return mentions[0][0].casefold()
    return None


def subjects_in(text, subject):
    if subject and not ENTITY.fullmatch(subject):
        return list(re.finditer(r"\b" + re.escape(subject) + r"\b", text, re.I))
    return list(ENTITY.finditer(text))


FIELD_LINE = re.compile(r"""[ \t]*["']?([\w -]+)["']?[ \t]*:[ \t]*["']?([^"'\n,{}]+?)["']?,?[ \t]*""")
SECONDARY = re.compile(
    r"(?i)\b(?:backup|alternative|proposed|tentative|previous|original|cancelled|canceled|pending)\b"
)


LAUNCH_EVENT = re.compile(
    r"(?i)\b(?:launch(?:ed|es|ing)?|release[ds]?|ships?|shipped|roll[ -]?out|(?:go|goes|went) live)\b"
)


def dated_clauses(quote, subject, request):
    """Accept prose in its own clause, or two consecutive fields in one record."""
    launch = subject and LAUNCH_EVENT.search(request)
    lines = quote.splitlines()
    for index, line in enumerate(lines):
        for clause in CLAUSE.split(line):
            if launch and not LAUNCH_EVENT.search(clause.replace("_", " ")):
                continue
            if not subject:
                yield clause
                continue
            names = {m[0].casefold() for m in subjects_in(clause, subject)}
            if names == {subject}:
                if not ENTITY.fullmatch(subject):
                    others = {m[0].casefold() for m in NAME.finditer(clause)} - NAME_STOP - {subject}
                    if others:
                        continue
                if not SECONDARY.search(clause.replace("_", " ")):
                    yield clause
        if index == 0:
            continue
        owner = FIELD_LINE.fullmatch(lines[index - 1])
        field = FIELD_LINE.fullmatch(line)
        if not owner or not field or owner[2].strip().casefold() != subject:
            continue
        key = field[1].replace("_", " ").replace("-", " ")
        if (
            re.search(r"(?i)\b(?:date|launch|deadline|release|day)\b", key)
            and (not launch or LAUNCH_EVENT.search(key))
            and not SECONDARY.search(key)
            and (DAY.fullmatch(field[2]) or ISO.fullmatch(field[2]))
            and len(set(dates(quote))) == 1
        ):
            yield field[2]


def genuine_quotes(quotes, source):
    """Verify boundaries against locally parsed text, including for saved previews."""
    for q in quotes:
        if not q or q not in source:
            return False
        left = r"(?<![\d.,+\-−])" if q[0].isdigit() else ""
        right = r"(?!\d|[.,]\d|%|\s+percent\b)" if q[-1].isdigit() else ""
        if (left or right) and not re.search(left + re.escape(q) + right, source, re.I):
            return False
    return True


def date_conflict(quotes, source):
    # A quote ending before the next key can hide a second date in the same record.
    for q in quotes:
        if not (DAY.search(q) or ISO.search(q)) or "\n" not in q or ":" not in q:
            continue
        start = source.find(q)
        end = start + len(q)
        before = max(source.rfind(sep, 0, start) for sep in ("{", "}", "\n\n"))
        after = min(
            (i for sep in ("{", "}", "\n\n") if (i := source.find(sep, end)) >= 0), default=len(source)
        )
        if len(set(dates(source[before + 1 : after]))) > 1:
            return True
    return False


def picture_approval(request, quotes, source):
    """When approval is requested, evidence about an earlier picture is insufficient."""
    if not re.search(r"(?i)\bapproved\b", request):
        return True
    if re.search(r"(?i)\b(?:not (?:yet |been )?approved|unapproved|pending|awaiting)\b", source):
        return False
    cited = "\n".join(quotes)
    if not re.search(r"(?i)\bapproved\b", cited):
        return False
    if not re.search(
        r"(?i)\b(?:correct\w*|replac\w*|revised|supersed\w*|earlier|previous|old|original)\b", source
    ):
        return True
    # "Correction to the approved chart" names the old item. Require
    # approval of the replacement itself in a single cited statement.
    return any(
        re.search(r"(?i)\bapproved (?:new|replacement|revised|corrected)\b", clause)
        or re.search(
            r"(?i)\b(?:new|replacement|revised|corrected)\b.{0,160}\b(?:is|was|has been) approved\b", clause
        )
        for clause in CLAUSE.split(cited)
    )


def current_dates(clause):
    # An explicit move resolves an old and new date. Bare alternatives stay ambiguous.
    pattern = r"(?i)\b(?:moved|changed|rescheduled|shifted|postponed|delayed)\s+from\s+(.+?)\s+to\s+(.+)"
    change = re.search(pattern, clause)
    if change and len(list(dates(change[1]))) == 1:
        clause = change[2]
    yield from dates(clause)


def caveat(text, status):
    # Ignore an explicitly historical caveat only if a later correction is itself unqualified.
    if status == "corrected":
        revision = REVISION.search(text)
        if revision and PAST.search(text[: revision.start()]):
            text = text[revision.start() :]
    return bool(WARN.search(text) or DENIAL.search(text))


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


def numeric_clauses(evidence, subject):
    """Keep adjacent metric fields usable without pairing unrelated prose."""
    lines = evidence.splitlines()
    for i, line in enumerate(lines):
        if i and subject:
            owner = FIELD_LINE.fullmatch(lines[i - 1])
            field = FIELD_LINE.fullmatch(line)
            if owner and owner[2].strip().casefold() == subject and field and NUMBER.fullmatch(field[2]):
                key = field[1].replace("_", " ").replace("-", " ")
                if METRIC.search(key) and not SECONDARY.search(key):
                    yield f"{owner[2]} {key}: {field[2]}"
                    continue
        yield from CLAUSE.split(line)


def supported_number(want, evidence, subject, context):
    """Keep subjects paired with values even when both appear in one quoted sentence."""
    found = set()
    metrics = {
        m[0].lower()
        for m in METRIC.finditer(re.split(r"(?i)\b(?:reject|exclude|ignore|instead of)\b", context)[0])
    }
    person = subject and not ENTITY.fullmatch(subject)
    clauses = list(numeric_clauses(evidence, subject))
    for index, clause in enumerate(clauses):
        if re.search(r"(?i)\btest\b", context) and re.search(
            r"(?i)\b(?:validation|training|calibration)\b", clause
        ):
            continue
        entities = subjects_in(clause, subject)
        if subject and (
            entities and subject not in {e[0].casefold() for e in entities} or person and not entities
        ):
            continue
        if person and any(m[0].casefold() not in NAME_STOP | {subject} for m in NAME.finditer(clause)):
            continue
        clause_metrics = list(METRIC.finditer(clause))
        clean = DAY.sub(lambda m: " " * len(m[0]), ISO.sub(" " * 10, clause))
        for m in NUMBER.finditer(clean):
            if any(e.start() <= m.start() < e.end() for e in entities):
                continue
            if re.search(
                r"(?i)\b(?:not|except|rather than|instead of|formerly|previously)\s*$", clause[: m.start()]
            ):
                continue
            if metrics and clause_metrics:
                prior = [e for e in clause_metrics if e.end() <= m.start()]
                label = prior[-1] if prior else clause_metrics[0]
                if label[0].lower() not in metrics:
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
            elif subject:
                # A chart caption can name its subject immediately before
                # the metric. Do not inherit it from arbitrary earlier prose.
                heading = clauses[index - 1] if index else ""
                if (
                    not re.fullmatch(
                        r"(?i)(?:correction to the )?" + re.escape(subject) + r" (?:chart|figure|table)[.:]?",
                        heading.strip(),
                    )
                    or not clause_metrics
                    or len(set(named(evidence))) != 1
                ):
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
    primary = primary_subject(request)
    if any(caveat(q, "corrected") for q in quotes):
        return None
    if (
        not primary
        and len(set(named(request))) > 1
        and (NUMBER.fullmatch(value) or DAY.fullmatch(value) or ISO.fullmatch(value))
    ):
        return None
    proof = []

    def scalar(token, subject):
        want = amount(NUMBER.fullmatch(token))
        options = []
        for i, q in enumerate(quotes):
            if subject and not any(e[0].casefold() == subject for e in subjects_in(q, subject)):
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
        if re.search(r"(?i)\b(?:status|name|title|accuracy|percentage|score)\b", request) and not re.search(
            r"(?i)\b(?:date|when|day)\b", request
        ):
            return None
        parsed = list(dates(value))
        if not parsed:
            return None
        y, m, d = parsed[0]
        possible = set()
        for i, q in enumerate(quotes):
            for clause in dated_clauses(q, primary, request):
                for yy, mm, dd in current_dates(clause):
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
            + r"\)\s+(leads|trails|ties|beats|outperforms|matches)\s+"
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
            pair = {a.casefold(), b.casefold()}
            if len(pair) != 2 or not set(named(request + " " + fmt)) <= pair:
                return None
            # Ranking ambiguous metrics by the larger number can reverse the conclusion.
            if verb.lower() not in ("ties", "matches") and re.search(
                r"(?i)\b(?:cost|latency|loss|error|time|duration)\b", context
            ):
                return None
            if not scalar(first, a.casefold()) or not scalar(second, b.casefold()):
                return None
            x, xp = amount(NUMBER.fullmatch(first))
            y, yp = amount(NUMBER.fullmatch(second))
            if (
                xp != yp
                or not {
                    "leads": x > y,
                    "beats": x > y,
                    "trails": x < y,
                    "ties": x == y,
                    "outperforms": x > y,
                    "matches": x == y,
                }[verb.lower()]
            ):
                return None
        elif copied is not None:
            if primary:
                copied = next(
                    (
                        i
                        for i, q in enumerate(quotes)
                        if any(
                            value in clause
                            and {m[0].casefold() for m in subjects_in(clause, primary)} == {primary}
                            for clause in CLAUSE.split(q)
                        )
                    ),
                    None,
                )
                if copied is None:
                    return None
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
