# I — Save Session downloads in each browser

For [Ticket 52](../../issues/52-reliable-save-session-downloads.md). Repeat this section in each available Safari, Chrome, and Firefox. Record the version actually used.

Use these three cases.

| Case | Open this HTML | Then load |
| --- | --- | --- |
| Small | [completed.html](../../exports/browser-checks/round08-repacked-20261214/completed.html) | Nothing |
| Representative large graph | [Pong HTML](../../exports/browser-checks/round08-repacked-20261214/pong.html) | [Pong session](../../exports/phase-2.8.2/6d7d0d3f0ebd25f27ea2b67128725cf4160ec758/pong_global_foldable_session_save.json) |
| Nested restoration | [Round 08 ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html) | [nested-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json) |

For all cases, open the Round 08 HTML above before loading or reopening a session. The previously linked `1dc8d06` HTML predates the composite snapshot repair and can save a file it rejects on reopening. The uncommitted Round 08 fixture viewers reuse the original graph payloads; see their [README](../../exports/browser-checks/round08-repacked-20261214/README.md).

| Step | What to do | Expected result |
| --- | --- | --- |
| I1 | Click **Save Session** and wait for the browser's download to finish. | A complete `.json` file appears. Record its size and approximate wait time, plus any wait prompt or silent failure. |
| I2 | If the browser asks whether to allow downloads, allow the first save to finish. When the browser lets you click without a prompt, click **Save Session** twice in quick succession. | Two independent downloads appear. Browser-added filename suffixes are acceptable. If a prompt still interrupts the clicks, record this row as blocked by the prompt. |
| I3 | Open each download through **Open Session…**. If I2 was blocked, use the download from I1. | Each file reopens with the expected graph, names, and view. |
| I4 | In the large or nested case, use Component-Local Unfold and continue editing. Save again. | The restored graph remains usable and the next complete download reopens. In the nested case, unfold `level0()` to inspect its retained inner calls. |
| I5 | Keep the browser open for at least 30 seconds after saving, then save once more. | Later downloads still work. The reviewing agent checks resource cleanup using the existing automated download tests. |

Record unavailable browsers as **Not available**, with the other browsers' individual results. A file size alone is insufficient for a pass; I3 checks that the completed bytes reopen.

## Browser results, 2026-11-29

| Step | Small graph, `completed.html` | Large graph, Pong HTML | Nested session, `ui.html` |
| --- | --- | --- | --- |
| I1 | Passed | Passed | Passed |
| I2 | Passed | Passed | No pass recorded. The earlier attempt was interrupted by the browser's download-permission prompt. |
| I3 | Passed | Passed | Failed on `1dc8d06`. Save Session downloaded [ui_session_save-7.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/ui_session_save-7.json) (179,928 bytes). The build's Open Session parser rejects it with `document.finalSm cannot be null without a Reduction Outcome`. |
| I4 | Outside this small-graph case | Passed | Untested |
| I5 | Passed | Passed | Untested |

These browser results were reported by the user. Browser version and coverage across Safari, Chrome, and Firefox remain unrecorded for this run.

The saved file contains complete JSON with 41 graph elements. It matches the nested example's node IDs. The nested input has no reduction outcome or final-score field. After Open Session restores that composite session, Save Session writes `document.finalSm: null` without an outcome. In a recovery copy, removing only that field makes the original build's parser accept the file. The regular viewer round trip still needs a fix. The original download's SHA-256 is `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`. [Score metadata regression in Ticket 73](../../issues/73-safe-fallback-and-incomplete-results.md#2026-11-29--composite-session-can-save-a-snapshot-it-cannot-reopen).

## Round 06 candidate, 2026-11-30

The viewer fix is implemented on `codex/phase-2.8.2-call-refolding`. A new build and unchanged reproduction files are preserved in [`browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/`](../../exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/). The new `ui.html` is 1,394,512 bytes (SHA-256 `ce3f6895354c6585577d1ccc997c72e0ffcdf02b3f29f6348245d6f267196325`). The prior failing download remains byte-for-byte unchanged at 179,928 bytes (SHA-256 `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`).

The production-handler Open → Save → Open lifecycle, the exact previous download, malformed-score rejection, `level0()` local unfold, and subsequent save/reopen pass headlessly. **No rendered browser run was performed for this candidate.** I3–I5 for the nested session and the Safari/Chrome/Firefox matrix remain pending; the headless results do not count as browser acceptance. Use the build README's sequence and record the browser/version and observed download results here when performed.

## Follow-up candidate, 2026-11-30

The user reported that the prior Round 06 candidate opened `nested-session.json` but its untouched Save Session download failed to reopen with `document.finalSm cannot be null without a Reduction Outcome`. The attached failing file is 179,928 bytes with SHA-256 `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`; it is byte-for-byte the preserved pre-fix browser download above.

The candidate's save guard treated `undefined !== null` as an existing Reduction Outcome. JSON then omitted the undefined outcome property but retained `finalSm: null`. Commit `07d5eb4` now emits outcome metadata only for a string outcome and omits an unavailable null score when the outcome is undefined. A regression reproduces the exact parser error before the fix and passes through production serialization and parsing after it. The focused snapshot-validation and download-lifecycle classes pass 17 tests; `make test` still cannot start because `pytest` is unavailable.

The regenerated build is [`ui.html`](../../exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/ui.html), 1,394,534 bytes, SHA-256 `990188b43acee836ba1e472969bd61e6ca951042bc57896af9d4344029e924e9`. Open this build for the repeat I1–I5 nested-session check. **Rendered browser acceptance remains pending**; no browser pass is claimed for this candidate.

## Round 07 live-weight candidate, 2026-11-30

The stale accumulated-weight fix is preserved in [`ui.html`](../../exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/ui.html) with the compact [`incomplete-local-unfold.json`](../../exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/incomplete-local-unfold.json) reproduction. It starts at 1.0; after right-clicking `nested()` to unfold its retained inner transition, the live weight should be 7.0. Save, reopen, and check that the graph and displayed weight remain 7.0. The browser/version and results have not yet been reported for this candidate; acceptance remains pending.

## Version check, 2026-12-14

The user reported that a later saved file could not be opened. The main table above was still linking the nested case to the older `1dc8d06` viewer; it now points to the Round 08 working-tree viewer. A recent `ui_session_save-17.json` in Downloads (179,973 bytes; SHA-256 `e5232040e99bb91b3165743cdf797289e3d12c531caef6fd248f3e17a77e7b2b`) has the known composite shape with `finalSm: null` and no Reduction Outcome. The parser extracted from the old HTML rejects that file with `document.finalSm cannot be null without a Reduction Outcome`; the parser extracted from the Round 08 HTML accepts its 41 elements and normalizes that legacy field. The file's originating viewer and the user's precise error have not been independently confirmed. This parser replay is not a rendered-browser I3–I5 pass; retry the saved file and the subsequent save/reopen sequence in the Round 08 HTML.

## User result, 2026-12-14

The user reported that all Section I tests passed. Exact browsers, versions, and builds were not specified in that report. They also reported slow folding/unfolding of `p79` in the old Pong HTML and slow opening of a later saved file. The saved file and optimization follow-up are recorded in [Ticket 79](../../issues/79-pong-fold-and-session-performance.md).

[Back to the section list](README.md)
