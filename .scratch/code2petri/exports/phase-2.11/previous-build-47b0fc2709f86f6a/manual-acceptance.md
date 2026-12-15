# Manual acceptance — pending

The coordination chat is arranging a human walkthrough of Viewer Build
`47b0fc2709f86f6a`. Follow the [walkthrough](README.md) with the named local
HTML and record the browser name, version, operating system, exact fixture,
observed result and any download or rendering issues.

- [ ] Pong and both Dots & Boxes variants, including separate routes and local restoration
- [ ] Nested snapshot save, completed download, reopen and local unfold
- [ ] Historical HTML opened as data and replayed from the original file
- [ ] CLI, viewer and external PNML, including provenance and re-export
- [ ] Save, Discard, Cancel and invalid input with unsaved edits
- [ ] Safari and other available browsers, with coverage gaps recorded

The automated evidence is recorded separately in the walkthrough guide.

## 2026-12-15 — User-reported partial walkthrough

The user reported that the coordination chat's tests 1–3 passed. They cover switching Pong and Dots fixtures, the two Dots expansion paths and exit routing, and the nested session replacement and restoration workflow. Browser and version are still unrecorded.

Test 4 remains pending. The user could not locate the imported analysis information. A replay with the named build and `cli-complete.pnml` in headless Chrome 159.0.8154.59 confirmed that the information was visible in the bottom-left graph information card at both 1120 × 740 and 720 × 480. The walkthrough now identifies that location explicitly. The user's observation is a discoverability issue and does not establish a missing render in their browser.
