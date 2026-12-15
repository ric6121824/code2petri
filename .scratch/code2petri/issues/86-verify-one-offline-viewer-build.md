# 86: Verify one offline Viewer Build across the walkthroughs

**What to build:** Give testers one named standalone Viewer Build and a step-by-step guide for opening the Phase 2.11 fixtures. Record a rendered offline acceptance run that identifies the build, fixtures, and browser independently.

**Blocked by:** [82 — Open supported historical Code2Petri HTML as data](82-open-supported-historical-html-as-data.md), [84 — Open PNML with multiple pages and supported references](84-open-paged-pnml-and-references.md), and [85 — Keep imported PNML scores separate from live analysis](85-preserve-imported-pnml-analysis-provenance.md).

**Status:** resolved

- [x] Name the standalone viewer artifact and identify the exact inputs in the walkthrough. Preserve earlier browser evidence with its original HTML and build attribution.
- [x] Run the local-file viewer offline with Pong and both Dots & Boxes variants, a compatible nested Fold State Snapshot, supported historical HTML, and CLI, viewer, and external PNML fixtures. Check Viewer Build and document identity, both call expansion paths, separate outcomes, eligible folding and local restoration, Save Session and reopen, and PNML re-export and score provenance.
- [x] Verify file-switching and failure behavior with unsaved edits, including Save, Discard, Cancel, and rejection of an invalid input. Record the observed results with the Viewer Build, fixture identity, browser and version. Exercise supported browsers where available and name the coverage gaps.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: Viewer Build 75ad3f6a17e0ab77 has recorded offline rendered runs in Chrome 159.0.8154.59, Edge 159.0.4402.55 and Firefox 162.0. Chrome and Edge exercised the named walkthrough actions. Firefox covered opening and identity. Safari WebDriver could not start because remote automation is disabled. See the [walkthrough and evidence](../exports/phase-2.11/README.md).

2026-12-15: The user reported that chat walkthrough Tests 4–5 passed on Viewer Build `75ad3f6a17e0ab77`. The manual report covers PNML provenance, export and reopen, and rejection of an invalid snapshot. Browser and version are unrecorded. Tests 1–3 retain their earlier build attribution in the [manual acceptance record](../exports/phase-2.11/manual-acceptance.md).
