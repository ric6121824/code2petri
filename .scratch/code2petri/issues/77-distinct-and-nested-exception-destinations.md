# 77: Preserve distinct and nested exceptional destinations

**What to build:** Extend Fold with Exception Outcomes from a shared exceptional destination to function interiors and nested call occurrences with distinct exceptional destinations. Preserve every destination, successful recovery, and nested restoration through both browser-expanded and backend-inlined editing. Verify the real Dots & Boxes occurrences as well as independently justified small controls.

**Blocked by:** 76 — Fold normal sequences with Exception Outcomes; 72 — Preserve normal and exceptional exits during browser call expansion, specifically the correction of nested browser exception routing to its enclosing destination.

**Status:** ready-for-agent

**Browser walkthrough:** Follow [L — Ticket 77, step by step](../reviews/browser-checks/L-distinct-and-nested-exceptions.md) using the regenerated examples from `codex/exception-ticket77-hardening` at `1dc8d06`. The [section list](../reviews/browser-checks/README.md) links all remaining browser checks.

- [ ] Extend the sequence-fold interface to preserve each distinct exceptional destination as a separate associated alternative. Failures that share a destination may share one summary. Retain the origin of every represented failure in local restoration data.
- [ ] All normal and exceptional alternatives share the component's validated entry preset and compete for the invocation token. A single completion takes one outcome and never activates multiple handling routes.
- [ ] Support functions with independently identified `end` and `exception_end` roles and nested calls whose boundaries have been fused into caller places. Retain those roles and occurrence interfaces through renaming, further folds, save/open, and export.
- [ ] Verify Ticket 72's corrected nested browser routes against independently expected caller destinations. A nested raise caught by the enclosing caller reaches that handler. A modeled uncaught raise reaches the correct enclosing exceptional boundary.
- [ ] Exercise the real `_edge_for_move` occurrence and both nested `_coerce_direction` caller contexts through browser expansion and backend Inline Expansion. Use sufficient callee depth to expose the nested occurrences and preserve their separate identities.
- [ ] Keep direction-coercion routes that can recover and return normally available to normal-flow folding. The caller's handling context determines whether a callee exception is internal recovery or an escape from the selected region. Retain external handlers and unrelated caller or sibling regions outside the fold.
- [ ] Further folds retain and correctly reassociate existing exception summaries, nested Folded Components, Call Refolding restoration, call-result ownership, resolution, and return metadata. No route or contribution is duplicated by composing summaries.
- [ ] Component-Local Unfold restores each fold's exact immediate pre-action state with its original exceptional destinations and failure origins. Continued nested restoration preserves unrelated later edits and remains available after save/open and history eviction.
- [ ] Preserve one gesture per fold, exact Undo/Redo, transactional failure rollback, component allocation, current view, and available Redo on refusal. Test stale candidates and malformed recognized outcome or restoration metadata.
- [ ] Save/open and PNML preserve the complete alternative interface, relevant arc weights, and documented contribution meaning. Full and dimmed views expose the same eligible actions, and Show restores full opacity on the current summaries.
- [ ] Preserve justified accumulated contributions once and keep final SM unavailable while the new operation lacks validated completion evidence. Verify live accumulated reporting across viewer, inspector, session, and export and repeated equivalent cycles.
- [ ] Cover distinct handlers, mixed handler and exceptional-boundary destinations, recovery, normal-only and exception-only controls, ambiguous legacy provenance, and unsupported marked or weighted interfaces. Supported cases retain independently expected boundary outcomes. Unsupported cases give a specific refusal with the active graph retained.
- [ ] Verify through the existing production generated-viewer expansion, place-fold, Unfold, history, session, and export actions. Record actual regenerated Dots & Boxes browser acceptance for both expansion paths, nested outcomes, continued editing, and save/reopen, including source and artifact identities.

## Context and limits

The dependency on Ticket 72 concerns a concrete routing gap found during the research. Some nested browser exceptions currently end at a newly created local sink after their parent's boundary has been fused away. This slice needs the correct enclosing interface before it can promise preservation of those outcomes. The global demonstration in Tickets 75 and 76 has a validated shared handler and can proceed independently.

This ticket extends the complete outcome representation used by Ticket 78. It follows the accepted bounded exception model and carries forward the existing score-availability contract. New exception-type inference and repair of damaged historical topology remain outside the phase scope.

Specification and evidence are in the [Phase 2.8.2 specification](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md), [confirmed individual-fold discussion](../specs/exception-branch-folding-question-tree.md), and [exception-path research](../research/ticket-71-exception-path-projection.md). Follow [ADR 0008](../../../docs/adr/0008-preserve-exception-outcomes-during-place-folding.md).

## Comments

### 2026-11-17 — Approved publication

Published after the user approved the four-ticket breakdown and blocking edges. Ticket 76 supplies the folding lifecycle and Ticket 72 supplies the required nested routing correctness. Implementation and acceptance verification remain pending.

### 2026-11-18 — Browser occurrence identification

G2.1 identified the browser calls as t4, t4__t7, and t10__t1 in their expected caller contexts. The backend hover values identified the edge container and both coercion contexts, with the edge/coercion value matching its retained opaque call ID. Long source paths and IDs are clipped in Search and the inspector; that display finding is recorded in Ticket 69. The guide now includes the verified expanded-container and refolded-call IDs. G2.2 outcome-route checks remain pending.

### 2026-11-18 — Dots & Boxes nested route evidence

G2.2 subsequently passed on both `1dc8d06` Dots & Boxes examples. The user traced normal returns to their respective caller continuations, the error inside `_edge_for_move()` to the enclosing handler, and the error inside `_adjacent_boxes()` to the escaping boundary. The supplied backend-inlined PNML shows those same destinations in a mixed folded and expanded state. Record this as evidence for the real caller contexts. Ticket 77's dedicated Section L remains to be completed. [Section G results](../reviews/browser-checks/G-refolding.md#browser-results-2026-11-18).

### 2026-11-30 — Section L browser results

The user reported completing L1–L7 on the `1dc8d06` examples. The report marks L2, L3, L5, and L6 passed, records the distinct browser-expanded and backend-inlined call IDs, and describes results for the other steps. The reported routes, folding, unfolding, display, history, and session checks provide browser evidence. The L5 handler-place rename step remains incomplete because the handler places could not be selected for renaming. The user confirmed the paths remained connected through fold and unfold. Renaming the temporary exception summaries did not carry those names through unfold and a fresh refold, while Undo restored them. Decide the intended naming behavior before classifying that observation as a defect. [Section L report](../reviews/browser-checks/L-distinct-and-nested-exceptions.md).

The user reported completing the PNML actions. The report does not identify corresponding exports or matching sessions for independent comparison of all destinations, arc weights, and live accumulated weight. Keep those comparisons and the wider production-action verification open. Browser name and version were not recorded.

The report also requests a separate place-selection action, copyable long node IDs, and a consistent explicit action for folding expanded calls. These interface findings are tracked in Tickets 69 and 71. The user asked to discuss the call-folding interaction later.

### 2026-11-30 — Deferred exception naming improvements

Keep handler-place renaming and carrying generated exception-summary names into a fresh refold as optional quality-of-life ideas. The user deferred both from the current handoff. Treat the unavailable rename action in L5 as deferred and retain the independent check that both routes and destinations survive folding and unfolding.
