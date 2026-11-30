# Round 06 serializer follow-up browser candidate

This regenerated viewer checks the outcome-free composite save failure reported against the previous Round 06 candidate.

- **Generator commit:** `07d5eb486870b2a511d6ecb1203a1f9465a3d896` (`codex/phase-2.8.2-call-refolding`)
- **Source game commit:** not applicable; this uses a synthetic Code2Petri browser fixture.
- **Source fixture:** [`browser_cases.py`](browser_cases.py), SHA-256 `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95`
- **Related review:** [Round 06 implementation review](../../../reviews/phase-2.8.2-implementation-review-round-06.md)
- **Generation command:**

```sh
python3 -m code2petri.engine \
  .scratch/code2petri/exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/browser_cases.py \
  --target-function demo \
  --context .scratch/code2petri/exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/browser_cases.py \
  --output .scratch/code2petri/exports/browser-checks/07d5eb486870b2a511d6ecb1203a1f9465a3d896/ui.html \
  --project-title "Guide UI"
```

## Retest

Open `ui.html`, load `nested-session.json`, save without editing, and reopen that new download. Then open `prior-browser-download.json`, unfold `nested = call: level0()`, save again, and reopen it. Record the browser/version and I1–I5 results in [Section I](../../../reviews/browser-checks/I-downloads.md). Rendered browser acceptance is pending; headless tests are not a browser pass.

`prior-browser-download.json` is the exact failing download attached for this report. Its SHA-256 matches the earlier preserved 179,928-byte failure.

## File identities

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `browser_cases.py` | 1030 | `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95` |
| `ui.html` | 1394534 | `990188b43acee836ba1e472969bd61e6ca951042bc57896af9d4344029e924e9` |
| `nested-session.json` | 275002 | `ff69d56c407895fcf21d975257543c4430444c819ddbdde183074665b6697a4f` |
| `prior-browser-download.json` | 179928 | `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf` |
| `invalid-score.json` | 261676 | `0833db832bf20eef08fe2f5e1033dd9640b203d7b212c38a17b0b5c5731a974c` |
