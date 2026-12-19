# Close and deliver in session

On the board return `wait: close` after approval. Leave the entire procedure, including recovery, to the board.

Run `policy <id> --review` to obtain the candidate and approval token. Its `problems` list what the final review usually rests on and is missing: independent acceptance, current evidence for the implementation and, for visual features, for the visual review, and open findings. Resolve them with the roles, or show them to the user as they are. In manual and review modes follow [Human approvals in session](orchestrator.md#human-approvals-in-session) and run `policy <id> --approve TOKEN --channel CHANNEL` with the presented token and the answer channel. In automatic mode record the automatic decision and run `policy <id> --approve TOKEN`. If the candidate, base or evidence changed, `--approve` records the token the user saw and says it is not the current one: repeat the affected validation and obtain approval of the new token.

Start the [close interval](measurement.md). Run `close <id> --check` with no extra arguments. Stop the interval with the observed readiness before continuing. The CLI reads `validation.md` and resolves the accepted delta from the validator's current evidence, including documented reuse. Keep the design digest for `revision --confirm` and the final token for `policy --approve`. Never fill an absent acceptance with the live digest from `check-delta`.

Read `checks`, `revisions`, `reused` and the full `problems` list. If acceptance is absent or stale, compare `recorded_delta` with `current_delta` and inspect `evidence <id>`. Send affected work back to the appropriate role, or explicitly justify valid reuse under the evidence rules. Repeat final review for a changed candidate. Recheck until `ok` and `ready` are true.

Only when marking defects as fixed, pass `--input FILE` to both calls with a JSON object mapping `fixed_defects` to spec paths and their exact Markdown list lines verified as fixed. Keep this file outside the repository. Omit `validation` so the accepted report is read directly. There is no `tests` key.

Deferred items (`handoff defer`, with the user's approval) are no longer open: `close` appends each one to `docs/PENDING.md` in the same transactional close, so stage that file with the closure changes. Include them, the manual scenarios and the `known_failures` that `check-evidence` reports in the final handoff.

The CLI journals the archive summary in `feature.md` together with any retired review links in the proposal and plan. The summary distinguishes automated successes from manual scenarios and links to the retained records. Leave the original reports and decision log intact.

Final approval authorizes automatic cleanup of the folders declared in `close.review_only`. Leave them in place for the close command, including a viewer generated after the last checkpoint. Do not request separate deletion permission. Closing deletes the review-only artifacts (`prototype/` and `screenshots/`) before archiving, so they never reach the principal branch; `visual-review.md` is archived with `validation.md`.

Run `close <id> --apply`. It resolves and checks the inputs again. If `closed` is null, resolve the returned problems and repeat the check. Never switch to explicit arguments to bypass a discrepancy. Verify `closed` matches the feature before committing. If selection reports `resume_close`, verify the recorded acceptance and visual approval still cover the implementation, then run `close --resume` to continue the journaled plan.

Check the resulting closure changes and send any changes to implementation code back to the validator. Stage only feature changes and create or amend the applicable local task commit. Run `close --finish` after the commit (before it, it keeps the journal and says so), then follow the project push policy. The CLI stores recovery data in Git metadata and leaves Git staging and delivery to the orchestrator.
