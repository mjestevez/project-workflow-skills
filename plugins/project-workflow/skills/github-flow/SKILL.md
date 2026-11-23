---
name: github-flow
description: Start or resume features in separate Git worktrees and manage proposal and implementation reviews through GitHub pull requests.
---

# GitHub Flow

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Invoking this skill selects GitHub worktree delivery for the requested features. Read the project's delivery instructions, [runner configuration](../feature-flow/references/github-review.md), and the instructions below. An explicit project policy that conflicts with branch and PR delivery still applies. Routine setup in this skill does not require adding a mode declaration to the project's instructions.

## Start or resume

1. Inspect the target checkout, its instructions, and its GitHub `origin`. Resolve the principal branch from the project instructions or GitHub's configured default. Check Python, Git, authenticated `gh`, and the executor CLI. Use `--executor` with the agent CLI of the current host (`codex`, `claude` or `opencode`) unless the user or project names another, and check that it is installed. Report only missing prerequisites and continue the independent checks.
2. Use the requested feature IDs. If the user asks for the next feature, use [workflow.py](../feature-flow/scripts/workflow.py) from the checkout with `select flow` to identify a candidate, and check its registration on the remote base. A new worktree needs a registered draft with completed dependencies. If the user supplies a feature idea without an ID, use [feature-propose](../feature-propose/SKILL.md) to register it first. Publish the draft using the project's delivery policy before registering it with the runner.
3. Reuse an established reviewer or one provided by the user. For personal CLI authentication, use the login returned by `gh api user --jq .login` when it is the user's GitHub account. If an automation identity is authenticated and the human reviewer is unknown, ask for the reviewer's login without requesting new credentials. Use the project's worktree location or a sibling directory named after the checkout with a `-worktrees` suffix.
4. Run [github-review.py](../feature-flow/scripts/github-review.py) with the resolved options and `launch <id> [<id> ...]`. It registers new features, resumes registered ones and starts a watcher if needed. Pass `--auto-merge` only with explicit authorization and the documented GitHub branch rules. An existing watcher retains its startup settings. If the user requests a settings change, such as another executor, check those settings before restarting it.
5. Check the runner log or GitHub for the created PR, current stage, or blocker. Give the user the PR link once available and explain the next decision in plain language. The proposal and implementation approvals happen in the same PR. The watcher processes submitted feedback and reports results there. When work is still running, report the verified watcher status and log location. If the host cannot keep a background process alive, report that constraint and use a supported persistent execution environment when available.

When the user asks only for status, inspect the existing registration and GitHub PR without launching a watcher. For errors that leave a feature paused, use the recovery instructions in the runner reference.
