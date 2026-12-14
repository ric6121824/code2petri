# Round 08 working-tree browser candidate

This is a generated browser-check pack for the uncommitted Round 08 implementation. The generator worktree is based on `d903de0` (`Record Round 08 handoff and viewer closeouts`) and contains local changes. Treat the artifact hashes below as the candidate identities; `d903de0` alone does not identify this build.

## Source and browser identity

- Dots & Boxes source: commit `3f9b5bfab39540a056e7a7fa152b686974c20b67`; `rules.py` SHA-256 `5071aaf108850e9b9e76a547788536f9c7b0a74dcf94f18a4cc3ff9c7e9d4db6`.
- Generator base: `d903de038bb9127ccc9258e2364ae5088adde4af`, with uncommitted changes. Key source hashes: `viewer/template.html` `7943ab44ceb9fa0c37e9f77c1dfe81c1d3ca2a3a19c189341ead4921b18cefae`; `engine/reduction_engine.js` `ffc814b6585c9644784b436eda80fd348da4bc58eb1d75e3424cca9ca7ad8fe6`; `engine/action_history.js` `3783a3d3645666bb4913d787a6a8c207fc32c46af8ea6ccebdea36db2341ab6f`; `engine/session_snapshot.js` `b857b55225bef73beba115da78e4a48380c06eac8526244444487e82aef7a2a8`; `engine/exception_display.js` `4ffc1286257e269d9155b533156fbc1b455f864bc83938d6c8988453fe2c8c0d`.
- Browser: VS Code `1.148.0`, Electron `43.8.10`, Chrome `150.0.7871.250`. Default viewport `1024×768`; narrow check `760×768`.

## Artifacts

| File | Purpose and generation mode | SHA-256 |
| --- | --- | --- |
| [dots-browser.html](./dots-browser.html) | Browser-expanded `GameState.apply_move`; resolved callees are expanded through viewer actions. | `00ca92eb1d14c1311b5c24cee4c5fd168a307e09bddb643a1f36609815237546` |
| [dots-inlined.html](./dots-inlined.html) | Composite HTML with backend-inlined `GameState.apply_move` and nested calls (`--inline-depth 20`). | `6a9e8e208a15d5960557bf2a286323573173045a1d19b630b697957879bcda07` |
| [score-control.html](./score-control.html) | Small single-exit fold-mode control; expected final SM `3.0`. | `c1cf97ea74a7a215e1eed621d2e38cdd4a535e0dba997d946179d225d3abe162` |
| [ui.html](./ui.html) | Basic generated-viewer toolbar shell from the existing browser fixture. | `e3659cb644ca6ef2916b49d7ea540a04ce8dfc0f94407eb4d2e09f7529d5b74e` |

The completed-score control source is [score_control.py](./score_control.py), SHA-256 `a1ebb6c57dd7233eb5a4a9334a33c9cc24e12112d075f1d7361f4f16052cc5d2`.

The Dots artifacts were generated with the configured project interpreter from `/Volumes/SharedDrive/Documents/GitHub/Python-Games/Dots & Boxes/rules.py`, targeting `GameState.apply_move` and using that source file as call-resolution context. `dots-browser.html` used `--fold --no-fold` to keep browser-side expansion available without starting playback fold analysis. `dots-inlined.html` used `--no-fold --inline --inline-depth 20`. The completed control used `--fold`. The browser fixture `ui.html` used `browser_cases.py`, target `demo`, and `--fold --no-fold`.

## Browser checks recorded

- **Browser-expanded path, G2.3–G2.5.** The `t4` occurrence was expanded, a manual `c_01` fold and unrelated caller move were retained, then **Fold Entire Function** and a click on the refolded call restored the diagram. Before and after had 112 elements, no missing or extra IDs, and no parent-ID changes. The only node-position difference was the intentional later move of unrelated `t22`. The root call position matched. Final SM stayed unavailable and accumulated weight was `30.0`.
- **Backend-inlined path, G2.3–G2.5.** A place click selected and inspected the eligible place; pressing **Fold** created manual component `c_01`. After moving unrelated caller transition `t8`, **Fold Entire Function** produced the resolved refolded call `t4` with weight `22`, plus the distinct exception alternative `t4__exception` with weight `0`. Both routes shared input `p1`; normal output remained `t4 → p4` and exceptional output remained `t4__exception → p3`, each with arc weight `1`. The status read **Reduction incomplete**, final SM **Unavailable**, and accumulated weight `61.0`. Clicking `t4` restored 235 of 235 original element IDs, all original parent relationships, the prior manual fold, and all prior node positions; the later `t8` move remained. The compound bounds differed by 7 px per side while the baseline carried a transient `search-active` class; no hierarchy or node-position change remained after normalizing the search highlight.
- **History.** Undo returned the inlined graph to the refolded call (161 elements); Redo restored the local diagram (235 elements), with no position or parent differences and the same zoom and pan. This exercised history for the local-restoration action, not the separate Fold Entire Function pan/zoom scenario from G2.7.
- **Toolbar.** At `760×768`, the Dots incomplete-result toolbar wrapped to two rows without horizontal overflow. All four action buttons stayed within the viewport. The full reason remained in the keyboard-accessible `aria-label` and `title`; the visible status stayed compact, final SM stayed unavailable, and accumulated weight remained separate. At the same width, `score-control.html` continued to show final SM `3.0` and all toolbar buttons remained reachable.

## Still open

This pack does not close G2.6–G2.10, repeated-cycle acceptance, save/reopen and continued editing, matching JSON/PNML export parity, cross-browser checks, or the remaining G/K/L/M exception routing and export cases. The round's focused generated-viewer test suites were not run for this browser pass. Keep Tickets 71 and 73 open for their remaining acceptance criteria.

