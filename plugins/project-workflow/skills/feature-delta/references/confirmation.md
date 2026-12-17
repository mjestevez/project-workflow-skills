# Confirm the proposal

Run `revision <id>` on the saved delta and present its client summary with the plan's decisions. For a visual feature, name the approval mode, link the original project references where present, state which details are indicative and present the prototype in the same message as its page for the user to open and move through (`docs/features/<id>/prototype/prototype.html`), never as rendered images, and ask for everything together. Follow User decisions and offer “Confirmar y continuar” and “Revisar cambios”. Keep the question pending through follow-ups. Clarify ambiguous answers and wait for explicit approval of this feature and design.

On corrections, send them to the planner, and to the prototyper when they concern the prototype, and present the new revision when both are back. After explicit approval in session, recheck the presented digest, plan and prototype. If unchanged, run `revision <id> --confirm <presented-digest> --channel CHANNEL` with `dialog` or `conversation` according to where the user answered. On a mismatch, present the current version again. Implement only when `revision <id>` returns `confirmed: true`.

In delegated work, the orchestrator handles the exchange and records approval. The planner edits the contract and the plan; the prototyper, the prototype.
