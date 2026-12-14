# B — Hide and show the sidebar

For [Ticket 64](../../issues/64-hide-recall-docked-sidebar.md). Open [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| B1 | Find the small `›` tab near the top of the sidebar's left edge. Click it. | The whole sidebar disappears immediately and the graph gets its width. A `‹` tab stays at the right edge at the same height. |
| B2 | Click `‹`. Repeat hiding/showing three times. | The sidebar returns immediately at the same width. Nodes keep their positions and zoom. The graph remains clickable in the newly available area. |
| B3 | Search for `marker_a`, inspect its rectangle, and type `unfinished name` in **Name** without pressing **Save**. Hide/show the sidebar. | The same unfinished text returns. The rectangle's label has not been renamed. |
| B4 | Hide the sidebar, then inspect a different rectangle. Show it. | It shows the new node's details. Hiding stayed in effect until you explicitly showed it. |
| B5 | Hide the sidebar, click blank graph background, then show it. | It shows the empty inspection state. |
| B6 | Reload. Hide the sidebar and click the highlighted `p1` circle between `marker_a` and `marker_b`. Show the sidebar and press **Fold**. | The place is selected while the sidebar stays hidden. It opens only on your explicit click and offers the applicable fold action. |
| B7 | Save once while the sidebar is shown and once while hidden. Open each download while the host viewer has the opposite state. | Each session restores its own shown/hidden setting and saved view. You can continue clicking/folding. |
| B8 | Open [legacy-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/legacy-session.json), then try [invalid-sidebar.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-sidebar.json). | The older session defaults to shown. The invalid file is rejected without replacing the current graph or visibility. |
| B9 | Use Tab until the edge tab has a visible focus outline. Use Enter and Space to operate it. Also focus **Name**, then hide using the pointer. | The tab works with the keyboard. Focus moves out of hidden content. Further Tab presses cannot enter the hidden sidebar. Showing it restores ordinary keyboard access. |
| B10 | Scroll the sidebar, narrow the window, and hide/show it again. | The edge tab remains accessible and is not clipped by scrolling or the window edge. |

If **Fold Selected Places** is visible before hiding, check that its availability still matches the current selected places after showing.

To start this section again, refresh the page with Cmd+R on Mac or Ctrl+R on Windows/Linux. The new session starts with the sidebar shown. Save Session first if you want to keep your current edits.

**User result, 2026-11-18** — B1–B10 produced the expected results.

[Back to the section list](README.md)
