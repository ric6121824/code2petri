# J — Dim and show escaping exception paths

For [Ticket 75](../../issues/75-dim-escaping-exception-branches.md), open the Round 08 [demo.html](../../exports/browser-checks/round08-repacked-20261214/demo.html).

Use **Open Session…** to load [this original session](../../examples/exception_fold_demo_global_20261117_session_save.json). The preserved source is [exception_fold_demo.py](../../examples/exception_fold_demo.py).

| Step | What to do | Expected result |
| --- | --- | --- |
| J1 | Click **Dim Exceptions**. | Exception rectangles and arrows become visibly fainter at 70 percent opacity. Their destinations and the normal loop stay present. The button changes to **Show Exceptions**. |
| J2 | Look at `p4` (`except_entry`), its handler, and the shared final `end`. Compare full and dimmed views. | The escaping handler route is classified correctly. Shared normal endpoints stay at ordinary opacity. Nodes keep their positions and your view stays put. |
| J3 | Click **Show Exceptions**. Operate the button with Tab and Enter/Space as well as the pointer. | The same current exception paths regain full opacity. The button returns to **Dim Exceptions**. |
| J4 | Compare the available highlighted fold places in full and dimmed views. Then expand/unfold a call while dimmed. | The same eligible folds are offered in both views. Restored exception paths inherit the current display preference. |
| J5 | Save once in each opacity setting. Open each download while the viewer has the opposite setting. | The saved setting returns with the same graph and view. An older session without the preference opens at full opacity. |
| J6 | Open [two-exits.html](../../exports/browser-checks/round08-repacked-20261214/two-exits.html), [recovery.html](../../exports/browser-checks/round08-repacked-20261214/recovery.html), and [pong.html](../../exports/browser-checks/round08-repacked-20261214/pong.html). Toggle in each. | A separate `exception_end` dims correctly. A successful fallback remains part of normal flow. Pong's handler that exits the loop is recognized even though it eventually reaches ordinary `end`. |
| J7 | Rename an exception boundary, toggle again, then export PNML at full and dimmed opacity. | Classification survives the rename. Both exported files describe the same executable outcomes and weights. The agent checks the files. |
| J8 | While a valid graph is active, try opening [invalid-opacity.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-opacity.json). | The invalid preference is refused with current work retained. |

The agent checks ambiguous routing and classification refusal through the existing automated controls. The rendered steps above establish actual opacity, button/focus behavior, and viewing-state restoration.

## User report — 2026-12-14

J4 exposed a lost exception route when restoring `last_frame = call: draw_frame()` from the supplied original session in the Round 08 fixture viewer. Before restoration, `p6 → t6__exception → p4` reaches `except_entry`; after restoration the user observed that the exception transition and path disappear. The saved `function_restoration` contains the normal `draw_frame` interior but lists `t6__exception` among nodes to remove. A focused replay of the current restoration handler confirms the exception alternative and its handler connection are removed. This conflicts with [Ticket 72](../../issues/72-browser-call-expansion-exits.md), which requires retaining the bounded caller exception when the callee has no explicit exception exit. J4 remains failed and this report does not establish a fix or a completed browser retest.

The user reported that all other Section J checks passed. Browser/version and individual export filenames were not specified.

[Back to the section list](README.md)
