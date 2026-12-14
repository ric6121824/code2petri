# Phase 2.8.2 — Implementation Review, Round 05

- **Review date:** 2026-11-18
- **Candidate:** `272f5ded4695ea87b434deadb9e61787c011a150` (`codex/exception-ticket77-hardening`)
- **Comparison base:** `9d37b572f735dee6edab4257f0da807632ba8b08`
- **Scope:** Tickets 75–78, including changes after Round 04
- **Prior review:** Round 04 (`af7475fdcf27af006311c43eeb2c8ab14d24d610`); [Round 03](phase-2.8.2-review-round-03.md)

## Standards

No documented-standard breaches were found.

**Judgment call — Duplicated Code:** `code2petri/viewer/template.html` repeats the exception-fold type check across refolding, Fold Entire Function, and batch-fold handling. A shared predicate would reduce the risk that these paths classify new exception-fold types differently. This is a maintainability smell, not a standards violation.

## Spec

**Blocking — structural Component-Local Unfold can lose nested compound containers.** Ticket 78 requires restoring the exact pre-action component, including nested Call Refolding state. Structural folds retain pruned containers in `consumedSubnet.consumedCompounds` (`code2petri/viewer/engine/reduction_engine.js`, around line 3328). However, `_unfoldSingleOpaqueTransition` takes the `outcomeRestore` path, restores nodes and edges, and returns before reinjecting those containers. A nested compound pruned by an exception-aware structural fold is therefore missing after Unfold. This conflicts with Ticket 78's restoration requirement (line 15).

**Acceptance remains incomplete.** Tickets 75, 76, and 78 leave rendered-browser checks open. Ticket 77 also requires exercising the real `_edge_for_move` and nested `_coerce_direction` caller occurrences through browser expansion and backend Inline Expansion. The current distinct-outcome lifecycle tests use hand-built nets and do not verify that real-occurrence workflow. See Ticket 77 lines 13 and 21.

No scope creep was found.

## Verification

This was a static review; no tests were run. Rendered browser acceptance remains open and is tracked in Tickets 75–78.

## Result

Standards: no hard findings and one judgment-call smell. Spec: one blocking restoration finding and one incomplete acceptance finding. The implementation is not ready for closure until the structural restoration path is repaired and the required human browser checks are recorded.

## Solution and implementation handoff for Luna — 2026-11-18

This addendum targets `codex/exception-ticket77-hardening` at `1bd881dd8ea1e1badc162740c48ccf6df536fca6`. The original review above assessed `272f5de`. The findings and verification below distinguish the later commits from that original static review. The remaining production restoration repair and rendered-browser acceptance are still open.

The sections below preserve the pre-implementation handoff state. See **Round 05 resolution status** at the end for the completed implementation and current acceptance state.

### Agreed behavior to retain

- Offer the same eligible individual folds at full and 70 percent exception opacity. The display control changes opacity. Show exposes the current exceptional summaries, and Component-Local Unfold restores the selected fold's immediate pre-action graph.
- In the saved global demonstration, allow `p5` and `p6` in either order. The resulting normal component is a self-loop at `p3`, with a competing exceptional alternative to `p4`, labelled `except_entry`. Retain that destination and its existing handler outside the consumed region.
- Retain each original failure origin, update ownership to the replacement component, and preserve distinct destinations separately. Keep recovery paths that can return normally available to normal-flow folding.
- Restore nested containers, Call Refolding state, component names, weights, metadata, positions, and outcome routes exactly. Local Unfold preserves unrelated later edits and the current view. Carry forward the existing final-SM unavailability and contribution-validation contract.

The [canonical Phase 2.8.2 specification](../specs/phase-2.8.2-call-refolding-and-exit-preservation.md), [saved acceptance discussion](../specs/exception-branch-folding-question-tree.md), and [ADR 0008](../../../docs/adr/0008-preserve-exception-outcomes-during-place-folding.md) contain the complete agreed scope.

### Repair the structural restoration path first

