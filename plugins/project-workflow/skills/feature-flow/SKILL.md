---
name: feature-flow
description: Run, resume or close features through planning, implementation and independent validation, in session or on the optional feature board.
---

# Feature Flow

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

| Operation | In session | On the board |
|---|---|---|
| Select work | Orchestrator | Board assigns the item |
| Choose depth, coordinate roles and resolve blockers | Orchestrator | Orchestrator for the assigned item |
| Write the delta and plan, prototype, implement, run phase checks | Assigned role | Assigned role |
| Request and record approvals | Orchestrator | Board on orchestrator request |
| Run required baseline `## Setup` or explicitly approved installs | Orchestrator | Orchestrator within board permissions |
| Prepare and retire shared services | Orchestrator for session-owned services | Board for managed services |
| Clean up temporary test processes | Role that started them | Role that started them |
| Apply close, commit, integrate and publish under project policy | Orchestrator | Board |

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to let the main agent coordinate the roles of one feature:

- `planner` runs `feature-delta`: first the delta and acceptance criteria, later the plan.
- `prototyper` runs `feature-prototyper` (prototype of a visual feature), between the delta and the plan.
- `implementer` runs `feature-implementer`.
- `validator` runs `feature-validator`.
- `visual validator` runs `feature-visual-validator` (screens of a visual feature against the prototype), beside the validator.

The main agent is the orchestrator. It chooses the next role, launches the right subagent, reviews the result, keeps the same feature moving until an explicit stop condition and, after all applicable approvals, applies the close in session or requests it from the board. Closure is the only moment when `docs/specs/` changes.

All paths are relative to the repository root. Questions, role summaries and handoffs addressed to the user are in Spanish; project documents follow the repository's docs language.

## Board or session

