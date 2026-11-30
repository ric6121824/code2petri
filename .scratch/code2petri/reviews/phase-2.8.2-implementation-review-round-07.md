# Phase 2.8.2 — Implementation Review, Round 07

- **Review date** 2026-11-30
- **Branch** `codex/phase-2.8.2-call-refolding`
- **Candidate** `c2d2614421e87f21a28e327b2449546d6473b8d9` plus the current working-tree changes reviewed in Round 06
- **Comparison base** `b83875b90fc2a8082cbe8fe162ac4025e344ecd6`
- **Follow-up to** [Round 06](phase-2.8.2-implementation-review-round-06.md)

## Finding — Saved accumulated weight can be stale

In `code2petri/viewer/template.html`, `getFoldStateDocumentContext()` records `accumulatedReductionWeight` using `stepNets[totalSteps] || originalNet` (around line 4077). After a user performs a local fold or Unfold on an incomplete result, the current Cytoscape graph can differ from that playback snapshot. Saving then records a weight for the old graph; reopening the session can show an accumulated weight that disagrees with the restored graph.

**Suggested fix:** calculate the saved weight from the live graph through `currentGraphToNet()` before serializing the session, with a fallback only for contexts where no live graph is available. The viewer already uses the live graph for its accumulated-weight display (around lines 3234–3236). Add a regression that changes the graph through a local fold or Unfold, saves and reopens the session, then checks that the saved and displayed accumulated weights match the live graph.

This was the P2 finding from the Round 06 review. No code change was made as part of this report.

## Browser check

The user reports that the browser check passed. The report does not include the browser/version, candidate artifact, or scenario details, so this records the result without attributing those specifics.

## Verification

This round records the review finding and the user's browser-check update. No tests were run for this report.

## Resolution — 2026-11-30

Implemented in commit `0cc4ec8` (`fix: save live accumulated reduction weight`). `getFoldStateDocumentContext()` now calculates `accumulatedReductionWeight` from `currentGraphToNet()` whenever the viewer has a Reduction Outcome and a live graph converter. It falls back to the playback net only when that converter is unavailable. The same live-graph conversion drives the incomplete-result display and PNML export.

Added the compact [live-weight fixture](../../../tests/fixtures/viewer_live_weight_incomplete.json), with a visible component at weight 1.0 and a retained inner transition at weight 7.0. The regression opens it through the production restore function, performs Component-Local Unfold, checks the live display, saves and parses the snapshot, reopens it, and confirms the saved and displayed weights remain 7.0. The full nested recovery lifecycle remains a separate test.

The focused snapshot-validation and download-lifecycle classes pass 18 tests. The canonical `make test` command was attempted but cannot start because `pytest` is unavailable. No full-suite pass is claimed.

Standards review found no documented breach or smell. Spec review found no missing or unrequested behavior. A fresh browser build and compact session are preserved in [`exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/`](../exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/). Its README records the generation command, file hashes, and a 1.0 → 7.0 manual check. Rendered-browser acceptance for this candidate is pending.