The `outcomeRestore` branch of [`_unfoldSingleOpaqueTransition`](../../../code2petri/viewer/engine/reduction_engine.js#L860) removes the replacement and reinstates retained nodes and edges before returning. The ordinary path's [container restoration](../../../code2petri/viewer/engine/reduction_engine.js#L930) is therefore skipped. The structural producer already [captures and prunes those containers](../../../code2petri/viewer/engine/reduction_engine.js#L3328), so the retained record contains the information needed for repair.

1. Prepare and validate the complete restoration plan before removing the opaque transition, its exceptional summaries, or their arcs. Include `consumedSubnet.consumedCompounds` alongside the retained nodes and edges. Preserve supported legacy outcome versions with no compound records. Reject malformed records, duplicate or conflicting identities, unresolved parents, and cyclic parent relationships before mutation.
2. Restore retained compound containers before their children. Resolve parent-before-child insertion from the retained hierarchy and the live outside parents. Keep existing outside containers and unrelated edits intact. Use the captured records so their metadata, classes, positions, and nested call restoration survive.
3. Restore `consumedSubnet.nodes`, then the structural `internalEdges`, then `outcomeRestore.edges`. Keep the existing outcome-interface checks and `preserveViewport: true` behavior. Restore each captured arc once through the outcome path to prevent duplicate boundary arcs.
4. Keep restoration inside the existing [production Component-Local Unfold action](../../../code2petri/viewer/template.html#L3510) and its Viewer Action History transaction. Verify an insertion error restores the graph, allocation state, history, available Redo, and camera.

An in-memory proof reinserting `consumedCompounds` immediately before `consumedSubnet.nodes` made the regression below pass directly and after reopening. That establishes the missing restoration step. The production patch still needs the validation, ordering, and lifecycle checks above.

### Regression that exposes the missing containers

Extend the existing [structural-outcome integration tests](../../../tests/test_exception_structural_fold.py). Their current examples cover structural outcomes but omit the compound-pruning shape that fails.

- Start from the exceptional Marked Graph fixture with root entry `p_in`, normal fork `t_src`, two internal places `p1` and `p2`, normal join `t_snk`, normal exit `p_out`, and an exceptional alternative owned by `t_src` reaching `p_error`.
- Put `p1` in compound `nested_a` and `p2` in sibling compound `nested_b`. Using two siblings makes both containers eligible for pruning instead of selecting the single parent as the replacement's retained parent.
- Fold through `handleFoldReduction` and assert both original containers were captured in `consumedSubnet.consumedCompounds` and pruned from the current graph.
- Unfold through `handleRightClickUnfold`. Require both containers to exist again and require each place's actual Cytoscape parent to match its original container. Also compare the retained metadata, positions, normal arcs, exceptional route, and outside boundaries.
- Repeat after saving, opening, and clearing chronological history. Include nested Call Refolding records and an unrelated later edit. Verify local restoration independently of Undo.
- Add a parent-order case, a conflicting restoration identity, and an injected insertion failure. Preserve earlier outcome-record versions and the existing refusal of edited or stale summaries.

On the current branch, the direct and reopened regression both return success while losing `nested_a` and `nested_b`. The places return without their actual compound parents. Reinstating the captured containers before those places repairs both in the in-memory proof.

### Account for the work already available

- `0e4d46f` maps distinct callee exception exits to caller outcomes through backend inlining, browser expansion, and session validation.
- `1bd881d` adds frozen real Dots & Boxes caller graphs and production expansion, Fold Entire Function, and Undo/Redo coverage. The two `_coerce_direction` contexts are checked independently. The occurrence within `_edge_for_move` reaches caller `except_entry`, while the occurrence within `_adjacent_boxes` reaches the caller's exceptional boundary. These later tests address part of the original review's real-occurrence coverage gap.
- A further test-only change is available as `2505bd4e20ac9fb6177a121ae95ea43ceddae728` on `codex/ticket77-real-persistence`, in the local worktree `/private/tmp/code2flow-ticket77-real-persistence`. Review and apply or adapt that change when completing the acceptance gap. It extends the real caller scenarios with the production Save/Open Session actions, PNML checks, and local Unfold, including the function metadata needed by the frozen backend fixture. Integration into this target branch remains pending.

After the restoration repair, rerun the structural, distinct, Sequence, Choice/While, display, real-caller expansion, and action-history coverage relevant to the changed path. Check the real caller persistence tests after integrating their prepared change. Use the established production action seam for new regressions.

### Verification performed for this addendum

| Check | Source state | Observed result |
| --- | --- | --- |
| Structural-outcome tests, distinct-outcome tests, and the two real caller tests | Target branch at `1bd881d` | 17 tests passed. These existing tests omit the failing pruned-container shape. |
| Pruned sibling-container regression through production fold and Unfold, directly and after reopening | Target implementation loaded in memory | Reproduced missing containers and lost actual parent links despite a successful Unfold result. |
| Same regression with container insertion before retained-node insertion | In-memory proof change | Direct and reopened cases passed. Production repair remains pending. |
| Two real caller tests with Save/Open Session and PNML extensions | Prepared persistence branch at `2505bd4` | Both tests passed headlessly in that worktree. Integration into the target branch remains pending. |
| Rendered browser acceptance | Not exercised during this handoff | Remains open for Tickets 75–78. |

The 17-test target check used the following command.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
  tests.test_exception_structural_fold \
  tests.test_exception_distinct_fold \
  tests.test_interactive_expansion.TestExplicitExceptionRouteInlining.test_real_dots_and_boxes_inline_keeps_both_coercion_callers_distinct \
  tests.test_interactive_expansion.TestCytoscapeClientSideExpansion.test_real_dots_and_boxes_nested_coercion_contexts_keep_distinct_browser_destinations \
  -v
```

### Remaining acceptance and cleanup

After the repair and focused regressions pass, record rendered-browser checks of both opacity states, the saved `p5`/`p6` workflow, nested structural Unfold, Undo/Redo, save/reopen, and PNML on the affected Pong and Dots & Boxes cases. Record source and generator revisions and artifact identities. The headless real-occurrence checks provide supporting evidence for the same routes.

The repeated exception-fold type recognition remains a maintenance cleanup from the Standards section. A shared predicate or registry-based check should recognize all supported exceptional fold kinds wherever aggregate actions update score availability. Cover the affected Fold Entire Function, refolding, and batch actions if that cleanup is made. Keep the restoration repair and its proof as the primary closure condition for the blocking finding.

## Round 05 resolution status — 2026-11-18

Implemented on `codex/exception-ticket77-hardening` in the requested worktree. The original review's production restoration blocker is fixed by commits `2d064ad` (real Dots & Boxes Save/Open, PNML, and local-Unfold tests), `11db803` (compound restoration and lifecycle regressions), and `b6ee0df` (live boundary-arc identity collision preflight and regression).

Outcome-aware Component-Local Unfold now validates its complete restoration plan before mutation, restores consumed compound containers parent-first, then restores nodes, internal edges, outcome edges, and captured boundary arcs. Older outcome records without compound records remain supported. Invalid hierarchy, malformed or duplicate identities, live ID conflicts, and insertion errors are refused or rolled back through the Viewer Action History transaction. The regression covers reopened state with cleared history, nested Call Refolding data, unrelated later edits, live outside parents, camera/history/Redo preservation, and a boundary arc ID reused by a later edit.

### Review outcome

- **Standards:** No documented-standard violations. The judgment-call smell is duplicated inline Save/Open workflow in `tests/test_interactive_expansion.py`; it is non-blocking and was not refactored in this fix.
- **Spec:** The reviewer found one P2 issue: a captured boundary arc ID colliding with a later live edge was silently renamed. Commit `b6ee0df` rejects that collision during preflight. The regression confirms the operation leaves graph and history unchanged. Follow-up review found no new spec findings.
- **Rendered browser acceptance:** Still pending. Headless production-action tests do not replace the required generated-HTML browser run. Record the human browser results and artifact revisions when available.

### Verification outcome

| Check | Result |
| --- | --- |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_exception_structural_fold -v` after the final fix | 7 tests passed |
| Focused exception-fold, action-history, and real Dots & Boxes caller persistence coverage before the final boundary-ID guard | 82 tests passed |
| `make test` | Could not start: the environment has no `pytest` executable; `python3 -m pytest` also reports that the module is absent. |
| `python3 -m unittest discover -s tests -p 'test_*.py' -v` fallback | 710 tests ran; 4 failures and 4 errors. This is not a full-suite pass. One reported error was `ReferenceError: exceptionDisplay is not defined` in a generated Node harness. Re-run the project’s canonical pytest command in the supported development environment to establish the full-suite result. |
| `git diff --check` | Passed before the final code commit. |

The follow-up boundary-identity regression first failed on the old behavior, which accepted the conflicting live edge, then passed after the preflight guard was added. The final structural module was rerun after that change.
