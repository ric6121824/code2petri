# D — Colors at different nesting depths

For [Ticket 67](../../issues/67-cycle-nested-compound-colors.md). Open [ui.html](../../exports/browser-checks/round08-repacked-20261214/ui.html). Search for each `level` name when you need to center it.

| Step | What to do | Expected result |
| --- | --- | --- |
| D1 | Inspect the expanded containers from `level0()` through `level8()`. | Their background, border, and readable name follow the table below. Parent and child differ. |
| D2 | Compare the two outer `create_board()` containers. | They are the same color because they are siblings at the same depth. |
| D3 | Inspect the orange `external_value()` return at the deepest level. Use **Fold Entire Function** on an ordinary `create_board()` function. | The unresolved transition stays orange. The resolved call uses its hierarchy color. |
| D4 | Open [legacy-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/legacy-session.json). | Its old depth classes are corrected on screen. `level3()` is green and `level4()` is blue. |
| D5 | Open [nested-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json), find `level0`, and use **Component-Local Unfold**. | Restored containers follow the same depth colors, with readable labels and the orange leaf intact. |
| D6 | Save that graph, reopen it, and continue inspecting/folding. | Colors remain correct and the graph stays editable. |
| D7 | In the browser-expanded Dots & Boxes example from [G](G-refolding.md), expand `_edge_for_move()` and its `_coerce_direction()` call. | Adjacent nesting levels use different colors. Compare actual depth with the cycle below. |

| Name | Color |
| --- | --- |
| `level0`, `level3`, `level6` | Green |
| `level1`, `level4`, `level7` | Blue |
| `level2`, `level5`, `level8` | Purple |

The agent checks the internal Reset/playback color refresh and preservation of detached saved records and history through the existing automated tests.

**User result, 2026-11-18** — D1–D7 produced the expected results.

[Back to the section list](README.md)
