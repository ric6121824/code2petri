# 67: Cycle Nested Compound Colors

**What to build:** Make expanded called-function compounds repeat green, blue, and purple by nesting depth, keeping parent and child visually distinct at any depth. Reserve orange for unresolved call transitions and retain the existing brown/gold collapsed-compound appearance, including when opening older sessions.

**Blocked by:** None (can start immediately).

**Status:** resolved

**Implementation:** complete (`3d54cbb`; shared depth helper in `96b6fb5`, harness follow-up in `6c37849`).

**Verification:** Complete. Browser steps D1–D7, depth regressions, and the legacy restoration, Playback, and Reset replays passed. [Closeout evidence](../reviews/browser-checks/README.md#closeout-check-for-tickets-6368).

- [x] Use the existing green, blue, and purple palette cyclically: depth zero green, one blue, two purple, three green, four blue, five purple, and repeat at arbitrary depth. Siblings at the same depth share a color.
- [x] Derive presentation from the active compound parent hierarchy and use depth modulo three only for palette selection. Do not clamp or overwrite semantic depth, change ownership, or restart depth-dependent padding.
- [x] Apply coherent expanded background, border, and label/text-background styling in the existing light theme. Parent and child differ visually; deeper expanded compounds never use the orange palette slot.
- [x] Preserve ordinary unresolved-call transitions' orange styling and all type-specific reduction affordances. Fully collapsed compounds retain the existing brown/gold override independent of their depth.
- [x] Apply the same convention at fresh generated-viewer boot, runtime expansion, Component-Local Unfold, Reset, playback, and Open Session.
- [x] On opening older compatible sessions, recompute active presentation from hierarchy rather than trusting legacy clamped color classes. Local unfolding must likewise normalize restored compounds. No source access or session schema migration is required.
- [x] Styling does not mutate unopened snapshot input, detached captures, or stored restoration history, and does not change graph topology, parent/depth metadata, nested padding, tokens, names, fold eligibility/actions, component weights/SM, or viewport.
- [x] Verify actual rendered colors and readable labels in the generated browser viewer at depths zero through at least eight, including equal-depth siblings, distinct parent/child pairs, collapsed overrides, and unresolved orange transitions. CSS string matching alone is insufficient.
- [x] Cover the Dots & Boxes shape where depth-four GameState._coerce_direction() and depth-three GameState._edge_for_move() formerly shared orange, using a self-contained fixture rather than the user's export path.
- [x] Cover an older snapshot with a legacy depth-three class on a deeper compound, local unfold restoring old classes, runtime expansion, Reset/playback, and save/open continuation; assert canonical active colors and preserved analysis/session state.

## Context and decisions

Before this implementation, the palette clamped depths three and above to the same orange class. The reported _coerce_direction() compounds had true depth four but carried that legacy depth-three class. This follow-up changes presentation only, independently of structural function-fold eligibility.

This belongs to Phase 2.7's Nested Compound Nodes presentation, extending delivered Ticket 30 without reopening it. [Ticket 66](./66-function-scoped-structural-folding.md) separately handles structural function folding in Phase 2.8; neither ticket blocks the other.

See the [Phase 2.7 specification](../specs/phase-2.7-live-fold-reduction.md).

## Comments

- 2026-10-13: User approved green/blue/purple cycling by depth, equal colors for siblings, no orange expanded compound slot, and retention of brown/gold collapsed compounds. Published locally with to-spec and to-tickets.

### 2026-10-13 — Implementation

Implemented cyclic expanded compound classes and separate depth-padding classes. Initial element generation is covered headlessly for depths zero through eight, sibling consistency, hierarchy, and exact semantic depth. CSS keeps the collapsed brown/gold override and removes the expanded orange depth class. Actual browser colors, labels, legacy-session restoration, runtime expansion/reset/playback, and session-history preservation remain pending; keep this ticket ready for human verification.

The final full suite ran 576 tests with 1 failure and 4 errors: the prototype runner could not bind its test port; optional `pygraphviz` and `pytest` dependencies are unavailable; and two pre-existing integration expectations disagree with current return shapes (`PetriNet.initial_net` and two-value `WalkerProtocol` unpacking). Focused regression suites and `compileall` passed.

### 2026-10-16 — Review disposition and delivery documentation

The user confirmed implementation completion. Initial rendering and refreshed compound presentation share the depth-class helper after `96b6fb5`; `6c37849` includes it in the affected harnesses. The [Round 02 review](../reviews/phase-2.10-tickets-65-67-round-02.md) found no concrete palette mismatch. Its comment-placement finding was addressed in `1885e61`; implementation history now sits under Comments.

The [Phase 2.7 delivery record](../specs/phase-2.7-live-fold-reduction.md), README, and [grand plan](../grand_plan.md) now show the palette as implemented. Unchecked rendered-color, label, legacy-session, runtime restoration, and invariance acceptance remains pending; this documentation update ran no tests or browser checks.

### 2026-11-17 — Checklist audit

The depth/class regressions pass. A temporary self-contained Dots & Boxes hierarchy used the generated viewer's `netToElements` and production stylesheet with Cytoscape styles enabled. It checked the computed background, border, label background, and label from depth zero to eight, including equal-depth siblings. `_edge_for_move()` at depth three is green and its `_coerce_direction()` child at depth four is blue. The collapsed gold override and unresolved orange transition also passed. The palette selectors target compounds and the existing type-specific reduction styling remains in place. Rendered browser readability and the full legacy-session/action lifecycle are still open. [Depth/class regressions](../../../tests/test_html_viewer.py#L1233).

### 2026-11-18 — Browser walkthrough

Follow [D — Nested colors](../reviews/browser-checks/D-colors.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-18 — User browser results

The user confirmed that all walkthrough steps D1–D7 passed on the prepared hardening candidate. Rendered depth-zero-through-eight colors, sibling consistency, gold and orange controls, legacy-session opening, local unfold, save/reopen continuation, and the Dots & Boxes adjacent-depth example produced the expected results. Browser name/version was not supplied.

### 2026-11-30 — Closeout

The focused closeout run passed all 77 tests. [Closeout evidence](../reviews/browser-checks/README.md#closeout-check-for-tickets-6368).
