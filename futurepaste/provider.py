"""Provider boundary. No filesystem, application database or document access."""

import json
import re
from typing import Protocol
from urllib.parse import urlsplit

import httpx

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
MODEL = "gemini-helium"
TOKENROUTER = "https://api.tokenrouter.com/v1"
TOKENROUTER_MODEL = "deepseek/deepseek-v4.1-flash-1214-free"
THINKING_LEVELS = ("minimal", "low", "medium", "high", "xhigh")
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "requirements": {"type": "array", "items": {"type": "string"}},
        "concepts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["subject", "requirements", "concepts"],
    "additionalProperties": False,
}
MATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {
            "type": "string",
            "enum": ["unrelated", "draft", "partial", "conflict", "uncertain", "final", "corrected"],
        },
        "reason": {"type": "string"},
        "quotes": {"type": "array", "items": {"type": "string"}},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"slot": {"type": "integer"}, "value": {"type": "string"}},
                "required": ["slot", "value"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["status", "reason", "quotes", "changes"],
    "additionalProperties": False,
}


class Provider(Protocol):
    name: str
    model: str
    configured: bool

    def check_payload(self, payload: str) -> None: ...
    def complete(self, system: str, payload: str) -> dict: ...


class ProviderError(RuntimeError):
    pass


def rate_limit(response):
    """Interpret known conditions without logging raw gateway responses."""
    body = bytearray()
    for chunk in response.iter_bytes(chunk_size=4096):
        body.extend(chunk)
        if len(body) >= 16384:
            break
    reason = body.decode("utf8", "replace").casefold()
    if any(w in reason for w in ("balance", "insufficient credit", "recharge", "top up")):
        detail = "The provider reports an account balance constraint."
    elif any(w in reason for w in ("capacity", "overload", "channel", "unavailable", "busy")):
        detail = "The provider reports limited model availability."
    elif any(w in reason for w in ("daily", "per day", "quota")):
        detail = "The provider reports a quota limit."
    else:
        detail = "The provider is limiting requests."
    delay = response.headers.get("Retry-After", "").strip()
    if not (delay.isdigit() and 0 < int(delay) < 3600):
        match = re.search(r"retry in (\d+(?:\.\d+)?)\s*s", reason)
        if match:
            delay = str(int(float(match.group(1)) + 0.999))
        else:
            try:
                error = json.loads(body.decode("utf8", "replace")).get("error", {})
                for item in error.get("details", []):
                    candidate = item.get("retryDelay", "") if isinstance(item, dict) else ""
                    if isinstance(candidate, str) and re.fullmatch(r"\d+(?:\.\d+)?s", candidate):
                        delay = str(int(float(candidate[:-1]) + 0.999))
                        break
            except (ValueError, TypeError, AttributeError):
                pass
        if not (delay.isdigit() and 0 < int(delay) < 3600):
            delay = ""
    guidance = (
        f"Retry in {delay} seconds."
        if delay.isdigit() and 0 < int(delay) < 3600
        else "Check provider limits before retrying."
    )
    return ProviderError(f"HTTP 429. {detail} {guidance}")


class ChatCompletions:
    def __init__(self, key, model=TOKENROUTER_MODEL, base_url=TOKENROUTER, transport=None):
        url = urlsplit(base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Choose an HTTPS API base without credentials.")
        self.name = url.hostname
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = key
        self.configured = bool(key and model)
        self._transport = transport

    def check_payload(self, payload):
        if self._key and (self._key in payload or json.dumps(self._key)[1:-1] in payload):
            raise ProviderError("A credential was found. Remove it before retrying.")

    def complete(self, system, payload):
        if not self.configured:
            raise ProviderError("No API key configured.")
        self.check_payload(payload)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": payload}]
        req = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        parts = []
        done = False
        try:
            with httpx.Client(
                transport=self._transport, timeout=60, trust_env=False, follow_redirects=False
            ) as client:
                with client.stream(
                    "POST", self._url, json=req, headers={"Authorization": "Bearer " + self._key}
                ) as response:
                    if response.status_code == 429:
                        raise rate_limit(response)
                    response.raise_for_status()
                    size = 0
                    for line in response.iter_lines():
                        size += len(line)
                        if size > 1_000_000:
                            raise ProviderError("Response exceeded the local size limit.")
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            done = True
                            break
                        chunk = json.loads(data)
                        if "error" in chunk:
                            raise ProviderError("The provider reported a streaming error.")
                        if choices := chunk.get("choices"):
                            choice = choices[0]
                            if choice.get("finish_reason") not in (None, "stop"):
                                raise ProviderError("Incomplete or refused response.")
                            content = choice.get("delta", {}).get("content")
                            if content:
                                parts.append(content)
            raw = "".join(parts).strip()
            if not done or len(raw) > 32000 or self._key in raw:
                raise ProviderError("Incomplete or unsafe provider output.")
            if raw.startswith("```json") and raw.endswith("```"):
                raw = raw[7:-3].strip()
            parsed = json.loads(raw)
            self.check_payload(json.dumps(parsed))
            return parsed
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Provider returned HTTP {exc.response.status_code}. Check settings and retry."
            ) from None
        except (httpx.HTTPError, TypeError, ValueError, KeyError, IndexError, AttributeError):
            raise ProviderError("Provider unavailable or response invalid. Retry when ready.") from None


