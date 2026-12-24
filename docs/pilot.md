# Pilot readiness for students and research teams

The first milestone is to make a missing fact easy to reserve and safe to correct in a real Windows workflow. Try this with synthetic files before inviting participants. A five-person pilot, an Office add-in and new source adapters are separate decisions. No real-user trial or new live model evaluation is represented here.

## What changed since the initial handover

- **One selection**. Import the report and slides before creating a request. Start with the [five-place walkthrough](../README.md#start-on-windows). Look for missing and extra destinations before approving. Check that you can exclude individual places or switch off discovery.
- **Later imports**. Repeat in a separate workspace, this time opening the Word report after requesting a result on the slide. Try opening it before evidence arrives, during review and after approval. An expanded preview requires a fresh review. A current approved result should give you a separate preview of just the new file. Undo that update and check that the earlier working copy is unchanged. Corrected evidence should reach both files. New single-selection requests record the discovery choice. Existing requests without that recorded choice and manually selected sets stay as they were.
- **Stale evidence**. Change the source on disk before approving a later import. Approval should fail even before the watcher runs. A removed source, paused folder, competing proposal, archived decision or manual answer should prevent reuse. A competing destination is left unlinked. The app still needs to be running for folder monitoring.
- **Local scope**. A single new selection enables discovery. Field labels can include table row and column headings, aligned slide captions and short labelled values within paragraphs. The app can preserve the label around a changing value. PowerPoint pictures must match embedded media and crop or the same approved image revision. Blank frames need explicit selection. Existing reservations take priority. Test with unrelated projects using the same label as well as unrelated fields with the same number.
- **Comparison**. An explicit pending comparison with one matching two-row accuracy table can use both quoted values. A missing second score leaves the initial placeholder empty of new claims. A correction that would leave an existing comparison stale requires individual attention. Free-form conclusions, formulas, conflicting labels and arbitrary inline selections are outside automatic discovery.
- **Latest version**. Review matching locations. Original content gets the approved change again and the dialog says so. A version containing the approval becomes the new working file without rewriting that field. For conflicting edits choose which to keep. For a stopped reservation whose location was deleted, retain that edit in the backup only. Context sharing resets for that document and prior pending proposals close.
- **Recovery**. Under Review, download the previous working copy. A refresh starts a new undo history for that file. Changes involving it before the refresh cannot be undone through a partner file. A backup is a standalone document, not a rollback of the entire database.
- **Selection**. In the [bullet deck](../samples/bullets.pptx), reserve only the middle bullet. Explicit line breaks and separate paragraphs have individual anchors. Wrapping caused by a font or window size does not define a line. Uniform adjacent runs can be replaced as one unit. Word can tolerate certain proofing and bookmark marks. Mixed styles, fields, hyperlinks and arbitrary highlighted substrings remain out of scope.
- **Evidence**. Review shows numbered quotes, copied values, locally assembled text and AI wording or conversions. Check the source, subject, conditions and direction of a conclusion. The local rules can miss both valid and invalid answers. “Copied” describes the words in the quote and gives no assurance about their truth.
- **Typed by you**. A single active text proposal with valid source quotes can be reviewed manually, including a held answer. Check the quote, type the answer, preview the complete group and approve. Identical outputs share one entry. A comparison has its own entry. This path checks versions, current source bytes and text safety. It cannot be invoked through bulk approval. It never creates a synthetic quote or substitutes another picture.
- **Misses**. Inbox shows the last 100 unmatched checks on active sources and reservations. It distinguishes skipped excerpts, duplicate content and model decisions. Files without any eligible reservation can still appear only in Source history. Monitoring still requires FuturePaste to be running.

## Reliability checks after the December handover

The original Atlas example now stays on hold. A separate check found that selecting only relevant lines from JSON could make a date in one record appear to belong to another. FuturePaste preserves gaps between excerpts and checks quoted passages against locally parsed source text. If the passage itself cannot be verified, supply a clearer source. An individual text override still requires a genuine quote.

| Workflow | Verified behavior on synthetic inputs |
| --- | --- |
| [Dates, numbers and pictures](../tests/test_evidence_binding.py) | A launch date for Borealis cannot fill a pending Atlas date in the tested examples. A valid direct date or adjacent field pair works. The checks reject a comparison naming the wrong model and distinguish an approved replacement from a correction to an earlier approved chart. |
| [Reordered slides](../tests/test_slide_order.py) | Two slides have identical placeholders. Editing text, a cell and an image changes only the selected slide, including with a saved index from an older workspace. |
| [File monitoring and review](../tests/test_reliability.py) | Corrections can return to a previous value. A surviving copy can replace a missing pending source. The tested dismissals and undos stay closed. A changed file invalidates an in-flight result. Retrying one failed check leaves the others intact. |
| [Refresh and undo](../tests/test_reliability.py) | A different row heading prevents automatic remapping. A changed comparison score blocks automatic reuse of the earlier summary. Refresh closes undo for an approval that depends on the refreshed file. |
| [Browser interaction](../tests/workspace.cjs) | Inspecting another reservation preserves a draft’s discovery choice. The reservation dialog lets users remove places found in later imports, even before a proposal is ready. |

### What still needs measurement

In a synthetic workflow, one selection in PowerPoint found four more places across a deck and a Word report. One approval applied all five changes. A second approval applied the correction. Native PowerPoint and Word showed the expected scores and comparisons after each approval and the first undo. The second undo restored both original files byte for byte. There were no manually entered answers in that example.

The [repeated-output experiment](../scripts/measure_reuse.py) reopened and checked 2, 20 and 200 destinations on 1, 10 and 100 slides. Each request description still had two distinct output formats and 241 bytes of variable JSON. This excludes model instructions, replies and transport overhead. The measurements establish reuse for identical outputs only. They do not measure provider costs or profitability.

These checks used simulated decisions and locally generated files. The earlier interrupted live scenarios remain unverified. Evidence rules can still miss unfamiliar language and hold valid answers. A five-minute rescan supplements file events, but an intermediate version overwritten between observations may be lost. Compare real task effort, correction rates, repeated use and willingness to pay before making pricing or launch decisions.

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

The file refresh uses the original and approved content, available Word paragraph IDs, PowerPoint shape identities and picture identities to suggest destinations. Identity alone is insufficient. You must review every mapping. No markers are injected into originals and no downloaded file synchronises automatically. Missing locations must be resolved before refresh. Stored earlier proposals cannot be blindly replayed on a new revision.

For the repeated-output experiment, run `python -m scripts.measure_reuse`. It builds synthetic decks with 1, 10 and 100 slides, two fields per slide, identical instructions, no shared context and the same evidence. It verifies every replacement by reopening the file. The variable matching JSON was 241 bytes in all three runs. This excludes system instructions, transport framing and replies. Byte count is not token count. Repeated destinations share outputs. Distinct requests, contexts and evidence revisions can increase model work. Document parsing and patching run locally and still scale with file size.

The five reviewed dependency pins were updated. [The remaining Pillow ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) concerns integer division and modulo. No direct ImageMath use was found in this project. This does not establish that the full dependency tree is risk-free.

## Next decision

The team still needs an independent end-to-end evaluation with suitable permissions, an agreed data retention process and the user study. Keep some variations hidden from developers until the evaluation. Count incorrect one-click proposals, missing links, needless holds and typed corrections separately. Record how many selections, exclusions and typed fields each person needed. A person should normally make one selection, describe the fact once and review one group.

The [additional evidence cases](../tests/test_evidence_variants.py) and [workflow checks](../tests/test_discovery.py) are known regression examples. They cover word order, denials, corrections, mixed metrics, dates, non-research text, identical figures, opt-outs, typed edits and undo. They use supplied decisions. The GitHub workflow runs Python and browser checks on Windows and Linux without a live AI service.

Expand discovery only when measured misses justify the change. The [shared Office checks](../tests/test_late.py) exercise both adapters’ location labels, identity-based remapping, previews, edits and round trips. Extend these checks for each new format. Repeated outputs within one reservation already reuse a result. Processing distinct requests against the same file, handling service limits, arbitrary substring editing and desktop notifications remain separate work. Use pilot observations to decide when to invest in an Office integration, Excel, email and additional sources.
