# Confirm the proposal

Run `revision <id>` on the saved delta and present its client summary with the plan's decisions. For a visual feature, present the prototype in the same message as its page for the user to open and move through (`docs/features/<id>/prototype/prototype.html`), never as rendered images, and ask for everything together. Use the synchronous dialog specified in the skill with “Confirmar y continuar” and “Revisar cambios”. Wait for an explicit submitted response.

On corrections, send them to the planner, and to the prototyper when they concern the prototype, and present the new revision when both are back. After explicit approval run `revision <id> --confirm <presented-digest>`. On a mismatch, present the current version again. Implement only when `revision <id>` returns `confirmed: true`.

In delegated work, the orchestrator handles the exchange and records approval. The planner edits the contract and the plan; the prototyper, the prototype.
