---
name: workflow-migrate
description: Adapt a project and its open features to the installed Project Workflow version after an upgrade.
---

# Workflow Migrate

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill after upgrading Project Workflow, or when `select flow` returns `migration`, to bring the project's harness and the features in progress to the installed design. Migrations are listed per version in [migrations.md](references/migrations.md); the project records the version it is migrated to in `.project-workflow.json`.

All paths are relative to the repository root.

## Hard Rules

- Apply only the steps of the pending migrations. Do not redesign features, refresh plans beyond what a step asks, or touch closed features in `docs/features/archive/`.
- Never edit `docs/specs/` or a feature's `feature.md`. A step that would change a delta, acceptance criteria or an approved prototype goes back to the planner (`feature-delta`) for that feature: report it and leave the feature as it is.
- Change a feature's status only with `status <id> <status> --role <role>`, and only when a step says so.
- Ask the user only what a migration lists under `Ask`; apply the rest without confirmation.
- Record the version only when every pending migration has been applied or its open items reported.

## Workflow

### 1. Check

Run the installed [workflow.py](../feature-flow/scripts/workflow.py) from the main checkout: `migrate`. It returns the `installed` and `recorded` versions, the `pending` versions with their entries, and the open `features` with the worktree that holds each one (a feature on the feature board lives in its own worktree). Without a record every entry is pending: each step says how to tell it is already done.

If nothing is pending, say so and stop. Start from a clean worktree in the main checkout. If the feature board is running, ask the user to stop it (`feature-board` `stop`) before migrating features in its worktrees, and to reopen it afterwards.

### 2. Automatic Steps

Run `migrate --apply` in the main checkout. It runs the CLI steps the pending entries name under `Automatic` and skips those already done.

### 3. Project Steps

Apply the `Project` steps of each pending entry, oldest first, in the main checkout. A file a later step needs in a feature worktree (for example `ENVIRONMENT.md`) is copied there unchanged, so the later merge of that branch is clean.

### 4. Feature Steps

For each open feature, apply the steps for its status in the worktree the CLI reports, oldest entry first. Search and read only the sections a step touches. Do not add a `progress.md` entry: the next role reads only the last entry in full, and it must stay the last working session's. List what changed per feature in the output summary instead.

### 5. Record And Deliver

Run `migrate --record`. Check the main checkout with `gate --preflight` when a migration touched the environment. Commit the main checkout following the applicable Git delivery policy, as one task (`chore: migrate to project-workflow <version>`). Leave the changes in board worktrees uncommitted: the board takes them into the feature's next commit.

## Output Summary

Report the versions migrated, the automatic steps run, the project files changed, each open feature with what changed or what was sent back to the planner, what the user must do (tools to install, the board to reopen), and the commit.
