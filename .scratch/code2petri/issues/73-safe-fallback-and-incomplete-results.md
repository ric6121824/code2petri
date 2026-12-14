# 73: Preserve exit boundaries and report incomplete reduction honestly

**What to build:** Python analysis and the generated viewer refuse whole-net Unstructured fallback when it would erase an exit or violate the applicable component assumptions. Users retain the graph and safe local reduction actions. When analysis cannot safely complete, export still produces the preserved diagram, with final SM explicitly unavailable and Accumulated Reduction Weight shown separately. Deliver this independently verifiable safety-and-reporting slice of Phase 2.8.2 — Call Refolding and Exit Preservation.

**Blocked by:** None (can start immediately).

**Status:** ready-for-human

- [ ] Reconstruct the state immediately before the invalid final fold in the retained standalone Dots & Boxes session. Refuse the fallback that selects the normal sink and consumes the exceptional exit: both exits survive, and running weight 22 is not transformed into the invalid apparent final score 2200.
- [x] Validate distinct justified source and sink boundaries, applicable single-entry/single-exit structure, complete source-to-sink coverage, consumed-place markings, incident/crossing interfaces, and relevant arc weights. Multiple exits, disconnected remainders, missing exits, identical source/sink, or unsupported interfaces cannot be repaired by choosing an arbitrary boundary.
- [x] Reject unsafe candidates during discovery and independently revalidate immediately before execution, including stale or directly supplied candidates in Python and browser entry points. Validate before changing graph state, allocating component IDs, advancing counters, or committing history.
- [ ] Refusal preserves nodes, arcs, tokens, weights, names, metadata, accumulated weight, component allocation, history, and camera. Provide a specific explanation; do not leave partial replacement or misleading success state.
- [x] Preserve weights and markings under the applicable validated reduction rules. Explicitly refuse unsupported weighted rewiring or internal-token consumption rather than silently creating unit arcs or dropping tokens. Preserve valid local reductions inside a larger unsupported graph.
- [x] Retain supported single-exit workflow reductions, including legitimate Unstructured components and their established penalties. Update legacy tests that forced numeric results for invalid non-WF inputs; preserve dead ends and infinite loops as faithful diagrams rather than forcing termination.
- [x] Represent three distinct Reduction Outcomes: completed through structured components, completed using Unstructured components, and incomplete analysis with its remaining graph preserved. Preserve the historical meaning of the structural-reducibility indicator; it must not stand in for completion. A single remaining transition or stored number alone does not prove a valid final SM.
- [x] For incomplete analysis, continue exporting the preserved diagram and display “Final SM unavailable—reduction incomplete” with its reason. Report Accumulated Reduction Weight separately. Never present the first remaining transition, zero, or the running total as a verified final SM. Keep legitimate completed scores and actual input/output-error behavior correct.
- [ ] Carry outcome, reason, and final-score availability consistently through public analysis results, CLI messages, JSON, supported graph exports, generated HTML presentation, inspector/playback, and saved document state. Export the intended preserved result rather than an unrelated earlier playback state.
- [x] Keep supported legacy sessions openable without guessed topology repairs. Missing completion evidence is unknown, not proof of final SM. Validate recognized new metadata and reject malformed incoming state transactionally, preserving the active document.
- [ ] Verify through public Python API/CLI/export behavior and existing production viewer action, parity, history, and session/export seams. Cover multiple sources/sinks, missing or identical boundaries, disconnected nodes, marked interiors, crossing interfaces, unsupported weights, stale/direct candidates, valid local folds, and all three Reduction Outcomes with independent topology and score-availability assertions.
- [ ] Record an actual regenerated Dots & Boxes browser check of refusal, preserved exits, explanatory status, accumulated weight, save/reopen, and continued valid editing. Record artifact and source identities and distinguish performed checks from unperformed browser acceptance.

## Context and limits

Follow the canonical Phase 2.8.2 specification and ADR 0007, which amends ADR 0003's fallback applicability. This ticket is independent of Ticket 72 and does not wait for Ticket 71's scoring construction. It does not implement multi-exit Call Refolding, approve a common-sink projection, repair already-damaged historical topology, or change parent-ticket status.

Specification: [Phase 2.8.2 — Call Refolding and Exit Preservation](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md). Design record: [Confirmed question tree](../specs/phase-2.8-ticket-71-question-tree.md).

## Comments

### 2026-11-03 — Approved publication

Published after the user approved the three-ticket breakdown, scopes, and blocking edges. Tickets 72 and 73 can start independently; Ticket 71 is blocked by both. Publication does not claim implementation or browser acceptance.

### 2026-11-03 — Implementation progress

Implemented in the Ticket 73 work branch: Python fallback validation and incomplete `ReductionOutcome` reporting, browser Unstructured candidate revalidation, preserved-result HTML/PNML export metadata, and snapshot outcome validation. Focused API, CLI, Python export, headless viewer, PNML, and session tests pass. The regenerated Dots & Boxes browser check (refusal, preserved exits, save/reopen, and continued editing) was not performed in this worktree; keep this ticket open for that acceptance and the remaining integration review.

