# Confirm the proposal

Run `revision <id>` on the saved delta and present its client summary with the plan's decisions. For a visual feature, present the prototype images in the same message (rendered, not just their paths) and ask for everything together. Use the synchronous dialog specified in the skill with “Confirmar y continuar” and “Revisar cambios”. Wait for an explicit submitted response.

On corrections, send them to the planner, and to the prototyper when they concern the prototype, and present the new revision when both are back. After explicit approval run `revision <id> --confirm <presented-digest>`. On a mismatch, present the current version again. Implement only when `revision <id>` returns `confirmed: true`. Preserve documented legacy approval for an already specified feature whose agreed behavior is unchanged.

In delegated work, the orchestrator handles the exchange and records approval. The planner edits the contract and the plan; the prototyper, the prototype.

In the opt-in GitHub runner, the orchestrator follows the handoff supplied by the runner for the contract gate. It returns the summary, plan decisions and prototype to the PR and records confirmation only after receiving an approval for that candidate.
