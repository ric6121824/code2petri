# G — Fold calls, preserve their exits, and restore their layout

For [Tickets 71](../../issues/71-call-refolding.md) and [72](../../issues/72-browser-call-expansion-exits.md), including the Pong gold-box check from [Round 03](../phase-2.8.2-review-round-03.md).

## G1 — Pong's resolved calls

Open the [Round 08 Pong HTML](../../exports/browser-checks/round08-repacked-20261214/pong.html). Use **Open Session…** to load the [copied Pong save](../../exports/phase-2.8.2/6d7d0d3f0ebd25f27ea2b67128725cf4160ec758/pong_global_foldable_session_save.json).

The expanded containers are labelled `write()`. The numbers below identify where the game calls the function. Their associated `exception: call: write()` rectangles include those line numbers in the canvas label.

1. Search for `compound_inline_write_t67` and locate that container. Click its `write()` container, then **Fold Entire Function**. It becomes a resolved call in the current hierarchy color. This is the call at line 157.
2. Repeat with `compound_inline_write_t74`, the call at line 164. The normal arrows go to their own continuations. Each exceptional alternative still reaches `except_entry`. After folding, the calls have IDs `t67` and `t74`; their sidebar **Line** fields retain `157` and `164`.
3. Save, reopen, and check both labels and resolved calls. Locally unfold each. Its `pen.write()` rectangle should return with its original connections.

**User result, 2026-11-18** — G1 produced the expected result. The user noted that only the exception rectangles displayed line 157/164 in their canvas labels. The instructions now identify the normal containers by their occurrence IDs.

## G2 — Dots & Boxes through both expansion paths

Run the new Round 08 candidate in [dots-browser.html](../../exports/browser-checks/d903de0-working-tree-20261201/dots-browser.html), then in [dots-inlined.html](../../exports/browser-checks/d903de0-working-tree-20261201/dots-inlined.html). The prior `1dc8d06` files below remain the source of the historical 2026-11-18 result. In the first file, click each green call rectangle to expand it. The second file already has the call interiors present. The candidate's dirty-worktree base, hashes, browser version, and performed checks are recorded in its [README](../../exports/browser-checks/d903de0-working-tree-20261201/README.md).

### G2.1 — Identify the three call occurrences

The backend container and its restored opaque call have different IDs. Both name the same call occurrence at different fold states.

| Occurrence | Browser-expanded ID | Backend expanded-container ID | Backend refolded-call ID |
| --- | --- | --- | --- |
| `_edge_for_move()` | `t4` | `compound_GameState__edge_for_move` | `t4` |
| `_coerce_direction()` under `_edge_for_move()` | `t4__t7` | `inline_GameState._edge_for_move__compound_GameState__coerce_direction` | `inline_GameState._edge_for_move__t7` |
| `_coerce_direction()` under `_adjacent_boxes()` | `t10__t1` | `inline_GameState._adjacent_boxes__compound_GameState__coerce_direction` | `inline_GameState._adjacent_boxes__t1` |

**User result for G2.1, 2026-11-18** — The caller occurrences were identified. The backend search row and sidebar clipped the IDs. The native hover titles supplied the reported values. The edge/coercion ID ending in `__t7` matches that occurrence's retained opaque-call ID. The long-path readability finding is tracked in [Ticket 69](../../issues/69-node-search-and-explicit-reveal.md).

### G2.2 — Trace the arrows leaving each `_coerce_direction()` box

Keep both `_coerce_direction()` calls expanded so you can see the rectangles inside. If either is refolded, use **Component-Local Unfold**. Do this check in both HTML files before folding any more places.

| Inside the caller | Start at this rectangle inside `_coerce_direction()` | Follow its outgoing arrow to |
| --- | --- | --- |
| `_edge_for_move()` | `return direction` (line 159) | Circle `p5`, then `points = …` (line 148) |
| `_edge_for_move()` | `raise ValueError('unsupported direction')` (line 168) | Circle `except_entry` in `apply_move()` |
| `_adjacent_boxes()` | `return direction` (line 159) | Circle `p1`, then `boxes = …` (line 179) |
| `_adjacent_boxes()` | `raise ValueError('unsupported direction')` (line 168) | Circle `exception_end` |

The return rectangles at lines 162 and 165 reach the same circle as line 159 in each occurrence. Search for `return direction` or `unsupported direction` to locate the starting rectangle, then use the result for the caller you are checking.

### G2.3–G2.10 — Fold and restore the calls

