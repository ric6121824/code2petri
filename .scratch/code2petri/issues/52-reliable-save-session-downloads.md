# 52: Reliable large Save Session downloads across browsers

**What to build:** Let users download complete Fold State Snapshots from the generated offline viewer in Safari, Chrome, and Firefox, including the compact nested snapshots from Ticket 51. Save Session must keep each download available long enough for the browser to consume it, clean up afterward, and leave the active session usable.

**Blocked by:** 51 — Compact, lossless Fold State Snapshot saves (provides the nested snapshot used for end-to-end browser acceptance).

**Status:** ready-for-human

**Implementation:** complete; Ticket 51's prerequisite is satisfied.

**Verification:** browser download acceptance remains pending; unchecked criteria below are not recorded as passed.

- [ ] Replace Save Session's unconditional 100 ms Blob URL revocation with a bounded lifecycle supported by evidence from the target browsers. The URL remains usable while its download is being initiated/consumed, then is eventually released; temporary DOM resources are also cleaned up.
- [x] Two or more rapid Save Session actions each produce an independent, correctly named, complete JSON file. Starting or cleaning up one download does not interrupt another or leave unbounded object URLs behind.
- [x] Detectable initiation, serialization, and download-helper errors leave the active graph, fold state, selection, names, metrics, layout, and viewport intact and show a useful failure message. Do not claim to detect an operating-system/browser cancellation that the page cannot observe.
- [x] Automated regression coverage exercises the actual Save Session download helper, including object-URL creation, click, delayed cleanup, repeated saves, and failure paths. An injected replacement download callback alone is insufficient. Saved bytes parse and reopen through Open Session with folding/unfolding intact.
- [ ] With freshly generated HTML, verify a small snapshot, a representative large net, and a deeply nested compact snapshot in Safari 18.6, Chrome, and Firefox where those browsers are available. Inspect each completed file, reopen it, continue Component-Local Unfold, repeat the save, and record browser versions, file sizes, responsiveness, and any recurrence of the reported wait prompt or silent failure. Report unavailable browser coverage as a validation gap rather than a passed check.
- [x] Keep the Safari/Firefox root cause provisional until reproduced or otherwise established. The older WebKit Blob-URL reports support testing cleanup timing but do not prove this specific failure. PNML export and its download helper are outside this ticket.

Specification: [Phase 2.9 — Compact and Reliable Fold State Snapshots](../specs/phase-2.9-session-snapshot-optimization.md).

## Comments

- 2026-10-10: The production helper now keeps each Blob URL alive independently for a bounded 30-second grace period, removes its temporary anchor, and immediately cleans up detectable initiation failures. Automated helper tests verify repeated-download isolation, complete mocked bytes, and cleanup. The grace period is not treated as evidence that the browser finished writing the file.
- Browser acceptance remains unverified. Safari, Chrome, and Firefox are installed, but browser automation could not be initialized in this environment (the computer-use runtime failed before exposing browser controls). No claim is made about completed files, browser versions, or whether the reported failures recur; the browser-validation checkbox remains open as an explicit gap.
- Focused snapshot/download tests pass (11 tests); the full viewer module passes (134 tests). The observed Safari/Firefox failure cause remains provisional.

### 2026-10-16 — Delivery documentation synchronized

The user confirmed implementation completion. The bounded independent download lifecycle is delivered; this documentation update did not exercise Safari, Chrome, or Firefox, establish completed-file evidence, or rerun tests. Keep the recorded browser gaps and provisional root cause explicit. The [Phase 2.9 delivery record](../specs/phase-2.9-session-snapshot-optimization.md) and [grand plan](../grand_plan.md) now distinguish implemented behavior from pending acceptance.

### 2026-11-18 — Browser walkthrough

Follow [I — Save Session downloads](../reviews/browser-checks/I-downloads.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-29 — Partial Section I browser results

The user reported I1 passed. The browser's download-permission prompt blocked the rapid pair in I2. The example build `1dc8d06` downloaded a complete 179,928-byte snapshot in the I3 nested case, but its Open Session parser rejected the score metadata. Removing the stray null final-score field from a copy allows parsing, which isolates the I3 failure to the session round trip. Ticket 73 tracks the defect. The user later confirmed that all applicable checks passed for the small `completed.html` control and the large Pong case. I4 and I5 could not be tested on `ui.html`. The nested case and the full browser matrix keep browser acceptance open. [Section I results](../reviews/browser-checks/I-downloads.md#browser-results-2026-11-29).

### 2026-11-30 — Section I browser acceptance handoff

[Round 06](../reviews/phase-2.8.2-implementation-review-round-06.md) reproduces the nested Open → Save → Open failure on both viewer revisions and records the repair and browser retest.

### 2026-11-30 — Nested-session repair candidate generated

The viewer-side serialization and compatibility fix is available in [the fresh Round 06 browser candidate](../exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/). Its headless Open → Save → Open and `level0()` unfold lifecycle passes, but the required rendered-browser checks were not run. Keep Safari, Chrome, and Firefox acceptance open; record completed downloads, versions, and I3–I5 results in [Section I](../reviews/browser-checks/I-downloads.md#round-06-candidate-2026-11-30).

### 2026-11-30 — Follow-up build after browser report

The user retested the previous candidate and attached the exact 179,928-byte failing download. Commit `07d5eb4` fixes an undefined-outcome path that the earlier tests missed. A regenerated build is available in [the follow-up browser candidate folder](../exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/). Headless coverage passes, but rendered-browser acceptance still needs the user's I1–I5 retest; record the browser/version and results in [Section I](../reviews/browser-checks/I-downloads.md#follow-up-candidate-2026-11-30).
