# Round 08 working-tree viewer

Generated 2026-12-01 from the uncommitted `codex/phase-2.8.2-call-refolding` working tree based on `d903de0`, including the integrated exception hardening and subsequent Round 08 edits. This is a working candidate, not a released revision or a replacement for earlier evidence.

- Source: `../1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/browser_cases.py`, target `demo`, with the same file provided as context.
- `ui.html` SHA-256: `31774814415eb8b287b701f457bf9361047da0bd49a65470ea44f9c4a599857d`.
- `code2petri/viewer/template.html` SHA-256 at generation: `b6f0b654f496c2c7e1519395ecbfaca9b8130d7d852d4878a9fdd6ab7b715a4d`.
- Browser checks: not run. The available browser rejected the local-file URL and the session denied binding a local HTTP server. No browser version or visual pass is claimed.
- Dots & Boxes `GameState.apply_move` uses the earlier `rules.py` source (SHA-256 `5071aaf108850e9b9e76a547788536f9c7b0a74dcf94f18a4cc3ff9c7e9d4db6`).
- `dots-browser.html` SHA-256: `baa6a90389ca482a3b10b2e277d83e739f1382cd33c009a75b4362d5f18566f0`. It starts unexpanded and includes precomputed callees through depth 20.
- `dots-inlined.html` SHA-256: `b93de2ab3d8d270d5f18aa96b19448dd609da9afb0f8ceae203fee8a2c9ce04a`. It uses backend inline expansion until fixpoint.
- The full revision-named browser pack and visual verification remain outstanding.

## Working-candidate interaction steps

1. In `dots-browser.html`, expand `_edge_for_move()` from the graph; `dots-inlined.html` contains the backend-expanded occurrence. Click the function background to inspect it.
2. Move an unrelated caller node, manually fold an eligible place inside the function by selecting it and pressing **Fold**, and record positions and parent relationships.
3. Press **Fold Entire Function**, move a different unrelated caller node, then click the refolded call. Compare the restored local positions, parent relationships, compound bounds, and viewport with step 2; verify the later unrelated move remains.
4. Exercise Save Session and PNML export in corresponding states. Record the browser name/version, working-tree identity, filenames, and any differences before reporting a pass.

These are instructions for further verification, not recorded results.
