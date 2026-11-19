---
name: feature-flow
description: Orchestrate the spec, implementer and validator workflow for one feature from docs/features/feature_list.json using subagents, and close it after validator acceptance and user approval of visible UI changes (apply the delta to docs/specs, archive the feature folder, mark it done) with a commit. Use when the user asks to run the feature flow, continue the next available feature, delegate to planner/implementer/validator agents, move a feature through spec, implementation and validation, or close an accepted feature.
---

# Feature Flow

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

Use this skill to let the main agent coordinate three roles for one feature:

- `planner` runs `feature-delta` (delta, acceptance criteria, plan).
- `implementer` runs `feature-implementer`.
- `validator` runs `feature-validator`.

The main agent is the orchestrator. It chooses the next role, launches the right subagent, reviews the result, keeps the same feature moving until an explicit stop condition and, after all applicable approvals, **closes** the feature: the only moment when `docs/specs/` changes.

All paths are relative to the repository root.

## Hard Rules

- Work on one feature at a time. Never run roles in parallel for the same feature.
- Do not skip roles unless the required artifact already exists and is current.
- Do not do a role's work in the main agent while a subagent owns that role.
- `implemented` is not accepted: it means the implementer self-verified. Closing requires validator `accept` and, for visible UI changes, explicit user approval of the reviewed implementation.
- `revise` → send the repair brief back to `implementer`, then `validator` again for the same feature.
- `block` → stop and report the blocker.
- Subagents never commit, never close features and never edit `docs/specs/`. The orchestrator owns closing, verified local commit checkpoints and final publication.
- Follow the applicable Git delivery policy after acceptance and closing. With `work-standards`, push automatically only after final checks; without a configured push policy, require an explicit user request.

## Inputs To Read First

1. `AGENTS.md`
2. `docs/features/feature_list.json`
3. `docs/features/<id>/` of the selected feature (`feature.md`, `plan.md`, `progress.md`)
4. Current git status

## Feature Selection

If the user provides a feature id, use it. Otherwise select in this order:

1. The feature with status `in_progress`.
2. The first feature with status `implemented`.
3. The first `specified` feature whose `depends_on` are all `done`.
4. The first `draft` feature whose `depends_on` are all `done`.

Skip `blocked` features and report them. If no unfinished feature is ready, report the blocking dependency ids. When the user asks what can run in parallel, list every ready feature in list order (they still run one at a time in this flow).

If the list has no `draft` or `specified` features left and the user wants to continue, suggest `feature-propose`.

## Role Selection

For the selected feature, resume a pending visual review or a requested revision recorded in the latest `progress.md` entry before applying the default role selection:

- `draft`, or `feature.md` without delta, or no `plan.md`, or the plan is stale → `planner`.
- `specified` or `in_progress` → `implementer`.
- `implemented` → reuse a current validator acceptance to resume visual review or close; otherwise run `validator`.
- `done` → report that it is closed; select the next feature if the user asked to continue.
- `blocked` → report the reason from `progress.md` and stop.

## Subagents

Launch the subagents configured for the active runtime for each role. If none are configured, launch a general-purpose subagent instructed to follow the role's skill (`../<skill>/SKILL.md`).

Use a fresh validator independent from the implementation agent. Resolve the packaged role skill path before delegation. If the runtime cannot launch independent subagents, stop and explain the requirement; the individual skills remain usable directly.

Send only dynamic handoff context: repository path, feature id, role, the feature folder path, the validator's repair brief when applicable, the task baseline revision, any verified local task commit, expected existing task changes, applicable project exceptions and the expected output summary. Do not duplicate the role instructions here.

## Orchestration Loop

- **Until-accepted (default)**: planner → implementer → validator for one feature, with applicable visual reviews, then close. Pause for pending user decisions, `block`, or a subagent that cannot continue.
- **Client summary gate**: the planner stops after writing the delta and its client summary. Show the summary to the user (and resolve any open functional question), then request confirmation through an available structured user-input dialog with options equivalent to "Confirmar y continuar" and "Revisar cambios", allowing free-text corrections. Use only a tool permitted in the current mode; prefer `request_user_input_async` when available. If no permitted dialog tool is available, ask in plain text. Wait for an explicit submitted answer: a preselected option, empty response or elapsed time is not confirmation. On "Revisar cambios", collect corrections, update the summary and request confirmation again. After confirmation, run the planner again to apply agreed corrections and write the plan. Never start the implementer on an unconfirmed summary.
- **Visual review**: for features with UI impact, read `references/visual-review.md`. Review unresolved design decisions before implementation and review the running result after technical acceptance for any visible UI change. Check the early review before dispatching the implementer and the implemented review before any close, including when an older plan omitted visual review.
- **Repair loop**: on `revise`, implementer with the repair brief, then validator again.
- **One-step**: run only the next required role when the user asks for a single step, dry run, preview or next-role-only execution.
- **Next feature**: after closing, select the next feature and report its next role; do not start it unless asked.

## Reviewing Subagent Results

After each subagent returns:

- the expected artifact or verdict exists (planner: delta and client summary at the confirmation gate, then `plan.md` and status `specified` after confirmation; implementer: `progress.md` entry and status `implemented`; validator: a verdict);
- the subagent stayed in role (no edits to `docs/specs/`, no status it may not set);
- state updates are not missing.

Do not redo a subagent's work unless it clearly failed or the user asks.

## Closing After Approval

Once the validator returns `accept` and any required visual approval is recorded for that implementation, close the feature following `references/closing.md`:

1. save the validation record as `docs/features/<id>/validation.md`;
2. apply the delta to `docs/specs/`;
3. move the folder to `docs/features/archive/<id>/` and set the entry to `done`;
4. create or amend the verified local task commit, including code, specs and feature docs, then complete final checks and Git delivery under the applicable policy.

If the delta cannot be applied cleanly (the spec changed since the delta was written, an ID collides), stop and report it instead of improvising; resolve it with the user, or send the feature back to `planner` to refresh the delta.

## Final User Handoff

After closing and committing, give a concise handoff. Its headings are in Spanish because it is addressed to a Spanish-speaking user:

- `Qué cambia en la app`: the validator's client summary, in plain words, including differences from the summary confirmed before implementation.
- `Specs actualizadas`: one line per spec (e.g. `scoring.md: +SCO-003, ~SCO-001`).
- `Cómo probarlo`: the automatic command (usually `./init.sh`) plus concrete manual steps when the feature has observable behavior; state env vars, services or ports needed.
- `Validación`: verdict and the most relevant checks that actually ran.
- `Commit`: hash and message, plus push result or the specific blocker.
- `Siguiente`: next feature id and its next role.

If no meaningful manual test exists, say so and give the closest verification command. Do not invent behavior that was not implemented.

## Output Summary

Report the feature id, roles executed, artifacts produced, verdicts, closing result (specs updated, archive path), commit and push status, and the next feature with its next role.
