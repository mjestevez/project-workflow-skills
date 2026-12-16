# Close and deliver in session

On the board return `wait: close` after approval. Leave the entire procedure, including recovery, to the board.

Run `policy <id> --review` to obtain the candidate and approval token. Its `problems` list what the final review usually rests on and is missing: independent acceptance, current evidence for the implementation and, for visual features, for the visual review, and open findings. Resolve them with the roles, or show them to the user as they are. In manual and review modes follow [Human approvals in session](orchestrator.md#human-approvals-in-session) and run `policy <id> --approve TOKEN --channel CHANNEL` with the presented token and the answer channel. In automatic mode record the automatic decision and run `policy <id> --approve TOKEN`. If the candidate, base or evidence changed, `--approve` records the token the user saw and says it is not the current one: repeat the affected validation and obtain approval of the new token.

Prepare a temporary JSON input with `validation` containing the accepted record in Markdown. Optionally include `fixed_defects` mapping spec paths to exact Markdown list lines verified as fixed. There is no `tests` key: each test names its requirement ID, and the close drops the `Tests` line of the requirements it merges.

Deferred items (`handoff defer`, with the user's approval) are no longer open: `close` appends each one to `docs/PENDING.md` in the same transactional close, so stage that file with the closure changes. Include them, the manual scenarios and the `known_failures` that `check-evidence` reports in the final handoff.

Closing deletes the review-only artifacts (`prototype/` and `screenshots/`) before archiving, so they never reach the principal branch; `visual-review.md` is archived with `validation.md`.

Run `close <id> --check --approved-revision <revision> --input <file>` and read its `problems` (status, dependencies, a revision other than the accepted one, open findings, a final approval for another candidate); then repeat with `--apply`. The close applies whatever it reports: resolve what you would not close with before applying. An `error` (a spec or the index changed during the close, an archive already there) is the close's own input and stops it. If selection reports `resume_close`, verify the recorded acceptance and visual approval still cover the implementation, then run `close --resume`.

Check the resulting closure changes and send any changes to implementation code back to the validator. Stage only feature changes and create or amend the applicable local task commit. Run `close --finish` after the commit (before it, it keeps the journal and says so), then follow the project push policy. The CLI stores recovery data in Git metadata and leaves Git staging and delivery to the orchestrator.
