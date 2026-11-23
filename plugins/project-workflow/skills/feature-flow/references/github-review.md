# GitHub worktree delivery

Use this mode only in projects that select it in their repository instructions. Keep the existing interactive workflow for other projects. The runner polls GitHub and resumes features in their own worktrees whenever the runner is online. It needs no inbound webhook.

## Set up the target project

- Record GitHub worktree delivery in the target project's `AGENTS.md`. Identify its principal branch, remote and verification commands. Install Project Workflow where the runner can read the entire plugin, including its sibling roles.
- Use Python 3.9+, Git, an authenticated GitHub CLI (`gh`) and an authenticated Codex CLI (`codex`). Use a dedicated automation identity for the PR author if the reviewer will use GitHub's review buttons. Configure Git credentials for the feature branch pushes and `gh` permissions to read reviews and publish PRs. Keep runner credentials and the plugin installation outside feature worktrees. Run the executor under a dedicated account or environment with only the credentials and repository access needed for this project.
- Require a PR into the principal branch and enable squash merges. For automatic integration, configure required CI with the branch required to be up to date. In this pilot the runner evaluates the implementation approval before publishing a closure commit. A native GitHub rule requiring another approval of that closure commit adds a manual step. Keep any existing reviewer or compliance rules. This runner does not bypass branch rules or queue PRs for later auto-merge.
- Register the draft features on the base branch first, using the project's usual delivery path. Start with independent features. A dependency must already be done on the base branch.

Run the commands below from the trusted checkout. Use the same options on each invocation. Put the feature worktrees outside the main checkout.

```sh
python /path/to/feature-flow/scripts/github-review.py --repo OWNER/REPO --reviewer YOUR-LOGIN --worktrees ../feature-worktrees start first-feature second-feature
python /path/to/feature-flow/scripts/github-review.py --repo OWNER/REPO --reviewer YOUR-LOGIN --worktrees ../feature-worktrees watch
```

Defaults are `--base main`, two concurrent jobs and a 30-second poll interval. Use `once` to process one round and exit. `start` can register more features while `watch` runs. Run one watcher per checkout. Add `--auto-merge` before `watch` or `once` only if the project authorizes automatic integration and has configured the branch rules above. Otherwise GitHub handles the final manual squash merge. The runner keeps the worktrees for inspection after integration.

## Review and resume

1. **Proposal.** The runner publishes the client summary, criteria and applicable sketch in a draft PR. Approve using a GitHub review where available, or copy the exact `/workflow approve <commit>` command shown in the PR into a conversation comment. To revise, submit **Request changes** or use `/workflow revise <commit>` on the first line of a comment followed by the feedback. Every feature needs agreement on its contract.
2. **Implementation.** After contract approval, the agent implements and obtains independent technical acceptance. The runner publishes the evidence and keeps the PR in draft through both review gates. Request changes in a single submitted review to include its summary and inline comments. The runner uses the latest eligible decision for the published commit from an explicitly configured reviewer. Ordinary discussion comments are informational. Scope or design changes go back to proposal.
3. **Integration.** Approval of the implementation allows the agent to apply the existing close procedure. The closure commit updates the shared specs and feature archive. The runner then marks the PR ready for merge. In automatic mode the runner submits ready squash merges in sequence, matching the exact closure commit, and GitHub enforces CI. When the base has moved before closing or GitHub reports the closure branch is behind, the runner updates the worktree and requests fresh review after validation. The runner can reconcile concurrent edits to different entries in the feature index. An edit to the same entry or a conflicting spec change pauses the feature for intervention. Other feature worktrees remain independent.

Decisions and published candidates are persisted under `project-workflow-pr/` inside the repository's common Git directory. Interrupted network publication resumes on the next poll. When an agent or local Git operation fails mid-stage, that feature pauses with its worktree preserved and the error on the runner console. Inspect the worktree and preserve or reconcile interrupted changes. Stop the watcher before using `retry <feature>`, which requires the expected clean checkpoint. If a runner was killed and left a lock file, verify that its recorded process is gone before removing the lock. The watcher will continue other features.

## Noninteractive executor contract

The runner passes a feature ID, the stage instruction, any reviewed commit and the submitted feedback to Codex. Apply the relevant role skills and the project's instructions. Use the supplied GitHub decision for these two gates in place of the interactive dialog. If a new user decision is required to proceed, return `blocked` with the question rather than inferring approval. The dispatcher applies the deterministic close, commits and pushes.

- At proposal review, use an independent planner and leave the feature ready for contract confirmation. Include the client summary, criteria and the sketch when required. For an HTML sketch, include an inline wireframe or a link to a rendered sketch accessible to the reviewer. A repository file link alone does not show the sketch. Record the pending review in the normal feature artifacts.
- On proposal approval, use the reviewed `feature.md` digest with `revision --confirm` and record the approved sketch when applicable. Then complete planning, implement and use a fresh validator. When returning an implementation candidate, persist the current `accept` in `validation.md` and include the actual preview or review evidence and the steps to verify it. Use the project's available preview service, accessible screenshots or reproducible local steps as applicable. A visible feature with no adequate preview or screenshots remains blocked.
- On implementation revision, route in-scope adjustments through implementation and independent validation. A changed contract or design returns to the planner and requires approval of the new proposal. Leave application code untouched when publishing that proposal revision.
- On implementation approval, record the reviewed revision and the applicable approval in the feature progress log and return the integration summary. The dispatcher checks the stored delta fingerprint and validator record, applies and commits the close, then finishes its journal. CI checks the resulting pull request.
- During refresh, recheck the contract and sketch against the updated project. Obtain fresh independent validation before returning to implementation review. Return to the proposal gate if the contract or design has changed.
- Return a structured stage (`design`, `implementation`, `integration` or `blocked`), a Spanish Markdown summary for the PR and a scoped English Conventional Commit subject for the checked change.
