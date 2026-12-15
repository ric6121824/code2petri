# Phase 2.11 — Standalone Offline Viewer

Status: resolved

## Problem Statement

I test folding, saving, and reopening across Pong, Dots & Boxes, and other examples. Each generated HTML file embeds the viewer that existed when it was made. Two examples can behave differently even when I open them in the same browser on the same day. To report a failure, I need to know which viewer ran and which graph it opened. Repackaging every example whenever the viewer changes makes that difficult. I also export PNML and want to open it again as a new session where I can inspect the graph, use the folds it supports, and save my work.

## Solution

Open one versioned Code2Petri viewer in a browser and use it offline to load graphs and sessions. The existing CLI produces an Analysis Export for fresh work. The viewer can also read supported historical Code2Petri HTML as data, resume existing Fold State Snapshots, and open a single place/transition net from Code2Petri or third-party PNML as a new session. Keep self-contained HTML export available for sharing and replaying historical results.

The app shows its Viewer Build alongside the active file's identity. Human testing records that build, the exact fixture, and the browser version. Opening a PNML starts from its exported graph, with eligible viewer folding, session saving, and PNML export available. Analysis results carried by the PNML remain identified as imported information.

## User Stories

1. As a tester, I want one offline viewer to open Pong and both Dots & Boxes examples, so that each test uses the same viewer code.
2. As a tester, I want the Viewer Build visible with every graph, so that I can report exactly which build I used.
3. As a maintainer, I want the graph fixture and viewer build identified separately, so that I can reproduce a failure without regenerating the graph.
4. As a viewer user, I want to open the app directly in my browser, so that I can work offline.
5. As a CLI user, I want to export fresh analysis data for the standalone viewer, so that I can move from source analysis to interactive folding.
6. As an analyst, I want a fresh export to include browser-expandable callees, so that I can inspect individual calls offline.
7. As an analyst, I want a backend-inlined analysis to retain its function hierarchy and caller routes, so that I can fold and unfold it in the same viewer.
8. As an analyst, I want an analysis with Fold Steps and Reduction Outcome data to retain those details, so that I can distinguish playback from my own edits.
9. As a viewer user, I want Project Title, file, and root function to follow the input I opened, so that I know which graph I am editing.
10. As a viewer user, I want to reuse supported older generated HTML, so that I can inspect its graph with the current viewer.
11. As a tester, I want to replay historical self-contained HTML with its original viewer, so that existing acceptance evidence remains reproducible.
12. As a viewer user, I want to open an older Fold State Snapshot, so that I can continue my saved work.
13. As a viewer user, I want Component-Local Unfold to restore the saved interior of a nested fold, so that I can inspect the original graph and my manual folds.
14. As a viewer user, I want saved names, positions, viewport, Fold Config, and viewing preferences restored, so that I can pick up where I left off.
15. As a viewer user, I want each opened session to start with its own Undo/Redo history, so that an edit belongs to the graph currently open.
16. As a PNML user, I want to open PNML exported by the CLI and the viewer, so that I can continue working with either source.
17. As a PNML user, I want to open an ordinary one-net place/transition PNML from another tool, so that I can inspect its graph in Code2Petri.
18. As a PNML user, I want places, transitions, IDs, arcs, labels, markings, and arc weights preserved, so that the imported graph has the same firing behavior.
19. As a PNML user, I want a graph with no saved coordinates to open with a usable layout, so that I can inspect it immediately.
20. As a PNML user, I want an imported result to show any recorded analysis with its provenance, so that I can tell which score came from the file.
21. As an analyst, I want a numeric final SM to require verified completion for the active analysis, so that imported numbers remain interpretable.
22. As a PNML user, I want to apply eligible folds to a new session, so that I can simplify a graph after importing it.
23. As a PNML user, I want newly created folds to survive Save Session and Open Session, so that I can continue editing and unfold them later.
24. As a PNML user, I want to export the current graph again, so that I can use its topology and markings in other tools.
25. As a viewer user, I want a clear reason when a file is malformed or unsupported, so that I can choose a supported input.
26. As a viewer user, I want a failed open to preserve my current session, so that I can try another file without losing work.
27. As a viewer user, I want Save, Discard, and Cancel when opening a valid file would replace unsaved edits, so that I control what happens to my work.
28. As a viewer user, I want meaningful filenames for saved sessions and exports, so that Pong and Dots & Boxes files are easy to tell apart.
29. As a maintainer, I want both the standalone app and self-contained HTML export to share viewer behavior, so that a fix can be maintained in one place.
30. As a maintainer, I want a documented PNML profile and historical HTML compatibility checks, so that supported imports can be verified as the viewer evolves.

