# Round 07 live accumulated-weight browser candidate

This candidate checks that an incomplete analysis saves the weight of the live graph after a component-local unfold.

- **Generator commit:** `0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799` (`codex/phase-2.8.2-call-refolding`)
- **Source game commit:** not applicable; this uses a synthetic Code2Petri browser fixture.
- **HTML source fixture:** [`browser_cases.py`](browser_cases.py), SHA-256 `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95`
- **Session fixture:** [`incomplete-local-unfold.json`](incomplete-local-unfold.json), copied from [`tests/fixtures/viewer_live_weight_incomplete.json`](../../../../../tests/fixtures/viewer_live_weight_incomplete.json), SHA-256 `a43204c025aea08944b38a985cb3dc2cd2b11d319fba6aff8688435fa2d5ef9c`
- **Related review:** [Round 07 implementation review](../../../reviews/phase-2.8.2-implementation-review-round-07.md)
- **Generation command:**

```sh
python3 -m code2petri.engine \
  .scratch/code2petri/exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/browser_cases.py \
  --target-function demo \
  --context .scratch/code2petri/exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/browser_cases.py \
  --output .scratch/code2petri/exports/browser-checks/0cc4ec8deaa98def4e9cc064a74c6b0ba2ad9799/ui.html \
  --project-title "Live Weight UI"
```

## Browser check

Open `ui.html`, load `incomplete-local-unfold.json`, and confirm the accumulated weight is **1.0**. Right-click the `nested()` component (`t_component`) to unfold it; the live weight should become **7.0**. Save the session, reopen the download, and confirm the graph and displayed weight remain at **7.0**. Record browser/version and results in [Section I](../../../reviews/browser-checks/I-downloads.md). Rendered browser acceptance is pending; headless tests do not count as a browser pass.

## File identities

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `browser_cases.py` | 1030 | `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95` |
| `ui.html` | 1394783 | `f828958a10ca9d5472eaef9466f2b1b31d0e364768a42db8f279d54115e899cc` |
| `incomplete-local-unfold.json` | 3151 | `a43204c025aea08944b38a985cb3dc2cd2b11d319fba6aff8688435fa2d5ef9c` |
