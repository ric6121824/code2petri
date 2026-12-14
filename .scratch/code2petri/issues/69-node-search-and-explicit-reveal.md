# 69: Node Search and Explicit Reveal

**What to build:** Let users find named node occurrences through a top-toolbar search, including nodes retained inside nested Folded Components. Locate results without changing the graph, then explicitly Reveal a hidden occurrence through normal unfolding, with the entire Reveal forming one Undo/Redo action.

**Blocked by:** [68 — Viewer Action History — Undo and Redo](./68-viewer-action-history-undo-redo.md).

**Status:** ready-for-human

- [x] Search the current graph and all its restorable hidden nodes, including nested restoration records. Do not add unused source definitions, other playback states, original-net backups, or unexpanded callee-template copies as extra current occurrences. Search must work offline without source execution or access.
- [x] Match literal case-insensitive substrings across node labels, stored original function names, custom names, and node IDs. Do not invent overwritten labels or infer identity from the query. Include places, transitions, and function compounds where their current/restorable records exist.
- [x] List repeated occurrences separately with caller path, unique occurrence ID, and source location where available. Track exact occurrence/restoration ownership separately from function ancestry; a shared callee-definition reference or a stale node object is insufficient. Avoid counting canonical/legacy restoration aliases twice.
- [x] Put the search bar and results dropdown in the top toolbar, usable with the right sidebar hidden. Use an X clear control inside the field's right edge, shown only when the query is nonempty. Distinguish visible/hidden results and provide readable occurrence context and empty/no-match feedback. Bound rendered work without silently discarding additional matches; preserve access to all results.
- [x] Choosing a result or pressing Enter performs Locate only: highlight the visible target or its currently visible containing component, preserve zoom, and center it. Use dedicated navigation rather than synthesizing a node tap, fold, unfold, or source-call expansion.
- [x] Keep search highlights separate from graph selection and inspector contents. Locate/search typing must not replace batch selections, change inspection, discard/commit naming drafts, or force a hidden sidebar open. Clearing search removes its query/highlights without refolding or clearing graph selection.
- [x] Up/Down navigates results; Enter locates the active result; Escape closes the dropdown while retaining the query. Keep Reveal an explicit action with an accessible control. Preserve native text editing and composition, including the input's own Undo/Redo.
- [x] A hidden result offers Reveal when its actual retained interior can be restored. Locate an opaque-child ID already represented by a collapsed compound through that visible tile; do not offer an unfold that destroys the matched component merely to claim it was revealed.
- [x] Reveal restores only the containing folds needed to reach the exact occurrence. Each opened component may restore its full immediate interior, including neighboring nodes; off-path folded components remain folded unless needed for the target. After each required owner unfolds, use the same whole-graph layout as right-click Component-local Unfold without fitting the camera. Unrelated node positions may change; keep zoom and center the revealed target.
- [x] Treat Reveal as ordinary persistent graph unfolding: update weights/SM normally, retain the unfolded result when the query changes/clears, and save that current graph through existing Save Session. Do not introduce an automatic refolding preview mode.
- [x] Use Ticket 68's action boundary so an entire multi-level Reveal is one history entry. One Undo returns the pre-Reveal folds; one Redo restores the exact graph result and same occurrence. Undo/Redo keeps the user's current zoom/pan rather than replaying the original Reveal navigation.
- [x] Revalidate the exact target and its current restoration chain before mutation and after each unfold. Require a visibly represented target on success. Missing/stale/unrestorable matches produce useful feedback without guessing from source or historical copies. An error rolls back the whole Reveal, attempted navigation/UI changes, and history position; no partial failed Reveal or empty history entry remains.
- [x] Preserve the query and refresh/reconcile results after edits, renaming, Reset, playback/expansion changes, Undo, and Redo. Keep result identity stable where the occurrence survives; do not jump to a different same-named call when one disappears. Successful Open Session clears query/results; rejected Open leaves current search and graph intact.
- [x] Reuse the existing generated-viewer and production snapshot seams with self-contained nested/repeated-call fixtures. Cover hidden places/transitions/compounds, visible and deeply hidden matches, literal special characters, case variants, aliases/custom names, duplicate names and legacy restoration aliases, current-state-only scope, collapsed-tile representatives, live refresh, and missing/stale records.
- [x] Verify Locate is graph-neutral and Reveal preserves unrelated topology/positions, names, tokens, metadata, correct weights/SM, and hierarchy. Cover one-entry Undo/Redo, failure injected after intermediate restores, existing local unfolding, save/open of the revealed graph, empty history/query on successful Open, and malformed-session preservation.
- [ ] Use actual generated-HTML browser acceptance for toolbar/dropdown layout, labels and context, Up/Down/Enter/Escape, explicit Reveal, target centering at unchanged zoom, independent selection/inspection/highlights, same-node draft continuity, and hidden-sidebar access. Do not substitute mocked DOM or CSS strings for rendered/pointer/focus behavior; record unavailable coverage honestly.

## Context and decisions

This is a Phase 2.8.1 implementation ticket, extracted from the agreed Phase 2.8 follow-up scope. Folded interiors already retain the node and arc data required for local restoration, so search can discover those occurrences without unfolding them. Restoration ownership is distinct from compound parentage: folds may cross container boundaries, and several call occurrences may share a function definition.

