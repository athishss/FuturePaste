# FuturePaste project handover

*Windows pilot for students and research teams. Snapshot taken 24 December 2026, 07:20 UTC.*

**Fix the date error before inviting pilot users.** FuturePaste updated five linked places across PowerPoint and Word, reversed a comparison after a correction and restored both originals. A separate local check found that the current validator can accept a launch date belonging to the wrong project. Three live scenarios also stopped before completion.

### What the results establish

| Question | Finding |
| --- | --- |
| Can one result update two files? | **Yes, with predefined links.** Gemini Helium passed all 29 checks in one synthetic run on 23 December. The test supplied the five destinations. |
| Can one selection find them all? | **Yes in local tests.** Starting in either Word or PowerPoint found all five places. These checks used simulated replies. The live linked test bypassed discovery. |
| Was the rest of the suite successful? | **Incomplete.** Helium completed 5 of 16 checks on 24 December. All three scenarios stopped on request errors. Eleven checks remain unverified in that run. |
| Did the browser workflow work? | **Yes for Flash-Lite.** The download contains both supported updates. The comparison stayed on hold. No completed Helium browser result was available. |

### What the user should experience

A researcher chooses one destination and describes what belongs there. FuturePaste saves the request, searches imported working copies for related places and watches authorized folders. When evidence arrives, the researcher reviews the proposed values and supporting quotes together. Approval changes working copies. A correction reopens the linked places for review.

PowerPoint supports simple text, table cells and selected picture frames. Word supports simple paragraphs, headings and table cells. Local matching can suggest related fields, but a repeated number alone is insufficient. Excel, email and an Office add-in remain outside this release.

**Scope of this handover.** The evidence comes from synthetic runs, saved Office files and local validation checks. No new live requests or real-user trials were part of this review. The results do not establish general accuracy or time saved.

*The project README and docs/pilot.md describe the pilot. The one-selection test is in tests/test_discovery.py. The live case in scripts/evaluate_provider.py supplies five links explicitly.*

## What Gemini Helium completed

### Linked PowerPoint and Word update on 23 December

**One run passed all 29 checks.** Two earlier runs held the final answer as uncertain and two others stopped on HTTP 503 errors. In the successful run the app waited for permission before contacting the model. Both downloads stayed unchanged until approval. It then held a draft reporting 96% validation accuracy because the request concerned the final test result.

| Event | What changed in the working copies |
| --- | --- |
| Final score approved | Model B’s 94% appeared on slides 1 and 2 and in a Word cell. Slide 3 and the report said “Model B (94%) leads Model A (91%).” |
| Correction approved | All five places reopened. The three scores became 89%. Both conclusions changed to “Model B (89%) trails Model A (91%).” |
| Two grouped undos | The first restored 94% and the earlier comparison in both files. The second restored both original downloads byte for byte. |

Inspection of both exported files confirmed the 89% value and the reversed comparison. The saved test report records both undos. The successful run predates later changes to the prompts and local evidence checks.

### Three interrupted scenarios on 24 December

Between 06:52:06 and 07:00:52 UTC, five checks passed. The report marked all three cases as failed because request errors prevented the remaining eleven checks from finishing.

| Scenario | Passed | Last confirmed outcome and remaining question |
| --- | ---: | --- |
| Reject weak evidence | 0 of 4 | Planning finished. The first match stopped before the draft, partial, wrong-subject or unrelated cases could be assessed. |
| Launch date | 2 of 3 | May 8 reached review and appeared in the download. Conflicting dates remained untested. |
| Picture replacement | 3 of 9 | The approved chart matched the reviewed file’s hash and appeared in the download. The unclear replacement, correction and undo checks remained open. |

**Failure pattern.** Three requests returned HTTP 503. Three others ended after 90.9–91.6 seconds with a shared error for an unavailable service or invalid reply. The timing suggests timeouts, but the error alone cannot prove the cause.

*Local reports in tmp/ are gemini-live-linked-pass-results.json and gemini-live-helium-2026-12-24-0652-results.json. The corrected pair shares the name gemini-live-linked-corrected.*

## Other recorded results

### Separate synthetic runs on 23 December

The same application workflow produced different outcomes across runs. Each row applies only to the recorded model and case. Earlier failures matter because both the instructions and the checks changed during the evaluation.

| Model and run | Outcome | What the evidence shows |
| --- | --- | --- |
| 3.5 Flash-Lite, low | 4 of 4 rejection checks passed | Draft, incomplete, wrong-subject and unrelated evidence produced no ready edit. In two other runs, a valid date stayed held and an unclear picture replacement reached review as ready. |
| 3.5 Flash-Lite, high | 3 of 3 date checks reported. 9 of 9 picture checks verified. | The evaluation notes report the date pass. The saved picture report confirms that the app held an unclear replacement, accepted an explicit correction and restored the earlier image and package entries on undo. |
| 4 Hydrogen | 3 of 3 date checks passed | May 8 appeared in the downloaded slide. Conflicting dates led to no edit. A quota response stopped the picture case before its first check. |
| 3.8 Flash and 3.6 Flash | No completed checks | The recorded launch and picture attempts ended in service or response errors. These attempts do not establish answer quality. |

