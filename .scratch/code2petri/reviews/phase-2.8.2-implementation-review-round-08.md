# Phase 2.8.2 — Implementation Review, Round 08

- **Review date** 2026-11-30
- **For** Luna
- **Viewer code reviewed** `codex/phase-2.8.2-call-refolding` at `0cc4ec8`
- **Previous browser evidence** `codex/exception-ticket77-hardening` at `1dc8d06`
- **Prior work** [Session reopening, Round 06](phase-2.8.2-implementation-review-round-06.md) and [saved accumulated weight, Round 07](phase-2.8.2-implementation-review-round-07.md)

The two branch tips contain different changes. Use an integration candidate that includes the hardening branch's exception folds and restoration fixes, the Round 06 session compatibility work through `07d5eb4`, and the live-weight save fix at `0cc4ec8`. Verify those behaviors together before regenerating browser examples. The snapshot-validation and download-lifecycle classes passed all 17 tests at `0cc4ec8`. Those tests are headless. Keep the earlier HTML, screenshots, sessions, and browser results as evidence for their respective builds.

## Agreed interaction changes

### Resolved calls and Fold Entire Function

1. Clicking the background of an expanded function inspects it in either expansion path. Remove the separate user-facing **Collapse Expansion** action. The existing collapse helper also serves **Fold Entire Function**. Trace its callers before removing code.
2. **Fold Entire Function** performs Call Refolding and returns the occurrence to the appearance of an ordinary resolved call. Use the same green → blue → purple cycle for resolved calls at successive levels of the function hierarchy, starting with green at the outermost level and repeating at depth three. Derive the color from the current hierarchy on initial render, expansion, refolding, history restore, and session reopen. Keep semantic depth and the existing colors for unresolved calls and ordinary structurally folded components.
3. Clicking a refolded resolved call restores its exact pre-action diagram, including prior manual folds, names, node positions, hierarchy, and nested restoration records. For a resolved call with no retained expansion, the existing first expansion still opens the callee. Keep local restoration available after save/reopen, preserve the normal and exceptional routes and justified accumulated weight, and record each refold or restoration as one history action.
4. Update production-action tests that expect a tap to collapse a browser-expanded call or a refolded call to turn gold. Apply the new checks to both expansion paths, an old save with retained restoration, both Pong `write()` calls, and the two Dots & Boxes coercion contexts. Check a nested occurrence at each of the first four levels so the repeat is visible. [Ticket 71](../issues/71-call-refolding.md).

### Place selection, folding, and IDs

1. A single click selects and inspects a place, including a nonfoldable place. For an eligible place, put **Fold** in the inspector and revalidate the candidate when pressed. A place click must leave graph structure and Undo/Redo history alone. A hidden sidebar stays hidden. Reveal the inspector to use the action.
2. Preserve Shift-drag and **Fold Selected Places**. Check sequential folds in K, the L4 nested place folds, the place triggers in M, and a place that previously left the prior node's inspector details on screen. Adapt browser steps that formerly folded by clicking a place.
3. Keep the full node ID and source path available. Make the ID copyable by clicking it, with keyboard access and clear confirmation. Reproduce clipping with the long Dots & Boxes paths in both Search and the inspector. Preserve Search Locate and Reveal, selection, and draft behavior. [Ticket 69](../issues/69-node-search-and-explicit-reveal.md).

## Remaining findings and acceptance

| Finding | Work and evidence |
| --- | --- |
| Local unfold layout | Reproduce G2.3–G2.5 in both Dots & Boxes viewers. Compare positions, parent IDs, and rendered compound bounds. Restore the exact local diagram while preserving the later unrelated move and the current view. Check whether the enclosure is visual or reflects an ownership change before adjusting the layout. [Section G](browser-checks/G-refolding.md#browser-results-2026-11-18). |
| Incomplete-score toolbar | Keep a compact unavailable status and the separate accumulated weight in the toolbar. Make the full reason accessible. Check that the buttons fit at narrow widths with the Dots & Boxes reason and that the completed control retains its score. Compare the live total in the viewer, saved JSON, and PNML after a local fold or unfold. [Ticket 73](../issues/73-safe-fallback-and-incomplete-results.md). |
| Marked Graph trigger | On the `1dc8d06` M fixture, a replay of the production highlight function and stylesheet assigned `contractible-marked-graph` to `fork` (`t_src`), but its computed border was `rgb(36,41,46)`. With the call-refolding branch's stylesheet change, the same hardening-engine replay computes the blue border `rgb(88,166,255)`. Carry this style change into the integrated viewer and verify the highlight and inspector action on the regenerated fixture. Check eligibility before requiring a Marked Graph button in any real-game fixture. [Ticket 78](../issues/78-structural-folds-with-exception-outcomes.md). |
| Nested session download | The compatibility and live-weight repairs are implemented on the call-refolding branch. Round 07 records a reported browser pass without naming the build, browser, or exact steps. Confirm the results attributable to that pass and finish any remaining I2–I5 and cross-browser checks on a named regenerated build. Use the exact prior failing download as a recovery control. [Ticket 52](../issues/52-reliable-save-session-downloads.md), [Section I](browser-checks/I-downloads.md#follow-up-candidate-2026-11-30). |
| Exception display, routing, and exports | Section J has no complete recorded result. Use the existing rule that also dims an exception branch escaping a loop into a handler. Retain the G, K, L, and M results and rerun the interaction steps affected by this round. Compare matching JSON and PNML for the browser-expanded Dots & Boxes case and remaining G/K/L/M export cases. Confirm separate destinations, competing outcomes, arc weights, and accumulated totals at equivalent states. H5 and one backend-inlined G export already have independent inspections. [Browser checklist](browser-checks/README.md). |

Keep exception-handler naming and carrying generated summary names into a fresh refold as optional ideas. L5 still verifies distinct routes and failure origins through fold and unfold. Folding `except_entry` is a follow-up design investigation. Revisit dimming after that investigation. Final SM for exception outcomes remains deferred. The historical Dots & Boxes `22 → 2200` case stays recorded as skipped because the original session cannot open. [Ticket 77](../issues/77-distinct-and-nested-exception-destinations.md), [Ticket 76](../issues/76-sequence-folds-with-exception-outcomes.md), [Section H](browser-checks/H-incomplete-results.md).

## Finish the handoff

Run the focused generated-viewer action, history, session, and export suites on the integrated candidate. Record the results against the owning tickets. Regenerate the browser examples in a new revision-named folder, then update the walkthrough steps for the new call and place interactions. Keep reported browser results attributable to their original build. Record the new build and browser versions with the rerun.