Reveal follows the existing Component-local Unfold action for each owner on the exact target path, including its full-graph layout after each step, while grouping the sequence into one history entry. No new reduction rule, source resolution, inline-depth expansion, saved search history, or session schema is introduced.

Specification: [Phase 2.8.1 — Viewer Search and Action History](../specs/phase-2.8.1-viewer-search-and-action-history.md). History prerequisite: [Ticket 68](./68-viewer-action-history-undo-redo.md). Domain terms: [Folded Component and Viewer Action History](../../../GLOSSARY.md). Architecture: [session-local action history decision](../../../docs/adr/0005-session-local-viewer-action-history.md).

## Comments

- 2026-10-17: The user approved hidden-node search in the current/restorable graph, explicit Reveal, matching names/IDs, separate occurrences, top-toolbar controls, query continuity, independent selection/inspection, preserved unrelated positions, and one-action Reveal Undo/Redo through grill-with-docs. Published locally after the dependent history slice; implementation and acceptance remain pending.
- 2026-10-17: Documentation moved to standalone Phase 2.8.1. The original end-to-end ticket is retained after the model-context assessment; it remains blocked only by 68. No further child issues or implementation were created.
- 2026-10-17: Implemented in `00fb21c` and completed the review fix in `3888388`, including literal matching for stored `resolved_to`. Focused history, search, snapshot, batch, and function-fold acceptance passed 53 tests; generated viewer JavaScript syntax checks and `git diff --check` passed. The combined viewer suite passed 179/180; its sole error is an unchanged CLI integration test expecting `initial_net` on a raw `PetriNet`, outside this viewer change. Rendered browser acceptance remains open because the CUA browser policy denied the local HTML URL and prohibited local-server or alternate-browser workarounds.
- 2026-10-17: In manual browser review, the user reported that the search dropdown overflowed the window, restored Reveal nodes overlapped, and fold/unfold plus step controls crowded the toolbar. The dropdown now anchors to the search controls' left edge and the fold/step toolbar group is forcibly hidden. An initial local Reveal layout fix was superseded by the user's direction to use the existing Component-local Unfold behavior; see the follow-up below. Browser recheck remains open.
- 2026-10-17: The user clarified that Reveal should behave like right-clicking each required component on the target path, including allowing unrelated nodes to move during the whole-graph layout. The multi-component sequence remains one history action. The search clear control should be an X inside the field, shown only while a query is present.

### 2026-11-18 — Browser walkthrough

Follow [F — Search and Reveal](../reviews/browser-checks/F-search.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-18 — User browser results

The user confirmed that all walkthrough steps F1–F8 passed on the prepared hardening candidate. Rendered search layout, result context, keyboard navigation, Locate, nested Reveal, one-action history, independent selection/inspection/drafts, hidden-sidebar access, and saved revealed state produced the expected results. Browser name/version was not supplied.

### 2026-11-18 — G2.1 long source paths obscure occurrence IDs

The user identified the browser-expanded `_edge_for_move()` as `t4`, with nested coercion occurrences `t4__t7` under `_edge_for_move()` and `t10__t1` under `_adjacent_boxes()`. In the backend-inlined viewer, long source paths used most of the search detail row, leaving IDs unreadable. The sidebar also clipped long IDs, although its hover title exposed them. The reported hover values were `compound_GameState__edge_for_move`, `inline_GameState._edge_for_move__t7`, and `inline_GameState._adjacent_boxes__compound_GameState__coerce_direction`.

The earlier F1–F8 pass remains recorded for the smaller guide fixture. This real Dots & Boxes long-path case fails readable occurrence presentation, so the rendered-browser acceptance row is open again. Reproduce on the supplied hardening `dots-inlined.html`, keep the occurrence ID readily readable alongside caller context, and retain access to the complete source path and full ID. Recheck the inspector with the same long IDs. Routing and outcome correctness require their own G2.2 results.

### 2026-11-30 — Place inspection and copying long IDs

In Section L on `1dc8d06`, the user reported that clicking some places leaves the inspector showing the previously inspected node. Clicking eligible places folds them, which prevents the user from inspecting their IDs without changing the graph. The user also could not select the handler places to rename them in L5. The generated viewer's place-click handler attempts a fold and returns, while exception-refusal handling may open the inspector. The resulting behavior depends on the place and can leave earlier information visible. Investigate reliable place inspection and a way to select a place separately from folding. Verify the intended rename support before promising the L5 rename workflow.

The backend-inlined node IDs remain clipped in the inspector, though hovering reveals them. The user requests a way to copy an ID by clicking it. [Section L report](../reviews/browser-checks/L-distinct-and-nested-exceptions.md).

### 2026-11-30 — Place selection and folding

A single click selects and inspects a place. A separate explicit fold action runs the eligible reduction. The inspection shows the selected place and its ID, whether or not a fold is available. The **Fold** button belongs in the inspector. With the sidebar hidden, reveal the inspector to use the action.

### 2026-12-01 — Round 08 working-tree progress

The integrated working tree presents a place Fold action in the inspector, makes place taps inspect without folding, provides a keyboard-accessible node-ID copy action, and wraps Search details. The generated-viewer suite passed 187 tests before the subsequent clipboard fallback change. Rendered long-path, copy, hidden-sidebar, and Search Locate/Reveal checks remain open on a named build.
