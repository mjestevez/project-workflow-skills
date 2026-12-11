# Close and deliver

Run `policy <id> --review` to obtain the candidate and approval token. It requires current independent acceptance and evidence for the implementation and, for visual features, for the visual review. Obtain final human approval in manual and review modes, or record the automatic decision in automatic mode, then run `policy <id> --approve TOKEN`. If the candidate, base or evidence changed, repeat the affected validation and obtain approval of the new token.

Prepare a temporary JSON input with `validation` containing the accepted record in Markdown. Optionally include `fixed_defects` mapping spec paths to exact Markdown list lines verified as fixed. There is no `tests` key: each test names its requirement ID, and the close drops the `Tests` line of the requirements it merges.

Deferred items (`handoff defer`, only with the user's approval) do not block the review or the close: `close` appends each one to `docs/PENDING.md` in the same transactional close, so stage that file with the closure changes. Include them, the manual scenarios and the `known_failures` that `check-evidence` reports in the final handoff.

Closing deletes the review-only artifacts (`prototype/` and `screenshots/`) before archiving, so they never reach the principal branch; `visual-review.md` is archived with `validation.md`.

Run `close <id> --check --approved-revision <revision> --input <file>`, then repeat with `--apply`. On conflict, resolve it before applying. If selection reports `resume_close`, verify the recorded acceptance and visual approval still cover the implementation, then run `close --resume`.

Check the resulting closure changes and send any changes to implementation code back to the validator. Stage only feature changes and create or amend the applicable local task commit. Run `close --finish` after the commit, then follow the project push policy. The CLI stores recovery data in Git metadata and leaves Git staging and delivery to the orchestrator.
