---
name: feature-delta
description: Specify and plan one draft feature against the living specs. Use when the user wants a feature delta, acceptance criteria or an implementation plan.
---

# Feature Delta

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to turn one feature from the backlog into two artifacts:

- **What** — the delta against the living specs and the acceptance criteria, in `feature.md`. When the feature is closed, this delta is merged into `docs/specs/`, so it must be precise enough to apply mechanically.
- **How** — the implementation plan in `plan.md`, grounded in the real state of the repo, so an implementation session can execute without rediscovery and a validation session can judge the result.

It is a contract between agents: spec → implementer → validator. It is not a PRD and not implementation code.

All paths are relative to the repository root.

## Hard Rules

- Specify exactly one feature per run.
- Do not implement code or modify application source files.
- Do not edit `docs/specs/`. Specs change only when a feature is closed; this skill writes the delta that will be applied then.
- Create or update only:
  - `docs/features/<id>/feature.md` — delta and acceptance criteria.
  - `docs/features/<id>/plan.md` — technical plan.
  - `docs/features/<id>/sketch.html` or `sketch.md` — the sketch for visible UI changes.
  - `docs/features/<id>/progress.md` — the confirmed revision and the entry recording that the feature was specified.
  - `docs/features/feature_list.json` — only the selected entry (`status`, and `areas` if the delta touches other specs).
- Feature status lives only in `feature_list.json`. Never write it in `feature.md` or `plan.md`.
- Prefer concrete repository findings over assumptions. If something was not inspected, say so.
- Write in the language of the repository's docs.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. `docs/features/<id>/feature.md`, `plan.md` and `progress.md` if present
4. The specs in the feature's `areas` (`docs/specs/<area>.md`) and any spec they list under "Related Areas" that the feature may touch
5. Product and discovery docs as needed:
   - `CONTEXT.md`
   - `docs/build-brief.md` or `docs/product-brief.md`
   - `docs/domain-model.md`
   - `docs/user-and-access-model.md`
   - `docs/technical-discovery.md`
   - `docs/mvp-scope.md`
   - `DESIGN.md` when the feature has UI or visual behavior
   - `docs/risks-and-open-questions.md`
   - `docs/adr/*.md`
6. Application files relevant to the feature: enough to identify file changes, patterns, commands and risks.

If `docs/features/feature_list.json` is missing, stop and tell the user to run `harness-starter` first. If a spec in the feature's `areas` has status `baseline in progress`, warn that the delta may miss existing behavior and suggest finishing that area with `spec-baseline` first.

## Workflow

### 1. Select The Feature

Run `python3` with the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON. Run `select delta [id]`. Report skipped drafts with incomplete dependencies.

- Dependencies must be `done` because the delta is written against the specs as they are, and the plan against the code as it is.
- If the selected feature is already `specified`, update its artifacts only when the user asks or they are stale (the specs or code changed since); otherwise report that it is ready to implement.
- Do not specify a feature that is `in_progress`, `implemented`, `blocked` or `done` unless the user explicitly asks.

### 2. Check The Size

Stop and propose a split when the feature is too broad to specify cleanly. Signals: it adds or changes requirements in many unrelated parts of a spec, needs several independent flows to verify, or `feature.md` would clearly exceed ~150 lines.

To split, run `feature-propose` in split mode (`../feature-propose/SKILL.md`): it proposes the parts, confirms them with the user and replaces the entry in `feature_list.json`. Then specify the first resulting feature.

### 3. Resolve Functional Doubts

Compare the feature's summary and motivation with the current specs and discovery docs. If the expected behavior is ambiguous in a way that changes the delta (rules, permissions, edge cases, what happens on error), ask the user **one question at a time**, giving your recommended answer. Do not ask about things the docs already settle or that are purely technical.

Non-blocking unknowns go to the "Open Questions" section instead of a question.

### 4. Write The Delta And Acceptance Criteria

Fill `docs/features/<id>/feature.md` using `references/feature-templates.md`. Keep the summary and motivation written by `feature-propose`; adjust them only if they were wrong. Use its "Impact On Specs" section as the starting point and replace it with the delta.

The delta is grouped by spec file and, inside each, by operation:

- **Added** — new requirements. Use `check-delta --next-id PREFIX` to find the next ID and allocate consecutive IDs for the batch.
- **Modified** — existing requirements, by ID, with their **full** new text and scenarios, plus a one-line note on what changes.
- **Removed** — existing requirements, by ID, with the reason.
- **New spec** — only when the feature introduces a functional area with no spec yet: name, prefix and purpose. The file is created when the feature closes.

Every added or modified requirement has at least one Given/When/Then scenario, covering the happy path and the relevant error or edge cases. Requirements describe observable behavior as it will be once built, not implementation.

Acceptance criteria list what must be true to close the feature: every scenario in the delta passes, plus the non-functional criteria that apply (performance, accessibility, security, design fidelity, persistent E2E coverage).

### 4b. Confirm The Client Summary

