# Phase 2.11 offline viewer walkthrough

Open [Viewer Build 75ad3f6a17e0ab77](viewer-75ad3f6a17e0ab77.html) directly as a local file. The Viewer Build remains visible when switching inputs. The files below contain graph data. The historical HTML files remain available for replay with their original embedded viewers.

## Walkthrough

1. Use **Open** for [Pong](pong.c2p), [Dots & Boxes with browser expansion](dots-browser.c2p), and [Dots & Boxes with backend inlining](dots-inlined.c2p). Check Project, File, and Function. Inspect `_edge_for_move` in the inlined graph. In the browser version, expand the corresponding call, fold the entire function, and locally unfold it. Check the separate normal and exceptional routes.
2. Open the [older nested session](../browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json). Fold an eligible place, save the session, reopen the download, and locally unfold the new component and the retained `level0()` call. Inspect names, positions, markings, weights, viewport and Undo/Redo.
3. Open the historical [Pong](../browser-checks/round08-repacked-20261214/pong.html), [browser Dots](../browser-checks/round08-repacked-20261214/dots-browser.html), and [inlined Dots](../browser-checks/round08-repacked-20261214/dots-inlined.html) HTML files as data. The current build remains active. Open those original files directly when replaying their embedded viewers.
4. Open [completed CLI PNML](cli-complete.pnml), [incomplete CLI PNML](cli-incomplete.pnml), [viewer PNML](viewer-export.pnml), and [external paged PNML](external-paged.pnml). In the white graph information card at the **bottom left**, look below **Function** and above **Petri Net View** for the line beginning **Imported analysis information**. With the completed CLI file, it ends with `final SM 2` and describes a later reduction state than the exported graph. The external PNML fixture contains no recorded analysis, so its card omits that line. Fold an eligible place in the complete CLI graph, save, reopen, locally unfold, and export PNML. Check IDs, directed arcs, markings and weights. The external fixture has a marking of 3, an arc weight of 2 and a cross-page reference.
5. Edit a graph and choose another input. Exercise **Cancel**, **Discard**, and **Save**. Try an invalid file and a detectable save failure. Check the active graph, identity, viewport and history after each refusal. Successful replacement starts with empty history.

## Previous build and manual observations

The [previous build](viewer-47b0fc2709f86f6a.html) and its
[recorded evidence](previous-build-47b0fc2709f86f6a/README.md) remain available.
The user reported that chat walkthrough Tests 1–3 passed on the previous build.
See the [original manual record](previous-build-47b0fc2709f86f6a/manual-acceptance.md).
The current build adds validation for malformed historical payloads. The user
reported that chat walkthrough Tests 4–5 passed on build `75ad3f6a17e0ab77`,
covering PNML provenance, export and reopen, and rejection of an invalid
snapshot. The browser and version are still unrecorded. See the [current manual record](manual-acceptance.md).

## Recorded automated rendered evidence

The named HTML is unchanged during testing. The Chrome and Edge harness uses a debugger breakpoint to inspect the running graph and dispatch viewer actions. Network access is disabled through the browser protocol. The Firefox run uses a temporary offline profile and WebDriver BiDi. These runs are automated and do not establish human acceptance or completed OS download behavior.

| Browser | Observed coverage |
| --- | --- |
| Chrome 159.0.8154.59 | [Run](automated-chrome.jsonl), [screenshot](automated-chrome.png). Opened all listed analyses, historical HTML and PNML; checked identities and build; exercised both Dots paths, separate routes, refolding and local unfolding, nested save/reopen, PNML fold/re-export and provenance, and replacement outcomes. |
| Edge 159.0.4402.55 | [Run](automated-edge.jsonl), [screenshot](automated-edge.png). Same named-build checks as Chrome. |
| Firefox 162.0 | [Run](automated-firefox.jsonl), [screenshot](automated-firefox.png). Checked opening identities, build, rendered canvas and imported provenance for the three analyses, historical Dots HTML, nested snapshot, CLI PNML and external PNML. Action and download checks remain unverified in Firefox. |
| Safari 18.6 | WebDriver returned `session not created` because **Allow remote automation** is disabled. Safari remains an automated coverage gap. The browser used for the manual results has not been reported. |

The opt-in Chrome regression also checks malformed PNML categories, mismatched scores, completion evidence before and after unfolding, preservation of history on refusal, and the nested snapshot round trip:

```bash
CODE2PETRI_BROWSER_TESTS=1 CODE2PETRI_GAMES_ROOT='/path/to/Python-Games' python -m unittest tests.test_ticket80_browser tests.test_phase_211_browser -q
```

The Chrome/Edge walkthrough can be repeated with:

```bash
node tests/browser/phase_2_11_walkthrough.cjs .scratch/code2petri/exports/phase-2.11 .scratch/code2petri/exports/phase-2.11/viewer-75ad3f6a17e0ab77.html
```

Set `CHROME` to the Edge executable and `EVIDENCE_IMAGE=automated-edge.png` for Edge. The Firefox command is `node tests/browser/phase_2_11_firefox.cjs` followed by the same two paths.

## Fixture provenance

Pong and Dots & Boxes were generated from Python-Games commit `3f9b5bfab39540a056e7a7fa152b686974c20b67`. The source files are `Pong/game.py` and `Dots & Boxes/rules.py`. The browser Dots export uses resolved callees with folding and backend inlining disabled. The inlined export uses a depth of 20. The CLI PNML sources are [complete](completed-source.py) and [incomplete](incomplete-source.py). The external fixture is defined in [the generator](../../../../tests/browser/build_phase_2_11.py). Historical HTML and nested snapshots retain their earlier build attribution in their original directories.

[SHA-256 manifest](sha256.json) identifies the exact artifacts. To generate a new build and inputs, run `python -m tests.browser.build_phase_2_11 --games-root /path/to/Python-Games --output /path/to/output`. Record new evidence for the resulting build.
