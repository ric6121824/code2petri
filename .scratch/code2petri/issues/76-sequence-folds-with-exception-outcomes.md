# 76: Fold normal sequences with Exception Outcomes

**What to build:** Let users click individual places to fold a normal sequence across an Escaping Exception Branch whose destination is shared with the other represented failures. In the supplied saved demonstration, clicking `p5` and `p6` in either order produces one normal loop component and a competing exception alternative to the retained `except_entry`. Deliver the complete editing lifecycle, including nested Unfold, history, save/open, export, and honest contribution reporting.

**Blocked by:** 75 — Dim Escaping Exception Branches, which supplies shared classification and retained outcome roles.

**Status:** ready-for-agent

- [ ] Through the production Open Session flow, load the supplied saved demonstration with its current edits and existing Call Refoldings. Offer the requested place folds at both full and 70 percent exception opacity.
- [ ] Clicking `p5` folds `while True` with `advance_frame`. Retain a normal route from `p3` to `p6` and an associated exceptional alternative from `p3` to `p4`, labelled `except_entry`. The second operation and its exceptional alternative remain available for the next fold.
- [ ] Clicking `p6` next adds `draw_frame`, producing a normal self-loop at `p3` and one competing exceptional alternative from `p3` to `p4`. Repeat from the saved state in the reverse click order and verify equivalent normal and exceptional outcomes.
- [ ] Retain `p4` and its existing handler component outside both consumed regions. Preserve their identities, metadata, names, positions, and the handler's continuation. Preserve unrelated edits and the current view.
- [ ] Create the normal component and its exceptional alternative together, sharing the validated entry preset. One firing takes one outcome. Keep both original failure origins in restoration data and update exceptional ownership when an owning transition is consumed.
- [ ] Validate the complete normal and exceptional interface before discovery offers the fold and immediately before execution. Preserve the applicable containment, marking, weight, and normal-candidate priority rules. Explicitly refuse unsupported cases, including distinct destinations until the later extension supplies their validated replacement.
- [ ] Component-Local Unfold of the second fold restores the immediate state after the first click, including the earlier component, intermediate place, second operation, and both then-current exceptional alternatives. Unfolding the first component restores its original operations, place, and exceptional origin.
- [ ] Preserve the nested Call Refolding restoration records already attached to `advance_frame` and `draw_frame`. Continued local unfolding can open those calls after the outer place folds have been restored, including after history eviction and save/open.
- [ ] Each place fold and its associated exception summary form one Viewer Action History gesture. Undo restores its exact preceding state and Redo restores its recorded result. Capture failures, execution failures, unchanged actions, and stale candidates preserve graph state, counters, history, and available Redo.
- [ ] Save/open retains the live normal and exceptional routes, component names, hierarchy, positions, outcome ownership, and nested restoration. Validate recognized new data transactionally and preserve supported older sessions.
- [ ] PNML export retains competing normal and exceptional transitions with the correct destinations and arc weights. Both opacity settings export equivalent execution outcomes. Showing exceptions changes the current summary's opacity, while Unfold restores its underlying detail.
- [ ] Preserve justified accumulated contributions once, including the existing call weights. Summarizing an exceptional alternative adds no extra operation charge. Report live Accumulated Reduction Weight consistently in the viewer, inspector, saved session, and export. Keep final SM unavailable while the new operation lacks validated completion evidence.
- [ ] Verify the full workflow through existing generated-viewer actions, production history and session/export seams, and independently expected boundary outcomes. Cover repeated equivalent fold/unfold cycles, an unrelated later edit, malformed restoration data, and injected rollback.
- [x] Record rendered browser acceptance on the supplied saved example for both click orders and opacity states, Show, nested Unfold, Undo/Redo, save/reopen, and PNML. Keep a disposable normal-copy contraction experiment distinct from acceptance of the committed exception-preserving action.

## Context and limits

This is the shared-destination Sequence slice. Ticket 77 extends the outcome interface to distinct and nested destinations. Ticket 78 covers the remaining existing normal fold types. The normal loop remains cyclic and the exceptional alternative remains a real exit. The existing final-SM deferral continues during contribution validation.

Specification and the saved acceptance evidence are in the [Phase 2.8.2 specification](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md) and [confirmed individual-fold discussion](../specs/exception-branch-folding-question-tree.md). Follow [ADR 0008](../../../docs/adr/0008-preserve-exception-outcomes-during-place-folding.md) and the established action-history and incomplete-result contracts.

## Comments

### 2026-11-17 — Approved publication

Published after the user approved the four-ticket breakdown and blocking edges. Ticket 75 precedes this ticket because its shared classification is reused by folding. Implementation and acceptance verification remain pending.

### 2026-11-18 — Browser walkthrough

Follow [K — The p5/p6 saved demonstration](../reviews/browser-checks/K-sequence-exceptions.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-29 — Section K browser acceptance

The user reported K1–K11 passed on the `1dc8d06` example. The supplied Session JSON was independently checked in that build's engine. It retains the normal self-loop at `p3`, the competing exceptional route to `p4`, and the separate handler path, with accumulated weight `12` and no final SM. The K10 export actions were user-reported as passed. The supplied evidence for independent inspection was the JSON snapshot. [Section K results](../reviews/browser-checks/K-sequence-exceptions.md#browser-results-2026-11-29).

After the two Sequence folds, `p3` has no ordinary exit transition. This is the expected result of Section K. Its exceptional route remains available and the existing While Loop rule does not offer a third fold. Section M's positive While Loop control has an ordinary exit and is eligible in the same engine.

### 2026-11-30 — Proposed follow-on fold at `except_entry`

The user would like to explore making the `except_entry` place foldable after the loop's operations have been summarized in the saved demonstration. In [demo_session_save-2.json](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/demo_session_save-2.json), the loop head `p3` leads either back through the normal loop or through the exception alternative to `p4` (`except_entry`), then the `except RuntimeError; pass` handler to normal `end`.

A possible further reduction could combine the exception alternative and handler into a branch from `p3` to `end`. Validate whether that operation is justified and how it would preserve the competing loop path, handled-exception meaning, all failure origins, local unfolding, and the handler's accumulated contribution. The current `1dc8d06` engine protects the incoming exception alternative and offers no fold at `p4` at either opacity. Record this as a follow-on idea for design and validation. The agreed K folds keep the handler outside their consumed region. This note does not change those acceptance criteria or assign new implementation work.

### 2026-11-30 — Follow-up scope for folding `except_entry`

The proposed `except_entry` fold belongs to a follow-up design investigation. The current handoff covers the existing K fold workflow. Revisit the dimming decision after this investigation.
