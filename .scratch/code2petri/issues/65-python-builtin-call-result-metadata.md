# 65: Inspect Python built-in call results and import aliases

**What to build:** Users can inspect trustworthy result types for supported Python built-in calls even when there is no indexed project-source callee definition. The viewer distinguishes each contained call from its enclosing function's returned expression, explains Unknown with a specific reason, and preserves the evidence through supported inference, folding, and offline saved sessions. Simple explicit import aliases retain the same built-in contract.

**Blocked by:** None (can start immediately).

**Status:** resolved

**Implementation:** complete (`3d54cbb`; validation follow-ups in `96b6fb5`; imported-alias rebinding fix in `1885e61`).

**Verification:** Complete. Browser steps C1–C7, the built-in metadata suite, and the comparison with a legacy snapshot without call-result records passed. [Closeout evidence](../reviews/browser-checks/README.md#closeout-check-for-tickets-6368).

- [x] Support a documented static normal-result catalog for range→range, len→int, str→str, int→int, float→float, bool→bool, list→list, tuple→tuple, dict→dict, and set→set. Range denotes Python's immutable integer sequence. Claims describe the result if a call completes normally, not guaranteed execution, argument validity, inferred element types, or evaluated values. Never execute/import the analyzed application or invoke its callables to obtain evidence.
- [x] Recognize unshadowed bare catalog names, explicit imports from builtins with optional imported-name aliases, and qualified calls through an explicit builtins module import with optional module aliases. Derive identity from supported lexical bindings and actual import targets, not alias spelling. Rebinding, parameter/local/global shadowing, conflicting imports/project definitions, wildcard imports, writes to catalog attributes through a recognized builtins module binding, unsupported writes/control flow, or dynamic uncertainty must not inherit a catalog contract. Assignment-created callable aliases and alias chains are deferred.
- [x] Capture independent Call Result Metadata for each call from original source expression/location and owning function/statement identity. Retain repeated, nested, and multiple calls on the same transition without last-call overwrite. Store result type/state, canonical built-in identity where recognized, and static-contract provenance or a specific unknown reason separately from labels and enclosing Function Return Metadata. Field names and storage factoring remain implementation choices.
- [x] In the existing sidebar, show the enclosing return-expression/function evidence and contained-call results separately. The create_board example displays an enclosing list result and a contained range call's range result with distinct expression/location/provenance. Root information continues to describe the root function; Global Scope stays Not applicable. A return statement containing a call must not be presented as though the statement itself were that callee.
- [x] Unsupported or uncertain calls display Unknown with an informative reason such as unavailable contract, unsupported built-in/alias form, or shadowed/uncertain binding. Distinguish absent metadata in an older snapshot from an analyzed unknown result. Do not borrow another function's record, a known inner call's result, the enclosing expression's type, or a written annotation as verified call evidence. Existing declared custom types remain visible independently.
- [x] Reuse recognized built-in contracts in directly returned calls and the existing supported expressions, assignments, reassignments, and copies. A direct returned range call and a returned local assigned that call can infer range. Keep known outer and unknown inner calls independent, and keep unknown outer calls unknown despite known inner calls. Preserve conservative invalidation, incomplete coverage, declaration/inference distinctions, and async/generator result roles; arbitrary project-callee propagation is outside this slice.
- [x] Known contract evidence remains independent of project-source Call Site resolution. It must not set source resolution to true, create a fake target source file or function definition, make a built-in call expandable, or change existing resolution color/behavior. Preserve constructor-only Variable Bindings and existing call resolution; the new binding analysis serves result evidence only.
- [x] Retain optional metadata and correct occurrence associations in generated HTML, public net JSON, cloned/composite nets, and version-1 Fold State Snapshots. Renaming, supported folding, and Component-Local Unfold preserve/restore evidence without fabricating a contract for arbitrary multi-function components. Save/open inspection is offline and uses stored evidence, without reevaluating expression strings, rereading source, or applying a new catalog to old labels.
- [x] Validate recognized new metadata structures, states/reasons, and associations before replacing active session state; malformed data preserves the current graph/document/viewport. Old snapshots remain compatible and explain missing evidence honestly. Keep detached capture and compact history, with shared records/references rather than repeated whole catalogs or full source/AST payloads at nested restoration levels.
- [x] Verify the complete behavior through the existing source-to-generated-viewer/session seam. Include all ten contracts, bare/imported/qualified/module-alias forms, alias rebinding and shadowing, unsupported forms/custom types, multiple/repeated/nested calls, the create_board list/range distinction, direct returns/locals, known outer/unknown inner and the reverse, incomplete coverage, and specific unknown reasons. Inspect production panel output and public metadata, then save/open/continue-fold/local-unfold using self-contained fixtures; cover active-document replacement, old/malformed snapshots, and compactness. No application execution or private-helper/string-pattern assertions substitute for observable evidence.
- [x] Keep graph identities/topology, tokens, fold eligibility/results, component history/names, Transition Weight, Component Penalty, Structuredness Metric, Project Title, sidebar visibility, and viewport behavior unchanged. Other libraries/languages, assignment aliases, and custom-type/type-alias resolution are To-do roadmap items rather than blockers or hidden scope in this ticket.

## Context

This is a new Phase 2.10 follow-up to the implemented return-metadata foundation and list-expression inference. An unavailable project-source definition and an unavailable result contract are different conditions. Python built-in contracts can provide static evidence when binding identity is established; arbitrary unresolved names cannot. The present transition-level association can represent several contained calls, so independent per-call records are required for honest display.

“Simple import alias” means an explicit imported built-in name or module bound under another name, with that target still established at the call. It does not mean guessing a programmer-defined data type from an alias. Broader custom-type and alias evidence is deferred in the grand plan.

Specification: [Phase 2.10 — Function Return Metadata](../specs/phase-2.10-function-return-metadata.md).

## Comments

### 2026-10-13 — Published

The user approved separate enclosing/per-call results, Python built-ins first with the ten recommended contracts, specific Unknown reasons, propagation through existing local inference, and the recommended simple import aliases. Other libraries/languages and broader alias/custom-type resolution remain To-do in the grand plan. Published as one complete, unblocked slice; resolved earlier tickets remain resolved.

### 2026-10-13 — Implementation

Implemented the static catalog, supported import forms, per-call records, separate inspector sections, local return inference, clone support, and snapshot validation. Focused tests and `compileall` pass. The remaining acceptance items require end-to-end generated-viewer save/open/fold/unfold and active-session preservation checks; keep this ticket ready for human verification until those flows are exercised.

The first full suite at implementation time ran 576 tests with one environment failure and four pre-existing errors: prototype test port binding, missing `pygraphviz`, missing `pytest`, a legacy JavaScript return-shape expectation, and a legacy walker tuple-unpacking expectation. The Ticket 65 focused suite passes.

### 2026-10-13 — Round 02 review fix

Scope binding analysis now tracks non-import writes separately so rebinding imported built-in callable aliases or imported `builtins` module aliases invalidates static contract evidence. Regression coverage includes local aliases and module-level imported aliases followed by assignment. Focused metadata tests pass. The final full suite ran 577 tests with 1 port-binding failure and 4 existing errors: missing `pygraphviz`, missing `pytest`, and legacy JavaScript and walker return-shape expectations.

### 2026-10-16 — Delivery documentation synchronized

The user confirmed implementation completion. The [Round 02 review](../reviews/phase-2.10-tickets-65-67-round-02.md) predates `1885e61`; its alias-rebinding finding is addressed by that commit, as recorded above. The [Phase 2.10 delivery record](../specs/phase-2.10-function-return-metadata.md), README, and [grand plan](../grand_plan.md) now describe the catalog as implemented. This is not a new post-fix review or test run. End-to-end metadata/resolution fidelity, save/open/continue-fold/local-unfold, malformed-session preservation, and invariant checks stay explicit rather than being marked passed without evidence.

### 2026-11-17 — Checklist audit

The built-in metadata suite passes, including cloned occurrence ownership, offline snapshot round trips, and malformed record rejection at parse time. A temporary source-to-viewer check verified that `len([])` retains its `int` contract while remaining unresolved, orange, and non-expandable. A neighboring constructor-bound project call still resolves and is inlined. [Built-in metadata tests](../../../tests/test_python_builtin_call_result_metadata.py).

A second source fixture produced the same cloned `len([])` record in public JSON and generated HTML. After removing the fixture source, a headless fold, rename, save, reopen, and local-unfold round trip restored the original call record and its owning transition. The production inspector formatter displayed its stored `int` result and built-in provenance. The folded component itself carried no fabricated call result. The complete inspector workflow and broader invariance matrix are still open.

### 2026-11-18 — Browser walkthrough

Follow [C — Call result information](../reviews/browser-checks/C-call-results.md) for the numbered actions and expected screen results. The [section list](../reviews/browser-checks/README.md) covers the remaining tickets using the regenerated hardening candidate.

### 2026-11-18 — User browser results

The user confirmed that all walkthrough steps C1–C7 passed on the prepared hardening candidate. The call-result panel checks, both create_board occurrences, known/unknown call examples, and offline fold/rename/save/reopen/unfold steps produced the expected results. The invalid call-result session was rejected. Browser name/version was not supplied.

### 2026-11-30 — Closeout

The focused closeout run passed all 77 tests. [Closeout evidence](../reviews/browser-checks/README.md#closeout-check-for-tickets-6368).
