# L — Ticket 77, step by step

For [Ticket 77](../../issues/77-distinct-and-nested-exception-destinations.md), start with the Round 08 [dots-browser.html](../../exports/browser-checks/round08-repacked-20261214/dots-browser.html). For each single-place fold, select the place and press **Fold** in the inspector. Click an expanded function to inspect it, and use **Fold Entire Function** to refold it.

## L1 — Find the two calls

1. Open the browser-expansion viewer linked above. Its root function is `GameState.apply_move`.
2. Find and click `_edge_for_move()` to expand it. Inside it, click `_coerce_direction()` to expand that call too.
3. Use Search to copy the coercion occurrence's full ID and caller context into your result notes.
	- ID: t4__t7
	- caller's context: ```FUNCTION RETURN EVIDENCE
Function: GameState._coerce_direction
File: /Volumes/SharedDrive/Documents/GitHub/Python-Games/Dots & Boxes/rules.py
Definition: 157:4
Analysis status: unknown
Declared: Direction
Inferred result: Unknown — evidence is unavailable or incomplete.
Observed return expression: direction
Return site: line 159
Inferred type at this return: Unknown — evidence is unavailable or incomplete.
Evidence: No local assignment evidence.
CONTAINED CALL RESULTS
Call: self._coerce_direction(direction) (line 147:20)
Result: Unknown — shadowed_or_uncertain_binding```
4. Find `_adjacent_boxes()`. Expand it and its `_coerce_direction()` call. Copy this second occurrence's ID/context. It must be a separate occurrence.
	- ID: t10__t1
	- context: ```FUNCTION RETURN EVIDENCE
