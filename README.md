# FuturePaste

Choose one place in PowerPoint or Word and describe what belongs there. FuturePaste searches the imported working copies on this computer for related fields. When evidence arrives, review the proposed changes together. A later correction reopens the same places for approval.

**[Pilot reliability update](docs/pilot.md#reliability-checks-after-the-december-handover)** covers the wrong-project date fix, reordered slides, source corrections and refreshed tables. The [24 December 2026 handover](docs/FuturePaste-Handover-2026-12-24.md) records the earlier evaluation, including interrupted checks. Also available in [Word](docs/FuturePaste-Handover-2026-12-24.docx) and [PDF](docs/FuturePaste-Handover-2026-12-24.pdf).

Start with the [pilot checklist and changes since the initial release](docs/pilot.md). Read the **[project handover](HANDOVER.md)** for the original product vision, the live AI design, the changes by milestone, the code map, verification evidence and remaining work. Also available in [Word](docs/FuturePaste-Handover.docx) and [PDF](docs/FuturePaste-Handover.pdf).

## Update a file you edited elsewhere

In **Documents**, choose **Bring in latest version**. Choose a file of the same type and review the mapping. If the new copy already contains the approved value, it stays untouched. If it contains the original content, the approved update carries forward. A different edit requires a choice between the incoming and approved values. Unmatched locations require review. Earlier working copies are downloadable in **Review**. Refresh closes pending proposals, clears context sharing for that file and starts a new undo history for affected batches.

Try the [three-bullet slide](samples/bullets.pptx) to reserve a single line. The **Inbox** shows checked files that were skipped or did not match. **Review** distinguishes copied text from AI wording and conversions with numbered evidence.

## Start on Windows

Double-click **Start FuturePaste.cmd**. Keep the console open. Use the private address it prints if the browser does not open. The launcher listens on `127.0.0.1` at port 5118 and generates a new session key each time. Keep the link private. Press Ctrl+C in the console to stop monitoring.

1. Open the working copies to check. For the synthetic example, import the [Word report](samples/report.docx) and then the [PowerPoint deck](samples/evaluation.pptx).
2. Select **Pending** on slide 1 and type “Show Model B’s final test accuracy.” **Find related places in my files** checks imported copies locally. With only these two samples, the request covers five locations. Expand **Review links** to inspect reasons or exclude a place.
3. Choose **Create reservation**. There is no need to enter formats or share destination text. To link a custom set instead, select multiple destinations manually. **Edit & link** replaces a reservation, closes its open suggestions and lets you reconfirm context sharing.
4. Check **Inbox** for monitored folders and **Review** for proposed changes. A single approval or undo covers the linked copies together. To supply your own wording for a proposal with cited evidence, choose **Type my own**. Read the quote, enter the answer, preview it and approve it individually. History labels this **Typed by you**.

Discovery checks field labels, table headings, slide captions and identical supported pictures with the same crop. A number by itself never links two places. For a narrow class of two-row results tables it can also fill an explicit comparison placeholder if the quotes support both percentages. It cannot infer all narrative dependencies or recalculate arbitrary formulas. See [the pilot notes](docs/pilot.md) for the boundaries and outstanding work.

### Opening another file later

New single-selection requests with discovery enabled keep looking for matches when you import another working copy. If you open the report after requesting a slide result, you can see the linked places in the report without entering a second instruction. **Exclude this place** removes an unwanted new link. If two requests claim one place, it stays unlinked.

If evidence is still pending, review the expanded group together. If you already approved a verified result and its source is still current, the new file gets a separate **Previously approved** preview. Approve it to update just that copy. Undo restores just that copy and keeps the links for future corrections. Undo dependent changes first if you later want to undo the original approval. A correction needs a fresh group review. An answer you typed, dismissed or undid is never automatically reused.

With AI disabled, import, selection, saved reservations, local monitoring, history and downloads still work. AI interpretation, semantic matching and generation require a configured provider and explicit permission. There is no simulated response mode in the application.

## Optional live AI

The adapter uses [Gemini Helium](https://aistudio.google.com/docs/models/gemini-helium) with Google AI Studio's native `generateContent` API at `https://generativelanguage.googleapis.com/v1beta/models/gemini-helium:generateContent`. It uses a low thinking level. Check provider availability, pricing and data handling before enabling it. Google lists a free tier and a paid tier. Free-tier requests may be used to improve Google products; paid-tier requests are not. Use synthetic material for development checks. The [Gemini live evaluation record](docs/gemini-live-evaluation.md) lists the checks that passed, the free-tier daily quota limit, and what remains unverified.

1. Create or revoke keys in [Google AI Studio](https://aistudio.google.com/apikey). Run **Configure Gemini.cmd** and enter a fresh key at its hidden prompt. Restart the app. The launcher saves the key separately using [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) for the current Windows user. An existing process environment variable named `GEMINI_API_KEY` takes precedence. Keep keys out of source files, chat and the browser.
2. In **AI settings**, review the provider and set a content limit. Workspace permission allows interpretation of all active instructions, per-destination formats and explicitly checked destination text, up to 300 characters per destination. The default limit is 4,000 characters of serialized user content per request, configurable from 500 to 12,000. Fixed system prompts and protocol fields are separate.
3. In **Inbox**, enable only a dedicated folder you approve. **Both permissions are required for evidence matching.** Existing and future files in that folder can match active requests. Image descriptions require an additional checkbox for that folder. Turning off workspace or folder permission also disables image text sharing. Local filtering chooses excerpts using the instruction and model-proposed concepts. This can miss relevant evidence or include unrelated text. A short file can fit entirely in an excerpt. Keep unrelated or sensitive information out of enabled folders.
4. Inspect **AI activity** to see attempted transmissions, user content, provider, model, time and outcome. The page shows the latest 200 entries. Use **Revoke AI access** to stop future matching for one folder. Switching off workspace AI revokes every folder. An in-flight request may already have reached the provider. The app discards its result if permissions change.

The adapter receives JSON text. It has no tools for browsing files or editing documents. The app screens for common credentials, paths and prompt injection patterns, validates output structure, checks quoted evidence and restricts proposed edits to reserved destinations. Screening cannot catch every sensitive string, malicious instruction or incorrect interpretation. Check the source and wording before approving.

## Try a correction

Use the [synthetic evidence files](samples/evidence/) with an authorised, otherwise empty inbox. Copy one at a time as the same filename, such as `result.txt`, waiting for each review before replacing it.

| File | Expected review |
| --- | --- |
| [draft.txt](samples/evidence/draft.txt) | A 96% validation result is insufficient. The test has yet to run. |
| [first.txt](samples/evidence/first.txt) | Model B scored 94% against A’s 91%. Check all linked values and the comparison before approving. |
| [correction.txt](samples/evidence/correction.txt) | Model B’s corrected 89% reverses the comparison. Review again. Undo should restore the previously approved 94% version. |

Use **Review** to check quoted evidence, competing sources and the proposed change in each file. For a linked update, one approval changes every working copy together. Expand **Linked files** under **Document history** to download the current copies. **Undo last change** restores the previous values across the group. Download again to obtain the restored versions. Originals and previous downloads stay untouched.

For a second domain, try “Show the confirmed Atlas launch date” with [launch.json](samples/evidence/launch.json). The example evidence is May 8. The [campus showcase demo](docs/showcase.md) remains available separately.

## Try a picture reservation

1. Open **Picture frame** from Documents or its document switcher, or import [atlas.pptx](samples/atlas.pptx). Click the large picture. Enter “Insert the approved Atlas monthly usage chart for April, May and June.” Save it.
2. To use live matching, enable workspace AI and allow the specific folder in **Inbox**. Tick the option for PNG and JPEG descriptions. If the folder already has permission, choose **Allow image text**. This setting starts off even for folders enabled before the upgrade.
3. Copy [usage.png](samples/evidence/usage.png) into the monitored folder under a name such as `chart.png`. Review the quoted evidence, inspect the picture, approve and download. June is 87 in this file.
4. Replace that same file with [usage-unconfirmed.png](samples/evidence/usage-unconfirmed.png). Its description leaves the approval of the replacement unclear. The live trial held it for clarification.
5. Replace it with [usage-corrected.png](samples/evidence/usage-corrected.png). Its description explicitly confirms approval and supersession. June is 52. Check the preview, approve and try undo.

The local reader checks the PNG description, EXIF image description or title first. When these are absent, it tries Windows text recognition. If no text is available, **Describe picture** in Inbox attaches a local note to the revision. You do not need to assign it to a destination. Matching uses bounded excerpts of this text. The model cannot see the pixels or verify that a caption accurately describes a picture. Check the preview yourself.

## Scope and local data

- Presentations must be unsigned, unencrypted, macro-free .pptx files under 50 MB with 1–250 slides. Supported elements include simple titles, placeholders, text boxes and unmerged cells with supported text. Each paragraph, bullet or explicit line break can form a separate target. Runs must have matching formatting within a target. Rectangular embedded PNG and JPEG pictures and empty picture placeholders can receive images. The new picture is fitted inside the frame with transparent margins as needed. Complex text, groups, native chart objects, masked or linked pictures, rotated objects and fields remain read-only. Replacing a picture leaves the original media in the PowerPoint package, where other slides may reference it. An export is unsuitable for redacting sensitive content. Slide previews approximate the layout. Inspect text fit and styling in PowerPoint.
- Word supports simple body paragraphs, headings and unmerged single-paragraph table cells in macro-free, unsigned, unencrypted .docx files without enforced editing restrictions. The current import limits are 3,000 body blocks and 10,000 visible elements. Matching runs and supported proofing marks or bookmarks are allowed. Mixed-format runs, fields and embedded content are read-only. The preview shows structure. Verify pagination in Word.
- A request can link destinations across multiple files, with up to 12 distinct combinations of content type, output instruction and shared context. Repeated outputs share a transformation. A single source can satisfy multiple requests. Bring in external edits manually with **Bring in latest version**. Excel and email integration remain future work.
- Watchdog observes files directly inside enabled folders. The scanner checks stability over at least two seconds, hashes content and reconciles on startup and periodically. It can recover files still present after a restart. It cannot recover intermediate versions overwritten while offline. A long pause during a write can look like a completed file. Publish finished files by moving them into the folder when practical.
- Inputs are UTF-8 text, Markdown, CSV, JSON or text PDFs, up to 8 MB and 250,000 extracted characters. PDFs can have up to 100 pages and need a text layer. Local image inputs are still PNG or JPEG files up to 8 MB, 16 megapixels and 16 MB after normalization. Images are re-encoded without embedded metadata. Exported replacements have a maximum dimension of 4,096 pixels. Windows OCR depends on available recognition languages and can miss or misread text. A partial match stays pending until more complete evidence arrives. The current matcher evaluates each source revision individually.
- The default directory is `%LOCALAPPDATA%\FuturePaste`. Its `Inbox` is monitored locally. The SQLite workspace stores imported documents, extracted source revisions, local copies and previews of incoming images, instructions, approvals and AI activity in plaintext on disk. Pausing monitoring or revoking permissions keeps this history. Protect access to the Windows account and this directory.

## Development and offline verification

Tested with Python 3.13 on Windows. From the project root on a new machine, run the following commands.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m futurepaste
```

The launcher prefers that virtual environment. For runtime only, install `requirements.txt`. Use `python -m futurepaste --help` for the port, data directory and browser options.

The browser checks use Node, Playwright and installed Chrome. They create isolated workspaces. The document test substitutes an in-memory HTTP transport at the provider boundary. Test screenshots and downloads go to `tmp/`.

```powershell
npm install --no-save --no-package-lock playwright
$env:PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
node tests/workspace.cjs
node tests/workspace.cjs --linked
node tests/workspace.cjs --discover
node tests/workspace.cjs --late
node tests/browser.cjs
```

See the [migration plan](docs/migration.md) for design decisions, reused components and the separation of document, source and model adapters.
