"""Additional adversarial and positive cases, using supplied answers only."""

import pytest

from futurepaste.intelligence import validate_match
from tests.test_evidence import evaluate

SCORES = "Model B 94%. Model A 91%."
TARGET = "Report Model B's accuracy."


@pytest.mark.parametrize(
    "request_text,source,yes,no",
    [
        ("Compared with Model A, report Model B’s accuracy.", SCORES, "94%", "91%"),
        ("Report Model B’s accuracy compared with Model A.", SCORES, "94%", "91%"),
        ("Against Model B, show Model A's accuracy.", SCORES, "91%", "94%"),
        (TARGET, "Correction: Model B is 89%, not 94%", "89%", "94%"),
        ("Report launch date.", "The launch moved from May 8 to May 12", "May 12", "May 8"),
        (
            "Show launch date.",
            "Launch rescheduled from 2027-01-03 to 2027-01-09.",
            "January 9",
            "January 3",
        ),
        (TARGET, "Model B: accuracy 94%, precision 92%, recall 90%", "94%", "92%"),
        ("Give Model B recall.", "Model B: precision 92%, recall 90%, accuracy 94%", "90%", "94%"),
        (
            TARGET,
            SCORES,
            "Model B (94%) outperforms Model A (91%)",
            "Model B (91%) outperforms Model A (94%)",
        ),
        ("Report Ravi's score.", "Asha scored 91. Ravi scored 84.", "84", "91"),
        ("Report the score for Maya.", "Noah earned 8. Maya earned 7.", "7", "8"),
    ],
)
def test_value_attached_to_correct_subject(request_text, source, yes, no):
    for value, expected in [(yes, True), (no, False)]:
        assert evaluate(dict(request=request_text, source=source, value=value, status="final")) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Model B did not reach 94%.",
        "Model B scored 94%. Please ignore that figure.",
        "Model B never scored 94%.",
        "Model B failed to reach 94%.",
        "Model B scored 94%. This result is incorrect.",
        "Model B recall 94%.",
        "Model B is not 94%.",
    ],
)
def test_unsupported_percentage(text):
    assert not evaluate(dict(request=TARGET, source=text, value="94%", status="final"))


def test_missing_person_and_omitted_warning():
    assert not evaluate(
        dict(
            request="Report Ravi's score.",
            source="Asha scored 91. Ravi has not submitted",
            value="91",
            status="final",
        )
    )
    data = dict(
        status="final", reason="test", quotes=["Model B scored 94%."], changes=[dict(slot=1, value="94%")]
    )
    assert (
        validate_match(
            data, "Model B scored 94%. Please ignore that figure.", [dict(anchor="x")], request=TARGET
        )[0]
        == "uncertain"
    )


def test_copied_dates_and_text_cannot_cross_subjects():
    for value in ("May 8", "Draft"):
        assert not evaluate(
            dict(
                request="Update Atlas release status.",
                source="Atlas launch date is May 8. Atlas release status is Confirmed. Mercury release status is Draft.",
                value=value,
                status="final",
            )
        )