Function: GameState._coerce_direction
File: /Volumes/SharedDrive/Documents/GitHub/Python-Games/Dots & Boxes/rules.py
Definition: 157:4
Analysis status: unknown
Declared: Direction
Inferred result: Unknown — evidence is unavailable or incomplete.
Observed return expression: direction
Return site: line 159
Inferred type at this return: Unknown — evidence is unavailable or incomplete.
Evidence: No local assignment evidence.
CONTAINED CALL RESULTS
Call: self._coerce_direction(direction) (line 178:20)
Result: Unknown — shadowed_or_uncertain_binding```

**Historical `1dc8d06` report:** Clicking a browser-expanded function background folded it immediately, while the backend-inlined function required **Fold Entire Function**. Round 08 uses the explicit action for both paths and presents the refolded call in its resolved hierarchy color.

## L2 — Follow the successful route

1. Inside coercion under `_edge_for_move()`, find a `return` rectangle. Follow its outgoing arrow. It should reach the next `points = …` work in `_edge_for_move()`.
2. Inside coercion under `_adjacent_boxes()`, do the same. It should reach the next `boxes = …` work in `_adjacent_boxes()`.
3. Find the fallback inside coercion after its first `except ValueError`. Its second lookup can still return successfully. That recovering route must remain connected and available for normal-flow folding.

11/29: PASSED
12/14: PASSED

## L3 — Follow the escaping error route

1. Under `_edge_for_move()`, find the final `raise ValueError('unsupported direction')`. Its error route should lead to the enclosing `apply_move()` handler labelled `except_entry`.
2. Under `_adjacent_boxes()`, find the same final raise. Its error route should lead to the enclosing function's `exception_end`.
3. Check that neither raise leads to the caller's normal next statement. There should be no stranded local exception-ending circle replacing the required enclosing destination.

11/29: PASSED

12/14: PASSED, but the exception end of the coercion under `_adjacent_boxes()` is outside of the function `self._coerce_direction()`. I'm not sure if it is right to leave it outside because that end will disappear when the function is folded.

## L4 — Fold each call's interior

The two starting eligible circles in each expanded coercion call are labelled `p2` and `p8`. Their IDs below identify the browser-expanded occurrences.

| Coercion call | First circle | Second circle |
| --- | --- | --- |
| Inside `_edge_for_move()` | `t4__t7__p2` | `t4__t7__p8` |
| Inside `_adjacent_boxes()` | `t10__t1__p2` | `t10__t1__p8` |
**Historical `1dc8d06` report:** Place clicks could fold immediately or leave stale inspector details. In Round 08, selection and the inspector's **Fold** action are separate; check the selected place's ID before folding.

1. Take a screenshot showing the call, its normal destination, and its error destination.
2. Select `p2` inside that coercion container and press **Fold**. The accepted local Sequence fold must preserve the original caller destinations in L2–L3.
3. Select `p8` in the same container and press **Fold**. Existing normal and escaping-error routes must still reach their original destinations. These local reductions can leave the call only partially reduced. Use G2's function button separately to check Call Refolding.
4. Look at the external handler and other coercion occurrence. Their identities and connections must still be present.
5. Locally unfold the last fold, then the earlier fold. Each click returns its immediate preceding diagram, including the original failure routes.

## L5 — Check two different handlers

Open [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html) in a fresh tab and use **Open Session…** to load [distinct-handlers.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/distinct-handlers.json). It has normal operations `first` and `second`, and destinations labelled `handler a` and `handler b`.

1. Follow the two error arrows before folding. Record which operation reaches which handler.
2. Select the highlighted `middle` circle and press **Fold**. The folded component must still have separate error alternatives to both destinations.
3. Rename one handler, unfold the new component, and fold `middle` again. The renamed destination must still be the same node.
	- NOTE: I can't select places, so I can't rename `handler a` and `handler b`. I can rename `error a` and `error b`; I can rename both `exception` nodes when the middle place is folded, but they will be destroyed once I unfold, and can not be restored by folding the middle place again (It can still be restored by clicking the Undo button). Paths leading to each handler are not changed after folding and unfolding.
4. Locally unfold. Both original operations and their distinct failure origins return.
5. Open [mixed-destinations.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/mixed-destinations.json). Select and fold `middle`. The two destinations are `handler` and `renamed failure`, whose stored role is exceptional ending. Repeat the checks above.
6. Open [distinct-three.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/distinct-three.json). Select and fold `a`, then `b`. Separate alternatives still reach `ha` and `hb`. Unfold twice to return through each preceding state.
7. Open [completed.html](../../exports/browser-checks/round08-repacked-20261214/completed.html) and [exception-only.html](../../exports/browser-checks/round08-repacked-20261214/exception-only.html). The first has a normal return. The second has only the explicit error path and gives it no reachable successful return.

PASSED

## L6 — Check display, history, and saving

Repeat the following for the real nested calls and the distinct-handler control.

1. Run the same place folds at full opacity and after **Dim Exceptions**. Both settings must offer the same folds. **Show Exceptions** restores full opacity on the current summaries.
2. After a fold, move a separate caller node. Locally unfold. The function's original local positions return and the later outside edit remains.
3. Use one Undo and one Redo around a fold. The normal component and all its error summaries change together. Current zoom/pan stays.
4. Save a folded state, reopen it, and continue local unfolding down to the nested calls. Their names, places, failure routes, and applicable inspector information must return.
5. Repeat equivalent fold/unfold cycles three times. The accumulated total stays stable at equivalent states. Final SM stays unavailable.
6. Export PNML from full and dimmed views. Keep both files and the JSON. The agent checks all destinations, competing alternatives, weights, and the saved live total.
7. Try opening [invalid-restoration.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-restoration.json). Expect a specific refusal with the current graph and Redo retained.
8. Open [unsupported-weight.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/unsupported-weight.json), then [unsupported-marking.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/unsupported-marking.json). In each, click `middle`. The unsupported fold should refuse with a reason and retain its graph.

NOTE: PASSED

## L7 — Repeat with backend inlining

Open [dots-inlined.html](../../exports/browser-checks/round08-repacked-20261214/dots-inlined.html). Both coercion interiors should already be visible. Repeat L1's ID recording and L2–L4 plus L6's history/persistence checks. Inside each coercion container, use circles `p2` and `p8`. Record browser-expanded and backend-inlined results separately. L5's small controls only need their own full/dimmed runs.

NOTE: The ID is too long to show in the Node inspector. Although the full ID can be shown by hovering on the text box, we need to add a feature to copy the ID when you click it.

`GameState._coerce_direction()` in `GameState._edge_for_move()`:

- ID: `inline_GameState._edge_for_move__compound_GameState__coerce_direction`
- Context: `Function: GameState._coerce_direction
File: /Volumes/SharedDrive/Documents/GitHub/Python-Games/Dots & Boxes/rules.py
Definition: 157:4
Analysis status: unknown
Declared: Direction
Inferred result: Unknown — evidence is unavailable or incomplete.
Observed return expression: direction
Return site: line 159
Inferred type at this return: Unknown — evidence is unavailable or incomplete.
Evidence: No local assignment evidence.`


`GameState._coerce_direction()` in `GameState._adjacent_boxes()`:

 - ID: `inline_GameState._adjacent_boxes__compound_GameState__coerce_direction`
 - Context: `Function: GameState._coerce_direction
File: /Volumes/SharedDrive/Documents/GitHub/Python-Games/Dots & Boxes/rules.py
Definition: 157:4
Analysis status: unknown
Declared: Direction
Inferred result: Unknown — evidence is unavailable or incomplete.
Observed return expression: direction
Return site: line 159
Inferred type at this return: Unknown — evidence is unavailable or incomplete.
Evidence: No local assignment evidence.`


The agent verifies token exclusivity, every failure origin, exact metadata ownership, injected failures, and history eviction through automated production-action tests. Your browser report can say `L3.1 reached a local exception_end instead of except_entry`, which identifies the failing route directly.

**User report, 2026-12-14:** All Section L checks passed. The user asked whether the `exception_end` outside `_coerce_direction()` under `_adjacent_boxes()` belongs there and whether folding can remove it. Its position outside the callee is consistent with a caller-owned exceptional destination. A boundary created solely for an expanded occurrence can be removed when no longer used, but the refolded call must retain an exception route to the correct enclosing destination. The exact folded state and destination in the reported run have not been independently inspected; do not infer a lost route from placement alone. Browser/version and matching export files were not specified.

[Back to the section list](README.md)
