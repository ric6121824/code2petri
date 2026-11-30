# A — Project title

For [Ticket 63](../../issues/63-info-panel-project-title.md). Start with [ui.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/ui.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| A1 | Look at the information panel at the lower left. | It reads Project `Guide Project A`, File `browser_cases.py`, Function `demo`, in that order. |
| A2 | Open [global.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/global.html). | The project and file are the same. Function reads `Global Scope`. |
| A3 | Open [long-title.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/long-title.html). Narrow the browser window. | The complete title remains readable, including `台灣`, punctuation, and literal `<b>literal text</b>`. Text wraps without covering controls. |
| A4 | Duplicate that HTML in Finder, give the copy another filename, and open it. | Its Project value is identical. |
| A5 | Return to `ui.html`, click **Save Session**, then open [other-project.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/other-project.html). Use **Open Session…** to load your download. | Project changes from `Guide Project B` to `Guide Project A`. |
| A6 | Select `create_board()`, use **Fold Entire Function**, rename its gold box with **Save**, then use **Component-Local Unfold**. | Project stays `Guide Project A` throughout. The root function stays `demo`. |
| A7 | Open [no-title.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/no-title.html). Also load [legacy-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/legacy-session.json) into the other-project viewer. | Both show Project `Unavailable`. The old host title disappears. |
| A8 | While viewing a valid graph, try opening [invalid-title.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-title.json). | An error explains the invalid session. Your graph, project, and view stay as they were. |
| A9 | Open [dots-inlined.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/dots-inlined.html). | The real example shows Project `Dots & Boxes`, File `rules.py`, and Function `GameState.apply_move`. |

The reviewing agent checks the internal Reset/playback behavior and dated/fixed batch output through the existing automated tests.

**User result, 2026-11-18** — A1–A9 produced the expected results.

[Back to the section list](README.md)