### 2026-11-03 — Integrated review and validation

Integrated into `codex/phase-2.8.2-call-refolding` at candidate commit `10c7553b1c8459e0777ee2790a076123de88c0f7` before this tracking update. Final Spec review found no remaining code violations; final Standards review found no documented-standard breaches. The 62 focused viewer action, expansion, and reduction tests pass; `compileall` and `git diff --check` pass. Actual regenerated Dots & Boxes browser acceptance remains unperformed. The original retained standalone session needed to reproduce the historical final-fold refusal was not available as a browser artifact in this integration worktree, so do not count the current regenerated graphs as that specific acceptance. Keep the ticket open for the human browser check.

### 2026-11-03 — Current candidate review state

The user-supplied round-01 review's original fallback finding was measured against the pre-implementation publication commit; the integrated Ticket 73 fallback and incomplete-result fixes remain present. Final Spec review of candidate `0d7ecee` found no mismatch, and Standards review found no documented breach. The regenerated browser-expanded and backend-inlined artifacts are recorded in Ticket 72, but they do not reconstruct the historical retained standalone session for the specific refusal scenario. That browser acceptance remains open.

### 2026-11-03 — Historical browser scenario skipped

The user attempted to open the old graph needed for the historical invalid-fallback browser check. The viewer rejected it with `Invalid Fold State Snapshot: graph or restoration data contains a duplicate node ID`. The user chose to skip this scenario. No topology repair was attempted, and the pre-fix `backend-inlined_session_save.json` in the generator export folder is the Fold/Unfold leak progression, not the historical pre-fallback graph. Keep the historical refusal acceptance unchecked and the ticket `ready-for-human`; regenerated Phase 2.8.2 HTML does not substitute for the unavailable old graph.

### 2026-11-17 — Checklist audit

