# F — Search, Locate, and Reveal

For [Ticket 69](../../issues/69-node-search-and-explicit-reveal.md). Open [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| F1 | Search `create_board`, then narrow the window. | Both occurrences have separate results with readable context and IDs. The dropdown stays inside the window. The X appears inside the field. |
| F2 | Use Up/Down, Enter, and Escape. | Arrows choose a row. Enter locates it without folding/expanding. Escape closes the list and keeps the query. Zoom stays the same while the target is centered. |
| F3 | Click X, search uppercase `CREATE_BOARD`, then search `a_name_that_is_absent`. | Case does not affect matching. Clear removes the highlight. The unmatched query gives readable feedback. |
| F4 | Reload and select the highlighted `p1`, press **Fold**, then select `p2` and press **Fold** in the inspector. Search `marker_a`. Choose the original `marker_a = 1` result with node ID `t1`. | This result says it is hidden. Locating highlights its containing component and leaves the folds intact. A component's composite label may also match the query. |
| F5 | Click the `t1` result's **Reveal** button. | The actual `marker_a` rectangle appears, centered at the same zoom. Required containing folds open. Other independent folds remain. |
| F6 | Click **Undo** once, then **Redo** once. | The entire Reveal is one action. The query survives and its results refresh. The current zoom/pan is retained. |
| F7 | Inspect a different rectangle, type an unfinished name, then use search. Also try with two nodes selected and with the sidebar hidden. | Search highlights remain separate from graph selection. The draft and inspection survive. The sidebar stays hidden until recalled. |
| F8 | Clear/change the query after Reveal, save, and reopen. | Revealed nodes stay revealed when the query changes. The saved graph opens with empty search and empty history, and can still be edited. |

Allow whole-graph layout during **Reveal**, matching ordinary Component-Local Unfold. The preserved zoom and selected occurrence are the checks here. Exact pre-action layout restoration for refolded calls is checked separately in G.

**User result, 2026-11-18** — F1–F8 produced the expected results. The later G2.1 check found unreadable IDs with real Dots & Boxes source paths. That additional case is open under Ticket 69.

[Back to the section list](README.md)