## Implementation Decisions

- Deliver a self-contained browser app that runs from a local file with its bundled viewer, layout, and graph dependencies. Publish a visible, immutable Viewer Build identifier for each test or release artifact. Build identity identifies the shipped application independently of the source analysis, fixture, and snapshot schema. Preserve the existing self-contained HTML output for sharing and historical replays. Both delivery modes use the same viewer implementation.
- Use the existing CLI/API analysis workflow to produce a versioned, data-only Analysis Export. Share the graph and metadata preparation with generated HTML so equivalent generation settings produce equivalent inputs. Carry the graph, document identity, callee nets for browser Inline Expansion, backend-inlined hierarchy and call interfaces, and Fold Steps and Reduction Outcome data where present. Keep the existing generic net JSON output contract. Give the Analysis Export an explicit format identifier so Open can distinguish it from a Fold State Snapshot.
- Provide one Open action for the Analysis Export, compatible Fold State Snapshot JSON, supported Code2Petri-generated HTML, and PNML. Recognize compatible content and describe unsupported input with an actionable error. For historical HTML, extract and validate the known Code2Petri graph payload and callee map as inert data. Treat executable content, styles, and external resources in that document as outside the graph input. Maintain a documented compatibility set, including the historic walkthrough files used for acceptance.
- Use one active session. Validate the incoming file before replacing the current graph. When a supported input would replace unsaved work, offer **Save**, **Discard**, and **Cancel**. The Save path uses the existing JSON Fold State Snapshot workflow and keeps the current session available when saving fails. Cancel and invalid input preserve graph, identity, viewport, and history. Use the opened document's identity for default session and PNML filenames.
- A successful open begins with empty chronological Viewer Action History. Existing Fold State Snapshots retain the original graph context, names, markings, Fold Config, component-local restoration, layout, viewport, and viewing preferences supported by the format. Fresh analysis, historical HTML, and PNML open from their supplied data. Actions performed after opening use the existing history and session machinery.
- Support one ordinary place/transition net in a PNML document, including the project's CLI and viewer exports. Preserve the declared places, transitions, IDs, labels, directed arc endpoints, integer markings, and arc weights. Use standard defaults of zero for omitted initial markings and one for omitted arc weights. Preserve connectivity across pages of the supported net. Resolve supported PNML references explicitly and reject ambiguous or missing references, duplicate identities, invalid values, unsupported net types or arc semantics, and files containing multiple nets. Give a clear reason when an input would require semantics beyond the supported profile. Use supported position data when available and lay out the graph when it is absent.
- PNML begins a new editable session at the graph represented in the file. Offer Live Fold Reduction where existing candidate checks allow it. Pre-existing Component-Local Unfold requires restoration records from a Fold State Snapshot. New folds retain restoration records and can be reopened in JSON as usual. Preserve the graph's explicit normal and exceptional routes. Treat additional source metadata, callee definitions, function hierarchy, and restoration information as available only when supported input data establishes it.
- Read recognized Code2Petri analysis metadata from the CLI and viewer PNML encodings and present it as **imported analysis information**. A CLI export can describe the final analysis score while carrying a penultimate graph. Keep imported outcomes, reasons, and scores distinguishable from the active session's calculated weight and verified final SM, including after saving and reopening JSON. Treat PNML arc weights as firing quantities and Transition Weight as complexity evidence. Validate recognized values before using them and retain the existing completion requirements for a current final SM.
- Keep historical fixtures and browser results tied to their original builds. Use a single named standalone build and data fixtures for the new Phase 2.11 browser checks. The browser checking guide should show which app to open and which data files to load.