The feature board is an optional interface in its own plugin, Feature Board. When the `feature-board` skill is available, follow [User decisions](#user-decisions) to ask whether to run the features on the board (interactive web approvals) or in this session, unless they already said which. Without that skill, or when the host has no agent CLI the board can run, orchestrate in this session.

Both run the same orchestrator, described in [orchestrator.md](references/orchestrator.md): on the board it is an agent session per feature that the board starts with this skill's folder, its manifest `assets/workflow.json` ([workflow-manifest.md](references/workflow-manifest.md)) and the roles defined as native subagents; in this session it is you. Only the ports differ (launching roles, asking, approvals, closing). On the board, use the `feature-board` skill and pass it the absolute path of this skill's folder; do not run roles in this session while the board drives a feature. Keep the manifest and the guide in step when roles, outcomes or checks change.

The autonomy modes come from the manifest and are fixed per feature at launch. They differ only in the approval gates, not in the roles (which roles a feature needs is the Depth rule): the review mode records the contract revision instead of asking for the proposal approval; the automatic mode also skips the final review. In session, run `policy <id> --mode <mode>` after selection and before the first role, read `policy <id>` on resume, and pass the pinned mode as `PROJECT_WORKFLOW_AUTO_CONFIRM` on CLI calls for review and automatic modes. At the final gate follow [closing.md](references/closing.md).

## Hard Rules

- Work on one feature per orchestrator, one role at a time. Independent features can run in separate worktrees on the feature board.
- Fit the roles to the risk of the change with the **Depth** rule of [orchestrator.md](references/orchestrator.md): an adjustment that changes no requirement (a color, copy, a style) goes planner → implementer → the one validator it concerns, with no prototype; a restyle never needs a prototype; a role whose artifact already exists and is current need not run again. Record the depth with `decide --kind depth`.
- Do not do a role's work in the main agent. Delegate every role to its subagent and do not read application code or run builds in the orchestrator, so its context stays small. The validator owns verification.
- `implemented` is not accepted: it means the implementation is ready for independent validation. A close usually rests on validator `accept`, for a visual feature a visual review, and explicit user approval of the reviewed implementation; the CLI reports what is missing and the call is yours with the user.
- `revise` or `polish` → send the repair brief back to `implementer`, then validate again: the validator, and for a visual feature the visual validator after its accept.
- `block` or `blocked` → classify the blocker and recover or ask the user, as [orchestrator.md](references/orchestrator.md) describes; record the decision.
- Subagents never commit, never close features and never edit `docs/specs/`. Follow [Responsibilities](#responsibilities) for environment preparation and delivery.
- In session, follow project branch and checkpoint rules from the start. Publish only after acceptance and closing. With `work-standards`, push automatically only after final checks; without a configured push policy, push only when the user asks.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. `docs/features/<id>/` of the selected feature (`feature.md`, `plan.md`, `progress.md`)
4. Current git status

## Feature Selection

Run `python3` with the installed [workflow.py](scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON. Its commands and arguments are in [cli.md](references/cli.md): do not run `--help`. The CLI is a toolbox: it states facts and `problems` with exit 0 and never refuses or chooses a step; you decide with them.

On the board use the assigned item and its brief. Leave selection and recovery to the board.

In session run `select flow [id]`. If it returns `resume_close`, an interrupted close is pending: usually finish it with [closing.md](references/closing.md) before starting another feature. If it returns `migration`, the project is behind the installed skills: run `workflow-migrate` before starting a role. Use `--all` to report ready IDs. Report blocked features and missing dependencies when relevant. If the backlog is exhausted, suggest `feature-propose`.

At selection or resume and after planning, run `gate <id> --preflight --diagnose`. Pass relevant constraints to the planner. Before implementation resolve affected scenarios under [Environment ownership](references/orchestrator.md#environment-ownership). Only the session environment owner can run the separate preparation command without `--diagnose`.

## Role Selection

`select flow [id]` returns the feature's `state` as facts: `status`, `visual`, whether the `delta` (with its client summary), the `prototype` (visual features) and `plan.md` exist, whether the user `approved` the current revision, the recorded `verdicts`, the `last_handoff`, `repair_counts`, `recurring_findings` and `open_findings`. It does not choose the role: you do, from these facts, the latest `progress.md` entry and [orchestrator.md](references/orchestrator.md). The usual reading:

- No `visual` field in the entry → settle it with `feature-propose` first.
- No delta → `planner` for the delta; then, for a visual feature without a prototype, `prototyper`; then, without `plan.md` or with status other than `specified`, `planner` for the plan; then the proposal approval.
- `specified` and approved, or `in_progress` → `implementer`; resume a requested revision recorded in the latest `progress.md` entry first.
- `implemented` → the validators, unless their verdicts are recorded: then read `evidence <id>` and decide whether they still hold for the current candidate (see Evidence reuse in the guide).
- `done` → report that it is closed; select the next feature if the user asked to continue.
- `blocked` → report the reason from `progress.md` and stop.

## Subagents

Launch the subagents configured for the active runtime for each role. If none are configured, launch a general-purpose subagent instructed to follow the role's skill (`../<skill>/SKILL.md`).

For every launch apply the model selection rules in [orchestrator.md](references/orchestrator.md), including recurring repairs and focused reviews. Use fresh validators independent from the implementation agent. Launch one role at a time: planner for the delta, prototyper (visual feature), planner for the plan in a new subagent (its own context, and the strong profile only for complex implementation plans), and after implementation the validator and then the visual validator. Resolve the packaged role skill path before delegation. If the runtime cannot launch independent subagents, stop and explain the requirement; the individual skills remain usable directly.

Before launch follow [Environment ownership](references/orchestrator.md#environment-ownership). Send only dynamic handoff context including prepared services and any limitations, repository path, feature id, role, the feature folder path, the validator's repair brief when applicable, the task baseline revision, any verified local task commit, expected existing task changes, applicable project exceptions and the expected output summary. Do not duplicate the role instructions here.

## Orchestration Loop

Separate invalid submissions, retries and repeated reports from repairs after a new delivery. When the same component fails again, pass the previous evidence and require a revised diagnosis spanning its affected states. Record the decision at the existing repair threshold, including user approval for further rounds.

Follow [orchestrator.md](references/orchestrator.md): the normal flow, the checks after each role, the unexpected situations and how to recover from them, the autonomy limits, the decision log and the budgets.

- **One-step**: run only the next required role when the user asks for a single step, dry run, preview or next-role-only execution.
- **Next feature in session**: after closing, select the next feature and report its next role; do not start it unless asked.

Do not redo a subagent's work unless it clearly failed or the user asks.

## Closing After Approval

On the board return `wait: close` after implementation approval. The board applies and recovers the close and owns all delivery. In session follow [closing.md](references/closing.md). After final approval run `close <id> --check` without copying digests or reports. Only run `close <id> --apply` when `ready` and `ok` are true. The CLI prepares the changes, archives the feature and handles recovery. The orchestrator checks the closure artifacts and owns Git delivery.

## Final User Handoff

In session, after closing and committing, give a concise handoff. Its headings are in Spanish:

- `Qué cambia en la app`: the validator's client summary, in plain words, including differences from the summary confirmed before implementation.
- `Specs actualizadas`: one line per spec (e.g. `scoring.md: +SCO-003, ~SCO-001`).
- `Cómo probarlo`: the automatic command (usually `./init.sh`) plus concrete manual steps when the feature has observable behavior; state env vars, services or ports needed.
- `Validación`: use `metrics <id>` for results and limitations. Separate passed scenarios, prior failures, unclassified failures and untested boundaries. Keep missing measurements unknown.
- `Commit`: hash and message, plus push result or the specific blocker.
- `Siguiente`: next feature id and its next role.

If no meaningful manual test exists, say so and give the closest verification command. Do not invent behavior that was not implemented.

## Output Summary

Report the feature id, roles executed, artifacts produced, verdicts, closing result (specs updated, archive path), commit and push status, and the next feature with its next role.
