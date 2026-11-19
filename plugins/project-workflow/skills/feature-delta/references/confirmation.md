# Confirm the client summary

1. Compute a SHA-256 digest of the saved `feature.md` after writing its delta, acceptance criteria and client summary. Present the saved summary and retain the digest as the revision being reviewed.
2. Request explicit confirmation through a permitted structured input tool when available, preferring `request_user_input_async`. Offer “Confirmar y continuar” and “Revisar cambios” with free-text corrections. When a permitted dialog is unavailable, use text. Wait for a submitted response. A preselected option, empty response or elapsed time does not count.
3. On corrections, have the planner revise the delta and regenerate the summary first. Present the new summary with its corresponding revision and repeat the gate. If the revision changed between presentation and approval, present it again.
4. Record explicit approval in `progress.md` with the date and digest. The planner verifies that digest before technical research or writing the plan. A changed `feature.md` requires fresh confirmation. A resumed session may reuse a matching record. For previously specified features with documented approval but no digest, preserve the existing approval when the agreed behavior is unchanged.

When delegated, the orchestrator handles the user exchange and records approval. The planner owns changes to `feature.md` and produces `plan.md` after this gate.
