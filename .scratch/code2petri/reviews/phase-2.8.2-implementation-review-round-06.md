# Phase 2.8.2 — Implementation Review, Round 06

- **Review date** 2026-11-30
- **For** Luna
- **Browser candidate** `codex/exception-ticket77-hardening` at `1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38`
- **Also reproduced on** `codex/phase-2.8.2-call-refolding` at `9d37b572f735dee6edab4257f0da807632ba8b08`
- **Ownership** [Ticket 73 owns the viewer fix](../issues/73-safe-fallback-and-incomplete-results.md). [Ticket 52 owns the browser download retest](../issues/52-reliable-save-session-downloads.md).

## Finding — Save Session produces a nested snapshot that Open Session rejects

Open [`ui.html`](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/ui.html), load [`nested-session.json`](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json) through **Open Session…**, click **Save Session**, then open the downloaded JSON through **Open Session…**. The initial load and download succeed. Reopening the download reports `Invalid Fold State Snapshot: document.finalSm cannot be null without a Reduction Outcome`. The saved nested graph should reopen and remain editable, including Component-Local Unfold of `level0()`.

The [actual browser download](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/ui_session_save-7.json) is complete JSON with 41 graph elements, 179,928 bytes, and SHA-256 `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`. Keep it as failing evidence. The example pack and user download are currently local files in the project checkout. Use those paths or copy the relevant files into an isolated checkout for reproduction.