- **Fallback and revalidation.** The Python and generated-viewer tests passed for multiple exits, disconnected remainders, identical boundaries, unsupported weights, consumed markings, and stale candidates. Additional source/sink fixtures verified refusal of multiple sources or a missing sink. The browser engine rejected directly supplied unsafe candidates and the generated fold action left the graph, score, component counter, history, and camera unchanged. The engine returned a reason. The interactive click handler returns failure without displaying that reason, so the complete refusal-feedback row remains open. [Python safety tests](../../../tests/test_fold_reduction.py#L366), [viewer revalidation](../../../tests/test_html_viewer.py#L3830), [click handler](../../../code2petri/viewer/template.html#L2973).
- **Completed controls and incomplete reporting.** The structured and Unstructured controls retain their existing results, including an Unstructured penalty of `156` and final SM of `160` in the single-exit control. The single-place loop stays incomplete. A disconnected graph retains valid local reductions. The public CLI and graph exports tested here preserve the remaining graph and report the reason and accumulated weight separately from unavailable final SM. [Unstructured and loop controls](../../../tests/test_fold_reduction.py#L301), [export tests](../../../tests/test_fold_reduction.py#L455), [CLI and HTML test](../../../tests/test_cli_fold_inline.py#L28).
- **Session validation.** The outcome round-trip test passed. A supplemental replay of the generated viewer's Open Session handler confirmed malformed score metadata is rejected before replacing the active graph or clearing history. A parseable legacy snapshot with a stored number and no outcome evidence still has unknown completion. [Outcome round trip](../../../tests/test_html_viewer.py#L7740).
- **Saved accumulated weight remains inconsistent after live changes.** In a headless fixture, the production save context recorded `2` from the playback net while the live graph and viewer PNML export reported `7`. Final SM correctly stayed unavailable. This leaves the full cross-surface reporting and verification rows open alongside the historical and regenerated Dots & Boxes browser checks. [Save context](../../../code2petri/viewer/template.html#L4048), [viewer export](../../../code2petri/viewer/template.html#L4224).

### 2026-11-18 — Browser walkthrough

Follow [H — Incomplete results and preserved exits](../reviews/browser-checks/H-incomplete-results.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-18 — Incomplete-score status pushes toolbar buttons out of view

During Section G on `1dc8d06`, the user saw Final SM become unavailable as expected, but the long status pushed toolbar buttons outside the window. Keep a short visible `Final SM unavailable` label and the separate accumulated weight in the toolbar. Make the full explanation available in a visible or keyboard-accessible detail and keep actions reachable at narrow widths. Check the generated viewer with the Dots & Boxes reason at widths around the toolbar breakpoint and with the completed-score control. [Section G results](../reviews/browser-checks/G-refolding.md#browser-results-2026-11-18).

The supplied PNML records an incomplete outcome, unavailable final SM, and accumulated weight `61`. This verifies the fields in that export. Comparison against the matching saved JSON and live view remains open, as does the historical fallback reproduction.

### 2026-11-18 — Section H browser pass and export verification

The user reported H1–H7 passed on `1dc8d06`. This covers the fresh two-exit example, preserved exits after an attempted fold, session save/reopen, rejection of contradictory score metadata, and the completed single-exit control. Inspection of the H5 PNML confirmed the original graph's topology, arc weights, and initial token, the edited `Error` label, and the incomplete outcome with accumulated weight `2` and no numeric final SM. [Section H results](../reviews/browser-checks/H-incomplete-results.md#browser-results-2026-11-18).

The historical `22 → 2200` reproduction remains skipped. The Dots & Boxes toolbar overflow and the remaining Dots & Boxes refusal and export-parity checks remain open.

### 2026-11-29 — Composite session can save a snapshot it cannot reopen

Reproduced I3 with [ui_session_save-7.json](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/ui_session_save-7.json) and the generated viewer's parser at `1dc8d06`. The nested composite input has no Reduction Outcome or final-score field. Open Session restores that analysis state with a null score internally, and the next Save Session emits `document.finalSm: null` without `document.reductionOutcome`. Open Session rejects the emitted pair before restoring the graph. Removing only the stray score field from a copy allows parsing all 41 elements. [Section I results](../reviews/browser-checks/I-downloads.md#browser-results-2026-11-29).

Keep missing score metadata absent when resaving a composite session with no outcome. Preserve explicit incomplete and unknown outcomes, valid completed scores, and rejection of contradictory score metadata. Add a regression through the generated viewer's Open → Save → Open actions using a composite snapshot without an outcome. Verify the nested component can still be locally unfolded. Consider narrowly normalizing already-emitted composite snapshots that have a null score and no outcome or competing score evidence.

### 2026-11-30 — Session reopen repair handoff

[Round 06](../reviews/phase-2.8.2-implementation-review-round-06.md) reproduces the nested Open → Save → Open failure on both viewer revisions and records the repair and browser retest.

### 2026-11-30 — Round 06 snapshot repair implemented

Commits `14a50ea` and `efe8d41` fix the composite session round trip. The viewer omits an unavailable `finalSm` when no Reduction Outcome exists, while preserving numeric legacy scores and explicit outcome metadata. Open Session narrowly normalizes the known old schema-v1 composite download on its parser-owned copy and still applies ordinary snapshot validation. Tests cover the exact 179,928-byte prior browser download, the production Open → Save → Open path, rejection without replacing active graph/history, `level0()` Component-Local Unfold, and a second save/reopen. Focused snapshot validation and download lifecycle tests pass 16/16. The regenerated browser candidate and hashes are in [the Round 06 export folder](../exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/). Headless success does not close rendered-browser acceptance; keep the relevant human checks open.

### 2026-11-30 — Undefined outcome save follow-up

The user retested the `efe8d41` candidate and reported the same Open → Save → Open error. The attached download exactly matches the preserved 179,928-byte failure (`dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf`). The remaining case was `reductionOutcome === undefined`: the prior `!== null` guard serialized `finalSm: null`, while JSON dropped the undefined outcome. Commit `07d5eb4` now treats only string outcomes as present; the regression failed with the reported parser error before the fix and passes after it. The 17 focused snapshot and download tests pass. A new build is in [the follow-up export folder](../exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/). Browser retest remains open.

### 2026-11-30 — Live accumulated-weight persistence fixed

Round 07 found that Save Session used a precomputed playback net for `accumulatedReductionWeight`, even after local graph edits. Commit `0cc4ec8` now uses the same live graph conversion as the viewer display and PNML export, falling back only when that converter is unavailable. The small regression fixture exercises Component-Local Unfold from weight 1.0 to 7.0, then save, parse/reopen, and display checks. The focused snapshot and download test classes pass 18 tests. A fresh browser candidate is preserved at [the Round 07 export folder](../exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/); manual browser acceptance remains pending.

### 2026-12-01 — Round 08 toolbar sizing update

The working tree gives the incomplete-result status a dedicated toolbar grid slot, moves the responsive wrap breakpoint to 1280px, and wraps the controls so narrow windows keep the actions reachable. The accumulated-weight label is visually compact and retains its full accessible name; the full incomplete reason remains available on the keyboard-focusable status. The rendered check and results are recorded immediately below. The live/JSON/PNML comparison remains open.

### 2026-12-01 — Round 08 toolbar browser check

The regenerated Dots candidate was checked in VS Code `1.148.0` / Electron `43.8.10` / Chrome `150.0.7871.250`. At a 760px viewport, the incomplete-result status wrapped into two toolbar rows without horizontal overflow; all four actions remained within the viewport. The visible status remained compact, the complete reason was available through `aria-label` and `title`, Final SM remained unavailable, and accumulated weight remained separately visible as `61.0`. A generated single-exit control retained Final SM `3.0` at the same width. At 1024px the toolbar fit on one row.

The artifact identities and check details are in the [Round 08 browser pack](../exports/browser-checks/d903de0-working-tree-20261201/README.md). This does not cover the historical invalid-fallback session, click-feedback refusal behavior, saved JSON/PNML parity, or the remaining public API/export/session verification; keep those checklist rows open. No test suites were run for this browser pass.
