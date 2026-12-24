"""Offline checks for the Gemini provider boundary. No network calls."""

import json

import httpx
import pytest

from futurepaste.provider import Gemini, ProviderError


def mock_reply(parts, **extra):
    return httpx.Response(
        200,
        json={
            "candidates": [{"finishReason": "STOP", "content": {"parts": parts}}],
            "usageMetadata": {"totalTokenCount": 42, "thoughtsTokenCount": 7},
            **extra,
        },
    )


def test_native_request_uses_schema_and_ignores_thoughts():
    seen = {}

    def handle(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["authorization"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        answer = {"subject": "Final score", "requirements": ["Final test result"], "concepts": ["accuracy"]}
        return mock_reply([{"text": "private reasoning", "thought": True}, {"text": json.dumps(answer)}])

    provider = Gemini("synthetic-gemini-key", transport=httpx.MockTransport(handle))
    payload = {"instruction": "Show the final score.", "outputs": [{"slot": 1, "format": "Value"}]}
    assert provider.complete("Plan only.", json.dumps(payload)) == {
        "subject": "Final score",
        "requirements": ["Final test result"],
        "concepts": ["accuracy"],
    }
    assert seen["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-helium:generateContent"
    )
    assert seen["key"] == "synthetic-gemini-key" and seen["authorization"] is None
    body = seen["body"]
    assert body["systemInstruction"] == {"parts": [{"text": "Plan only."}]}
    assert body["contents"] == [{"role": "user", "parts": [{"text": json.dumps(payload)}]}]
    config = body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["thinkingConfig"] == {"thinkingLevel": "low"}
    assert config["responseJsonSchema"]["required"] == ["subject", "requirements", "concepts"]
    assert provider.last_usage == {"totalTokenCount": 42, "thoughtsTokenCount": 7}


def test_match_request_selects_match_schema():
    seen = {}

    def handle(request):
        seen["body"] = json.loads(request.content)
        answer = {"status": "unrelated", "reason": "No relevant result.", "quotes": [], "changes": []}
        return mock_reply([{"text": json.dumps(answer)}])

    provider = Gemini("synthetic-gemini-key", thinking_level="medium", transport=httpx.MockTransport(handle))
    payload = {"instruction": "Show the result.", "outputs": [], "source": "Unrelated text."}
    assert provider.complete("Match only.", json.dumps(payload))["status"] == "unrelated"
    config = seen["body"]["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingLevel": "medium"}
    assert config["responseJsonSchema"]["properties"]["status"]["enum"][-1] == "corrected"


def test_rate_limit_keeps_provider_body_and_key_private():
    def handle(request):
        return httpx.Response(429, headers={"Retry-After": "45"}, json={"error": "Untrusted body"})

    provider = Gemini("synthetic-gemini-key", transport=httpx.MockTransport(handle))
    with pytest.raises(ProviderError, match="Retry in 45 seconds") as error:
        provider.complete("instruction", "{}")
    assert "Untrusted" not in str(error.value)
    assert "synthetic-gemini-key" not in str(error.value)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}),
        mock_reply([{"text": "{}"}], candidates=[{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]),
        mock_reply([{"text": "not json"}]),
    ],
)
def test_refused_incomplete_or_invalid_output_is_rejected(response):
    provider = Gemini("synthetic-gemini-key", transport=httpx.MockTransport(lambda request: response))
    with pytest.raises(ProviderError) as error:
        provider.complete("instruction", "{}")
    assert "synthetic-gemini-key" not in str(error.value)


def test_unconfigured_provider_and_credential_payload_are_blocked():
    provider = Gemini("")
    assert not provider.configured
    with pytest.raises(ProviderError, match="No API key"):
        provider.complete("instruction", "{}")
    provider = Gemini("synthetic-gemini-key")
    with pytest.raises(ProviderError, match="credential"):
        provider.complete("instruction", json.dumps({"source": "synthetic-gemini-key"}))
