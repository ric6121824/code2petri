# K — Click `p5` and `p6` in the saved demonstration

For [Ticket 76](../../issues/76-sequence-folds-with-exception-outcomes.md). Open the Round 08 [demo.html](../../exports/browser-checks/round08-repacked-20261214/demo.html), then load [the original saved demonstration](../../examples/exception_fold_demo_global_20261117_session_save.json). In these steps, selecting a place and pressing **Fold** in the inspector performs a single-place fold.

The starting normal loop is `p3 → while True → p5 → advance_frame → p6 → draw_frame → p3`. Both exception alternatives go to `p4`, labelled `except_entry`. Its handler is `c_05`.

| Step | What to do | Expected result |
| --- | --- | --- |
| K1 | At full opacity, select `p5` and press **Fold**. | One component represents `while True` and `advance_frame`, going from `p3` to `p6`. Its error alternative goes from `p3` to `p4`. `draw_frame` and its own error alternative remain. |
| K2 | Select `p6` and press **Fold**. | One normal component loops from `p3` back to `p3`. One competing error summary goes from `p3` to `p4`. The `p4 → c_05 → end` handler path stays outside the fold. |
| K3 | If dimmed, click **Show Exceptions**. | The current error summary becomes fully visible. The normal component stays folded. |
| K4 | Locally unfold the final component once. | You return to the exact state after K1, including the first component, `p6`, `draw_frame`, and their two error alternatives. |
| K5 | Unfold the first component, then locally unfold the restored `advance_frame` and `draw_frame` calls. | The original operations and failure routes return, followed by each call's own retained interior. |
| K6 | Reload the original save. Select and fold `p6` first, then select and fold `p5`. | The final normal loop and error destination match K2. |
| K7 | Repeat K1–K6 at 70 percent exception opacity. | The same folds work in both orders. Current error summaries inherit the dimmed setting. Show restores their opacity. |
| K8 | After either first click, press Undo once and Redo once. After the second click, repeat. | Each entire fold and its error summary are one history action. Graph positions and the current view restore correctly. |
| K9 | Fold twice, move/rename the outside handler as a later edit, save, reopen, and locally unfold the normal component twice. | Nested restoration remains available after reopening. The later outside edit is retained. |
| K10 | Repeat fold/unfold three times and export PNML in both opacity settings. | Equivalent folded states keep the same accumulated weight and routes. Final SM stays unavailable. The agent compares the saved JSON and exports. |
| K11 | Reload the original save. Use Shift-drag to select `p5` and `p6`, then click **Fold Selected Places**. Undo once. Repeat while dimmed. | The batch performs its valid folds as one action, retaining the handler and error outcome. One Undo restores the complete pre-batch graph. |

Record component IDs as they appear. K1's and K2's new IDs depend on the session's counter. The agent also tests stale candidates, invalid restoration, rollback, and restoration after history eviction automatically.

## Browser results, 2026-11-29

The user reported K1–K11 passed on the `1dc8d06` example. The supplied [demo_session_save.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/user-sessions/demo_session_save.json) was independently reopened with that build's parser and checked with the same reduction engine. It contains the normal component `hello` (`c_10`) looping back to `p3` and its competing exception alternative reaching `p4` (`except_entry`). The handler stays outside the component. The saved accumulated reduction weight is `12` and the final SM is unavailable. The PNML downloads were outside this artifact check. SHA-256 `d68d85c1664aa22f1c50aca51efdecc41826ba39536af8bd58a8834968a712ba`.

**User report, 2026-12-14:** All Section K checks passed. The separately reported [J4 draw-frame restoration defect](J-exception-opacity.md#user-report--2026-12-14) remains open, including its effect when reaching that restoration through K5. Browser/version and downloaded export filenames were not specified.

**Why `p3` stays unhighlighted.** After the two Sequence folds, the only normal arrow leaving `p3` starts the next loop iteration. The other arrow leaves through the exception handler. The existing purple While Loop fold requires an ordinary exit transition as well as the transition that returns to the head. The exception-aware check sees two incoming and one normal outgoing arc and offers no fold on `p3`. The same engine offers the purple fold at `head` in the [Section M While Loop example](M-other-exception-folds.md), which has a separate ordinary exit.

[Back to the section list](README.md)
