# 85: Keep imported PNML scores separate from live analysis

**What to build:** Show recognized Code2Petri PNML scores and outcomes as imported analysis information while showing the active session's calculated weight and final SM separately.

**Blocked by:** [83 — Open single-page PNML as a new editable session](83-open-single-page-pnml-as-new-session.md).

**Status:** resolved

- [x] Validate recognized analysis information from the CLI and viewer PNML encodings before using it. Display imported provenance, Reduction Outcome, reasons, and available scores with their original attribution.
- [x] Check completed and incomplete exports and a plain PNML control. Include a CLI export whose final analysis score describes a later state than the exported graph. Show a numeric final SM for the active session only when its completion evidence qualifies.
- [x] Preserve the distinction between firing quantities on arcs and Transition Weight used as complexity evidence. Verify invalid recognized values cannot be presented as valid imported or active analysis results.
- [x] Edit the imported graph, save a Fold State Snapshot, reopen it, and verify that imported information stays attributed to the original analysis while current-session reporting reflects the reopened graph.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: Imported CLI and viewer analysis is attributed to the original PNML and survives snapshot saves. The active session shows its own weight and withholds final SM without verified completion. Tests cover completed, incomplete, plain and invalid scores, including export before and after unfolding.
