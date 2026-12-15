# 84: Open PNML with multiple pages and supported references

**What to build:** Open one ordinary place/transition net whose PNML spans pages or uses supported references. Work with the connected graph as one editable session and export its current topology.

**Blocked by:** [83 — Open single-page PNML as a new editable session](83-open-single-page-pnml-as-new-session.md).

**Status:** resolved

- [x] Import a namespaced fixture with one net spread across multiple pages and with supported references. Resolve each supported reference to its declared place or transition and preserve cross-page directed connectivity, markings, and weighted arcs.
- [x] Reject missing, ambiguous, cyclic, or unsupported references and duplicate identities. Give a clear reason and retain the active graph, viewport, identity, and history on failure.
- [x] Inspect and fold an eligible part of the imported graph, save and reopen the session, locally unfold, and compare the re-exported topology to the expected connected net.
- [x] Extend the PNML compatibility documentation and tests with the page and reference forms covered by the importer.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: The importer resolves same-kind references across nested or sibling pages and rejects missing, cyclic, duplicate and wrong-kind identities. The named Chrome and Edge runs opened the paged fixture; the Chrome regression checked rejection cases. The profile is documented in docs/pnml-import.md.