### What the browser download shows

The Flash-Lite browser check used a synthetic inbox, the file watcher, review, approval and download. The evaluation notes record two successful requests and two HTTP 503 responses.

**Two of three places changed.** Slides 1 and 2 each say “Model B reached 94%.” Slide 3 still says “Waiting for the final comparison.” The quote covered Model B alone, so the comparison lacked support for Model A.

**Discovery was tested separately.** With simulated replies, selecting a single place in either a slide or the report found all five locations. The test checked for reasons on all four extra links, inspected the exported files at 94% and 89%, and confirmed undo restored the earlier Word value. The saved Helium run used explicit links throughout.

*Sources include docs/gemini-live-evaluation.md and the files in tmp/ beginning with gemini-live-. The relevant report names end in flash-rejections-results.json, flash-high-pictures-pass-results.json and hydrogen-launch-pass-results.json. The inspected browser download is gemini-live-browser.pptx.*

## Changes since the published version

The [published baseline def3ff5](https://github.com/athishss/FuturePaste/commit/def3ff531e2deec3e3e2059525dc95fc5e2ca02b) includes the shared Office interface and discovery on later imports. A later import can expand a pending preview or receive its own preview using current, approved evidence. Stale approvals are blocked. The Gemini work was still uncommitted on main at the time of review.

### What changed locally

| Area | Work in the local copy |
| --- | --- |
| Model integration | The app now selects Gemini by default. Interpretation and matching use structured replies. The earlier compatible adapter remains in the code. The Windows credential store, launcher and settings text changed together. |
| Evidence checks | Prompts ask for the subject and value together and distinguish a replacement from explicit approval. The parser now recognizes “compare it with Model A” and allows dates in adjacent fields. That last change introduced a risk described on the next page. |
| Tests and reporting | The evaluation distinguishes request failures from check results. Handling of temporary errors changed after the interrupted run. The picture undo test now compares ZIP entry names and contents because timestamps can vary. |

### Request performance in the two Helium reports

| Run | Attempts | Successful | Failed | Median | Longest | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Linked | 5 | 4 | 1 | 4.87 s | 4.91 s | 3,745 |
| Remaining cases | 11 | 5 | 6 | 12.97 s | 45.10 s | 3,898 |

Times and tokens cover successful replies only. A request can support several checks. The linked run had one HTTP 503 response. Earlier quota errors also interrupted testing. The 24 December report existed under three filenames with identical contents and counts as one run. The 07:03 UTC log recorded only a start.

### Privacy and handoff

Cloud processing defaults to off. Workspace, folder and image-text permissions are separate. Picture matching uses descriptions or recognized text while pixels stay local. The local workspace retains source history, and evaluation logs can contain excerpts and responses. This handover omits raw logs, credentials and private paths.

*Local changes cover provider.py, credentials.py, intelligence.py, evidence.py, server.py, the app launcher, workspace.js, tests and the evaluation script. The two Helium reports supply the counts.*

## What blocks the pilot

### A date can be attributed to the wrong project

**Request.** “What is the confirmed launch date of Atlas?”

**Source.** “Atlas launch is pending. Borealis launches on May 8.”

Given a proposed answer of May 8, the current local validator marked it final for Atlas and labeled it “Copied from evidence.” The earlier version held it. This was a controlled local check with a supplied answer. It shows that an incorrect proposal can pass validation. No document was changed.

| Source case | Baseline def3ff5 | Current local result |
| --- | --- | --- |
| Atlas and May 8 in adjacent fields of one record | Held | Accepted as intended |
| Atlas with May 8 and a backup date of May 9 | Held | Held as uncertain |
| Atlas pending, Borealis on May 8 | Held | **Wrongly accepted for Atlas** |

In futurepaste/evidence.py, the date check carries a recognized subject across clauses. For a standalone name, the lookup searches for Atlas and can miss Borealis. A sentence about another project can then supply the only date. The quote proves that May 8 appears in the text, but it does not establish whose date it is.

### What to verify before inviting pilot users

**First, correct the date check.** Require the date and subject to belong to the same statement or structured record. Keep the existing adjacent-field and conflicting-date tests. Add the Atlas and Borealis example and require it to stay on hold.

**Then check the complete user task.** Start from one selection, include an unrelated repeated number and inspect the suggested links. Verify that approval, correction and two undos leave unrelated content intact. Track missed links, unnecessary suggestions and manual edits separately.

### How to interpret the test totals

The [baseline CI run](https://github.com/athishss/FuturePaste/actions/runs/51345713784) covered 162 Python tests and five browser flows on Windows and Linux. The supplied handover reports 172 offline passes in 58.86 seconds on the later build.

**This review independently verified 105 local tests.** All 81 evidence tests passed in 2.02 seconds. All 24 discovery and later-import tests passed in 22.53 seconds. The 105 tests overlap with the broader suite. The wrong-project example was a separate check.
