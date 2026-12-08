---
name: feature-flow
description: Run, resume or close features through planning, implementation and independent validation, in session or on the optional feature board.
---

# Feature Flow

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to let the main agent coordinate the roles of one feature:

- `planner` runs `feature-delta`: first the delta and acceptance criteria, later the plan.
- `prototyper` runs `feature-prototyper` (prototype of a visual feature), between the delta and the plan.
- `implementer` runs `feature-implementer`.
- `validator` runs `feature-validator`.
- `visual validator` runs `feature-visual-validator` (screens of a visual feature against the prototype), beside the validator.

The main agent is the orchestrator. It chooses the next role, launches the right subagent, reviews the result, keeps the same feature moving until an explicit stop condition and, after all applicable approvals, **closes** the feature: the only moment when `docs/specs/` changes.

All paths are relative to the repository root. Questions, role summaries and handoffs addressed to the user are in Spanish; project documents follow the repository's docs language.

## Board or session

The feature board is an optional interface in its own plugin, Feature Board. When the `feature-board` skill is available, ask the user with the dialog whether to run the features on the board (interactive web approvals) or in this session (CLI mode), unless they already said which. Without that skill, or when the host has no agent CLI the board can run, orchestrate in this session.

On the board, use the `feature-board` skill and pass it the absolute path of this skill's folder: the board runs this skill's [workflow.py](scripts/workflow.py) and role skills, and runs the flow declared in `assets/workflow.json`, described in [workflow-manifest.md](references/workflow-manifest.md). There is no orchestrating agent there: the board runs each role in its own session and owns approvals, commits and closing. Keep the manifest in step with the flow when roles, outcomes or steps change.

In this session, follow the rest of this skill.

The board reads its optional autonomy modes from the manifest and fixes the choice for each task at launch. Every mode keeps the prototype, the visual validator and the functional validation with their repair loops. In the review mode the board records the contract revision instead of asking for the proposal approval, and the user only approves the final review and the close. The automatic mode also skips the final review and closes automatically after acceptance. The session uses the same manifest modes and fixes the mode and policy version before starting the feature.

In session, run `policy <id> --mode <mode>` after selection and before the first role. On resume read `policy <id>`. Pass the pinned mode as `PROJECT_WORKFLOW_AUTO_CONFIRM` on CLI calls for review and automatic modes and run `revision --confirm` at the proposal gate. Implementers and validators hand off with `handoff submit` in their own session and return its `handoff_id`; run `handoff verify <id> --handoff <handoff_id> --role <role> --outcome <outcome>` after each of them, and `check-role --outcome` after the planner and the prototyper. Send any problem back to the same role. An escalated result leaves the feature pending. At the final gate follow [closing.md](references/closing.md).

## Hard Rules

- Work on one feature per orchestrator, one role at a time. Independent features can run in separate worktrees on the feature board.
- Do not skip roles unless the required artifact already exists and is current.
- Do not do a role's work in the main agent. Delegate every role to its subagent and do not read application code or run builds in the orchestrator, so its context stays small. The validator owns verification.
- `implemented` is not accepted: it means the implementation is ready for independent validation. Closing requires validator `accept`, for a visual feature a visual review, and explicit user approval of the reviewed implementation.
- `revise` or `polish` → send the repair brief back to `implementer`, then validate again: the validator, and for a visual feature the visual validator after its accept.
- `block` → stop and report the blocker.
- Subagents never commit, never close features and never edit `docs/specs/`. The orchestrator owns closing, verified local commit checkpoints and final publication.
- Follow the applicable Git delivery policy after acceptance and closing. With `work-standards`, push automatically only after final checks; without a configured push policy, require an explicit user request.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. `docs/features/<id>/` of the selected feature (`feature.md`, `plan.md`, `progress.md`)
4. Current git status

## Feature Selection

