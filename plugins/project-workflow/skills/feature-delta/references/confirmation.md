# Confirm the client summary

Run `revision <id>` on the saved delta and present its summary. For a visible UI change, present the sketch in the same message (rendered or inline, not just its path) and ask for both together. Ask explicitly using a permitted structured tool when available, preferring `request_user_input_async` with “Confirmar y continuar” and “Revisar cambios”. Use text if needed. Wait for a submitted response.

On corrections, have the planner edit the delta and regenerate the summary before presenting the new revision. After explicit approval run `revision <id> --confirm <presented-digest>`. On a mismatch, present the current version again. Plan only when `revision <id>` returns `confirmed: true`. Preserve documented legacy approval for an already specified feature whose agreed behavior is unchanged.

In delegated work, the orchestrator handles the exchange and records approval. The planner edits the contract and writes the plan.
