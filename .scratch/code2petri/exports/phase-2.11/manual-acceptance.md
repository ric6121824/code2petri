# Manual acceptance — build 75ad3f6a17e0ab77

The [previous build record](previous-build-47b0fc2709f86f6a/manual-acceptance.md)
records the user's chat walkthrough Tests 1–3 as passed on build
`47b0fc2709f86f6a`.

## User-reported results, 2026-12-15

The user reported that Tests 4–5 from the chat walkthrough passed on build
`75ad3f6a17e0ab77`. The browser name and version have not been reported.

- [x] Test 4. Find the imported final SM for [completed CLI PNML](cli-complete.pnml), then open [external paged PNML](external-paged.pnml), export it, and reopen the download.
- [x] Test 5. Reject the [invalid-restoration snapshot](../browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/invalid-restoration.json) and retain the active graph.

## Additional manual coverage

- [ ] Pong and both Dots & Boxes variants, including separate routes and local restoration
- [ ] Nested snapshot save, completed download, reopen and local unfold
- [ ] Historical HTML opened as data and replayed from the original file
- [ ] Incomplete CLI PNML and the viewer PNML fixture
- [ ] Save, Discard, Cancel and a detectable save failure on this build
- [ ] Confirm the browser and version for the recorded manual results

The automated evidence is recorded separately in the walkthrough guide.
