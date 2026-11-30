# Preserve exception outcomes during individual place folds

Date recorded 2026-11-17.

Status accepted design, implementation pending.

Allow a Fold with Exception Outcomes to reduce eligible normal flow across an escaping exception branch while representing the exceptional destinations as alternatives at the folded component's entry. Offer the same eligible folds in full and dimmed views. The exception display control changes opacity between 70 percent and full opacity. Showing exceptions exposes the current component's exceptional alternatives, and Component-Local Unfold restores the original failure points.

The user wants to click `p5` and `p6` in the saved global demonstration while retaining `p4`, labelled `except_entry`, and its existing handler outside the folds. Both failures share that handler, so the final component can have one associated exceptional alternative. Distinct exceptional destinations require distinct routes. Retain the pre-action graph and nested call restoration records, and treat the normal component and its exceptional alternatives as one editing gesture.

This extends the interface available to an individual fold beyond the ordinary SESE Structural Fold defined in [ADR 0003](./0003-adopt-prom-local-reduction-algorithm.md), using the mutually exclusive outcomes of [ADR 0006](./0006-alternative-exception-outcomes.md). Validate the complete interface before committing a fold. Preserve justified accumulated contributions once, and continue to report final SM as unavailable while contribution derivation remains engineering validation work under [ADR 0007](./0007-preserve-exits-and-report-incomplete-analysis.md). The [confirmed design and saved example](../../.scratch/code2petri/specs/exception-branch-folding-question-tree.md) record the agreed behavior and current verification limits.

The [Phase 2.8.2 specification](../../.scratch/code2petri/specs/phase-2.8.2-call-refolding-and-exit-preservation.md) owns the published requirements and acceptance criteria for this extension.