class Gemini:
    """Native Google AI Studio generateContent adapter with structured JSON output."""

    def __init__(self, key, model=MODEL, base_url=GEMINI_BASE, thinking_level="low", transport=None):
        url = urlsplit(base_url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Choose an HTTPS API base without credentials.")
        if not model or not all(c.isalnum() or c in "-._" for c in model):
            raise ValueError("Choose a valid Gemini model identifier.")
        if thinking_level not in THINKING_LEVELS:
            raise ValueError("Choose a supported Gemini thinking level.")
        self.name = "Google AI Studio"
        self.model = model
        self.thinking_level = thinking_level
        self._url = base_url.rstrip("/") + f"/models/{model}:generateContent"
        self._key = key
        self.configured = bool(key and model)
        self._transport = transport
        self.last_usage = {}

    def check_payload(self, payload):
        if self._key and (self._key in payload or json.dumps(self._key)[1:-1] in payload):
            raise ProviderError("A credential was found. Remove it before retrying.")

    def complete(self, system, payload):
        if not self.configured:
            raise ProviderError("No API key configured.")
        self.check_payload(payload)
        self.last_usage = {}
        try:
            data = json.loads(payload)
        except ValueError:
            raise ProviderError("Provider unavailable or response invalid. Retry when ready.") from None
        schema = MATCH_SCHEMA if isinstance(data, dict) and "source" in data else PLAN_SCHEMA
        req = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": payload}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "maxOutputTokens": 8192,
                "thinkingConfig": {"thinkingLevel": self.thinking_level},
            },
        }
        try:
            with httpx.Client(
                transport=self._transport, timeout=90, trust_env=False, follow_redirects=False
            ) as client:
                response = client.post(
                    self._url,
                    json=req,
                    headers={"x-goog-api-key": self._key, "Content-Type": "application/json"},
                )
                if response.status_code == 429:
                    raise rate_limit(response)
                response.raise_for_status()
                if len(response.content) > 1_000_000:
                    raise ProviderError("Response exceeded the local size limit.")
                body = response.json()
            if not isinstance(body, dict):
                raise ProviderError("Provider unavailable or response invalid. Retry when ready.")
            self.last_usage = body.get("usageMetadata") or {}
            feedback = body.get("promptFeedback") or {}
            candidates = body.get("candidates") or []
            if feedback.get("blockReason") or not candidates:
                raise ProviderError("Incomplete or refused response.")
            candidate = candidates[0]
            if candidate.get("finishReason") != "STOP":
                raise ProviderError("Incomplete or refused response.")
            parts = (candidate.get("content") or {}).get("parts") or []
            raw = "".join(
                part["text"]
                for part in parts
                if isinstance(part, dict) and part.get("thought") is not True and isinstance(part.get("text"), str)
            ).strip()
            if len(raw) > 32000 or self._key in raw:
                raise ProviderError("Incomplete or unsafe provider output.")
            if raw.startswith("```json") and raw.endswith("```"):
                raw = raw[7:-3].strip()
            parsed = json.loads(raw)
            self.check_payload(json.dumps(parsed))
            return parsed
        except ProviderError:
            raise
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"Provider returned HTTP {exc.response.status_code}. Check settings and retry."
            ) from None
        except (httpx.HTTPError, TypeError, ValueError, KeyError, IndexError, AttributeError):
            raise ProviderError("Provider unavailable or response invalid. Retry when ready.") from None
