# One request across PowerPoint and Word

A researcher wants a score, a table and a conclusion to stay consistent across a presentation and a report. The example uses invented results. The original files contain no FuturePaste tags.

## Choose the destinations

1. Open **Linked results** in Documents. Select **Pending** on slide 1 and describe the result you want. For example, “Use Model B’s final held-out test accuracy. Exclude validation scores. Compare it with Model A in the conclusions.”
2. Select the result cell on slide 2 and the conclusion on slide 3. Choose **Link another file** and open **Word report**. Select the corresponding table cell and paragraph. You can also begin in Word and link a presentation.
3. Give matching destinations identical format instructions. Save with **Create reservation**. The same request appears in both files after reopening the workspace.

| Destination | Output format | First approval | Later correction |
| --- | --- | --- | --- |
| Slide 1, score | Percentage only | 94% | 89% |
| Slide 2, result cell | Percentage only | 94% | 89% |
| Slide 3, conclusion | Compare with Model A in a sentence. | Model B (94%) leads Model A (91%). | Model B (89%) trails Model A (91%). |
| Word, result cell | Percentage only | 94% | 89% |
| Word, conclusion | Compare with Model A in a sentence. | Model B (94%) leads Model A (91%). | Model B (89%) trails Model A (91%). |

## Review a change

- **Review** groups proposals by source. **Preview** compares each affected slide and the Word document. Read the quoted source and check the proposed language. A correction needs another review.
- **Approve both files** commits both working copies together. A changed source, stale version or failed render blocks the entire update. If another edit has been applied, check the latest preview before trying again.
- Expand **Linked files** in **Document history** to download the current versions. **Undo last change** restores the linked copies together. A later independent change in either document must be undone first. FuturePaste leaves originals and earlier downloads untouched.

## Supported content

PowerPoint supports simple text, table cells and supported picture frames. One incoming image can provide the picture and a text description for several slides and Word text. The matching stage reads a description or locally recognised text. Check the pixels in the preview yourself.

Word supports simple body paragraphs, headings and unmerged cells with one paragraph. Rich runs, fields, headers, footers and drawings stay untouched. The preview is a structural guide. Open the exported files in Office to check the final layout. Anchors belong to the imported copies. External edits to downloads do not flow back.

## Evidence in the example archive

**Browser** contains the 94% to 89% correction. An isolated browser test supplied simulated model replies. It exercised file monitoring, review, both downloads and grouped undo.

**Conversation** is a separate synthetic case. The chat assistant evaluated six excerpts. Four were unrelated, pending, incomplete or conflicting. The remaining two supplied a 95% result and an 84% correction. The application validated the supplied decisions and used its normal document and approval logic in a temporary workspace. Two undos restored the imported files byte for byte. The JSON records those decisions. This was a manual evaluation within the conversation.

**Office** contains renders of the corrected documents from Microsoft Word and PowerPoint. These checks cover export and rendering. No live provider requests were made for either example.
