# 72: Preserve normal and exceptional exits during browser call expansion

**What to build:** Expanding a resolved call in the generated viewer preserves the callee's distinct normal and exceptional outcomes and connects each to the correct caller destination. Users can expand and collapse a call without losing unrelated work, changing execution meaning, or introducing duplicate complexity contributions. Deliver the browser-expansion slice of Phase 2.8.2 — Call Refolding and Exit Preservation; opaque Call Refolding belongs to Ticket 71.

**Blocked by:** None (can start immediately).

**Status:** ready-for-human

- [x] Reproduce the direction-coercion expansion defect using the retained standalone Dots & Boxes reference export. Verify successful return reaches the caller's next statement and uncaught raise reaches its exceptional boundary; neither outcome is disconnected or routed to the other destination.
- [x] Identify normal and exceptional boundaries independently using semantic roles and validated provenance. Match the accepted backend Inline Expansion contract while testing independently expected reachable markings or execution traces, rather than relying only on implementation parity.
- [x] Preserve exception routing with and without caller handlers, including nested handlers. Create or reuse an exceptional function boundary where the accepted contract requires it. Do not invent a reachable normal return for an exception-only callee merely because it contains an unused normal-end placeholder.
- [x] Replace a paired opaque exception alternative only when an explicit callee exceptional outcome replaces it. Retain the existing bounded opaque-call exception behavior when the callee has no explicit exceptional exit. Do not add exception-type inference or unsupported finally-override semantics.
- [x] Preserve unique identities for nested and repeated call occurrences, call-resolution and return information, source evidence, hierarchy, call-result ownership, and exception-alternative associations. Remap cloned references to their cloned owners.
- [x] Preserve arc weights and the accepted backend initial-marking policy: cloning the callee does not introduce an extra invocation token. Expansion containers contribute no fictitious operation or duplicate transition weight to the top bar or export.
- [x] Expansion and collapse operate on the current graph, preserving unrelated live folds, committed names, metadata, positions, and subsequent independent edits. Preserve the current camera and viewing preferences.
- [x] Missing or ambiguous boundary information produces a specific refusal. Failed and unchanged actions leave graph state, component allocation, Undo/Redo history, and success messaging consistent; no partial splice remains.
- [x] Undo/Redo, save/open, and PNML export retain correct occurrence identities, outcome alternatives, weights, and restoration data. Exported execution behavior agrees with the visible expanded graph; reopening permits continued editing.
- [x] Verify through the existing production generated-viewer action and session/export seams, covering normal-only, exception-only, no-explicit-exception, repeated/nested calls, handlers, non-unit weights, metadata ownership, initial markings, and existing edits. Retain valid backend controls.
- [ ] Record an actual regenerated Dots & Boxes browser check of expansion/collapse, both outcome routes, score accounting, save/reopen, and continued editing. Record generator/source identities and distinguish agent-run, user-run, failed, interrupted, and unperformed checks; headless tests alone do not satisfy browser acceptance.

## Context and limits

Follow the canonical Phase 2.8.2 specification and ADR 0006's bounded exception semantics. Ticket 73 independently guards unsafe whole-net fallback and incomplete-result reporting. Ticket 71 depends on both fixes. Do not modify or close Tickets 66 or 70, rewrite the original failing artifacts, or implement opaque Call Refolding in this ticket.

Specification: [Phase 2.8.2 — Call Refolding and Exit Preservation](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md). Design record: [Confirmed question tree](../specs/phase-2.8-ticket-71-question-tree.md).

## Comments

### 2026-12-14 — Lost bounded exception on saved call restoration

The user reported that restoring `last_frame = call: draw_frame()` in the original [exception demonstration session](../examples/exception_fold_demo_global_20261117_session_save.json) removes `exception: last_frame = call: draw_frame()` and breaks the path to `except_entry`. The saved occurrence `t6` has normal interior `inline_draw_frame__t1`, while its restoration record lists `t6__exception` for removal and does not include that alternative or its `p6 → t6__exception → p4` edges. A focused replay of the current local-restoration handler confirmed removal of the alternative and its handler connection. The callee has no modeled explicit exception exit, so the bounded caller exception must be retained under this ticket's acceptance criteria. Investigate compatible restoration of this legacy record and current generated records, including routes, weights, history, and save/reopen; do not infer exception classes. [Section J report](../reviews/browser-checks/J-exception-opacity.md#user-report--2026-12-14).

Commit `d600a27` repairs the legacy and newly generated restoration paths. Headless Chrome 158 restored the original bounded route in J4 at full and dimmed opacity and in the nested K5 workflow. The browser-expanded control also retains the branch's original contribution and arc weights. A conflicting legacy route is refused with the active graph and history intact. [Implementation and verification](../reviews/phase-2.8.2-human-check-handoff-2026-12-14.md#implementation-and-verification)

### 2026-11-03 — Approved publication

Published after the user approved the three-ticket breakdown, scopes, and blocking edges. Tickets 72 and 73 can start independently; Ticket 71 is blocked by both. Publication does not claim implementation or browser acceptance.

### 2026-11-03 — Agent implementation and remaining browser check

