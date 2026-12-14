# 79: Optimize Pong folding and session opening

**What to build:** Reduce the time needed to fold and unfold place `p79` in the Pong viewer and to open a large saved Pong session, while preserving the graph, restoration records, history, viewport, and session compatibility.

**Blocked by:** None.

**Status:** ready-for-human

- [x] Reproduce and measure folding and unfolding `p79` in the [reported Pong viewer](../exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/pong.html), recording browser/version, starting state, operation times, and graph size. Determine whether the current Round 08 viewer reproduces the same slowdown.
- [x] Reproduce and measure Open Session with the [reported saved file](../exports/browser-checks/performance-20261214/pong_session_save-5.json) in the reported viewer and the current candidate. Separate parsing/validation, graph restoration, layout, and rendering costs where possible.
- [ ] Establish a repeatable representative benchmark and agree on a practical improvement target based on baseline measurements; verify the optimization preserves graph data, nested restoration, action history, viewport, and snapshot compatibility.
- [ ] Record before/after timing and browser acceptance without changing the historical artifact.

## Comments

### 2026-12-14 — User report

The user reported that folding and unfolding `p79` in the `1dc8d06` Pong HTML takes too long, and that opening a later saved Pong file also takes too long. No browser/version, timing, or precise starting graph state was supplied. The downloaded session was moved into the project unchanged: 659,449 bytes, SHA-256 `60d15d1ab710981958420ee6a4e81c9fad70ffb90d7a724a6423eabe9279fe94`. This records an optimization request; no timing or root cause has been established.

### 2026-12-14 — Implemented and measured

Commit `d600a27` reuses structural candidates within each highlight refresh. The exact saved session starts with `p79` inside `c_102` and 234 live elements. Unfolding `c_102` exposes `p79` in a 238-element graph. In headless Chrome 158.0.8127.108 on macOS, the original viewer took 35.88 s to open, 35.66 s to fold, and 3.23 s to unfold in the comparison run. Candidate medians over three runs were 0.46 s, 0.69 s, and 0.37 s. The session restore no longer repeats structural discovery for every node. The open-session highlight pass made one search instead of 101. The production-action regression also checks independent nested scopes and one discovery per scope.

Recheck the interaction in the user's browser before resolving the ticket. The benchmark procedure, stage timings, and limits are in the [implementation handoff](../reviews/phase-2.8.2-human-check-handoff-2026-12-14.md#implementation-and-verification).