## Testing Decisions

- Use two public seams. Generate fresh inputs through the normal CLI/API. Then exercise actual Open, folding, Save Session, reopen, Component-Local Unfold, and PNML export in the standalone viewer. Assert what is displayed, the resulting graph and file contents, and behavior after actions. Reuse the generated-viewer action, CLI-to-HTML parity, snapshot validation, history, and PNML export tests as precedents.
- Open Pong and both Dots & Boxes fixtures with one named offline viewer build. Check the build identifier across fixture changes, document identity, both call expansion paths, separate normal and exceptional continuations, folding, and supported local restoration. Compare equivalent generated HTML and Analysis Export inputs for graph, callee data, and relevant reduction metadata. Load historical HTML fixtures whose data came from an older viewer and verify the current actions are used and embedded code is inert.
- Open an older JSON snapshot with a nested restoration, fold and save, reopen, and locally unfold. Assert graph, names, positions, marking, weight, view, and relevant metadata. Check that chronological Undo/Redo starts empty on successful open and remains available when an open fails. Exercise Save, Discard, and Cancel with unsaved edits, including a detectable save failure.
- Import a CLI PNML, a viewer PNML, and an external-style one-net place/transition fixture with non-unit arc weights and an initial marking. Assert node identities, labels, routes, markings, and arc weights. Include a namespaced input, a net spread across supported pages, a file with missing layout data, and a negative fixture for each unsupported structural category. After import, apply an eligible fold, save JSON, reopen, unfold, and compare the re-exported PNML topology with the expected graph.
- Use completed and incomplete Code2Petri PNML exports to check imported analysis information, including a CLI export whose final analysis score describes a later state than the graph. Use a plain PNML as the control for missing score evidence. Verify current score reporting and imported provenance remain distinct through edit, save, and reopen. Check that malformed or unsupported inputs leave the active session and view intact.
- Record a rendered offline acceptance run with the actual Viewer Build, fixture identity, browser and version, and observed outcomes. Exercise supported browsers where available and record any coverage gaps. Preserve the established historical browser results as evidence for those artifacts.

## Out of Scope

- Desktop installers, hosted services, automatic updates, and analyzing source code inside the browser app.
- A multi-document editor or multiple simultaneously active sessions within one viewer.
- Opening arbitrary web pages, raw generic JSON net import, and adding a PNML import entry point to the source-analysis CLI.
- PNML documents containing multiple nets, colored or timed net semantics, or other unsupported arc types. Import coverage is limited to the supported ordinary place/transition profile.
- Reconstructing pre-export fold history or source-analysis evidence from PNML that lacks it.
- New reduction rules, scoring formulas, or the Pong performance optimization. Keep that optimization under Ticket 79.

## Further Notes

The user approved the offline launcher, the input and replacement workflows, and the acceptance seams on 2026-12-14. This phase takes up standalone viewing and PNML import that earlier viewer and snapshot phases deferred. [Phase 2.9 scope](phase-2.9-session-snapshot-optimization.md#out-of-scope), [Ticket 49](../issues/49-smart-open-session-pnml.md), [Ticket 79](../issues/79-pong-fold-and-session-performance.md), [ADR 0009](../../../docs/adr/0009-separate-viewer-builds-from-graph-data.md).


## Implementation record

Tickets 80–86 are implemented on `codex/phase-2-11`. The [named walkthrough and automated browser evidence](../exports/phase-2.11/README.md) identify the Viewer Build and coverage. [Manual acceptance](../exports/phase-2.11/manual-acceptance.md) is tracked separately.
