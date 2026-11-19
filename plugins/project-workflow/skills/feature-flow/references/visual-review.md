# Visual Review

The orchestrator owns both user reviews. Apply them to visible changes such as layout, styling, content presentation and interaction states. Use the plan and the actual implementation diff to determine whether review applies, including on features started before these instructions.

## Before implementation

When the plan identifies a meaningful design decision that existing patterns and user instructions leave open, show a sketch, reference or prototype and ask the user to decide before starting the implementer. Explain the decisions the artifact illustrates. Record the pending review before asking and reuse an agreed decision on resume while it still applies. Record the decision in `progress.md` and have the planner incorporate it into `plan.md`. If feedback changes agreed behavior, return to the delta and client summary confirmation before continuing. For routine changes with an established design, proceed to implementation.

## After technical acceptance

1. Save the validator's `accept` in `validation.md`. Record in `progress.md` the implementation reviewed, using a revision and any relevant uncommitted changes so the review can be matched on resume. Ignore review bookkeeping when comparing implementations. Keep the feature at `implemented` while visual review is pending.
2. Show a runnable preview with the route, setup and steps to reach the affected states. Prefer an existing local preview or approved preview environment. When an interactive preview is unavailable, show screenshots of the actual implementation at relevant sizes and states and explain which interactions still need checking. If neither is available, report what prevents review and keep the feature open.
3. Offer “Aprobar y cerrar” and “Pedir ajustes”, with free-text feedback, using the same dialog availability and explicit-response rules as the client summary. Approval applies to the implementation shown. Record the evidence presented, any feedback, the user's decision and the next step in `progress.md` so a later session can continue. If no answer arrives, leave the review pending.
4. For adjustments within scope, record the feedback and set the feature to `in_progress` before returning it to the implementer. The implementer self-verifies and the validator reviews again before the revised preview is presented for approval. If feedback changes the agreed behavior, record replanning as the next step and explicitly send the open feature back to the planner to revise the delta, reconfirm the client summary and produce the updated plan before implementation.
5. On resume, reuse review evidence only if it still matches the implementation. A change affecting the validation contract or its implementation requires a fresh validator verdict. A change to the visible result requires fresh visual approval. With both approvals current, proceed to closing. While review is pending, keep the feature folder active and withhold the closing changes and final publication.
