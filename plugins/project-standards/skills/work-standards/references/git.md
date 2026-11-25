# Git standards

## Feature board delivery

Apply this mode to features run on the `feature-flow` board. Project-specific exceptions take precedence. The remaining sections describe the default delivery mode; their branch, commit and push rules do not apply on the board.

- The board creates one worktree and one `feature/<id>` branch per feature from the local principal branch (`develop` under these standards). Respect dependencies before starting work.
- Agents work only in the feature's worktree, on its `feature/<id>` branch. Being there is expected: do not switch to `develop` or the principal branch, and never edit files or run commands that write in the main checkout or any other worktree.
- The board owns commits on the feature branch. Agents leave checked changes in the worktree. Keep the scoped English Conventional Commit format.
- When the principal branch moves before the final review, the board rebases the feature branch, falling back to a merge when the rebase conflicts. After the final approval and the close, it rebases onto the principal branch, squashes the feature into one commit and fast-forwards the principal branch. It pushes only when the project's push policy is passed to it.

## Start and resume

Inspect the worktree, current branch, recent history and configured remote before changing the repository. Start each task with a clean worktree. On resume or delegated handoff within the same task, inspect the diff against the recorded task baseline: expected changes belonging to that task do not require another clean start. If changes are unrelated or ownership is uncertain, ask the user what to do before implementation. Do not discard, stash or commit them on your own.

Outside the feature board, work directly on `develop`. If it does not exist locally, check for the corresponding remote branch and track it if present. If there is no develop branch, create it from the project's principal branch. Do not create a per-feature branch. If the principal branch or target remote cannot be determined, ask rather than guessing.

When resuming, identify and verify the task's existing local commit using the task context, history and diff. Continue amending it only if it belongs to this task and has not been published. A clean worktree alone does not establish ownership of the tip commit. If ownership is unclear, ask before rewriting it.

## Checkpoints and messages

Keep one commit per feature or task, including small fixes without a formal feature. Create the first commit at the first functional, verified checkpoint. Amend that same commit at subsequent functional, verified checkpoints and at completion. Do not amend a previous task's commit or a published commit as part of this checkpoint cycle. Keep intermediate checkpoints local. In an orchestrated workflow, only the orchestrator commits or pushes; delegated roles return their changes and evidence without Git mutations. Standalone role completion does not authorize publishing a feature before its required independent acceptance and closure.

Review and stage only the task's changes. Adjust the message as the task evolves so it describes the current aggregate change.

Use Conventional Commits in English with a required functional scope: `type(scope): short precise summary`. Choose a concise scope naming the affected functionality or module, following repository terminology; for example, `fix(feeding): decouple feeding from wake confirmation` or `fix(gestation): default missing gestation days to zero`. Do not prefix the summary with a feature ID (`fix: <feature-id> - ...`) or use a backlog ID as the scope merely for traceability. Feature traceability belongs in the workflow artifacts. Requiring a scope is this project standard; Conventional Commits itself makes it optional.

The entire message is one short, precise subject line that stands on its own. No body, description, attribution, textual signature or trailers such as `Co-authored-by`. Preserve the configured Git author identity; this rule concerns message text.

When another workflow includes a closing commit, fold its authorized closure changes into this task's commit with amend after the required checks. If that workflow explicitly requires a contradictory commit policy, consult the user before the affected action.

## Complete and push

After completing the task and its required validation, push develop automatically to its intended remote, setting upstream if necessary. Do not request routine push approval. No intermediate pushes. Demonstrated unrelated baseline failures may be reported as exceptions under the skill's verification rule.

If push fails, inspect the cause and resolve it autonomously when possible without overwriting remote work. If remote changes must be incorporated, preserve them and recheck affected behavior before retrying. Do not force-push automatically. Ask if resolution requires a user decision or a destructive operation. Stop repeating attempts when there is no new evidence or the failure needs credentials, permissions or user intervention, and report the blocker.

## Integrate into main only on explicit request

Completing a task and pushing develop does not authorize integration into main.

When the user requests integration after testing, check for a clean worktree, fetch and inspect the current local and remote histories, and ensure the intended main and develop tips are accounted for. Rebase develop onto the up-to-date main, verify the result, then advance main with a fast-forward only merge. Do not create a merge commit. Do not drop remote commits to make this succeed.

If a rebase conflict cannot be resolved within the agreed behavior, consult the user. Because rebasing develop after it has been pushed may require rewriting its remote history, inspect that consequence before publication. Ask before any required force push; do not infer that authorization from the integration request. Publish the integrated branches when this can be done without overwriting remote work; otherwise report what remains pending and ask for the required decision.
