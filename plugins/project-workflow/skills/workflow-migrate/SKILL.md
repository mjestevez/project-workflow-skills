---
name: workflow-migrate
description: Adapt a project and its open features to the installed Project Workflow version after an upgrade, or normalize closed feature archives on request.
---

# Workflow Migrate

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill after upgrading Project Workflow, or when `select flow` returns `migration`, to bring the project's harness and the features in progress to the installed design. Migrations are listed per version in [migrations.md](references/migrations.md); the project records the version it is migrated to in `.project-workflow.json`.

All paths are relative to the repository root.

## Closed features

For a standalone request to normalize historical closures or reclaim space outside a version upgrade, use the installed [workflow.py](../feature-flow/scripts/workflow.py) in the main checkout. This independent operation works even with no pending version migration.

1. Run `migrate --archive` and report affected IDs, review files, gross bytes removed and net savings (negative means growth). For an estimate alone, stop here.
2. When cleanup is requested, run `migrate --archive --apply` on a clean archive after any interrupted close is finished. During a version upgrade use the integrated flow below instead. It adds the same summary as a new close, retires local review links in `feature.md` and `plan.md`, and removes the archived `prototype/` and `screenshots/` directories. Leave evidence, ledgers and version records untouched. Preserve local changes if the command reports a conflict.
3. Repeat the preview and verify zero changes. Inspect the diff and deliver under the project Git rules or return it to the orchestrator when delegated. Do not rewrite Git history.

## Hard Rules for version upgrades

- Apply only pending steps. Only the CLI archive step may normalize closed features, including archived `feature.md` and `plan.md`. Do not redesign features or refresh plans beyond the requested steps.
- Never edit `docs/specs/` or an open feature's `feature.md`. A step that would change a delta, acceptance criteria or an approved prototype goes back to the planner (`feature-delta`) for that feature: report it and leave the feature as it is.
- Change a feature's status only with `status <id> <status> --role <role>`, and only when a step says so.
- Ask the user only what a migration lists under `Ask`; apply the rest without confirmation.
- Record the version only when every pending migration has been applied or its open items reported.

## Workflow

### 1. Check

Run the installed [workflow.py](../feature-flow/scripts/workflow.py) from the main checkout: `migrate`. It returns the `installed` and `recorded` versions, the `pending` versions with their entries, and the open `features` with the worktree that holds each one (a feature on the feature board lives in its own worktree). Without a record (a project set up before 0.10.0), estimate the version it uses: take the date of the latest commit that changed its workflow files (`git log -1 --format=%ad --date=short -- docs/features AGENTS.md init.sh`) and pick the newest entry released before that day (several versions can share a day, so the estimate errs on the old side). Follow [User decisions](#user-decisions) to confirm the estimate, offering that version and "desde el principio" (every entry, which is safe but slower), and pass it as `migrate --from <version>` to every later `migrate` call. Each step says how to tell it is already done, so an estimate that is too old only costs time.

If nothing is pending, say so and stop. Start from a clean main checkout. If the board is running outside maintenance, have it stopped before migrating feature worktrees and reopened afterwards. Use an existing maintenance window without another prompt.

### Archive decision before any changes

Read `archive` from the main `migrate` response. Report the total and affected closures, planned summaries and link updates, review files, gross bytes removed and net savings (negative means growth). If `archive.confirmation` is present and non-null, ask **once for all affected features** whether to normalize them and remove the listed features' archived `prototype/` and `screenshots/` in this upgrade. Explain that original evidence and Git history remain. Use User decisions above. In board maintenance return this single question to the operator. On decline or no answer stop before applying, recording or committing. Keep the migration pending.

Use the token from the preview the user approved. Never ask for a token or ask twice for the same approved plan. If the preview changed, stop and present the new impact before any new authorization. With no files to remove, continue without a cleanup prompt.

### 2. Automatic Steps

Run `migrate --apply --confirm-archive TOKEN` in the main checkout for an approved cleanup, otherwise `migrate --apply`. Stop on errors or `ok: false`. Never bypass a pending decision with standalone archive mode. Run `--root <worktree> migrate --apply --from <version>` in each linked feature worktree with the version the main checkout started from. Keep the token in the main checkout only. It runs the CLI steps the pending entries name under `Automatic`, oldest first, and leaves files already migrated unchanged; steps on feature files act on the open features of that checkout.

### 3. Project Steps

Apply the `Project` steps of each pending entry, oldest first, in the main checkout. A file a later step needs in a feature worktree (for example `ENVIRONMENT.md`) is copied there unchanged, so the later merge of that branch is clean.

### 4. Feature Steps

When migrating gate scenarios, match each to a real runner result in the required environment. Replace broad selectors with exact names or a focused command. Preserve historical returns and counters when the board and workflow both contain them. Do not concatenate the two histories.

For each open feature, apply the steps for its status in the worktree the CLI reports, oldest entry first. Search and read only the sections a step touches. Do not add a `progress.md` entry: the next role reads only the last entry in full, and it must stay the last working session's. List what changed per feature in the output summary instead.

### 5. Record And Deliver

Repeat `migrate` in the main checkout using the original starting version. If `archive` is present, require `changed: 0`. Inspect the diff, then run `migrate --record` and verify the installed version was recorded. Run `migrate` without `--from` to verify zero pending versions. Fix invalid `ENVIRONMENT.md` entries listed in the record response or report which remain. When a migration touched the environment, have the session environment owner check the main checkout with `gate --preflight` after verifying the declared starts are authorized. When delegated, return the changes for delivery. When standalone, commit the main checkout following the applicable Git delivery policy, as one task (`chore: migrate to project-workflow <version>`). Leave the changes in board worktrees uncommitted: the board takes them into the feature's next commit.

## Output Summary

Report the versions migrated, archive changes and net bytes saved, the automatic steps run, the project files changed, each open feature with what changed or what was sent back to the planner, what the user must do (tools to install, the board to reopen), and the commit.
