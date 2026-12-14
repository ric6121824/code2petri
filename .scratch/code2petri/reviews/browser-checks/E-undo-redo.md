# E — Undo, Redo, dragging, and names

For [Ticket 68](../../issues/68-viewer-action-history-undo-redo.md). Open [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| E1 | Look beside Search. Click the highlighted `p1` between `marker_a` and `marker_b`, then press **Fold** in the inspector. | Undo/Redo are readable and fit the toolbar. Initially both are disabled. Selection alone leaves history unchanged; after folding, Undo becomes available. |
| E2 | Click **Undo**, then **Redo**. | One click reverses the whole fold; the next restores it. Button availability follows the current history. |
| E3 | Zoom/pan somewhere else, hide the sidebar, and Undo/Redo again. | Your current view and hidden-sidebar preference are retained. |
| E4 | Reload. Drag the `level0()` container, then Undo once. Repeat with several nodes selected by a Shift-drag selection box. | One Undo restores the entire completed drag, including moved descendants or selected nodes. Redo repeats that recorded move. |
| E5 | Inspect a rectangle and type an unfinished name. Keep the text cursor in the Name field and press Cmd+Z, then Cmd+Shift+Z on Mac. | The text field handles its own undo/redo. The graph does not fold/unfold. |
| E6 | Keep an unfinished name in the same surviving node's inspector. Click the toolbar's Undo/Redo buttons for a graph move. | The unfinished name survives while the graph action is reversed/restored. |
| E7 | Save a committed name, click graph background, and use Cmd+Z then Cmd+Shift+Z. On Windows/Linux also check Ctrl+Z, Ctrl+Shift+Z, and Ctrl+Y. | Graph shortcuts undo and redo the committed rename. Focus is visible and ordinary typing still works in inputs. |
| E8 | Undo a graph edit, then save a different name. | Redo becomes unavailable because the new edit starts a different history path. |
| E9 | Save, reopen that download, and inspect a folded component. | Chronological Undo/Redo starts empty. Component-Local Unfold remains usable. |

Where an input method is available, also confirm that text composition stays inside the input. The agent checks the internal Reset/playback handlers and injected history failures through the existing automated tests.

**User result, 2026-11-18** — E1–E9 produced the expected results.

[Back to the section list](README.md)
