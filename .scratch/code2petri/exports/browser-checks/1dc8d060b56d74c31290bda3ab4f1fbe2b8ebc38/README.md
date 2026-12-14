# Examples for the browser walkthrough

Prepared 2026-11-18 from `codex/exception-ticket77-hardening`, generator commit `1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38`. Begin with the [step-by-step section list](../../../reviews/browser-checks/README.md).

| File | Purpose |
| --- | --- |
| [ui.html](ui.html) | Named-function graph with two `create_board()` occurrences, built-in result examples, three simple marker operations, and `level0()` through `level8()` |
| [global.html](global.html) | Global Scope identity for the same source |
| [other-project.html](other-project.html) | A second project title for opening another project's session |
| [long-title.html](long-title.html) | Long Unicode/punctuation/markup-like title rendering |
| [no-title.html](no-title.html) | Unavailable project title |
| [dots-browser.html](dots-browser.html) | `GameState.apply_move` before call expansion, with nested callee definitions available |
| [dots-inlined.html](dots-inlined.html) | The same method after backend Inline Expansion, including both coercion occurrences |
| [incomplete.html](incomplete.html) | Normal and exceptional endings, accumulated weight `2`, final SM unavailable |
| [completed.html](completed.html) | Valid single-exit control with final SM `1` |
| [ui-session.json](ui-session.json) | Laid-out initial UI graph |
| [legacy-session.json](legacy-session.json) | Compatible graph with missing title/sidebar preference and old depth classes |
| [nested-session.json](nested-session.json) | Refolded `level0()` call retaining its deeply nested pre-action interior |
| [demo.html](demo.html) | Regenerated viewer for the saved `p5`/`p6` loop example |
| [two-exits.html](two-exits.html), [recovery.html](recovery.html), [exception-only.html](exception-only.html) | Exception-display and routing controls |
| [pong.html](pong.html) | Real Pong Global Scope regenerated on the hardening candidate |
| [distinct-handlers.json](distinct-handlers.json), [mixed-destinations.json](mixed-destinations.json), [distinct-three.json](distinct-three.json) | Distinct exception destinations and successive folds |
| [choice.json](choice.json), [while.json](while.json), [state-machine.json](state-machine.json), [marked-graph.json](marked-graph.json), [well-structured.json](well-structured.json), [unstructured.json](unstructured.json) | The existing normal fold classes with preserved exception outcomes |
| [nested-structural.json](nested-structural.json) | Sibling containers consumed by a Marked Graph and restored on local unfold |
| [unsupported-weight.json](unsupported-weight.json), [unsupported-marking.json](unsupported-marking.json) | Valid session inputs whose attempted place fold should be refused |
| `invalid-opacity.json` | Deliberately invalid exception-opacity preference |
| `invalid-title.json`, `invalid-sidebar.json`, `invalid-call-results.json`, `invalid-score.json`, `invalid-restoration.json` | Deliberately malformed inputs for Open Session rejection checks |

The guide source is [browser_cases.py](browser_cases.py). Its function names describe static analysis examples. The HTML works offline, using its embedded graph and callee records. The Dots & Boxes source was `Python-Games/Dots & Boxes/rules.py` at `3f9b5bfab39540a056e7a7fa152b686974c20b67`. File hashes and source identity are recorded in [manifest.json](manifest.json).

The preparation run checked generated graph contents, laid out the session's nodes using the bundled Dagre plugin, parsed the valid sessions, and confirmed rejection of every deliberately invalid file. These are fixture checks. Rendered browser acceptance is for the person following the guide to record.

The added exception-fold controls are extracted from the hardening branch's existing regression fixtures. Their exact trigger types, destinations, fold action, and immediate local unfold were checked headlessly. The guide's Marked Graph sidebar button and unsupported marking/weight refusal entries were also replayed. A focused run of the exception Sequence, distinct-destination, Choice/While, structural, and real Dots & Boxes caller tests passed 29 tests on this candidate.

For future regenerated candidates, preserve these examples and put the new build in its own generator-commit folder. The browser-expansion Dots & Boxes file is generated from the unresolved-expansion net with a fully precomputed callee map. A depth-one backend-inlined export does not exercise that same entry path.
