# Separate viewer builds from graph data

Date: 2026-12-14

Status: accepted

Generated HTML embeds its viewer, so the same browser can run different folding and saving behavior across test fixtures. Ship one versioned offline viewer that loads analysis data, Fold State Snapshots, supported historical HTML, and PNML. Retain self-contained HTML exports for sharing and historical replay.

Use the JSON Fold State Snapshot for editing state and local restoration. PNML opens a new session from the exported graph, and any recorded analysis score remains attributed to its original analysis. [Phase 2.11 specification](../../.scratch/code2petri/specs/phase-2.11-standalone-offline-viewer.md).
