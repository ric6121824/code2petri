# 81: Resume saved sessions and protect unsaved edits

**What to build:** Open compatible Fold State Snapshots and continue editing in the standalone viewer. When a valid input would replace unsaved work, let the user save the current session, discard the edits, or cancel the open.

**Blocked by:** [80 — Open an Analysis Export in the standalone viewer](80-open-analysis-exports-in-standalone-viewer.md).

**Status:** resolved

- [x] Open a compatible older snapshot through the same **Open** action. Restore graph context, names, markings, weights, Fold Config, nested Component-Local Unfold records, layout, viewport, and supported viewing preferences.
- [x] Validate an incoming document before asking to replace unsaved edits. Provide **Save**, **Discard**, and **Cancel** for valid replacements through the shared Open workflow. Use the existing Fold State Snapshot download for Save and keep the active session available on detectable save failure.
- [x] Test successful Save and Discard, Cancel, a detectable save failure, and malformed input while another session is active. Cancel, failed input, and detectable save failure preserve the active graph, document identity, viewport, and chronological Undo/Redo. Successful replacement starts with empty chronological history.
- [x] Open an older nested snapshot, fold, save, reopen, then locally unfold the old and new components. Verify retained names, positions, graph and marking, weight, view, and relevant metadata. Check that the download filename identifies the document being saved.

[Phase 2.11 specification](../specs/phase-2.11-standalone-offline-viewer.md)

## Comments

2026-12-15: Compatible nested snapshots restore their graph and view. Open validates before prompting and supports Save, Discard and Cancel. Offline Chrome verified failed saves and invalid input preserve the active session and history, and verified the nested save/reopen/local-unfold round trip.
