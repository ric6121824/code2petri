# Fold normal paths across exception branches

Date recorded 2026-11-17.

This confirmed design extends the [research on exception paths](../research/ticket-71-exception-path-projection.md) to individual place folds in the executable graph. The user confirmed the concrete goal of clicking `p5` and `p6` in the [saved demonstration](../examples/exception_fold_demo_global_20261117_session_save.json) while retaining `p4`, labelled `except_entry`, and approved offering the same eligible folds in full and dimmed views. The discussion is published in the [canonical Phase 2.8.2 specification](./phase-2.8.2-call-refolding-and-exit-preservation.md). This record retains the decision tree and exact saved-graph evidence. Production implementation remains pending. [Recorded decision](../../../docs/adr/0008-preserve-exception-outcomes-during-place-folding.md).

## Decision tree

```text
Fold normal paths across escaping exception branches [confirmed goal]
|
+-- Support Global Scope and function interiors [confirmed]
|   +-- Pong exception routes leave the loop through an outside handler.
|   +-- Dots & Boxes may have a distinct exception_end boundary.
|
+-- Keep routes that can recover into normal flow [confirmed]
|   +-- Preserve the successful fallback in direction coercion.
|
+-- Preserve exceptional outcomes when committing a fold [confirmed direction]
|   +-- Give a folded component an associated exceptional alternative.
|   +-- Each distinct exceptional destination needs its own retained route.
|   +-- Original failure origins belong in local restoration data.
|
+-- Demonstration acceptance [confirmed user request]
|   +-- Click p5 and p6 while leaving except_entry outside the folds.
|   +-- Preserve the existing nested call restoration records.
|
+-- Show and Unfold behavior [confirmed]
|   +-- Dim exception paths at 70 percent opacity.
|   +-- Show restores full opacity on the current exception summaries.
|   +-- Component-Local Unfold restores each fold's immediate pre-action graph.
|
+-- Availability of the new fold [confirmed]
    +-- Permit eligible folds in both full and dimmed views.
    +-- The button controls opacity independently of fold eligibility.
```

The user confirmed the last product decision on 2026-11-17. The discussion above has no remaining product questions. Implementation and the engineering validation described below remain pending.

The user also approved the four-ticket implementation breakdown on 2026-11-17. Tickets 75–78 are published with their blocking edges in the [canonical phase specification](./phase-2.8.2-call-refolding-and-exit-preservation.md#work-ownership-and-dependencies).

## The supplied saved graph

The saved file has SHA-256 `492f3663a2e1a5710a4866ac017159ae5172e3990deaa93d00dfebbed6e82ef4`. Its current executable loop is the following.

```text
p3 -> t4 (while True) -> p5 -> t5 (advance_frame) -> p6 -> t6 (draw_frame) -> p3
p5 -> t5__exception -> p4 (except_entry)
p6 -> t6__exception -> p4 (except_entry)
p4 -> c_05 (except RuntimeError; pass) -> p_end
```

`t5` and `t6` are already Call Refoldings with retained `function_restoration` records. Their associated exception alternatives have weight zero. An outer fold needs to retain those nested records and associate its replacement exception alternative with the new component.

## Requested click sequence

`C1` and `C2` below are explanatory names. Allocation uses the viewer's current component counter.

After clicking `p5`, the proposed result is the following.

```text
p3 -> C1 (while True; advance_frame) -> p6
p3 -> C1_exception -> p4
p6 -> t6 (draw_frame) -> p3
p6 -> t6__exception -> p4
```

After clicking `p6`, the proposed result is the following.

```text
p3 -> C2 (while True; advance_frame; draw_frame) -> p3
p3 -> C2_exception -> p4
p4 -> c_05 -> p_end
```

The two alternatives compete for the token at `p3`. The exceptional transition records that the represented operations can complete by reaching `p4`. The handler stays outside the consumed region. Original origins remain available through the retained subnet.

Unfolding `C2` restores the state after the first fold, including `C1`, `p6`, `t6`, and both then-current exceptional alternatives. Unfolding `C1` restores `p5`, `t4`, `t5`, and its original exceptional alternative. Existing local restoration can then open the calls themselves.

## Verification and remaining engineering work

The production browser reduction engine was exercised headlessly with the supplied saved elements. Both places currently reject contraction because they have one input and two output arcs. Setting exception opacity to 70 percent gives the same result. Removing the two exceptional alternatives from a disposable copy lets the existing engine contract `p5` and `p6` in either order. Both orders yield the same normal self-loop at `p3`, with `p4` and its existing handler outside the consumed graph. These checks establish the example's topology. The proposed preservation of exceptional alternatives still needs implementation and verification through production actions. [Current place eligibility and contraction](../../../code2petri/viewer/engine/reduction_engine.js#L1005).

The implementation needs to validate the normal candidate and its complete exceptional interface, retain the pre-action subnet, and commit the normal component and exceptional alternatives as one Viewer Action History gesture. It also needs to preserve correct routing and ownership through subsequent folds, nested Unfold, Undo/Redo, save/open, and export. Merely contracting the disposable copy and copying its normal transition back would leave incomplete restoration or stale exception ownership.

The existing direction to keep final SM unavailable continues to apply. Deriving a contribution for the new operation remains engineering validation work. Preserve justified accumulated contributions and avoid charging an additional operation solely for representing the alternative. The topology checks above establish no new final SM formula. [Ticket 71 scoring direction](../issues/71-call-refolding.md#2026-11-16--scoring-for-exceptional-outcomes-deferred), [exit-preservation contract](../../../docs/adr/0007-preserve-exits-and-report-incomplete-analysis.md).
