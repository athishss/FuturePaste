# Moving from the showcase to document reservations

## Review before implementation

The starting tree passed 17 Python tests. The user brief makes a chosen destination the entry point. The research report tests a particular batch on page 4 and proposes a pilot on page 5. Neither the batch nor its two layouts defines the data model for later work.

| Existing code | Keep | Change |
| --- | --- | --- |
| server.py, __main__.py | Loopback launcher, bearer authentication, request limits and security headers | Register a document workspace at / and run ingestion for the server lifetime |
| store.py | SQLite transactions, revision checks, history and approval conventions | Isolate projects, teams, scoped contribution links and export archives behind /showcase |
| batch.py | The tested CSV, ID, conflict and card rules for that demonstration | No team ID, mandatory column or title field in document reservations |
| layout.py, embedding.py | The example renderer, font measurement and PDF proofs | Stop reconstructing imported presentations from designer examples |
| static/common.js, app.js | Local authentication, downloads, dialogs and review components | The default view starts with a slide, a selectable destination and a future instruction |
| tests | Keep pilot regression coverage | Add independent file preservation, monitoring, evidence, corrections and browser tests |

## Sequence and decision criteria

1. Extract shared error handling and transactions. Extend the existing database additively. Existing showcase data and contribution URLs remain reachable.
2. Introduce a document adapter. Store original bytes once. Use document-scoped anchors with slide ID, shape ID and optional table coordinates. Give an empty text body a writable destination. Leave ambiguous structures read-only. Apply approved replacements to a working copy. Test that unrelated package parts are byte-identical and run properties survive.
3. Store instructions independently of a concrete document format. One reservation can have multiple destinations and transformations. One source revision can match several reservations. Source adapters produce versioned content. File parsers have no permission to apply document changes.
4. Use Watchdog for prompt notification and reconciliation on startup and periodically for missed events. Check stable content before ingestion. Hash file bytes and persist origin and revision information. Maintain the inbox even when AI is unavailable.
5. Add a replaceable model contract for planning, semantic matching, extraction and transformation. Treat source content as untrusted data. Validate evidence in code and keep uncertain or incomplete results visible for clarification. Never let model output choose a file path or arbitrary target.
6. Review proposed changes together. Recheck the source and destination before applying. Preserve old values, evidence and an undo trail. Test validation versus final data, corrections, a second domain and stale approvals.

## Alternatives considered

Rebuilding each deck would discard unsupported content in the current renderer. Direct PowerPoint automation would require Office during normal operation. The chosen adapter patches the original package and uses PowerPoint separately for verification. The [PresentationML structure](https://learn.microsoft.com/en-us/office/open-xml/presentation/structure-of-a-presentationml-document) separates slides, masters, notes and other parts.

A directory scan alone adds latency between scans. [Watchdog](https://python-watchdog.readthedocs.io/en/stable/quickstart.html) provides events but cannot report what happened while the process was stopped. Combining the two supports both new arrivals and restart recovery.

The defining test is whether a person can reserve a destination before evidence exists, then review relevant updates and future corrections without sorting every incoming file by hand.

## Linked document milestone

Word and PowerPoint implement the same inspection and rendering contract. For Word the importer identifies a paragraph by its body position in the original package, or by body, row and cell position for a table. The renderer rechecks the structure and edits only supported text in the main document part. The original bytes remain the basis for every render.

A reservation has one membership row for each linked document. Each linked target carries its document ID and the adapter's local anchor. Earlier single-document targets still resolve against their original document. On upgrade, existing reservations gain membership records and existing approvals become individual batches. Reopening a workspace preserves both.

The review checks the submitted versions for every affected file. It renders linked copies, rechecks source hashes and commits overlays and history in one SQLite transaction. If any check fails the transaction rolls back. Undo requires the same batch to be the latest active edit in each file. Downloaded files are independent of this transaction.

See the [linked example](linked-documents.md) for the five-destination test. The next document adapter is Excel. Remote sources and Word picture replacement are outside this milestone.
