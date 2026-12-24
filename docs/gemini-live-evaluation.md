# FuturePaste · Gemini live evaluation

This record covers 23 December 2026. The [24 December handover](FuturePaste-Handover-2026-12-24.md) includes the subsequent partial results and supersedes the open items below.

## Scope

On 23 December 2026, the project was evaluated against Google AI Studio's native `generateContent` API. The production target is `gemini-helium` with `thinkingLevel: "low"` and JSON Schema structured output.

The harness (`scripts/evaluate_provider.py`) ran the production Flask routes, workspace watcher and worker against synthetic files in temporary workspaces. It checked reservation permissions, interpretation, evidence matching, review, apply, undo, downloads, activity logging, and picture handling. No personal files, owner workspace data, image pixels, or API keys were sent to the provider. Saved request ledgers contain user payloads and responses but no HTTP headers or credentials.

These are small synthetic development checks, not a benchmark. Repeated runs and fixes during the session make an aggregate accuracy percentage misleading.

## Gemini Helium results

| Check | Result |
| --- | --- |
| Linked PowerPoint and Word workflow | **Passed (29 checks)** |
| Provider attempts | 5 total: 4 successful, 1 HTTP 503 retried |
| Successful latency | Median 4,865.5 ms; maximum 4,910.7 ms |
| Token usage (successful calls) | 3,745 total: 3,015 input, 589 output, 141 thought |

The linked run verified that no provider call occurred before permission; a validation-only draft was held without edits; a 94% source filled all five destinations with `Model B (94%) leads Model A (91%).`; a correction produced 89% and `Model B (89%) trails Model A (91%).`; grouped undo restored 94%; a second undo restored both originals byte for byte; and AI activity did not expose the key.

Google then returned HTTP 429 with `RESOURCE_EXHAUSTED`: `generate_content_free_tier_requests`, limit 20, model `gemini-helium`, description “Generate content requests per day limit exceeded on Free Tier,” with a retry delay of about 17 hours 9 minutes. The rejection, launch, picture, and browser cases could not be completed on Helium in this session.

## What the live runs changed

- The matching prompt now states the exact comparison and single-result sentence forms accepted by local validation.
- The comparison parser accepts “Compare it with Model A”; previously it could not identify the primary subject.
- The matching prompt requires each quote to include the subject with its value, not only a value-bearing field.
- The image prompt states that words such as “correction” or “replaces” do not confirm approval of the new picture; explicit approval of the new or replacement picture is required.
- The date verifier accepts a subject and date in adjacent JSON fields or lines when the quote names only the primary subject and contains one date. It still holds quotes with two dates. Two regression tests cover this.
- The AI settings dialog now refers to `Configure Gemini.cmd` instead of the removed TokenRouter launcher.
- The evaluation harness accepts `--model`, retries transient 5xx responses up to eight attempts with capped backoff, and does not retry a daily quota 429 that has no short retry delay.
- Picture undo compares Office package entries rather than raw ZIP bytes. A newly added media entry receives a new ZIP timestamp on each render, while all entry names and contents are identical.

## Other free-tier models after the Helium quota

Google's daily free limit is per model, so the remaining cases were exercised with other free-tier models on the same key. These runs test the application workflow, not Helium's quality.

| Model and thinking | Outcome |
| --- | --- |
| `gemini-3.5-flash-lite`, `low` | Rejections **passed** (4 checks; 6 attempts: 5 successful, 1 HTTP 503). Launch and pictures failed at this level: the launch quote omitted the subject, and pictures twice treated the unclear replacement as approved. |
| `gemini-3.5-flash-lite`, `high` | Launch **passed** (3 checks; 8 attempts: 3 successful, 5 HTTP 503). Pictures **passed** (9 checks; 8 attempts: 4 successful, 4 HTTP 503): initial chart, approval, download, holding the unclear replacement as `uncertain` with no changes, the explicitly approved correction, and undo restoring the earlier picture digest and every package entry. |
| `gemini-4-hydrogen`, `low` | Launch **passed** (3 checks; 6 attempts: 3 successful, 3 HTTP 503). Pictures then received HTTP 429 quota limit after the interpretation call; that model's free daily quota was exhausted. |
| `gemini-3.8-flash`, `low` | Not usable in this window: 4 HTTP 503 responses, and a direct probe timed out. |
| `gemini-3.6-flash`, `low` | Not usable in this window: 3 HTTP 503 responses and 1 unavailable/invalid response. |

## Live browser check

A separate headless Chrome run used the production app, watcher, worker, review, approval, and download flow in an isolated temporary workspace with `gemini-3.5-flash-lite` at `high` thinking.

- The browser check **passed**. AI activity recorded 4 attempts: 2 successful and 2 HTTP 503 failures that were retried from the UI.
- The synthetic `first.txt` source proposed 94% for both linked text destinations. The comparison destination stayed held because the model quoted only the Model B sentence. After approval, the downloaded PowerPoint opened with `Model B reached 94%.` in both locations.
- AI activity did not contain a Google API key pattern.

## Evidence

The local evidence is under the ignored `tmp/` directory:

- `tmp/gemini-live-linked-pass-results.json` and `tmp/gemini-live-linked-pass.jsonl`: Helium linked pass and calls.
- `tmp/gemini-live-flash-rejections-results.json` and `.jsonl`: Flash-Lite low rejection pass.
- `tmp/gemini-live-flash-high-pictures-pass-results.json` and `.jsonl`: Flash-Lite high picture pass.
- `tmp/gemini-live-hydrogen-launch-pass-results.json` and `.jsonl`: Hydrogen launch pass.
- `tmp/gemini-live-browser.pptx`, `tmp/gemini-live-browser-review.png`, and `tmp/gemini-live-browser-activity.png`: browser check artifacts.
- A minimal quota probe (`tmp/quota_probe.py`) produced the recorded Helium 429 quota message.

The owner's key is stored only in the Windows DPAPI-protected `%LOCALAPPDATA%\FuturePaste\gemini.dpapi` file and is not in the repository or these ledgers.

## Still unverified

- Gemini Helium has not yet run the rejection, launch, picture, or browser cases because its free daily quota was exhausted. After the quota resets or paid-tier billing is enabled, rerun these cases with `--model gemini-helium`.
- Helium has not re-run the linked case after the later quote and date-validation changes; those changes passed offline tests and other Gemini models.

```powershell
# After Helium quota resets or paid billing is enabled:
.\.venv\Scripts\python.exe -m scripts.evaluate_provider --live --model gemini-helium --thinking-level low --pause 10 linked rejections launch pictures
```
