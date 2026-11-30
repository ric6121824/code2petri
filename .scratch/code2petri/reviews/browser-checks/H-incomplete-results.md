# H — A graph that cannot safely reach a final score

For [Ticket 73](../../issues/73-safe-fallback-and-incomplete-results.md). Open [incomplete.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/incomplete.html).

| Step | What to do | Expected result |
| --- | --- | --- |
| H1 | Look at the two outgoing branches from `start`. | `return 1` reaches `end`; `raise ValueError` reaches `exception_end`. Both exits remain visible. |
| H2 | Read the top bar and information panel. | Final SM says unavailable and explains incomplete reduction. Accumulated weight is a separate value of `2`. |
| H3 | Click the starting circle to try a fold. | The two exits and graph remain. An unsafe fold cannot erase the error route. If refusal gives no explanation, record that feedback gap. |
| H4 | Rename one rectangle with **Save**, change your view, then click **Save Session**. Open the download. | The name, graph, separate exits, and saved view return. Final SM stays unavailable. |
| H5 | Export PNML and keep the file with the saved JSON. | The download completes. The reviewing agent checks that both exits and the unavailable-score status survive export. |
| H6 | Try opening [invalid-score.json](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-score.json). | The contradictory score metadata is rejected before your current document or view changes. |
| H7 | Open [completed.html](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/completed.html). | This single-exit control has final SM `1`. Save/open/export continue to work. |

For a real Dots & Boxes continuation check, also record G2.4, G2.8, and G2.9. The hardening candidate calculates the saved total from the live graph. The user reported that the longer Dots & Boxes reason pushed toolbar buttons outside the window. Watch for that when checking H2. Keep the JSON session and PNML for the agent's comparison with the viewer. [Section G results](G-refolding.md#browser-results-2026-11-18).

The specific historical `22 → 2200` reproduction remains **Skipped — original snapshot cannot open**. Its duplicate-node error is already recorded. Keep this fresh two-exit example's result separate from that historical case.

## Browser results, 2026-11-18

The user reported H1–H7 passed on the `1dc8d06` examples. The two exits survived the attempted fold, the edited session reopened, the contradictory score snapshot was refused, and the completed control showed final SM `1`.

**H5 export inspection.** The supplied `Final_SM_unavailable___reduction_incomplete.pnml` matches the original graph's three places, two transitions, one token at `start`, and four unit-weight arcs. The normal branch reaches `end`. The branch renamed to `Error` reaches `exception_end`. The export records an incomplete reduction, unavailable Final SM, accumulated reduction weight `2`, and the reason that whole-net fallback found two sink places. SHA-256 `7217d8ca74b97f319bb6cf63a625cfee83361f050a2411aa6e65365502ca8201`.

[Back to the section list](README.md)
