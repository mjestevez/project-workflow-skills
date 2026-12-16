# Revise the approved delta

When the implementer hands over a needed delta change after the user approved the contract, check the current diff and decide:

- **Keeps the agreed behavior, or is exactly what the user asked for in their review feedback** (wording, an edge case that follows from the agreed rules, a detail the user would not decide, a change the user already decided): apply it to `feature.md` and to the plan, record it with `revision <id> --amend "<reason>"` and list it under "Decisiones del plan" in your summary. The implementer continues without asking the user.
- **Changes the agreed behavior or the approved prototype, or needs a user decision**: revise the delta, client summary and plan, set the status back with `status <id> specified --role planner` so the implementation runs again, and stop at the contract gate for a new confirmation; the prototype is updated there if the user asks.

When in doubt, stop: the user's approval covers the behavior, not your interpretation of it.