Run `python3` with the installed [workflow.py](scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON. Its commands and arguments are in [cli.md](references/cli.md): do not run `--help`.

Run `select flow [id]`. If it returns `resume_close`, use [closing.md](references/closing.md) before starting another feature. If it returns `migration`, the project is behind the installed skills: run `workflow-migrate` before starting a role. Use `--all` to report ready IDs. Report blocked features and missing dependencies when relevant. If the backlog is exhausted, suggest `feature-propose`.

## Role Selection

`select flow [id]` returns in `next` the roles to run and the reason, from the status and the files: `propose`, `planner`, `prototyper`, `proposal` (the gate), `implementer`, `validator`, `visual`, `review` (verdicts recorded: reuse them only if they still match the implementation), or nothing for `done` and `blocked`. Resume a pending visual review or a requested revision recorded in the latest `progress.md` entry first, and send a stale plan back to the planner. The rules it applies:

- No `visual` field in the entry → settle it with `feature-propose` first.
- `feature.md` without delta or client summary → `planner` for the delta; then, for a visual feature without a current prototype, `prototyper`; then, while there is no `plan.md`, the status is not `specified` or the plan is stale, `planner` for the plan.
- `specified` or `in_progress` → `implementer`.
- `implemented` → reuse a current validator acceptance and visual review to resume the final review or close; otherwise the validator, and for a visual feature the visual validator once the validator accepts.
- `done` → report that it is closed; select the next feature if the user asked to continue.
- `blocked` → report the reason from `progress.md` and stop.

## Subagents

Launch the subagents configured for the active runtime for each role. If none are configured, launch a general-purpose subagent instructed to follow the role's skill (`../<skill>/SKILL.md`).

Use fresh validators independent from the implementation agent. Launch one role at a time: planner for the delta, prototyper (visual feature), planner for the plan in a new subagent (its own context, and the stronger model where profiles apply), and after implementation the validator and then the visual validator. Resolve the packaged role skill path before delegation. If the runtime cannot launch independent subagents, stop and explain the requirement; the individual skills remain usable directly.

Send only dynamic handoff context: repository path, feature id, role, the feature folder path, the validator's repair brief when applicable, the task baseline revision, any verified local task commit, expected existing task changes, applicable project exceptions and the expected output summary. Do not duplicate the role instructions here.

## Orchestration Loop

- **Until-accepted (default)**: planner (delta) → prototyper (visual feature) → planner (plan) → proposal gate → implementer → validator → visual validator (visual feature) → final review, then close. Pause for pending user decisions, `block`, or a subagent that cannot continue.
- **Proposal gate**: follow [confirmation.md](../feature-delta/references/confirmation.md). The planner writes the delta, client summary and plan; present them, with the prototype of a visual feature, for one approval. Route corrections back through the planner (delta), the prototyper and the planner (plan), each updating only what the feedback changes, and wait for the updated artifacts before presenting them again. Record the approval for that revision before implementing. Resolve any open functional question before requesting approval.
- **Visual review**: for a visual feature, follow `references/visual-review.md`: the prototype before implementation and the visual validator after it. Closing deletes the prototype and screenshots.
- **Delta change**: when the implementer reports that the delta must change, send it to the planner. If the planner amends it without changing the agreed behavior, resume the implementer, and after a repair revalidate only what changed; otherwise present the revised summary for confirmation. After three amendments in one stage, block the feature.
- **Standard gate**: the validator runs `gate <id>` and the plan checks in every validation round. It sends actionable failures back with `revise` and returns `block` when required checks cannot run. The gate reuses successful results only for the same tree and verified executor environment.
- **Repair loop**: on `revise`, a new implementer subagent with the repair brief, then fresh validators in the same order, each told the findings of its last round and the files the repair changed so it rechecks only those (see the revalidation sections of the validator skills). On `polish`, send the repair brief to the implementer, then revalidate the changed tree before returning to visual review. After three `revise` rounds block the feature; after three visual repair rounds with open findings, leave the feature pending. A new implementer resumes from `progress.md`, so it does not resend a long session's context. Continue the same planner when a design revision sends feedback back to it. Never resume a validator or visual validator.
- **One-step**: run only the next required role when the user asks for a single step, dry run, preview or next-role-only execution.
- **Next feature**: after closing, select the next feature and report its next role; do not start it unless asked.

## Reviewing Subagent Results

After each subagent returns, run `check-role <id> --role <role>` and send what it reports back to that role. `handoff submit` writes the validators' records (`validation.md`, `visual-review.md`) from their data, replacing the previous one: it holds only the current verdict and summarizes earlier rounds; do not save them by hand. It checks:

- the expected artifact or verdict exists (planner: delta, client summary, `plan.md`, status `specified` and `areas` matching the delta; prototyper: `check-visual --stage design`; implementer: a new `progress.md` entry and a status it may set; validator: `- Verdict: accept` in `validation.md`; visual validator: its record and `check-visual --stage implementation`);
- nobody edited `docs/specs/`, and validators left the status at `implemented`.

Do not redo a subagent's work unless it clearly failed or the user asks.

## Closing After Approval

Use [closing.md](references/closing.md) with the validator's accepted revision and any required visual approval. The CLI prepares the changes, archives the feature and handles recovery. The orchestrator checks the closure artifacts and owns Git delivery.

## Final User Handoff

After closing and committing, give a concise handoff. Its headings are in Spanish:

- `Qué cambia en la app`: the validator's client summary, in plain words, including differences from the summary confirmed before implementation.
- `Specs actualizadas`: one line per spec (e.g. `scoring.md: +SCO-003, ~SCO-001`).
- `Cómo probarlo`: the automatic command (usually `./init.sh`) plus concrete manual steps when the feature has observable behavior; state env vars, services or ports needed.
- `Validación`: verdict and the most relevant checks that actually ran.
- `Commit`: hash and message, plus push result or the specific blocker.
- `Siguiente`: next feature id and its next role.

If no meaningful manual test exists, say so and give the closest verification command. Do not invent behavior that was not implemented.

## Output Summary

Report the feature id, roles executed, artifacts produced, verdicts, closing result (specs updated, archive path), commit and push status, and the next feature with its next role.
