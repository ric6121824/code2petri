# M — Choices, loops, and structural folds with exception paths

For [Ticket 78](../../issues/78-structural-folds-with-exception-outcomes.md), open the Round 08 [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html), then load each example with **Open Session…**. For a place trigger, select the circle and press **Fold** in the inspector. The Marked Graph uses its separate inspector action.

| Example session | Trigger | Expected normal connection after folding | Error destination |
| --- | --- | --- | --- |
| [Choice](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/choice.json) | Click circle `entry` | `entry → component → exit` | `handler a` and `handler b` |
| [While Loop](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/while.json) | Click circle `head` | `start → component → exit`; its retained interior includes the loop | `failure` |
| [State Machine](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/state-machine.json) | Click circle with ID `p_src`, label `src` | `p_src → component → p_snk` | `exception_end` |
| [Marked Graph](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/marked-graph.json) | Inspect rectangle `fork`, then click **Contract Marked Graph** | `input → component → output` | `exception_end` |
| [Well-Structured](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/well-structured.json) | Click circle `pw1` | `pw1 → component → pw5` | `exception_end` |
| [Unstructured](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/unstructured.json) | Click circle with ID `p_in`, label `in` | `p_in → component → p_out` | `exception_end` |

Run this same short sequence on each example in the table. The examples and trigger types were checked against the branch's production action tests.

| Step | What to do | Expected result |
| --- | --- | --- |
| M1 | Record the named normal and exception destinations, then use the listed trigger at full opacity. | The normal component has the promised connections. Its error alternatives retain every original destination. |
| M2 | Reload and repeat at 70 percent opacity. Click Show afterward. | The same fold is available. Show brightens the current error summaries while the normal component stays folded. |
| M3 | Locally unfold the component. | Its original normal structure and error paths return. Use K and L5.6 for two successive folds and nested restoration. |
| M4 | Move/rename an outside node after folding, then Undo/Redo and locally unfold. | Each fold is one whole action. Unfold preserves the outside edit and current view. |
| M5 | Save, reopen, continue editing, and unfold. | Normal/error destinations, names, positions, opacity choice, and nested restoration remain usable. |
| M6 | Repeat equivalent fold/unfold cycles three times. Export PNML in full and dimmed settings. | Accumulated weight stays stable across equivalent cycles and agrees across saved graph/export. Final SM stays unavailable for the new operation until its completion evidence is justified. |
| M7 | Try the unsupported marked and weighted sessions linked in L6.8. | A specific refusal preserves the graph and available Redo. The viewer does not erase an outcome to finish. The agent covers further interface/synchronization refusal and rollback cases automatically. |

NOTE: All example graphs passed the M1-M7 tests. However, it is better to color the `FORK` rectangle to indicate that the transition is foldable as a marked graph.

## M8 — Restore nested containers after a structural fold

1. Open [nested-structural.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-structural.json). It contains sibling function boxes `nested_a()` and `nested_b()` around the two branches.
2. Inspect `call: helper()` with ID `t_src`, then click **Contract Marked Graph**. Both small containers become part of the folded component. The separate path to `exception_end` survives.
3. Move or rename the outside `exception_end` as a later edit. Save, reopen, and use Component-Local Unfold.
4. Both `nested_a()` and `nested_b()` must reappear with their original branch contents and connections. The outside edit stays. This is the rendered check for the restoration defect repaired on the hardening branch.
5. Undo and Redo the unfold. Each restores the complete recorded result while retaining the current camera.

NOTE: PASSED

Use K's concrete loop to check the new Sequence action on the demonstration. Use J6's Pong case to check its real escaping-handler display, and G/L's Dots & Boxes cases for real call routing and nested restoration. These real workflows complement the six independently labeled fold controls above.

NOTE: I can't find any node in K, J6, and G/L that allows me to "constract marked graph."

## M9 — The aggregate action buttons

1. Run K11 to check Batch Place Fold on the two-place demo. One Undo restores the full action.
2. Load [mixed-destinations.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/mixed-destinations.json), select the outer `function()` container, and use **Fold Entire Function**. It should perform its eligible internal fold while keeping both destinations. A partial-progress report is possible for the remaining loop interface.
3. Undo once. The whole function action returns to its preceding state. Repeat while dimmed.

NOTE:PASSED

The agent verifies stale candidates, injected rollback, metadata validation, history eviction, and single-exit metric controls automatically.

## Browser results, 2026-11-30

The user reported M1–M7 passed for all six example graphs and M8–M9 passed using the `1dc8d06` examples. The report asks for a clearer color on `fork` to show that it can trigger a Marked Graph fold. It also records that the user could not find a **Contract Marked Graph** action in the K, J6, and G/L real-example workflows. Those workflows exercise other exception behavior and do not establish a Marked Graph candidate by themselves. Assess whether a suitable real example and candidate exist before drawing a conclusion about that coverage.

M6's export actions were reported passed. Corresponding PNML and session files have not been identified for independent comparison of topology and accumulated weight. Browser name and version were not recorded.

**User report, 2026-12-14:** All Section M checks passed. Browser/version and matching export filenames were not specified; independent export comparison remains open.

[Back to the section list](README.md)
