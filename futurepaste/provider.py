"""Provider boundary. No filesystem, application database or document access."""

import json
from typing import Protocol
from urllib.parse import urlsplit

import httpx

TOKENROUTER = "https://api.tokenrouter.com/v1"
MODEL = "deepseek/deepseek-v4.1-flash-1214-free"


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
        detail = "The gateway reports an account balance constraint."
    elif any(w in reason for w in ("capacity", "overload", "channel", "unavailable", "busy")):
        detail = "The gateway reports limited model availability."
    elif any(w in reason for w in ("daily", "per day", "quota")):
        detail = "The gateway reports a quota limit."
    else:
        detail = "The gateway is limiting requests."
    delay = response.headers.get("Retry-After", "")
    guidance = (
        f"Retry in {delay} seconds."
        if delay.isdigit() and len(delay) < 8
        else "Check provider limits before retrying."
    )
    return ProviderError(f"HTTP 429. {detail} {guidance}")


class ChatCompletions:
    def __init__(self, key, model=MODEL, base_url=TOKENROUTER, transport=None):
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
