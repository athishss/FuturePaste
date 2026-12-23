# Pilot readiness for students and research teams

The first milestone is to make a missing fact easy to reserve and safe to correct in a real Windows workflow. Try this with synthetic files before inviting participants. A five-person pilot, an Office add-in and new source adapters are separate decisions. No real-user trial or new live model evaluation is represented here.

## What changed since the initial handover

- **Latest version**. Choose **Bring in latest version** in Documents. Select a replacement of the same file type. Review each suggested destination and map the remaining ones. Cancel if the new document has no safe equivalent. The workspace keeps the new file's content, resets its shared destination context and retires prior pending proposals. The next evidence revision can reopen the request.
- **Recovery**. Under Review, download the previous working copy. A refresh starts a new undo history for that file. Changes involving it before the refresh cannot be undone through a partner file. A backup is a standalone document, not a rollback of the entire database.
- **Selection**. In the [bullet deck](../samples/bullets.pptx), reserve only the middle bullet. Explicit line breaks and separate paragraphs have individual anchors. Wrapping caused by a font or window size does not define a line. Uniform adjacent runs can be replaced as one unit. Word can tolerate certain proofing and bookmark marks. Mixed styles, fields, hyperlinks and arbitrary highlighted substrings remain out of scope.
- **Evidence**. Review shows numbered citations and whether each proposed text is copied or uses AI wording or conversion. Check the source, subject, conditions and direction of each conclusion. The app holds unsupported phrasing. A label indicates how the text relates to the quote, not whether the source is trustworthy.
- **Misses**. Inbox shows the last 100 unmatched checks on active sources and reservations. It distinguishes skipped excerpts, duplicate content and model decisions. Files without any eligible reservation can still appear only in Source history. Monitoring still requires FuturePaste to be running.

## Before the pilot

1. Observe five to ten potential participants doing their normal work. Ask for the last time they inserted a value late, how many files they had to revisit and who noticed a correction. Record frequency and baseline effort without collecting their files.
2. Obtain informed consent for each task. Agree on retention, deletion and model data handling before using real content. Until then use synthetic or appropriately anonymised material. Work in separate disposable local workspaces. This version stores evidence, backups and activity in a plaintext database and lacks selective deletion.
3. Check the participant's Office version. Ask which locations they want to reserve before showing supported elements. Count each desired destination once, including unavailable ones. Record how long mapping, review, correcting mistakes and exporting take.
4. Compare equivalent tasks with and without FuturePaste. Alternate which workflow runs first. Count active effort, external waiting time and assistance separately. Include the time needed to fix a misplacement or recover an older file.

## Five-person task

Show the synthetic correction once. Model B moves from 94% to 89%, reversing a comparison against Model A at 91%. Then let each participant try an equivalent task.

- Reserve a slide value, one bullet and a Word conclusion. Request final results and include a validation-only file as a decoy.
- Edit the Word file elsewhere by inserting a paragraph above the conclusion. Bring back that version, inspect the mapping and confirm the new paragraph survives.
- Review a final result and a later correction. Inspect the cited facts. Approve, download and reopen the files in Office. Undo the newest batch. Find the previous document backup.
- Ask where they expected the product to notify them and whether they would use it for their next task. Record actual repeat use separately from stated intent.

## Measures and decisions

| Measure | Proposed threshold or recording rule |
| --- | --- |
| Selection coverage | At least 90% of requested locations are actually selectable. Count failures by blocker. |
| Wrong ready | Count unsupported proposals presented as ready, before user correction. Proposed target is zero on the labelled set. |
| Missed matches | Count intended matches skipped or held, separately from wrong ready. Record the filtering, model or validation stage responsible. |
| Median active effort | Aim to halve effort relative to participants' own workflows. Record each person's paired observations. |
| Disclosure | Zero other participants' data shown. Stop immediately if a disclosure occurs. |
| Return use | At least three of five use FuturePaste again on a later task. |

Use anonymous participant IDs. Keep observations, quotes and real examples out of the public repository. The selection and wrong-ready thresholds are recommendations from the external review. The effort, disclosure and reuse criteria come from the original research proposal. They are goals, not results.

## Engineering evidence and limitations

[The 50 labelled cases](../tests/data/evidence.json) supply a request, source and candidate response. Twenty should pass and thirty should be held. The test harness checks them without external inference. A pass measures local validation on a known set, not model quality, matching recall, typical latency or pilot outcomes. Unseen grammar and other languages can still produce false holds or wrong approvals.

The file refresh uses the current text, available Word paragraph IDs, PowerPoint shape identities and picture previews to suggest destinations. Identity alone is insufficient. You must review every mapping. No markers are injected into originals and no downloaded file synchronises automatically. Missing locations must be resolved before refresh. Stored earlier proposals cannot be blindly replayed on a new revision.

For the repeated-output experiment, run `python -m scripts.measure_reuse`. It builds synthetic decks with 1, 10 and 100 slides, two fields per slide, identical instructions, no shared context and the same evidence. It verifies every replacement by reopening the file. The variable matching JSON was 241 bytes in all three runs. This excludes system instructions, transport framing and replies. Byte count is not token count. Repeated destinations share outputs. Distinct requests, contexts and evidence revisions can increase model work. Document parsing and patching run locally and still scale with file size.

The five reviewed dependency pins were updated. [The remaining Pillow ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) concerns integer division and modulo. No direct ImageMath use was found in this project. This does not establish that the full dependency tree is risk-free.

## Next decision

The team still needs an independent end-to-end model evaluation with suitable permissions, an agreed data retention process and the user study. The first repair pass defers manual overrides, substring editing, desktop notifications, automated retry and reconsideration of dismissed items. Trial results should inform whether to build the Office integration. Excel, email, additional sources and broader distribution can follow that decision.
