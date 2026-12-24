"""The copied words can be real even when the proposed attribution is wrong."""

import pytest

from futurepaste.intelligence import extract, validate_match

DATE = "What is the confirmed launch date of Atlas?"
SCORE = "Report Model B test accuracy."
COMPARE = SCORE + " Compare it with Model A."


def assess(request, source, value, quote=None, fmt=""):
    return validate_match(
        dict(
            status="final", quotes=[quote or source], reason="Synthetic", changes=[dict(slot=1, value=value)]
        ),
        source,
        [dict(anchor="answer", format=fmt)],
        request=request,
    )


@pytest.mark.parametrize(
    "source",
    [
        "Atlas launch is pending. Borealis launches on May 8.",
        "Atlas is pending, but Borealis launches on May 8.",
        "Atlas will not launch on May 8.",
        "Atlas release pending.\nLaunch date: May 8",
        '  "product": "Atlas",\n  "backup_launch_date": "May 8"',
        '  "product": "Atlas",\n  "product": "Borealis",\n  "launch_date": "May 8"',
        '  "product": "Atlas"\n},\n{\n  "launch_date": "May 8"',
    ],
)
def test_date_requires_the_requested_record(source):
    for request in (DATE, "Give the confirmed Atlas launch date."):
        state, changes, quotes, reason = assess(request, source, "May 8")
        assert (state, changes, quotes) == ("uncertain", {}, [source.strip()])
        assert "date" in reason.lower() or "caveat" in reason.lower()


@pytest.mark.parametrize(
    "source",
    [
        "Atlas will launch on May 8.",
        "The confirmed launch date of Atlas is May 8.",
        '  "product": "Atlas",\n  "confirmed_launch_date": "May 8",\n  "status": "approved"',
        "Product: Atlas\nLaunch date: May 8",
        "Atlas launch moved from May 1 to May 8.",
    ],
)
def test_direct_and_structured_dates_still_work(source):
    assert assess(DATE, source, "May 8")[1] == {"answer": "May 8"}


def test_selected_excerpt_cannot_join_separate_records():
    text = '  "product": "Atlas",\n},\n{\n  "launch_date": "May 8"'
    excerpt = extract(text, DATE, {"concepts": ["Atlas", "launch"]}, 300)
    assert assess(DATE, excerpt, "May 8")[0] == "uncertain"


@pytest.mark.parametrize(
    "request_text,source,answer",
    [
        (SCORE, "Model B had no result. Overall accuracy was 94%.", "94%"),
        (SCORE, "Model B is pending. Accuracy for the group was 94%.", "94%"),
        (SCORE, "Model B scored 94% on training.", "94%"),
        (COMPARE, "Model B 94%. Model C 91%.", "Model B (94%) leads Model C (91%)."),
        (
            "Compare Model B latency to Model A latency.",
            "Model B latency 5 ms. Model A latency 9 ms.",
            "Model B (5) trails Model A (9).",
        ),
    ],
)
def test_reject_unbound_metrics_and_wrong_comparisons(request_text, source, answer):
    assert assess(request_text, source, answer)[:2] == ("uncertain", {})


def test_comparison_must_also_respect_the_destination_format():
    assert assess(
        SCORE, "Model B 94%. Model C 91%.", "Model B (94%) leads Model C (91%).", fmt="Compare with Model A."
    )[:2] == ("uncertain", {})


def test_no_quoted_date_can_hide_a_conflict_in_the_same_record():
    quote = '"product": "Atlas",\n  "confirmed_launch_date": "May 8"'
    source = quote + ',\n  "backup_launch_date": "May 9"'
    assert assess(DATE, source, "May 8", quote)[0] == "uncertain"


@pytest.mark.parametrize("event", ["training starts", "opens for testing", "has a planning meeting"])
def test_right_project_but_unrelated_event_is_held(event):
    assert assess(DATE, f"Atlas {event} on May 8.", "May 8")[0] == "uncertain"


@pytest.mark.parametrize(
    "metric,ready",
    [
        ("test_accuracy", True),
        ("validation_accuracy", False),
        ("test_precision", False),
        ("previous_accuracy", False),
    ],
)
def test_keep_subject_and_metric_in_adjacent_fields(metric, ready):
    source = f'"model": "Model B",\n  "{metric}": "94%"'
    assert bool(assess(SCORE, source, "94%")[1]) == ready


@pytest.mark.parametrize(
    "caption,allowed",
    [
        ("Approved Atlas chart for April.", True),
        ("Correction to the approved Atlas chart. Replaces the earlier chart.", False),
        ("Correction to approved Atlas chart.", False),
        ("Atlas chart replaces the approved chart.", False),
        ("Correction. The new Atlas chart is approved and final.", True),
        ("Approved replacement Atlas chart.", True),
        ("Atlas chart awaiting review.", False),
        ("The Atlas chart has not been approved.", False),
    ],
)
def test_picture_approval_must_belong_to_the_new_image(caption, allowed):
    state, changes, *_ = validate_match(
        dict(
            status="corrected",
            quotes=[caption],
            reason="Synthetic",
            changes=[dict(slot=1, value="[picture]")],
        ),
        caption,
        [dict(anchor="frame", kind="picture")],
        "digest",
        request="Insert the approved Atlas chart.",
    )
    assert bool(changes) == allowed
    if not allowed:
        assert state == "uncertain"
