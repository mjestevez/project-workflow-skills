# Close and deliver

Require a current validator `accept` with its `check-delta` revision. Use `gate <id> --status` to confirm that the gate evidence still applies to the tree being closed. If the code changed, return it to the validator. For a visual feature, require its visual review and the user's approval of that implementation as described in `references/visual-review.md`.

Prepare a temporary JSON input with `validation` containing the accepted record in Markdown. Optionally include `tests` mapping changed requirement IDs to one-line evidence, and `fixed_defects` mapping spec paths to exact Markdown list lines verified as fixed.

Closing deletes the review-only artifacts (`prototype/` and `screenshots/`) before archiving, so they never reach the principal branch; `visual-review.md` is archived with `validation.md`.

Run `close <id> --check --approved-revision <revision> --input <file>`, then repeat with `--apply`. On conflict, resolve it before applying. If selection reports `resume_close`, verify the recorded acceptance and visual approval still cover the implementation, then run `close --resume`.

Check the resulting closure changes and send any changes to implementation code back to the validator. Stage only feature changes and create or amend the applicable local task commit. Run `close --finish` after the commit, then follow the project push policy. The CLI stores recovery data in Git metadata and leaves Git staging and delivery to the orchestrator.
