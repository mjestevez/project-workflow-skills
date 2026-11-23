# Git standards

## Opt-in GitHub worktree delivery

Apply this mode when the project explicitly selects GitHub worktree delivery or the user requests the `github-flow` skill for the task. Project-specific exceptions take precedence. The remaining sections describe the default delivery mode.

- Use one worktree and one branch per independent feature, based on the current remote principal branch. Respect dependencies before launching work. Confirm the branch, remote and task identity on every resume.
- Publish review candidates to the same feature branch and pull request. Amend only unpublished checkpoints. Append new verified commits for published revisions and preserve remote commits when updating from the target branch.
- The orchestrator owns commits and publication. Keep the existing scoped English Conventional Commit format. When supported, squash the approved PR into one task commit on the target branch.
- Integrate through the PR after the required approvals and checks. Serialize integration of shared spec changes and validate against the current target branch. Automatic integration requires an explicit project opt-in. The worktree branch receives the pushes for this mode, with GitHub performing integration.

## Start and resume

Inspect the worktree, current branch, recent history and configured remote before changing the repository. Start each task with a clean worktree. On resume or delegated handoff within the same task, inspect the diff against the recorded task baseline: expected changes belonging to that task do not require another clean start. If changes are unrelated or ownership is uncertain, ask the user what to do before implementation. Do not discard, stash or commit them on your own.

Work directly on `develop`. If it does not exist locally, check for the corresponding remote branch and track it if present. If there is no develop branch, create it from the project's principal branch. Do not create a per-feature branch. If the principal branch or target remote cannot be determined, ask rather than guessing.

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
