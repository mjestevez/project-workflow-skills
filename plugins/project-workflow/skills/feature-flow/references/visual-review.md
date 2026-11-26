# Visual Review

A feature is visual when its index entry has `visual: true`, agreed in `feature-propose`. If an open feature lacks the field, settle it with the user through `feature-propose` before starting. A visual feature gets a prototype before implementation and a visual validation after it.

## Before implementation: prototype with the proposal

The planner (`feature-delta`) and the prototyper (`feature-prototyper`) run at the same time from the agreed scope: the planner writes the delta, client summary and plan, and the prototyper captures the current screens and builds `docs/features/<id>/prototype/` (`prototype.html` and its images). Run `check-visual <id> --stage design` before asking.

- Present the client summary, the plan's decisions and the prototype images together, rendered and not only as paths, with the prototype's notes on what is approximate. Offer “Confirmar y continuar” and “Revisar cambios”, with free-text feedback, following [confirmation.md](../../feature-delta/references/confirmation.md).
- Send feedback to the planner and, when it concerns the look, to the prototyper; present everything again when both are back.
- Record the pending review before asking and the approved revision afterwards in `progress.md`. The prototype is the visual target for the implementer and the visual validator; the close deletes it, so visual decisions that must outlive it go into the plan.

## After implementation: two validators

The validator (`feature-validator`) and the visual validator (`feature-visual-validator`) review the implementation at the same time, each in a fresh session. The visual validator captures the real screens into `docs/features/<id>/screenshots/` with the prototype's names, measures what it can, scores five criteria out of 10 and returns `accept` (at least 9 and no blocking finding), `polish` or `block`. Save its record as `docs/features/<id>/visual-review.md`; `check-visual <id> --stage implementation` checks it and the screenshots.

1. Any `block` stops the feature. Otherwise a `revise` from the validator or a `polish` from the visual validator sends both repair briefs to the implementer, and then both validators run again.
2. After three `revise` rounds the feature is blocked. After three `polish` rounds it goes to the final review anyway, showing the score and the findings for the user to decide.
3. In the final review, show the validator's summary, the visual review with its score, and the screenshots beside the prototype images. Offer “Aprobar y cerrar” and “Pedir ajustes” with free-text feedback, and record the decision in `progress.md`. Adjustments go back to the implementer and then to both validators; a change to the agreed behavior or the approved prototype goes back to the planner and the proposal gate.
4. On resume, reuse a validator verdict and a visual review only if they still match the implementation.
