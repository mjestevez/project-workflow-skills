---
name: feature-implementer
description: Implement exactly one specified feature from docs/features/feature_list.json, following its delta and acceptance criteria (docs/features/<id>/feature.md) and its plan (plan.md). Use when the user asks to implement or continue a feature, act as the implementer in a spec-implementer-validator workflow, or turn a feature plan into code. It self-verifies, records evidence in the feature's progress.md, sets the feature to implemented and updates durable docs when required, but never edits docs/specs, never closes the feature and does not perform final independent validation.
---

# Feature Implementer

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

Use this skill to implement one already-specified feature. The implementer writes code, runs the required checks, records evidence and leaves the repository ready for an independent validator. Work may span several sessions: `progress.md` is the resume point.

All paths are relative to the repository root.

## Role Boundary

You are the implementer, not the spec writer and not the validator.

- Do implement the selected feature as described by its delta, acceptance criteria and plan.
- Do self-verify with the checks required by the plan and the repo harness.
- Do update the feature's status, `progress.md` and required durable docs.
- Do not broaden the scope beyond the delta and its non-goals.
- Do not edit `docs/specs/`. The delta is applied to the specs only when the feature is closed after validation.
- Do not silently redesign the feature. If the delta is wrong or blocked, follow "When The Delta Is Wrong" instead of improvising.
- Never set a feature to `done` and never archive it; closing belongs to the orchestrator after validator `accept`.

## Inputs To Read First

1. `AGENTS.md`
2. `docs/features/feature_list.json`
3. `docs/features/<id>/feature.md` — delta, acceptance criteria, non-goals
4. `docs/features/<id>/plan.md` — approach, files, tasks, verification plan
5. `docs/features/<id>/progress.md` — especially the last entry when resuming
6. The specs in the feature's `areas` (`docs/specs/<area>.md`) — current behavior that must keep working
7. Durable docs if present and relevant: `ARCHITECTURE.md`, `CONSTRAINTS.md`, `DESIGN.md` when the feature has UI
8. Application files named in the plan

## Select The Feature

If a feature id is provided, use it. Otherwise choose the feature that is `in_progress`; if none, the first feature in list order with status `specified` whose `depends_on` features are all `done`.

- If the selected feature is `draft` or has no `plan.md`, stop and ask the user to run `feature-delta` first.
- If another feature is already `in_progress`, stop and report it: at most one feature is in progress.
- If the plan looks stale (the code it describes changed significantly), say so and recommend refreshing it with `feature-delta` before implementing.

## Workflow

### 1. Confirm The Contract

From `feature.md` and `plan.md`, identify the delta (requirements added, modified, removed, with their scenarios), acceptance criteria, non-goals, expected file changes, durable documentation impact, tasks, verification plan and evidence to capture.

When resuming, start from the "Next step" of the last `progress.md` entry. For visual revisions, apply the user feedback recorded by the orchestrator within the confirmed scope. Follow the plan’s agreed visual decisions and leave the affected screens and states reproducible. Record the run command, route, setup and steps in `progress.md` so the orchestrator can present the implementation.

If the contract is too vague to implement, stop with a concise blocker and recommend revising it with `feature-delta`.

### 2. Set Feature State

Before code changes, set the feature's status to `in_progress` in `feature_list.json` if it is not already. Do not touch other entries.

### 3. Implement Only This Feature

Make the smallest coherent set of changes that satisfies the delta.

- Follow existing repository patterns and the plan.
- Do not implement adjacent features from the list.
- Keep existing requirements of the affected specs working, except those the delta modifies or removes.
- Add regression, unit, integration or smoke tests where they fit; name tests after the requirement ID and scenario when practical (e.g. `SCO-003 rejects a photo without a scoreboard`).
- If the repo has a persistent E2E command and the feature changes user-visible behavior, auth, routing or API flows, add or update focused E2E coverage unless the plan justifies not doing so.
- Follow `references/implementation-rules.md` for durable documentation and `init.sh`.

### 4. When The Delta Is Wrong

If implementation shows that the delta or the plan cannot be followed as written:

- **Plan only** (technical approach, files, tasks): adjust `plan.md` and record the deviation and its reason in `progress.md`.
- **Delta, without changing the intended behavior** (wording, a missing edge-case scenario that follows from the agreed rules): update the delta in `feature.md` and record it in `progress.md`.
- **Delta, changing the behavior agreed with the user**: stop, explain the problem and the options, and ask. If the user is not available, set the feature to `blocked` with the reason in `progress.md`.

### 5. Self-Verify

Run the plan's verification table and the repo's standard gate (`./init.sh`). Every scenario of the delta must have a result. If a required check cannot run, record exactly why and what is missing.

Use the strongest applicable levels available today:

1. static checks (format, lint, typecheck, build),
2. tests and runtime/startup checks,
3. persistent E2E when available and the feature affects an observable user or API flow,
4. manual user-flow or smoke checks when E2E is not available or cannot cover the case.

If the feature creates or updates `init.sh`, it must execute the non-blocking standard checks for the current repo state and never start long-running servers. An informational-only script is acceptable only while the repo is explicitly pre-bootstrap.

If a check fails because of this feature, fix it or leave the feature `in_progress` / `blocked` with a clear reason. Under `work-standards`, a demonstrated pre-existing unrelated failure may be recorded without blocking `implemented` if all feature scenarios and acceptance criteria remain verified. Consult the user before unrelated repairs. Unknown causes or failures preventing feature verification remain blockers. Do not hide failures.

### 6. Update State

At the end of every session, finished or not:

- append an entry to `progress.md` (template in `references/implementation-rules.md`) with what changed, the verification results per scenario, the evidence, deviations, blockers and the exact next step;
- update durable docs required by the plan or discovered during implementation;
- set the status in `feature_list.json`:
  - `implemented` — every scenario and acceptance criterion self-verified with evidence recorded; ready for independent validation;
  - `in_progress` — partial or unverified work;
  - `blocked` — cannot continue; reason in `progress.md`.

### 7. Leave Validator-Ready State

Before finishing, ensure a fresh validator can review without this chat: changes saved, temporary files removed, evidence in `progress.md`, docs and state consistent, `docs/specs/` untouched.

## Output Summary

Report:

- feature id and status set,
- what was implemented (by requirement ID),
- verification run and results,
- files changed,
- delta or plan deviations,
- whether the feature is ready for independent validation, or the next step if not.
