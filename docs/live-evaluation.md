# FuturePaste · DeepSeek evaluation

## Scope

The evaluation used [TokenRouter’s DeepSeek V4.1 Flash 1214 free route](https://www.tokenrouter.com/models/deepseek/deepseek-v4.1-flash-1214-free/) through streaming Chat Completions. There were **24 attempted requests**, including interpretation, matching and retries. A request is a single provider call. These are development checks with a small set of synthetic cases. Repeated cases and implementation changes during the run make a single accuracy percentage misleading.

Each case used a temporary database, generated slides and a test inbox. The harness invoked the application’s reservation, source reconciliation, matching, evidence validation and review code. It simulated an approval only in the test workspace. The normal app requires user review. The live evaluation did not enable cloud access on the owner’s workspace, read personal documents or send image pixels.

## Observations

| Requests | Evidence and outcome |
| --- | --- |
| 1–4 | The gateway returned HTTP 429 twice. One interpretation incorrectly assigned a repeated output to Model A. We clarified how repeated outputs work and added local validation. |
| 5–9 | The model rejected 96% validation accuracy as insufficient, withheld a result awaiting sign-off, identified the missing Model B value when the source named Model D, and ignored unrelated model kits. Request 6 encountered another HTTP 429 before a retry. |
| 10–12 | Two equivalent slots received different values on the final result. Validation prevented application. The run was interrupted in the following launch-date trial. These requests are excluded from the completed comparison below. |
| 13–15 | The revised engine requested a percentage once and reused it for both destinations. The first approved result gave 94% twice, with a sentence comparing against A’s 91%. A later correction gave 89% twice and a revised sentence. Undo restored the first version’s elements. |
| 16–18 | The model proposed the initial approved chart. It held the subsequent replacement because the description referred to approval of the older chart and left approval of the replacement unclear. |
| 19–21 | The model interpreted “officially make its public debut” as a launch and extracted May 8. Two dates with no stated precedence produced a conflict with no proposed edit. |
| 22–24 | A separate run used the same initial chart and a correction whose description explicitly confirmed approval. The later chart was proposed as a correction. Undo restored the earlier picture. |

## What changed

Equivalent destinations now share a single model output when their type, format instruction and explicitly supplied context agree. The engine expands that one value back onto the selected document anchors. An output with a different format, such as the conclusion sentence, keeps its own transformation.

For pictures, the model receives a bounded excerpt from an embedded description, locally recognised text or a user description. It returns an evidence decision and a fixed picture marker. The application binds the proposal to the source content hash and verifies the file again at approval. Only local code inserts the image. A supplied caption can be false, and a visual comparison remains necessary. The values 87 and 52 in the chart examples were checked in the native PowerPoint renders. The model never read those values from pixels.

## Evidence files

The accompanying ZIP contains exported PowerPoint working copies and PNG previews under **Scores** and **Pictures**. **Evidence** contains the synthetic source files, a redacted-by-design request ledger with user payloads and no HTTP headers, and the retained case output for requests 13–24. The review screenshot comes from the separate browser regression test with simulated replies. No credentials or owner database are included.

The regression suite also checks scope changes during processing, missing or conflicting evidence, shared pictures, picture placeholders, incorrect or malicious output, source revisions, undo, restart and migration. These checks cover known cases. They cannot establish reliability on arbitrary documents or guarantee model availability.
