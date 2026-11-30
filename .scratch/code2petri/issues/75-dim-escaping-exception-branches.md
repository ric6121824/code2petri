# 75: Dim Escaping Exception Branches

**What to build:** Let users switch Escaping Exception Branches between 70 percent and full opacity in the generated viewer. Recognize both exceptional function endings and handlers that leave a loop, while retaining recovering routes and shared normal endpoints. Preserve the viewing choice through save/open and expose consistent exception classification for subsequent Fold with Exception Outcomes actions. Deliver the independent display slice of Phase 2.8.2.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] Provide a graph control that switches qualifying exception nodes and arcs between 70 percent and full opacity. Display the current state clearly and support ordinary pointer and keyboard activation.
- [ ] Recognize Escaping Exception Branches in Global Scope and function interiors. Cover a distinct `exception_end` and an exception transfer to an outside handler that leaves the surrounding loop and eventually reaches ordinary `end`, as in Pong.
- [ ] Keep handler routes that can recover into normal flow available to that flow. Verify the successful direction-coercion fallback and the demonstration's recovering lookup. Preserve shared normal endpoints at their ordinary opacity.
- [ ] Classify using retained semantic roles and validated routing provenance. Retain meaning through editable node names and boundary fusion during Inline Expansion. Keep classification consistent for rendering and the later folding actions.
- [ ] Preserve the full graph when routing cannot be justified, with a specific explanation for affected routes. Support local classification where sufficient provenance exists. Follow the accepted exception model and preserve dead ends and cycles.
- [ ] The two opacity settings expose the same currently eligible folds. Toggling preserves executable nodes, arcs, markings, weights, Reduction Outcome, component allocation, graph positions, zoom, pan, and current editing work.
- [ ] Apply the current display setting to recognized exception alternatives after graph restoration, expansion, refolding, and supported folds. Showing exceptions restores full opacity on the current graph summaries.
- [ ] Save/open retains the opacity preference as viewing state. Existing sessions without the preference default to full opacity. Reject malformed recognized metadata before changing the active graph or current view.
- [ ] PNML and other supported graph exports retain the same execution outcomes at both opacity settings. Rendering state adds no operation, transition contribution, or final-score claim.
- [ ] Verify through the existing public source-to-viewer and production Open Session, control, save/open, and export actions. Use the supplied global demonstration, a self-contained Pong-shaped loop, explicit-exit and recovery controls, and correctly modeled function occurrences.
- [ ] Record a rendered browser check of actual node and arc opacity, control interaction, shared endpoints, and retained positions and camera. Keep supporting headless checks distinct from rendered acceptance.

## Context and limits

This ticket establishes the shared classification and retained outcome roles used by Ticket 76. The known nested browser-routing correction belongs to Ticket 72. Correctly modeled current graphs and the supplied global example can be handled independently of that correction. Contribution derivation and implementation of the new place folds belong to the dependent tickets.

Specification and evidence are in the [Phase 2.8.2 specification](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md) and [confirmed individual-fold discussion](../specs/exception-branch-folding-question-tree.md). The accepted operation is recorded in [ADR 0008](../../../docs/adr/0008-preserve-exception-outcomes-during-place-folding.md).

## Comments

### 2026-11-17 — Approved publication

Published after the user approved the four-ticket breakdown and blocking edges. This ticket can start immediately. Implementation and acceptance verification remain pending.

### 2026-11-18 — Browser walkthrough

Follow [J — Exception opacity](../reviews/browser-checks/J-exception-opacity.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-30 — Deferred dimming decision

Revisit whether to dim only exception paths that lead to an unhandled exceptional ending after the follow-up investigation into folding `except_entry`. The current escaping-branch rule remains the acceptance baseline. [Investigation scope](./76-sequence-folds-with-exception-outcomes.md).
