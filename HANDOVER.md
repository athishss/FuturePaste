# FuturePaste project handover

**The user decides where a future answer belongs before the answer exists.** They select a destination in a document, describe the missing information and keep working. FuturePaste watches authorised sources, proposes evidence-backed changes and remembers which destinations to revisit if the evidence changes.

The current Windows prototype links supported PowerPoint and Word elements. A real cloud language model can interpret requests, assess evidence and draft updates. Cloud access starts off. Only an approved proposal can change a working copy.

![A Word report with a table cell and conclusion selected, linked to three PowerPoint destinations](docs/assets/linked-draft.png)

*In this synthetic example, one reservation spans five destinations in two files. The instruction can be saved before any results arrive.*

**Reading guide**  Sections 1–3 cover the experience, product decisions and first pilot. Sections 4–8 trace the document, source, AI, review and privacy boundaries. Sections 9–12 cover the repository, testing evidence, local verification and remaining work.

**Baseline**  23 December 2026. Private repository [athishss/FuturePaste](https://github.com/athishss/FuturePaste). This handover describes the first version placed under Git control. The milestones below reconstruct the work from the project brief, code, tests and recorded evaluations.

## 1. What Request Here means

A researcher is writing a presentation and a report. Model A scored 91% on held-out tests. A teammate is still evaluating Model B. Ordinary paste requires the result first. FuturePaste lets the researcher specify the destinations now.

### The request

“Use Model B’s final held-out test accuracy. Reject validation results. Compare it with Model A in the conclusions.”

The researcher selects two PowerPoint values and a conclusion, then chooses **Link another file**. In Word they select a result cell and a paragraph. They use the same percentage instruction for the three values and the same sentence instruction for both conclusions. The five selections become one persistent reservation.

| Incoming evidence | What the reviewer should see |
| --- | --- |
| 96% on a validation set | Hold the result. It describes the wrong measurement. |
| A signed-off 94% on the test set | Three values become 94%. Both conclusions say B leads A, 94% to 91%. |
| A correction to 89% | All five destinations return for review. Both conclusions now say B trails A, 89% to 91%. |
| The reviewer undoes the correction | Both working copies return to the approved 94% state. Existing downloads stay unchanged. |

### What makes the connection useful

The conclusion depends on the meaning of the number. Replacing the digits alone could leave a confident but false statement. Here the AI can propose a new comparison, the engine checks the quoted values, and the reviewer checks that the comparison follows.

A reservation can use one incoming picture and its description for slide images and text. Separate reservations can also match the same file. The current implementation needs the required facts for a proposal in one source revision. Combining several partial files into a single verified answer remains open.

**Trace this case**  See [the linked walkthrough](docs/linked-documents.md) and [the browser scenario](tests/workspace.cjs). The 94% and 89% values are synthetic examples.

## 2. How the product evolved

The original brief describes an asynchronous clipboard. Its proposed shortcut, Ctrl + Shift + V, would turn selected space into a request from inside an editor. The current interaction lives in a web workspace. There is no system-wide shortcut or Office add-in.

### Decisions and their consequences

| Stage | What changed |
| --- | --- |
| Concept study | The brief proposed private requests, validation against real layouts, dependent conclusions, correction history and hypothetical versions. The research PDF chose a narrow pilot that could be measured. |
| Milestone 0 | A campus showcase proved scoped contributions, measured text fit, review, export and undo. Its fixed roster and two layouts remain in an optional demo. |
| General workspace | The main experience moved to ordinary imported files. A destination now belongs to an adapter. A reservation holds intent, destinations and output instructions independently of event data. |
| Evidence and AI | Folder monitoring, revisions, local extraction, a real cloud model interface and evidence checks made requests persist beyond a single editing session. |
| Pictures | PowerPoint gained image destinations. Recognition and insertion stay local. The model can reason over descriptions and text extracted from images. |
| Linked documents | One request can span multiple slides and a Word report. Approval and undo cover the affected working copies together. |

### Why the pilot is still useful

The research report asked how often someone must return to the same item as information changes. That is a better pilot question than counting paste commands alone. It also explains why a single clean paste may require less effort than setting up a reservation.

No organiser time savings, retention results or market exclusivity have been established. The concept paper’s suggested trial has yet to run.

**Source trail**  The owner’s original FuturePaste brief, features A–E, and FuturePaste Research, 15 December 2026, pages 1–5, informed these decisions. They are source materials outside the repository. The [migration notes](docs/migration.md) explain the engineering alternatives.

## 3. What the showcase proved

The optional `/showcase` experience imports a roster, response rows, one finalist slide and one table card. It maps supported text boxes, checks records, collects individual corrections and produces PowerPoint files and PDF proofs. These schema and design rules belong to the demo.

### The controlled example

The research report gave issue counts and two example measurements. A new synthetic dataset reproduces the exercise with 30 team IDs and 31 responses. It does not claim to recover the original rows.

| Check | Result in the example |
| --- | --- |
| Label width | “City Library Links” measured 137.168 pt. “Campus Water Watch” measured 173.568 pt. Both contain 18 characters. Only the first fits the 160 pt card space at the tested font and size. |
| Outstanding records | T04, T11 and T19 had oversized labels. T07 and T16 lacked demo URLs. Two answers for T23 conflicted. |
| Validation | Identical duplicates collapse. Incompatible answers require a decision. The server measures type widths and verifies HTTPS syntax. It does not visit the demo links. |

### Contribution and approval

The organiser requests one field for one team. A same-computer link shows the relevant layout and limited context. Its token is stored as a hash. It expires after 24 hours and can be revoked or replaced. A successful reply consumes it. The organiser can approve or decline the proposed correction.

Version checks prevent two replies from silently replacing one another. A corrected short display label can preserve the official title. Approved edits, exports and undo records remain available through the demo’s own history.

### What carries forward

The reusable ideas are scoped access, destination-aware validation, revision checks, reversible changes and proof before export. The general workspace has a separate reservation model. It has yet to extend contributor links to arbitrary document elements or replicate the pilot’s precise typography checks on arbitrary slides.

**Code trail**  [Showcase guide](docs/showcase.md), `batch.py`, `store.py`, `layout.py`, `embedding.py` and `showcase.py`. The original measurement exercise appears on page 4 of the research PDF.

## 4. How destinations survive an update

FuturePaste stores the imported file once. An adapter inspects its structure and returns a map of editable locations. Each location has an **anchor**, a stable identifier within that imported copy. Approved values are recorded separately in an overlay. An export combines the original package with the overlay.

### PowerPoint

A slide ID and shape ID identify an object. A table cell adds row and column coordinates. Supported titles, placeholders, text boxes and unmerged table cells use simple paragraphs with at most one text run. A run is a span that shares formatting. The editor exposes supported elements visually and through a list.

Picture targets include ordinary rectangular embedded PNG or JPEG images and supported empty picture placeholders. The adapter fits the whole replacement inside the existing frame, padding with transparency when necessary. It creates a separate media reference so another slide using the old picture stays intact.

Complex text, grouped objects, native charts, rotations, linked pictures and unsupported masks remain read-only. A chart image can be replaced. FuturePaste does not recompute an embedded chart workbook.

### Word

An anchor identifies the position of a body paragraph or a table, row and cell in the original XML. The outline uses title and heading styles. Simple paragraphs, including empty ones, and unmerged cells containing one simple paragraph are selectable.

The renderer checks that the original structure still matches the index, then patches the supported text in `word/document.xml`. Headers, footers, mixed formatting, drawings and fields stay outside the editable surface. The web preview shows structure and approximate styling. It cannot guarantee Word pagination.

### Why the original is retained

Rebuilding an entire file from a simplified preview could drop content the preview cannot represent. Patching selected package parts preserves unrelated material in the checked examples. The trade-off is that anchors belong to a specific import. A downloaded file edited outside FuturePaste becomes an independent copy.

**Code trail**  [Document adapters](futurepaste/documents.py), [picture patching](futurepaste/picture_parts.py) and [Word support](futurepaste/word.py). Document IDs qualify anchors so that identical slide IDs from separate files do not collide.

## 5. How incoming information becomes evidence

The default source is a dedicated Inbox. Additional local directories can be monitored separately. The source adapter watches files directly inside enabled directories while the application runs. It does not recursively traverse subfolders.

### From a file event to a source revision

1. Watchdog wakes the scanner after a relevant filesystem event. Startup reconciliation and periodic rescans recover files still present after downtime.
2. The scanner checks the file type and filesystem metadata, reads bounded bytes and verifies stability. The default settling period is two seconds. A long pause during writing can still look complete.
3. A SHA-256 digest identifies the content. Repeated observations of unchanged bytes create no additional revision for the same path. Replacing a file retires its previous active revision and makes obsolete pending proposals stale.
4. Parsers extract text locally. The worker evaluates eligible request and revision pairs. A single arrival can therefore satisfy several requests without the user assigning individual files.

| Input | Local processing and limits |
| --- | --- |
| TXT and Markdown | Decode UTF-8 text. Source files are limited to 8 MB and extracted text to 250,000 characters. |
| CSV and JSON | Read rows or structured values without the showcase schema. File names alone cannot satisfy a request. |
| PDF | Extract text from up to 100 unencrypted pages. Scanned pages without a text layer need separate recognition. |
| PNG and JPEG | Still images up to 16 megapixels, subject to the source limit and a 16 MB normalised image limit. Strip metadata from the replacement and produce a preview. |

### When a picture has no caption

The reader tries an embedded description, then local Windows text recognition. If neither yields useful text, the user can describe the image locally. That note belongs to the revision. Text recognition can misread numbers, and captions may misrepresent an image. Review the actual replacement.

**Code trail**  `sources.py`, `parsers.py`, `pictures.py` and `ocr.ps1`. A file overwritten several times while the application is stopped cannot reveal every intermediate version.

## 6. The live AI workflow

**A live language model is part of the intended product.** It interprets a future request and turns relevant evidence into proposed content. Users interact with the destination in their document. They need no separate conversation to instruct a chatbot every time a file arrives.

### Where the model contributes

| Stage | Division of responsibility |
| --- | --- |
| Interpret | The worker presents the instruction, output requirements and permitted context. The model returns a subject, explicit acceptance conditions and related concepts. The engine validates the structure. |
| Find candidates | Local code ranks sections using the instruction and model-suggested concepts. It can retain a relevant header or nearby qualifier. No matching excerpt means no matching call. This filter can miss paraphrases. |
| Assess evidence | The model evaluates entities, units, measurements, authority and finality. It can identify an unrelated file, draft, partial result, conflict, uncertainty, final answer or explicit correction. |
| Transform | A ready answer must cite exact passages and supply each requested output. One fact may become a percentage in a cell and a comparative sentence in a conclusion. |
| Check and propose | Local code validates the response shape, quoted passages, supported numbers and destination coverage. Only the document engine can resolve a destination or choose the image bytes. |

### Why identical outputs share a result

An early trial produced inconsistent answers for equivalent destinations. The worker now asks once for each unique combination of kind, formatting instruction and shared context. It expands that answer across the matching anchors. Up to 12 distinct combinations can be requested. Repeating one combination does not consume another slot.

### Live execution and test doubles

The runtime uses a replaceable streaming chat-completion adapter. The separate test transport supplies synthetic replies in automated checks. When AI is unavailable, the application can save reservations and monitor authorised local folders. Interpretation, semantic decisions and generated suggestions pause. It never substitutes test answers in the normal application.

**Code trail**  `worker.py` schedules processing. `intelligence.py` defines the plan, extraction and validation rules. `provider.py` isolates model transport. Model accuracy remains an empirical question.

## 7. Review, corrections and undo

The user sees the source, time, revision fingerprint, quoted evidence and proposed differences grouped by document. A preview compares the current and proposed versions. One review can start in either linked file.

### How a proposal moves through review

| State | Consequence |
| --- | --- |
| Unrelated or unchanged | Unrelated evidence is excluded from the review queue. A proposed value already present needs no new edit. |
| Draft, partial or uncertain | The request stays open. A clearer source or a completed revision is needed before a full proposal can be applied. |
| Conflict | Competing answers require a choice. Conflicts without complete proposed changes cannot be applied. |
| Ready or corrected | The user can inspect the changes and approve or dismiss them. A changed value from the same source after approval can be presented as a correction. |
| Stale, superseded or undone | The record remains part of the history. It cannot be silently reapplied as a fresh approval. |

### One decision across multiple files

The browser submits the exact proposal IDs and the document versions it reviewed. The engine verifies membership, destinations, active sources, permissions for monitoring and completeness. It checks that a proposed image belongs to the reviewed source digest.

Inside one SQLite write transaction, the engine constructs the new overlays, tests rendering for the linked files, records a shared batch identifier and verifies the source bytes again. A changed document, missing file or failed render prevents a partial commit. Downloading is a separate operation.

Undo checks that each member still has this batch as its latest active change. A later independent Word edit therefore blocks a linked rollback until that newer change is resolved. Successful undo restores the prior overlays across the batch and advances the versions.

**Boundary**  The guarantee applies to working copies in one local database. FuturePaste cannot recall a sent attachment, printed card or previously downloaded export. Someone must replace those copies separately.

**Code trail**  [Reservation and change engine](futurepaste/engine.py), [HTTP routes](futurepaste/workspace.py) and [linked regression tests](tests/test_linked.py).

## 8. Privacy and the repository boundary

The application is designed for one local user. Flask listens on the loopback interface. A fresh session secret protects the workspace. Treat the console and the private launch link as sensitive. The development server has no public hosting or multi-user identity layer.

### What can cross the network

Workspace AI permission starts disabled. A separate permission controls each folder. Image descriptions and recognised text have an additional gate. A folder can be monitored locally without sharing its contents with a model. Revoking workspace permission also clears folder sharing permissions.

The intended request includes the instruction, formatting requirements, explicitly authorised destination text and selected evidence. Checked destination text is limited to 300 characters per destination. The default user-content limit is 4,000 serialised characters, adjustable between 500 and 12,000. Fixed system prompts and protocol fields are separate.

The app does not attach the Office package, image pixels or filesystem path as model inputs. An excerpt may contain an entire short file or unrelated text from an authorised folder. Pattern checks can miss private data or hostile instructions. A quoted number can be real while the interpretation is wrong.

### What remains on the machine

The Windows workspace normally lives under `%LOCALAPPDATA%\FuturePaste`. SQLite stores imports, source text, pictures, reservations, overlays, history and activity in plaintext. The activity view exposes the latest 200 attempted transmissions, including user payloads, time, provider, model and outcome. Revoking consent does not erase that history or recall an in-flight request. Results are discarded if permission changes during processing.

Provider credentials are handled on the server. Windows credential protection is separate from the workspace database. The browser should never receive a provider secret.

### What belongs in Git

Track application code, tests, documentation, licensed assets and intentional synthetic samples. Keep real workspaces, local settings, credentials, transcripts, exports and personal documents outside Git. The ignore rules reduce accidental additions. They cannot recognise a secret pasted into ordinary source code.

If a credential is disclosed, revoke or rotate it at its issuer. Removing a local copy or making a repository private does not invalidate it. See [GitHub’s sensitive-data guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

## 9. Where to find the implementation

The Python package is `futurepaste/`. Start with the request journey, then inspect the corresponding storage and document modules. The browser is plain JavaScript and CSS. The production workspace does not require a front-end build process.

| Responsibility | Files and behaviour |
| --- | --- |
| Startup and access | `__main__.py` opens the workspace and local server. `server.py` registers Flask routes and request protections. `core.py` supplies database transactions, timestamps and application errors. |
| Document workspace | `workspace.py` accepts imports, examples, reservations, reviews and downloads. `static/workspace.js` manages selections across documents and the grouped review. `templates/workspace.html` is the page shell. |
| File execution | `documents.py` registers adapters and implements PowerPoint inspection. `word.py` handles simple Word locations. `picture_parts.py` patches relationships and media. |
| Evidence and matching | `sources.py` reconciles revisions. `parsers.py` and `pictures.py` extract content. `worker.py` chooses work and classifies results. `intelligence.py` validates model proposals. |
| Earlier pilot | `showcase.py`, `batch.py`, `store.py`, `layout.py` and `embedding.py` isolate the event-specific workflow. The contributor UI has its own script. |

### Follow the durable records

`documents` stores original bytes, a digest, the structure map, an overlay and a version. `reservations` stores the request and its targets. `reservation_docs` lists every participating document. Only the adapter interprets each local anchor.

`folders` and `sources` track origins, active revisions and hashes. `pictures` stores normalised assets and previews. `matches` joins a reservation to a source revision, with state, reason, quotes and changes. `changesets` records before and after overlays, approvals and the common batch. `privacy` and `ai_log` record permissions and activity.

On upgrade the engine backfills membership for older reservations and assigns existing approvals individual batch IDs. Existing text anchors remain usable. The picture migration requires new consent for sharing image descriptions.

## 10. What the evidence establishes

### Historical live model trial

The [evaluation record](docs/live-evaluation.md) describes 24 attempted calls to DeepSeek V4.1 Flash 1214 via TokenRouter, including interpretation, retries and interrupted work. This was a small synthetic trial before the linked Word milestone. Changes to the prompts and application during the trial make a single accuracy percentage misleading.

The trial encountered HTTP 429 responses and inconsistent repeated values. After equivalent destinations shared an output, the model proposed 94% for B, then 89%, reversing the comparison with A at 91%. It also identified a May 8 launch from paraphrased evidence and held conflicting dates for clarification.

In the picture trial an ambiguous replacement was held, while an explicitly approved revision was proposed. The model received descriptions. A person still needed to verify the actual picture. The historical 24-call limit belongs to the evaluation script. The application has no matching 24-call counter. Service availability and quotas remain separate constraints.

### Independent checks of the linked workflow

| Evidence | What was actually checked |
| --- | --- |
| Automated suite | 50 Python cases passed in a clean checkout. The document workspace, linked workflow and showcase browser runs all passed. Model replies in these checks were synthetic. |
| Browser correction | A five-destination linked request moved from 94% to 89%. Both downloads opened in native Office. The expected text changed in three slide XML parts and the Word main document part. |
| Fresh conversation exercise | The chat assistant assessed six synthetic excerpts. Four supplied no edits. A 95% answer and 84% correction each updated five destinations. Two undos recovered both originals byte for byte. This used no model API. |
| Failure and recovery | Tests exercised stale input, an independent edit, failed rendering, duplicate anchor IDs, migration and a picture correction across two slides and Word text. |

**Remaining evidence gap**  No live provider was exercised for the new cross-document path. SandBase was discussed but never integrated. No new provider calls were made for this handover.

## 11. How to verify the project locally

The recorded development environment used Python 3.13 on Windows. The guided check below uses the repository’s synthetic examples. It requires no personal files or provider credentials. Production dependencies are listed in `requirements.txt`. The development requirements add pytest and python-docx.

### A first walkthrough

1. In the local workspace, choose **Linked results**. Select Pending on slide 1. Type the request in section 1 and give the destination a percentage format.
2. Add the result cell on slide 2 and the conclusion on slide 3. Choose **Link another file** and open **Word report**. Add its result cell and conclusion. Save and reopen the reservation from either file.
3. Verify that the reservation has five destinations and survives a reload. With cloud processing off, the request stays saved. Merely importing a file or observing an arrival should never silently modify the originals.

### Repeatable checks

Run the following from the project root in a development environment with the dependencies installed. The browser checks require Node.js, Playwright and Chrome. They start an isolated local server and put their output in the ignored `tmp/` directory.

| Command | Coverage |
| --- | --- |
| `python -m pytest -q` | Engine, parsers, pictures, reservations, migrations, privacy, showcase and rollback. |
| `node tests/workspace.cjs` | Single workspace, visual selection, incoming text and picture replacement. |
| `node tests/workspace.cjs --linked` | Three slides, two Word locations, a correction, downloads, linked undo and a narrow viewport. |
| `node tests/browser.cjs` | Legacy showcase, contributions, review and export. |

### If a result looks wrong

First separate ingestion, matching and execution. A missing source belongs to the watcher or parser. A recorded source with no proposal may be filtered, incomplete or awaiting permission. An unavailable target may have unsupported formatting. A stale review needs fresh source and version checks. A linked undo can be blocked by a later edit in another member.

Keep a failing synthetic example and its expected result with the regression test. Avoid attaching workspace databases, session URLs or unredacted activity logs to issues.

## 12. What the next version must prove

The next release should demonstrate that users can reserve a destination today, receive trustworthy information later and safely revise every connected output. The priorities below distinguish the agreed direction from suggested acceptance checks. They are not delivery commitments.

| Direction | Suggested acceptance check |
| --- | --- |
| End-to-end model reliability | Under appropriate service eligibility and consent, independently evaluate real semantic decisions against labelled cases. Track wrong proposals, missed matches, requests for clarification, latency and availability separately. |
| Excel as the next adapter | A single request updates a selected spreadsheet value, a PowerPoint element and a Word paragraph. Formula cells and unrelated formatting remain protected. One stale member blocks the group. |
| Email and cloud sources | An explicitly authorised message or attachment enters the same revision history as a local file. A follow-up correction finds affected destinations. Revocation stops new ingestion. |
| Richer content and evidence | Test genuine image understanding separately from text recognition. Add chart regeneration and Word pictures only when their source bindings and rollback can be verified. Combine partial evidence without discarding attribution. |
| Editor and contributor experience | Move Request Here toward in-editor selection. Extend scoped contributions and layout feedback beyond the showcase. Keep contributors isolated from unrelated content. |
| Learning and scenarios | Learn repeated patterns from a finished example. Keep hypothetical better, worse and tied results clearly labelled and separate from approved evidence. |

### Product validation

Page 5 of the original research report proposes a five-organiser pilot. Measure time spent collecting, chasing, correcting and producing outputs. Compare against the current workflow. Record accidental disclosure separately from speed and ask whether each organiser returns for another event.

The proposed decision rule is a halving of median organiser effort, no disclosure of another team’s content and reuse by at least three of five organisers. These are proposed thresholds. The current engineering checks establish none of those adoption outcomes.

**Keep the defining interaction intact.** A new source or document format should extend what a person can reserve, verify and revise without making them manually route every arriving file.