1. The input is a schema-version-1 composite Fold State Snapshot without `document.reductionOutcome` or `document.finalSm`.
2. `restoreFoldStateSnapshot()` leaves the composite session without a Reduction Outcome and sets the viewer's internal `payload.final_sm` to `null` because no final score is available.
3. `getFoldStateDocumentContext()` writes that `null` as `document.finalSm`, while only emitting the outcome fields if a Reduction Outcome exists.
4. `parseFoldStateSnapshot()` rejects the resulting combination before graph restoration. Removing only `document.finalSm` from a disposable copy lets that same parser and Open Session handler restore all 41 elements. [Save context and restore](../../../code2petri/viewer/template.html#L4048), [score validation](../../../code2petri/viewer/engine/session_snapshot.js#L752).

## Verification performed in this round

Replayed the real Open Session and Save Session event handlers from both revisions in Node with headless Cytoscape. The replay used the production snapshot parser, serializer, and download helper, with file and download operations simulated. Both revisions opened the original nested input, produced `finalSm: null` with no outcome in the captured download, and rejected it on the next open. Both also rejected the actual browser download with the same error. The recovery copy opened, and [`invalid-score.json`](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-score.json) still failed with `incomplete reduction cannot include a final SM`. The replay confirms the serialization defect. Browser download behavior and continued unfolding on a repaired build need verification.

## Implementation handoff

1. Add a regression at the generated viewer's Open → Save → Open boundary. Open a composite snapshot with a retained local unfold and absent score metadata, capture the actual saved JSON, and reopen it through the existing event handler. Use the saved demo's lifecycle test as an example in `tests/test_exception_sequence_fold.py` on the hardening branch. Both branches have `TestFoldStateSnapshotValidation` and `TestSessionDownloadLifecycle` in `tests/test_html_viewer.py`. Include a second save after reopening to catch reintroduction of the invalid field.
2. Make the saved document context omit the stray null `finalSm` when the session has no Reduction Outcome. Preserve validated completed scores, explicit incomplete and unknown outcomes, and accumulated-weight reporting. Preserve the existing interpretation of legacy numeric scores without completion evidence. A composite session without score evidence should reopen without inventing a score or a completed reduction.
3. Recover downloads already written by the affected viewer. At the snapshot boundary, normalize the known schema-version-1 composite signature on the parser-owned copy. Require an absent `reductionOutcome`, an explicit `finalSm: null`, and no other score-availability, accumulated-weight, or explanation fields. Omit only the stray field and run the ordinary structural and metadata validation. Verify that the exact browser download opens and that the next save uses the corrected form. Keep rejecting contradictory outcome metadata and malformed graph or restoration records. A rejected open must preserve the active session and its history.
4. Exercise the complete nested round trip with the original input and the recovered download. Check graph connections, names, positions, viewport, and retained restoration. Verify Open Session clears chronological Undo/Redo and that Component-Local Unfold of `level0()` still works. Use the completed and incomplete fixtures from [Section H](browser-checks/H-incomplete-results.md) as score controls. Run the focused snapshot-validation and download-lifecycle tests.
5. Generate fresh HTML containing the fix and finish [Section I](browser-checks/I-downloads.md#browser-results-2026-11-29) for the nested case. I3 must reopen an ordinary new download and the prior browser download. I4 must continue unfolding and editing after reopen. I5 must confirm a later save can be downloaded and reopened. Retry I2 when browser permission allows rapid saves, and record any prompt that still blocks the test. Retain the already reported small and Pong passes for the previous build. Record the browser and version, build identity, and results for Safari, Chrome, and Firefox as available.

I3 belongs to Ticket 73 because the viewer emitted incompatible score metadata. Ticket 52's download grace period and I2 permission prompt are separate from that failure. The historical Dots & Boxes `22 → 2200` reproduction and the toolbar overflow remain separate Ticket 73 findings. [Outcome contract](../../../docs/adr/0007-preserve-exits-and-report-incomplete-analysis.md), [snapshot and download specification](../specs/phase-2.9-session-snapshot-optimization.md).

## Resolution — 2026-11-30

Implemented on `codex/phase-2.8.2-call-refolding` in commits `14a50ea` and `efe8d41`.

- The production save context omits `finalSm` when an outcome-free composite has no numeric legacy score. It retains numeric legacy scores without inventing completion evidence, and keeps explicit completed, incomplete, and unknown outcome fields intact.
- The parser recovers only the known schema-v1 composite shape with an explicit `finalSm: null`, no Reduction Outcome, and no other recognized score-availability, accumulated-weight, or explanation fields. It deletes only that field on its parser-owned copy, then runs the existing structural and metadata validation.
- Regression coverage replays production Open Session and Save Session handlers against the original nested input, the exact preserved browser download, and malformed score metadata. It checks graph, names, positions, viewport, transactional history behavior, `level0()` Component-Local Unfold, and a second save/open after unfolding.
- Standards review found no documented breach. A duplicate test assertion was factored into a helper. Spec review found no missing requirement or unrequested behavior in the implementation diff.

The focused snapshot-validation and download-lifecycle classes pass 16 tests. The exact prior browser file remains preserved with SHA-256 `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`.

The canonical `make test` command was attempted once after implementation but could not start because the environment has no `pytest` executable (`make: pytest: No such file or directory`). `python3 -m pytest` is unavailable as well. No full-suite pass is claimed.

A fresh candidate is preserved in [`exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/`](../exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/). Its `ui.html` is 1,394,512 bytes with SHA-256 `ce3f6895354c6585577d1ccc997c72e0ffcdf02b3f29f6348245d6f267196325`. The folder README records the generation command and hashes for all fixtures. **Rendered browser acceptance is still pending**; no Safari, Chrome, or Firefox result is claimed. See [Section I](browser-checks/I-downloads.md#round-06-candidate-2026-11-30).

## Browser follow-up — 2026-11-30

The user retested the Round 06 candidate and reported that opening the untouched Save Session download still produced `document.finalSm cannot be null without a Reduction Outcome`. The attached 179,928-byte file has SHA-256 `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`, exactly matching the preserved original failing download. The first regression modeled an explicit `null` outcome and did not cover an undefined outcome state. The save context used `reductionOutcome !== null`, which treats `undefined` as present; JSON omitted that outcome property but kept `finalSm: null`.

Commit `07d5eb4` changes both save-context guards to recognize only string outcomes. A new test serializes a composite with `final_sm: null` and an undefined outcome, then reopens it through the production parser. It failed before the fix with the reported message and passes after the fix. Focused snapshot-validation and download-lifecycle checks pass 17 tests. `make test` was attempted but cannot start because `pytest` is unavailable.

The fresh build is preserved at [`exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/`](../exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/). Its `ui.html` is 1,394,534 bytes with SHA-256 `990188b43acee836ba1e472969bd61e6ca951042bc57896af9d4344029e924e9`. The README records the generation command and hashes, and the folder includes the exact attached failure. The user has not yet retested this regenerated build; rendered browser acceptance remains pending. See [Section I](browser-checks/I-downloads.md#follow-up-candidate-2026-11-30).
