# Recover from unexpected situations

Classify before reacting. Record every recovery with `decide`.

| Situation | Response |
|---|---|
| A measurable environment blocker on the board | Reuse recorded decisions. Return `wait: blocked` with `details` like `environment:docker,compose,file:Dockerfile,image:app-deps:local`. Name only checks that must pass to resume. Never turn a dependency into a recurring user question. Use the permission flow for installations. |
| A tool, browser or service is unavailable | Follow [environment ownership](orchestrator.md#environment-ownership). For session startup failures inspect the cause and log tail, correct the cause and retry once. On the board report unresolved failures to the board. |
| A command or role failed on something transient (network, a lock, a timeout) | Retry once; a `timeout` outcome reruns with a longer `--timeout`; the same failure twice is not transient |
| The standard gate fails | `gate <id> --baseline`: when it passes as `baseline`, the failures predate the feature: continue and show `known_failures` in the final review. New failures are the feature's: repair |
| A manual scenario or a finding cannot be checked now (deployed environment, real device, third-party access) | `ask_user` whether to defer it; on approval `handoff defer <id> --item … --approval "<the user's answer, date>" --reason …`. Always ask, also in the automatic mode |
| `stage-plan` reports `suspect` | Identify required files in Expected File Changes with exact paths. Keep generated output outside the checkout. Verify the staged candidate before approving. |
| Untracked folders or files unrelated to the feature (caches, reports, tool output) | Leave them out of the commit: `stage-plan <id>` lists them; record `decide --kind exclude`. Ask when the plan mentions them |
| A role needs a judgment its brief left open (does this warning satisfy the scenario?) | Give the role the concrete question and the evidence to decide, instead of asking the user |
| A role returns `blocked` | Read the blocker: resolve what this table covers and relaunch it; ask the user what only they can give (a choice the delta leaves open, credentials, access) |
| A Git conflict while the board updated the branch | Follow [base updates](base-moved.md) for resolution and staging; when both sides change the same behavior in ways only the user can choose between, ask |
| Three repair rounds in one category (`repair_counts`) or a budget spent (the board's `Budget` line says which) | Ask the user: another round or more budget, replan, or leave the feature pending |
| `brief` lists `unexplained_failures` (failed attempts after the last decision) | Read each `cause` and its `steps`; record what you did about it with `decide` before relaunching anything |
| `attempts` marks tests as `unstable` | They fail in some runs of the same tree: do not let the baseline explain them; send them to an `implementer` to make them deterministic, or ask the user to defer them |
| A step this guide does not cover | Ask the user with what you saw and your recommendation |