Implemented Ticket 72 on the generated viewer. Production-action tests cover normal/exception alternatives with handlers, exception-only and normal-only callees, bounded opaque exceptions, uncaught exceptional boundaries, nested and repeated calls, refusal of ambiguous boundaries, weighted arcs, cloned result ownership, current-graph edits, camera/position preservation, action history, session restoration data, and PNML export. The test suite also checks reachable markings independently for the two outcomes.

**Agent-run:** `python3 -m unittest tests.test_interactive_expansion.TestCytoscapeClientSideExpansion tests.test_viewer_action_history -v` passes after the integration merge. A full `tests.test_html_viewer` run executed 179 tests; 10 fail because the installed Acorn environment cannot parse existing JavaScript fixtures. Focused changed production action, session, and export tests pass.

**Unperformed:** actual browser acceptance on the regenerated Dots & Boxes HTML, including the retained direction-coercion occurrences, save/reopen in the browser, and visual inspection. Keep this ticket open until that check is recorded.

### 2026-11-03 — Integrated review and fresh browser artifacts

Integrated into `codex/phase-2.8.2-call-refolding` at candidate commit `10c7553b1c8459e0777ee2790a076123de88c0f7` before this tracking update. Final Spec review found no remaining code violations; final Standards review found no documented-standard breaches. The 62 focused viewer action, expansion, and reduction tests pass; `compileall` and `git diff --check` pass.

Fresh acceptance files were generated from Dots & Boxes source commit `3ea8f5ea8b8514dca03e706c45b6cd7e8ca5672c` using generator commit `10c7553b1c8459e0777ee2790a076123de88c0f7`. `/private/tmp/code2petri-phase-2.8.2/browser-call-expansion.html` targets `GameState.apply_move` without backend inline expansion (SHA-256 `d396b1be7214adcd0efcf8252ce404f0ba4675697fbec0f56f28c45617af0746`). `/private/tmp/code2petri-phase-2.8.2/backend-inlined.html` targets the same method with backend inline expansion (SHA-256 `d30dd0dc91d63986df1b092bed10a26253f6ad3467389213f70d72d70659d170`). The browser check, including normal/exception routing and save/reopen, has not been performed.

### 2026-11-03 — Regenerated after Fold/Unfold leak repair

After integration commit `0d7eceea70795ad0ca3123adc44901644dcd593f`, regenerated the same two variants from source commit `3ea8f5ea8b8514dca03e706c45b6cd7e8ca5672c`. Use `/private/tmp/code2petri-phase-2.8.2/browser-call-expansion.html` (SHA-256 `cf57974ccbd9d3be0fc136c8eb97f5dd72f6062e723c1289dfaa9eacb4af175e`) for browser-expanded calls and `/private/tmp/code2petri-phase-2.8.2/backend-inlined.html` (SHA-256 `ff3a1dd355f9458e7a73cd743f83768b2ea07b01efc43865b7ee2bf09e9253fe`) for backend-inlined calls. These regenerated files await human browser acceptance, including both outcome routes, refold, history, save/reopen, and continued editing.

### 2026-11-03 — User-run browser checklist results

The user checked normal and exceptional routing, caller-handler behavior, and the Fold/Unfold lifecycle in Safari 18.6 using the regenerated browser-expanded and backend-inlined artifacts from generator commit `0d7eceea70795ad0ca3123adc44901644dcd593f`. Backend-inlined PNML outcome preservation was marked checked; browser-expanded PNML export was skipped. The standalone reference-export reproduction was not separately recorded, and the checklist's overall result fields are partial. Keep the ticket `ready-for-human` pending complete acceptance.

The user noted layout/position restoration problems during Undo/Redo and Unfold. This also affects current-graph/view preservation; the details are recorded under Ticket 71. For long inline node IDs, use the Search graph result row to capture the occurrence ID and owner path; the inspector did not show the full value.

### 2026-11-17 — Standalone reference replay

The [question tree](../specs/phase-2.8-ticket-71-question-tree.md#additional-confirmed-defect--browser-expansion-reverses-exit-routing) records the original failure on the retained standalone artifact. Replayed the same artifact's embedded caller and callee graphs through the current generated-viewer tap handler on `fdc198b`. Expanding `t7` sends all three returns (`t7__t3`, `t7__t6`, and `t7__t8`) to `p5`, and only the explicit raise (`t7__t11`) to the caller's `p_exception_end`. The expanded callee has no disconnected exit place. This headless replay verifies the reference case; the broader rendered browser checklist remains partial. Reference SHA-256 `1188bede41bb4e47e949c098f9991620461868011d1129023edfbf2f62f3ecff`. [Retained export](../exports/GameState__edge_for_move.html).

### 2026-11-18 — Browser walkthrough

Follow [G — Call expansion and caller routes](../reviews/browser-checks/G-refolding.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-18 — Dots & Boxes browser route and lifecycle evidence

The user reported G2.2–G2.10 passed on the `1dc8d06` browser-expanded and backend-inlined examples. This includes checking the two distinct caller destinations, with the enclosing handler under `_edge_for_move()` and the escaping boundary under `_adjacent_boxes()`. One backend-inlined PNML snapshot was independently inspected. Browser-expanded PNML content parity still needs a corresponding artifact. The G2.5 layout finding is recorded under Ticket 71. [Section G results](../reviews/browser-checks/G-refolding.md#browser-results-2026-11-18).
