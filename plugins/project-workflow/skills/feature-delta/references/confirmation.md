# Confirm the client summary

Run `revision <id>` on the saved delta and present its summary. For a visible UI change, present the sketch in the same message (rendered or inline, not just its path) and ask for both together. Use the synchronous dialog specified in the skill with “Confirmar y continuar” and “Revisar cambios”. Wait for an explicit submitted response.

On corrections, have the planner edit the delta and regenerate the summary before presenting the new revision. After explicit approval run `revision <id> --confirm <presented-digest>`. On a mismatch, present the current version again. Plan only when `revision <id>` returns `confirmed: true`. Preserve documented legacy approval for an already specified feature whose agreed behavior is unchanged.

In delegated work, the orchestrator handles the exchange and records approval. The planner edits the contract and writes the plan.

In the opt-in GitHub runner, the orchestrator follows the handoff supplied by the runner for the contract gate. It returns the summary and sketch to the PR and records confirmation only after receiving an approval for that candidate.
