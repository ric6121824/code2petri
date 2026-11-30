# Browser checks, one section at a time

Prepared 2026-11-18 against `codex/exception-ticket77-hardening` at `1dc8d06`, including its Round 05 restoration fixes. Open the guide for the ticket you want to check. Each numbered row is one small check with a visible expected result. You can report `B3 passed` or `L2 failed` and describe what appeared.

Your earlier Ticket 66 A/B/C results are already recorded. The sections below cover the remaining browser work.

| Section | Ticket | What you check | Availability |
| --- | --- | --- | --- |
| [A](A-project-title.md) | 63 | Project, file, and function names | User passed A1–A9 on November 18 |
| [B](B-sidebar.md) | 64 | Hide/show sidebar and unfinished names | User passed B1–B10 on November 18 |
| [C](C-call-results.md) | 65 | Built-in call information after save and unfold | User passed C1–C7 on November 18 |
| [D](D-colors.md) | 67 | Nested colors and older sessions | User passed D1–D7 on November 18 |
| [E](E-undo-redo.md) | 68 | Buttons, shortcuts, dragging, and names | User passed E1–E9 on November 18 |
| [F](F-search.md) | 69 | Search, Locate, and Reveal | F1–F8 passed; G2.1 long-path readability failed |
| [G](G-refolding.md) | 71–72 | Gold calls, exception routes, and restored layouts | G1 and G2.2–G2.10 reported passed. ID clipping, local-unfold layout, toolbar overflow, and full export comparison remain open. |
| [H](H-incomplete-results.md) | 73 | Preserved exits and unavailable final score | H1–H7 passed and H5 PNML verified. G2 toolbar overflow remains open. Historical case unavailable. |
| [I](I-downloads.md) | 52 | Completed downloads in each available browser | Small and Pong cases passed. For the nested case, I1 passed, I2 has no recorded pass, I3 failed, and I4–I5 were untested. |
| [J](J-exception-opacity.md) | 75 | Dim and show exception paths | Ready on the hardening candidate |
| [K](K-sequence-exceptions.md) | 76 | Click `p5` and `p6` in the saved example | K1–K11 reported passed. Saved loop and handler verified. |
| [L](L-distinct-and-nested-exceptions.md) | 77 | Different handlers and both `_coerce_direction()` contexts | User tested L1–L7. Handler-place renaming is deferred. Independent export inspection remains open. |
| [M](M-other-exception-folds.md) | 78 | Choices, loops, and structural folds with exception paths | M1–M9 reported passed. Marked Graph discoverability and independent export checks remain open. |

The [Round 08 handoff](../phase-2.8.2-implementation-review-round-08.md) records the approved call and place interactions for the next build. The steps below describe the older browser candidate.

## Before starting

1. Record your browser name/version and the section letter. To start over, refresh the page with Cmd+R on Mac or Ctrl+R on Windows/Linux. This reloads the HTML's original graph and starts fresh history and viewing preferences. Use Save Session first to keep your current edits. If the section starts from a JSON file, load that file again through Open Session after refreshing.
2. The guides link to a [prepared set of examples](../../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/README.md). Open the linked HTML in your normal browser. Use the viewer's **Open Session…** button to reopen JSON sessions. Keep PNML downloads for graph-export inspection.
3. Use the search field to find a named node. Selecting a search result locates it. Then click the rectangle on the graph to inspect it. Clicking a highlighted circle can fold it, so use that only when a step asks you to fold.
4. Scroll to zoom. Drag with the right or middle mouse button to pan. A short right-click on a folded component performs Component-Local Unfold. Its sidebar button provides the same action when available.
5. Record **Pass**, **Fail**, or **Not run** for each row. Keep a failed step's screenshot and downloaded files. Continue independent rows from a fresh tab.

The linked example pack was regenerated from `1dc8d06`. The small control files use the same graph shapes as that branch's regression tests. Their fold targets, destinations, local unfolding, and valid/invalid session inputs have been checked headlessly. Their rendered browser results are for you to record. Keep this pack separate from the older exports in the original checkout, which predates the exception-outcome implementation.

## Saving your results

For each section, record the browser/version, date, HTML filename or generator commit, passed step numbers, failed step numbers, and the downloaded session/PNML filenames. One record can support several tickets when the guide says so.

The agent reviewing your results should check exact arc weights, token behavior, metadata, malformed-state rollback, and downloaded PNML against the saved graph. Those checks accompany the browser results. You can hand over the files without reading XML or using developer tools.

For the reviewing agent, the internal Reset and playback handlers need automated coverage because their controls are hidden in this viewer. The user-facing steps use browser refresh whenever a fresh start is needed.

Ticket 71's final scoring research is deferred. A browser pass confirms the stated behavior and score availability, while that research remains open. Ticket 73's original invalid-fallback snapshot still fails to open, as already recorded in that ticket.

## Closeout check for Tickets 63–68

Tickets 63–68 are resolved. The closeout run passed all 77 focused tests, and the supplemental replays passed again on `14a50ea`. A1–E9 refer to the recorded browser results for the `1dc8d06` examples. Ticket 66 has its own A/B/C results in the issue. The supplemental replays below used the current viewer in the checkout at `216fdf9`, including the in-progress Session Open/Save changes. They drove production viewer handlers with headless Cytoscape and a simulated inspector. Visual and keyboard observations come from the recorded browser walkthroughs.

| Ticket | Evidence for the remaining checklist |
| --- | --- |
| [63 — Project Title](../../issues/63-info-panel-project-title.md) | A1–A9 and all five project-title tests passed. The tests cover CLI/API output, batch titles, and session identity. In a supplemental replay, opening another project's snapshot updated the title, which persisted through playback forward, playback backward, and Reset. |
| [64 — Docked Sidebar](../../issues/64-hide-recall-docked-sidebar.md) | B1–B10 passed. The supplemental replay showed that both hidden and shown states survive Reset and are captured by Save Session. All three sidebar tests pass. The corrected Save Session test uses the production state for a composite graph without a Reduction Outcome and verifies both visibility settings through the saved JSON. |
| [65 — Python built-in call results](../../issues/65-python-builtin-call-result-metadata.md) | C1–C7 and all ten built-in result tests passed, including invalid records, alias rebinding, shadowing, and per-occurrence identities. A temporary older-session copy with the call-result records removed opened with no fabricated call evidence. The same fold, rename, Undo/Redo, save, reopen, and local unfold produced identical graph and engine state, score, and view with and without those records. The detached snapshot stayed unchanged during edits, and the saved JSON carried no duplicate restoration alias, copied builtin catalog, or source/AST fields. |
| [66 — Function-scoped structural folding](../../issues/66-function-scoped-structural-folding.md) | All acceptance boxes are already checked. The focused rerun passed, including the saved function unfold that restores an orange unresolved call. The separate follow-ups about Call Refolding and exception scores stay with Tickets 71–73. |
| [67 — Nested colors](../../issues/67-cycle-nested-compound-colors.md) | D1–D7 and the depth regression passed. The supplemental replay verified the palette through legacy Open Session, playback and Reset. A copy with old depth classes inside retained restoration records normalized on local unfold. Its restored and reopened live elements, accumulated weight, and view matched the canonical copy. The input and detached restoration record were preserved. |
| [68 — Undo and Redo](../../issues/68-viewer-action-history-undo-redo.md) | All acceptance boxes are already checked. E1–E9 passed, and the viewer history suite passed again, including the internal playback and Reset actions. |

The focused run covered project titles, sidebar visibility, built-in call metadata, function-scoped folding, call boundaries, batch folds, nested depths, and Viewer Action History. Reset here refers to the viewer's existing internal action.
