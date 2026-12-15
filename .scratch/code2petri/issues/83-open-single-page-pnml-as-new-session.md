# 83: Open single-page PNML as a new editable session

**What to build:** Open an ordinary single-page place/transition PNML net as a fresh session in the standalone viewer. Inspect it, apply eligible Live Fold Reduction, save and reopen the new folds, and export the edited graph as PNML.

**Blocked by:** [81 — Resume saved sessions and protect unsaved edits](81-resume-saved-sessions-and-protect-unsaved-edits.md).

**Status:** resolved

- [x] Open PNML from the CLI, the viewer, and an external-style namespaced fixture through **Open**. Preserve IDs, labels, directed arc endpoints, integer markings, and arc weights, including a non-unit arc and a nonzero initial marking. Use zero for omitted markings and one for omitted arc weights.
- [x] Use supported positions when present and lay out a graph with no saved coordinates. Show the imported document identity and preserve its explicit normal and exceptional routes. Start with empty Viewer Action History and offer Component-Local Unfold for new folds with saved restoration records.
- [x] Reject malformed input, multiple nets, unsupported net or arc semantics, duplicate identities, invalid values, and missing endpoints with an actionable explanation. Keep the active session intact on refusal. Document the supported single-page PNML profile and include negative fixtures for the unsupported structural categories.
- [x] Apply an eligible fold, save a Fold State Snapshot, reopen it, and locally unfold the new component. Compare the re-exported PNML topology, markings, arc weights, and routes against the expected current graph. Check filenames and use plain PNML as the control for final SM availability.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: The PNML importer opens the ordinary place/transition profile with IDs, labels, markings, weights and supported positions. Chrome checked CLI, viewer and external inputs, invalid structural fixtures, and fold/save/reopen/local-unfold/re-export. See docs/pnml-import.md.
