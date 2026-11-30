# Round 06 nested-session browser candidate

This folder preserves a regenerated viewer build for the Round 06 nested composite-session regression. The build contains the snapshot recovery fix and is named for the commit that generated it.

- **Generator commit:** `efe8d41259b0359a9b0c2a767a8637f2a04fd90a` (`codex/phase-2.8.2-call-refolding`)
- **Source game commit:** not applicable; the input is a synthetic Code2Petri browser fixture.
- **Source fixture:** [`browser_cases.py`](browser_cases.py), SHA-256 `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95`
- **Related review:** [Round 06 implementation review](../../../reviews/phase-2.8.2-implementation-review-round-06.md)
- **Generation command:**

```sh
python3 -m code2petri.engine \
  .scratch/code2petri/exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/browser_cases.py \
  --target-function demo \
  --context .scratch/code2petri/exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/browser_cases.py \
  --output .scratch/code2petri/exports/browser-checks/efe8d41259b0359a9b0c2a767a8637f2a04fd90a/ui.html \
  --project-title "Guide UI"
```

## Browser files

- [`ui.html`](ui.html): generated viewer with the Round 06 fix.
- [`nested-session.json`](nested-session.json): original schema-v1 nested session with no score outcome.
- [`prior-browser-download.json`](prior-browser-download.json): exact prior failing browser download, preserved byte-for-byte.
- [`invalid-score.json`](invalid-score.json): contradictory score metadata used to verify rejected Open leaves the active session intact.

To retest, open `ui.html`, load the nested session, save and reopen the new download, then open the prior browser download. Unfold `nested = call: level0()`, save again, and reopen. Record the browser and version, file sizes, and I3–I5 results in [Section I](../../../reviews/browser-checks/I-downloads.md). Browser acceptance is pending; headless tests are not recorded as a browser pass.

## File identities

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `browser_cases.py` | 1030 | `9f0ea32aaf55a2868fb96532d96b95c667e5c2552f0f1ac53c537cd13f95cc95` |
| `ui.html` | 1394512 | `ce3f6895354c6585577d1ccc997c72e0ffcdf02b3f29f6348245d6f267196325` |
| `nested-session.json` | 275002 | `ff69d56c407895fcf21d975257543c4430444c819ddbdde183074665b6697a4f` |
| `prior-browser-download.json` | 179928 | `dd12c198ba5506f159116df3caa43c6255b5e512cefc96f07d16e00469ce88bf` |
| `invalid-score.json` | 261676 | `0833db832bf20eef08fe2f5e1033dd9640b203d7b212c38a17b0b5c5731a974c` |