| Step | What to do | Expected result |
| --- | --- | --- |
| G2.3 | Move an unrelated caller rectangle somewhere recognizable. Click an eligible highlighted place inside `_edge_for_move()` to inspect it, then press **Fold** in the inspector. Take a screenshot. | The place click only selects and inspects; **Fold** creates the manual fold. You have a before-fold state and a separate edit outside the function. |
| G2.4 | Select `_edge_for_move()` and press **Fold Entire Function**. | A resolved call in the current hierarchy color represents it. The separate normal and error routes survive. Final SM is unavailable for this multi-outcome result, and accumulated weight is shown separately. |
| G2.5 | Move another unrelated node after folding. Click the refolded resolved call once. | The function returns to the screenshot's pre-action state, including its prior manual fold and positions. The later unrelated move remains. The inspector's **Component-Local Unfold** action is also available for an explicit check. |
| G2.6 | Repeat Fold → Unfold three times. | No automatic `c_…` boxes remain outside the resolved call, no caller path is duplicated, and the weight at equivalent folded states stays stable. |
| G2.7 | Fold again, pan/zoom elsewhere, then use one Undo and one Redo. | Each restores the whole recorded function action. Node positions restore correctly while your current zoom/pan stays. |
| G2.8 | Use **Save Session**, reopen the downloaded JSON with **Open Session…**, then locally unfold and continue editing. | The resolved call, distinct routes, names, and restoration survive reopening. Chronological history starts empty. |
| G2.9 | Click **Export PNML** for both the folded and expanded states. Keep each download with its matching JSON session and label it with the HTML variant and fold state. | Downloading works and the diagram remains usable. The reviewing agent inspects the PNML. Use **Open Session…** with the JSON to reopen the graph in this viewer. |
| G2.10 | Try opening [invalid-restoration.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-restoration.json) while your valid session is active. | The malformed restoration is refused without replacing the current graph, view, or available Undo/Redo. |

The hardening candidate includes fixes for nested routing and derives the saved accumulated total from the live graph. These steps record their browser outcome and recheck the earlier position report. Keep the downloaded session and PNML for comparison. The final-score research is deferred even when these browser steps pass.

### Browser results, 2026-11-18

The user reported that G2.2–G2.10 passed on the `1dc8d06` examples. G2.5 has a separate visual finding. The later unrelated move remained and the relationship was restored. Compared with the G2.3 screenshot, the restored subnet disrupted the surrounding layout and the function rectangle visually enclosed nearby unrelated nodes. Exact visual restoration remains open under [Ticket 71](../../issues/71-call-refolding.md). The screenshot comparison was reported by the user.

When Final SM became unavailable, the status text widened the top bar and pushed buttons outside the visible window. The unavailable score itself was expected. Toolbar overflow remains open under [Ticket 73](../../issues/73-safe-fallback-and-incomplete-results.md).

**G2.9 file inspection.** The supplied `rules.pnml` contains one backend-inlined snapshot with `_coerce_direction()` folded inside `_edge_for_move()` and expanded inside `_adjacent_boxes()`. It has 38 places, 48 transitions, and 96 arcs without duplicate IDs, missing endpoints, or arcs joining two nodes of the same kind. The folded normal and exceptional transitions share an input place and lead separately to `p5` and the enclosing `except_entry`. The expanded occurrence sends all three returns to its caller's `p1` and its explicit raise to `exception_end`. The export records an incomplete outcome, unavailable final SM, and accumulated reduction weight `61`. The inspected occurrence arcs are unit-weight. The matching JSON or live view and the other state downloads were unavailable for direct comparison, so export parity across both paths and states remains open. SHA-256 `a89a2f688c06eba10028520a8f66afe55a0c8d877e6b2723e2e3156522adcee5`.

### Browser results, 2026-12-01 — Round 08 working-tree candidate

Using the candidate and browser recorded in the [build README](../../exports/browser-checks/d903de0-working-tree-20261201/README.md), G2.3–G2.5 passed in both generated Dots viewers. In the browser-expanded path, all 112 element IDs and parent IDs returned; the only position difference was the unrelated `t22` move made after refolding. In the backend-inlined path, the prior manual `c_01` fold and later `t8` move survived restoration; all 235 IDs, parent relationships, and other node positions matched. The `t4` normal call and `t4__exception` alternative retained separate unit-weight routes from `p1` to `p4` and `p3`. The reason shown was “Outcome-aware SM for a refolded call with exception outcomes is not validated,” final SM stayed unavailable, and accumulated weight was `61.0`.

Undo returned the backend-inlined view to the refolded call, and Redo restored its full local diagram with no position or parent differences and unchanged zoom/pan. This checked history for the local-restoration action; it does not close G2.7's separate Fold Entire Function pan/zoom scenario. At a 760px viewport, the incomplete-result toolbar wrapped without horizontal overflow, kept all actions reachable, and exposed the full reason through its accessible status. The completed single-exit control retained score `3.0` at that width. Save/reopen, continued editing after reopening, repeated-cycle acceptance, JSON/PNML parity, and the remaining cross-context G/K/L/M checks are still open. No generated-viewer test suites were run for this browser pass.

### User report, 2026-12-14

The user reported that the tests in Section G passed. The browser/version, exact build and individual downloaded artifacts were not specified in that report. Keep independent inspection of matching JSON and PNML files open until those artifacts are identified and compared.

[Back to the section list](README.md)
