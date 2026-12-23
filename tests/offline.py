"""Synthetic streaming transport for offline tests only. No production fallback."""

import json
from pathlib import Path

import httpx

from futurepaste.provider import ChatCompletions


class Offline:
    def __init__(self):
        self.calls = []
        self.override = None
        self.client = ChatCompletions(
            "synthetic-test-key",
            model="offline-fixture",
            base_url="https://test.invalid/v1",
            transport=httpx.MockTransport(self.handle),
        )

    def handle(self, request):
        body = json.loads(request.content)
        assert str(request.url) == "https://test.invalid/v1/chat/completions"
        assert body["model"] == "offline-fixture"
        assert body["stream"] and body["stream_options"]["include_usage"]
        payload = json.loads(body["messages"][1]["content"])
        self.calls.append(payload)
        answer = self.override(payload) if self.override else self.reply(payload)
        content = json.dumps(answer)
        lines = [{"choices": [{"delta": {"role": "assistant"}}]}]
        for chunk in [content[:13], content[13:]]:
            lines.append({"choices": [{"delta": {"content": chunk}}]})
        lines.extend([{"choices": [{"delta": {}, "finish_reason": "stop"}]}, {"choices": [], "usage": {}}])
        return httpx.Response(
            200, content="".join("data: " + json.dumps(m) + "\n\n" for m in lines) + "data: [DONE]\n\n"
        )

    def reply(self, payload):
        source = payload.get("source")
        atlas = "Atlas" in payload["instruction"]
        if source is None:
            return {
                "subject": "Release date" if atlas else "Final test accuracy",
                "requirements": ["Confirmed launch" if atlas else "Final test results, not validation"],
                "concepts": ["Atlas", "release", "launch"]
                if atlas
                else ["model", "accuracy", "held-out", "evaluation", "score"],
            }
        state = "final"
        if "validation" in source:
            state = "draft"
        elif "waiting" in source:
            state = "partial"
        elif "Correction" in source:
            state = "corrected"
        elif "practice" in source:
            state = "unrelated"
        value = "May 8" if atlas else "89%" if "89%" in source else "94%"
        examples = {
            "Sentence": "Model B reached " + value,
            "Compare with Model A in a sentence.": (
                "Model B (89%) trails Model A (91%)."
                if value == "89%"
                else "Model B (94%) leads Model A (91%)."
            ),
        }
        changes = (
            [
                {
                    "slot": item["slot"],
                    "value": "[picture]"
                    if item.get("kind") == "picture"
                    else examples.get(item["format"], value),
                }
                for item in payload["outputs"]
            ]
            if state in ("final", "corrected")
            else []
        )
        return dict(status=state, quotes=[source], reason="Synthetic response for testing", changes=changes)


if __name__ == "__main__":
    import secrets
    import sys

    from werkzeug.serving import make_server

    from futurepaste.server import build_app

    key = secrets.token_urlsafe()
    app = build_app(Path(sys.argv[1]) / "test.sqlite", key, Offline().client)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    app.extensions["workspace"].start()
    print(f"http://127.0.0.1:{server.server_port}/#{key}", flush=True)
    server.serve_forever()
