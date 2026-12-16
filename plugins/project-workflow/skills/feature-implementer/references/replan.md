# When the delta is wrong

If implementation shows that the delta or the plan cannot be followed as written:

- **Plan only** (technical approach, files, phases, tasks): adjust `plan.md` and record the deviation and its reason in `progress.md`.
- **User feedback on the implementation** that departs from the approved prototype or the plan without changing a requirement (an image, a color, copy, spacing): apply it, since the user already decided, and record the deviation in `progress.md`.
- **Delta** (any change, even wording or a missing edge case): never edit `feature.md`. Stop and hand the proposed change, its reason and the options to the planner: return outcome `replan` to the orchestrator. Leave application code as it is for that change. The planner decides whether it needs the user.
