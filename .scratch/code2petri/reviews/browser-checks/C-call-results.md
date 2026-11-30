# C — Information about called functions

For [Ticket 65](../../issues/65-python-builtin-call-result-metadata.md). Open [ui.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/ui.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| C1 | Search for `range(9)`, locate the first result, and click its return rectangle. | The sidebar separates the enclosing expression's `list` result from the contained `range(9)` call's `range` result. It shows source location and evidence. |
| C2 | Inspect the other `create_board()` occurrence. | It has its own node ID and caller context. It displays the same correct list/range distinction. |
| C3 | Search for `catalog`, inspect its long return rectangle, and scroll the sidebar. | All ten contracts are present. Use the small table below. Repeated and aliased calls each have their own expression. |
| C4 | Search for `custom(range(2))` and inspect that return rectangle. | `custom(...)` is Unknown, while its inner `range(2)` is known. Shadowed `len([])` is Unknown with a binding reason. `list(missing_items())` has known outer type `list` and an Unknown inner call. |
| C5 | Inspect the first `create_board()` compound and use **Fold Entire Function**. Rename the resulting gold box with **Save**. Save the session. | Folding and renaming work, with the outer document title and view behaving normally. |
| C6 | Reopen that saved session. Use **Component-Local Unfold**, then inspect the original return rectangle again. | The exact original list/range evidence and location return. Evidence belongs to the restored node. |
| C7 | Open [legacy-session.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/legacy-session.json), then try [invalid-call-results.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-call-results.json). | The valid session opens. The malformed record is rejected with your active graph and view retained. This particular legacy fixture still contains call records. |

| Call | Expected result |
| --- | --- |
| `range`, `python_builtins.range` | `range` |
| `len`, imported alias `size` | `int` |
| `str`, `int`, `float`, `bool` | Matching named type |
| `list`, `tuple`, `dict`, `set` | Matching named type |

The implementing agent should attach the existing automated evidence for an older session that lacks call records, additional shadowing/rebinding cases, compactness, and exact graph/weight invariants. Those cases supplement your panel and session checks.

**User result, 2026-11-18** — C1–C7 produced the expected results.

[Back to the section list](README.md)
