# Board updates to the principal branch

**Base moved** (event `base_moved`). The board updated the branch with the principal one and states what the update brought: the `conflicts` the merge left, the files it changed (`brought`), those the item changed too (`shared`) and the static gate on the updated branch. It judges nothing: you decide what the update can affect, under [Evidence reuse](orchestrator.md#normal-flow).
- Conflicts: an `implementer` edits only the listed files keeping both sides' intent. If the board explicitly requests staging, the orchestrator stages only those resolutions in the assigned worktree. The board commits. A `validator` checks the affected criteria.
- Shared files: a `validator` rechecks only the criteria whose code or tests are in them.
- A failing static gate: an `implementer` fixes it without changing the agreed behavior, then a `validator` checks the criteria it reaches.
- Nothing shared and the static gate passes: read `evidence <id>`. When what the base brought cannot reach the item's criteria (other features, docs), keep the acceptances with `reuse <id> --actor validator` (and `--actor visual`) and the reason. A `gate` file in `brought` (a dependency manifest, `init.sh`) reaches every criterion: a `validator` runs `verify-handoff`.

If resolving a conflict changes observable behavior, scope or a product choice, prefix the approval result’s `details` with `decision:` and summarize the change for the user. Recheck factual environment failures on the integrated tree. Do not waive a real environment discrepancy.

Repeat the visual review of a visual feature only when the brought files or the repair change a screen it captured. Then request the implementation approval again: the user already gave it, so the board closes the item itself once its checks pass, without the final review.
