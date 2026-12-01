# Visual Review

A feature is visual when its index entry has `visual: true`, agreed in `feature-propose`. A visual feature gets a prototype before implementation and a visual validation after it.

## Before implementation: prototype with the proposal

The planner (`feature-delta`) writes the delta and client summary first. The prototyper (`feature-prototyper`) then builds an interactive HTML prototype of only the screens and states the feature adds or changes, with the app's own assets, in `docs/features/<id>/prototype/` (`prototype.html` with a frame per screen and state, a `data-id` on every fixed element and its notes on what is fixed and what is indicative; no images besides its `assets/`), from the agreed scope and that delta, and the planner writes the plan last, pointing to the prototype. Run `check-visual <id> --stage design` before asking.

- Present the client summary, the plan's decisions and the prototype together: the prototype as its page for the user to open and move through (the board's Prototipo tab, or the file path to open in a browser), never as rendered images, with its notes on what is approximate. Offer “Confirmar y continuar” and “Revisar cambios”, with free-text feedback, following [confirmation.md](../../feature-delta/references/confirmation.md).
- Send feedback through the same order, planner (delta), prototyper and planner (plan), each updating only what the feedback changes; present everything again when all three are back.
- Record the pending review before asking and the approved revision afterwards in `progress.md`. The prototype fixes the structure for the implementer and the visual validator, not every pixel: the implementer owns the finish; the close deletes it, so visual decisions that must outlive it go into the plan.

## After implementation: two validators

The validator (`feature-validator`) reviews the implementation first; only after its `accept` does the visual validator (`feature-visual-validator`) review the screens, each in a fresh session, so the screens are not judged on code that still fails. The visual validator dumps the element tree of each real screen and state into `docs/features/<id>/screenshots/` as text, compares it with the prototype's `data-id`s and measures overlaps and clipping from it, captures at most eight images for the finish, checks structure, integrity, legibility, coverage and finish, and returns `accept` (no blocking finding), `polish` or `block`; suggestions never fail the review. Save its record as `docs/features/<id>/visual-review.md`; `check-visual <id> --stage implementation` checks it, the dumps and the captures.

1. Any `block` stops the feature. Otherwise a `revise` from the validator or a `polish` from the visual validator sends its repair brief to the implementer, and then the standard gate runs (`gate <id>`). After a `revise` the validators run again in the same order, only on what failed: each gets the findings of its last round and the files the repair changed. After a `polish` only the visual validator runs again, unless the implementer reports `logic` (the repair had to change behavior code), and then the validator rechecks first.
2. The round limits are those of the repair loop in `feature-flow`. After three `polish` rounds the feature goes to the final review anyway, showing the findings for the user to decide.
3. In the final review, show the validator's summary, the visual review, and the screenshots beside the prototype's page. Offer “Aprobar y cerrar” and “Pedir ajustes” with free-text feedback, and record the decision in `progress.md`. Adjustments go back to the implementer, the gate and then to the validators in order, each rechecking only the adjustments and the files they changed, not the whole feature; a change to the agreed behavior or the approved prototype goes back to the planner and the proposal gate.
4. On resume, reuse a validator verdict and a visual review only if they still match the implementation.