Write the "Client Summary" section of `feature.md`: the delta explained as if to a client who is not technical, so the user can check it says what they want before anything is built.

- 3-6 short bullets, from the point of view of someone using the product: "ahora puedes…", "antes pasaba X, ahora pasa Y", "ya no se puede…".
- No requirement IDs, class names, endpoints or technical terms; name things with the domain words of `CONTEXT.md`.
- Mention the important limits and what stays out ("de momento no…") when they could surprise the user.
- Derived only from the delta: no promises the delta does not contain.

When the feature changes anything visible in the UI, also create a sketch of how it will look, even if `DESIGN.md` already defines the style. Save it as `docs/features/<id>/sketch.html`: a self-contained static mockup (no external requests) using the `DESIGN.md` tokens and the app's real copy, showing the affected screens and their key states (default, empty, loading, error) at the relevant sizes. Base it on the current screens you can inspect; when HTML adds nothing (e.g. a tiny copy change), a short annotated description or ASCII wireframe in `sketch.md` is enough. It is a direction for review, not implementation code, and it is temporary: once approved its decisions go into the plan, and the close deletes it. Present it with the summary; feedback on it is handled like corrections to the summary.

Use [confirmation.md](references/confirmation.md) to present the summary, handle corrections and record approval. When delegated, return the written delta and summary with their revision to the orchestrator. On corrections, update both and return the revised pair before planning. Continue to step 5 only with a recorded confirmation for the current revision. Return any open functional questions to the orchestrator.

### 5. Research The Repository

Investigate how to implement the feature in this repo:

- current app and framework state,
- existing routes, screens, components, modules, tests, scripts and conventions,
- relevant data models and migrations,
- API boundaries and integrations,
- auth and permission patterns,
- verification commands available today, including persistent E2E commands when the feature has user-facing or API-flow behavior,
- gaps caused by pre-bootstrap or missing infrastructure.

Record inspected files in the plan. Do not pretend to have inspected files that do not exist.

If research shows the delta is wrong or infeasible, fix it and return to the confirmation gate before writing the plan.

### 6. Write The Plan

Create or update `docs/features/<id>/plan.md` using `references/feature-templates.md`: repository research, technical approach, expected file changes, visual design impact, durable documentation impact, ordered implementation steps and tasks, verification plan mapped to the delta's scenarios, and evidence to capture in `progress.md`.

For UI changes, use the Visual Design Impact section to identify affected screens and states, unresolved design decisions, and how the user can preview the result. When revising an open feature at the orchestrator’s explicit request, incorporate the requested changes and repeat client summary confirmation if they change `feature.md`. Record agreed visual decisions in the plan.

Keep it operational. A good default target is 80-200 lines.

### 7. Update State

- In `feature_list.json`, set the entry's `status` to `specified` and make `areas` match the specs the delta touches (including a new spec's file name).
- Append an entry to `progress.md`: date, "feature specified", open questions, next step (implement).

### 8. Quality Gate

Before finishing, check:

- Run `check-delta <id>` to verify that it can be merged. Ensure modified requirements carry their full new text. If it warns about the plan size, trim `plan.md` as the template describes.
- Every added or modified requirement has scenarios, and every scenario maps to at least one verification step in the plan.
- The client summary was confirmed by the user, matches the delta and has no technical terms.
- For visible UI changes, the sketch exists, was approved with the summary and its agreed decisions are in the plan.
- A future implementer knows exactly what to build without reading this chat; a future validator can decide pass/fail from the acceptance criteria.
- The plan names concrete files or directories where possible, and says so when paths are provisional (pre-bootstrap).
- Tasks are ordered and executable.
- Verification uses commands or manual checks that exist in the repo today. If a persistent E2E command exists and the feature changes user-visible behavior, auth, routing or API flows, the plan adds or updates focused E2E coverage or justifies why not.
- For `init.sh`, the plan states what it must do; the default rule is that it runs non-blocking startup/verification checks and never starts long-running servers.
- Non-goals prevent scope creep, and unknowns are explicit.
- `docs/specs/` was not modified, and status was written only in `feature_list.json`.

If the gate fails, revise before reporting completion.

## Delta Changes During Implementation

When the implementer hands over a needed delta change after the user approved the contract, check the current diff and decide:

- **Keeps the agreed behavior** (wording, an edge case that follows from the agreed rules, a detail the user would not decide): apply it to `feature.md` and to the plan, record it with `revision <id> --amend "<reason>"` and list it under "Decisiones del plan" in your summary. The implementer continues without asking the user.
- **Changes the agreed behavior or the approved design, or needs a user decision**: revise the delta, client summary and sketch, and stop at the contract gate for a new confirmation.

When in doubt, stop: the user's approval covers the behavior, not your interpretation of it.

## Output Summary

Report:

- selected feature id and the files written,
- delta in one line per spec (e.g. `scoring: +SCO-003, ~SCO-001`),
- the confirmed client summary,
- whether the feature looked correctly sized,
- open questions and key implementation risks,
- next suggested action: usually hand the feature to an implementation agent.
