# FuturePaste campus showcase demo

This optional demo checks a campus showcase batch against one finalist slide and one table card. It keeps the official title separate from an approved short label. Everything in the included example is fictional. The demo URLs are placeholders.

## Try it on Windows

Double-click **Start FuturePaste.cmd** in the project root. Keep the terminal open. Choose **Campus showcase demo** at the bottom of the Documents page. The demo lives at `/showcase`. If it does not open, use the private URL printed in the terminal. Close the terminal or press Ctrl+C to stop the server. Each start creates a new organiser key.

1. Open **T04 · Campus Water Watch**. Its full title fits the slide but crosses the card boundary.
2. Choose **Request here**, then **Open as contributor**. Type `Water Watch` and submit. The preview updates as you type.
3. Return to the organiser tab, close the link dialog and choose **Review change**. Approve it to move from 24 to 25 ready teams.
4. Choose **Export ready**. Open the ZIP to see editable slides and cards, PDF proofs and a list of included team IDs. The card for T04 says *Water Watch*. The slide still says *Campus Water Watch*.
5. Choose **Undo last change** on T04, then **Exports**. The earlier ZIP is now marked **Outdated**. Anything already downloaded or printed needs manual replacement.

Use the dropdown beside the batch name to select another batch or create a fresh copy of the sample. **Request update** on a ready team lets you ask for a new label or link. Until approval, exports keep the current values. **Activity** lists decisions and changes. **Field sources** shows where the selected team's current values came from.

## Setup on another computer

Development and tests used Python 3.13.3 on Windows. To create a separate environment, run these commands in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m futurepaste
```

The launcher prefers that environment and otherwise uses the Python on PATH. Run `python -m futurepaste --help` to change the port or data directory or disable browser launch. The default is port 5118 on 127.0.0.1.

## Import contract

Use **Import batch** to create a separate batch. Start with the files in [samples](../samples/). The two CSV files are required. Leaving a PPTX field blank selects the corresponding sample design.

| Input | Supported format |
| --- | --- |
| Roster | UTF-8 CSV with the single header `team_id`. Use 1–100 unique IDs made of letters A–Z, digits, hyphens or underscores. Matching is case-sensitive. |
| Responses | UTF-8 CSV with headers `team_id,title,demo_url` in this order. Provide a title for each roster ID. A blank demo URL creates a correction task. Up to 500 response rows. |
| Finalist slide | One PPTX page with a team ID, an official title and a fixed demo button caption in three separate text boxes. |
| Table card | One PPTX page with separate team ID and label boxes. An empty short-label override falls back to the official title. |

Use an uncropped full-page PNG or JPEG picture as the first shape. Place single-line, unrotated, top-left aligned text boxes above it. Use a single run with explicit DM Sans Regular or Bold, point size and RGB colour. Leave enough height for the text and space below the baseline. Use only shared artwork and static wording. Everyone who receives a request can see this part of the design. Avoid putting private information in image metadata or unmapped boxes.

The app suggests boxes by matching example text to incoming values and common demo captions. Confirm the mapping once per import. Duplicate responses with identical title and URL collapse to one record. Differing responses for the same ID require a decision. Missing or unknown IDs stop the import. Each import creates a distinct project. Changes made in a downloaded deck do not flow back into the workspace.

The import limit is 8 MB for the entire request. The app rebuilds the supported picture and text elements. Complex master slides, arbitrary shapes, rich text, animations, text effects, notes and existing actions are outside this format. Inspect the mapping and preview before accepting a design.

## Validation and limits

The supplied concept study reports totals and two measured titles on page 4. It does not supply all the source rows. The [new fixture](../samples/responses.csv) has 31 responses for 30 teams. It reproduces the specified issue counts with synthetic examples.

| Team | Result on import | Example correction |
| --- | --- | --- |
| T03 | City Library Links measures 137.168 pt | None |
| T04 | Campus Water Watch measures 173.568 pt | Water Watch |
| T11, T19 | Other oversized labels | Solar Hub and Grove |
| T07, T16 | Missing demo URLs | Use HTTPS placeholders on example.org |
| T23 | Two different titles for one ID | Pick the intended response |

The server measures DM Sans Bold 16 pt advances with ReportLab for the supplied designs. The slide and card limits are 320 pt and 160 pt respectively. The browser provides live estimates. The server repeats the fit test before accepting a reply. Only supported glyphs and one line per box are checked. A fit result describes text width, not collisions with other artwork. Demo validation checks HTTPS syntax without fetching the URL.

The export packages the bundled fonts with the decks. PowerPoint can still measure text differently or substitute fonts. Use the PDF proofs to check appearance and inspect the decks in the target viewer. A card PDF page is one card at its design size. Print at actual size.

## Privacy and scope

The local server binds to the loopback interface. Links work only on the same computer while the server runs on that port. A contributor link grants its holder one field on one team for 24 hours or until it is used, revoked, replaced or superseded by an edit. The server stores a hash of the link token. A reply requires separate organiser approval. The database stores the project, field history, responses and exported archives in plain SQLite at `%LOCALAPPDATA%\FuturePaste\workspace.sqlite3` by default on Windows. Protect the terminal, browser session, database and downloads.

This development server is for trusted local use with synthetic or anonymised inputs. Keep it off public networks. There is no public hosting, email delivery, external AI call, identity verification or editor add-in. No real organiser trial has been conducted. The original pilot's adoption and time-saving targets are still hypotheses.

## Verification

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The optional end-to-end check uses Node, Playwright and local Chrome. It starts a separate server on a free port with an isolated database. It writes screenshots and a test export to the ignored `tmp` directory.

```powershell
npm install --no-save --no-package-lock playwright
node tests/browser.cjs
```

Use `python -m scripts.make_examples` only when intentionally rebuilding the two sample PowerPoints. The layout and artwork are generated locally.

## Design choices and references

A local file workflow lets us test the organiser and contributor experience without setting up an editor account, add-in or hosted service. [Google Slides template merging](https://developers.google.com/workspace/slides/api/guides/merge) and [PowerPoint task panes](https://learn.microsoft.com/en-us/office/dev/add-ins/powerpoint/powerpoint-add-ins) are future integration options. This version uses [python-pptx file operations](https://python-pptx.readthedocs.io/en/latest/user/presentations.html) and [text runs](https://python-pptx.readthedocs.io/en/latest/user/text.html).

[DM Sans 4.004](https://github.com/googlefonts/dm-fonts/tree/d0520ba03bd780f5dccb3024854463d44f699b78/Sans/fonts/ttf) is bundled under the [SIL Open Font License](../futurepaste/static/fonts/OFL.txt). The PowerPoint font parts use [Embedded OpenType section 3.2](https://www.w3.org/submissions/EOT/). The local UI uses the same two static font files without contacting a font service.
