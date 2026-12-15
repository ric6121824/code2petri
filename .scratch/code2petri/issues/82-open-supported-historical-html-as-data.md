# 82: Open supported historical Code2Petri HTML as data

**What to build:** Load the graph and callee data from supported historical Code2Petri HTML through the standalone viewer's Open action and continue working with the active Viewer Build.

**Blocked by:** [80 — Open an Analysis Export in the standalone viewer](80-open-analysis-exports-in-standalone-viewer.md).

**Status:** resolved

- [x] Recognize supported Code2Petri-generated HTML and extract only its known graph payload and callee map as inert data. Include a regression that verifies embedded scripts, styles, and external resources have no effect when opening the file.
- [x] Open older walkthrough fixtures and verify document identity, graph and callee data, available reduction information, and folding or call expansion using the standalone viewer. Confirm the Viewer Build stays the same across artifact changes.
- [x] Report unrecognized HTML and missing, conflicting, or malformed payloads with actionable messages. Refusals leave the current graph, identity, viewport, and history intact.
- [x] Document the supported historical HTML compatibility set, including the walkthrough fixtures used for Phase 2.11 acceptance. Preserve the original self-contained files for replay with their embedded viewers.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: Historical HTML is read as inert JSON. The named Chrome and Edge runs opened the preserved Pong and both Dots HTML files. Tests reject missing, duplicate, malformed and non-object payloads and verify embedded code does not execute. The compatibility set is documented in docs/historical-html-import.md.
