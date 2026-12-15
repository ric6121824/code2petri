# 80: Open an Analysis Export in the standalone viewer

**What to build:** Open Code2Petri from a local browser file and load fresh Analysis Exports produced by the existing CLI/API. Show the Viewer Build alongside the active graph's identity and use the same viewer implementation in the standalone app and self-contained HTML exports.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] Launch the self-contained app directly from a local file with its bundled viewer and layout dependencies. Show an immutable Viewer Build identifier that stays the same as the user switches graphs.
- [x] Produce a versioned, explicitly identified, data-only Analysis Export through the normal CLI/API. Check parity with self-contained HTML generated with equivalent settings, including the graph, Project Title, source and root function, callee nets, inlined hierarchy and call interfaces, and available Fold Steps and Reduction Outcome. Preserve generic net JSON output and the existing self-contained HTML export.
- [x] Use **Open** to validate the Analysis Export before replacing the active graph. Report malformed data and unsupported versions clearly. A successful open shows the new document identity and starts with empty Viewer Action History. A failed open leaves the current graph, identity, viewport, and history intact.
- [x] In the standalone viewer, switch between Pong and the two Dots & Boxes variants. Exercise browser Inline Expansion and backend-inlined call inspection, fold and unfold with separate normal and exceptional routes, and use Fold Steps where supplied. Verify that downloads use the active document's identity.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)


## Comments

2026-12-15: Implemented on `codex/phase-2-11`. The targeted viewer suite passed
255 tests, and an offline headless Chrome 159 regression opened freshly generated
Pong and both Dots & Boxes analyses, exercised call expansion, separate outcomes,
fold/unfold, Fold Step playback, download filenames, and failed-open preservation.
Human browser acceptance remains part of Ticket 86.
