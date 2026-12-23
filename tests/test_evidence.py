"""Labelled local acceptance tests with supplied decisions. No inference or network."""

import json
from pathlib import Path

import pytest

from futurepaste import intelligence as ai
from futurepaste.provider import ProviderError

CASES = json.loads((Path(__file__).with_name("data") / "evidence.json").read_text(encoding="utf-8"))


def evaluate(case):
    source = case["source"]
    try:
        ai.encode({"source": source}, 4000)
    except ProviderError:
        return False
    if ai.COMMAND.search(source):
        return False
    decision = dict(
        status=case["status"],
        quotes=[source],
        reason="Synthetic proposal",
        changes=[dict(slot=1, value=case["value"])],
    )
    result = ai.validate_match(decision, source, [dict(anchor="x")], request=case["request"])
    return bool(result[1])


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_review_boundary(case):
    assert evaluate(case) == case["ready"]


def test_a_forged_quote_or_a_score_without_its_subject_cannot_pass():
    text = "Model A 91%. Model B 94%."
    for q in ["Model B 91%", "91%", "Model A 91%"]:
        verdict = dict(status="final", quotes=[q], reason="claimed", changes=[dict(slot=1, value="91%")])
        assert (
            ai.validate_match(verdict, text, [dict(anchor="x")], request="Model B test accuracy")[0]
            == "uncertain"
        )


def test_benign_urls_do_not_exempt_local_paths_or_secrets():
    for suffix in ["/Users/test/file.txt", "C:/Users/test/report", "/tmp/local.txt", "api_key=example"]:
        with pytest.raises(ProviderError):
            ai.encode({"source": "https://example.org/users/demo " + suffix}, 3000)


@pytest.mark.parametrize(
    "source,value,req",
    [
        ("The test accuracy is 94% or 89%.", "94%", "Test accuracy"),
        ("Model B validation score 94%.", "94%", "Model B test result"),
        ("May 8 or May 9.", "May 8", "Event date"),
        ("Team Blue May 8. Team Red May 9.", "May 8", "Team Red date"),
        ("Launch on May 8.", "8", "Launch date"),
    ],
)
def test_unresolved_evidence(source, value, req):
    assert not evaluate(dict(source=source, value=value, request=req, status="final"))


def test_a_number_fragment_cannot_be_used_as_a_quote():
    decision = dict(status="final", quotes=["94%"], reason="Synthetic", changes=[dict(slot=1, value="94%")])
    assert (
        ai.validate_match(decision, "Received 194%.", [dict(anchor="x")], request="Rate")[0] == "uncertain"
    )
