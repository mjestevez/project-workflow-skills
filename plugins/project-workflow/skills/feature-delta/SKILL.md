---
name: feature-delta
description: Specify one feature from docs/features/feature_list.json against the living functional specs and plan its implementation. Writes the delta (requirements added, modified or removed per spec, with Given/When/Then scenarios) and acceptance criteria in docs/features/<id>/feature.md, and the technical plan in docs/features/<id>/plan.md, then sets the feature to specified. Use when the user asks to specify, spec or plan a feature, write a feature delta, apply spec-driven development, or prepare work for an implementation agent. If no feature id is provided, select the first draft feature in list order whose dependencies are done.
---

# Feature Delta

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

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
  - `docs/features/<id>/progress.md` — one entry recording that the feature was specified.
  - `docs/features/feature_list.json` — only the selected entry (`status`, and `areas` if the delta touches other specs).
- Feature status lives only in `feature_list.json`. Never write it in `feature.md` or `plan.md`.
- Prefer concrete repository findings over assumptions. If something was not inspected, say so.
- Write in the language of the repository's docs.

## Inputs To Read First

1. `AGENTS.md`
2. `docs/features/feature_list.json`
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

Use a user-provided feature id when present. Otherwise choose the first feature in list order with status `draft` whose `depends_on` features are all `done`. If earlier `draft` features are skipped because of unfinished dependencies, report them.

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

- **Added** — new requirements, with the next free ID of that spec's prefix (check the spec, every open feature's delta and the archive so IDs are never reused).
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

Show the summary to the user and ask them to confirm it through an available structured user-input dialog, with options equivalent to "Confirmar y continuar" and "Revisar cambios" and support for free-text corrections. Use only a tool permitted in the current mode; prefer `request_user_input_async` when available. If no permitted dialog tool is available, ask in plain text. Wait for an explicit submitted answer; a preselected option, empty response or elapsed time is not confirmation. If they choose "Revisar cambios", collect corrections and request confirmation of the revised summary. If they correct it, fix the delta first and then the summary, so both always match. Do not begin technical implementation research or write the plan until the summary is confirmed; the earlier inspection needed to ground the delta remains required.

When running as a subagent that cannot talk to the user (e.g. inside `feature-flow`), stop here and return the delta and the client summary; the orchestrator gets the confirmation and runs you again to continue from step 5. Questions from step 3 are returned the same way.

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

If research shows the delta is wrong or not feasible as written, fix the delta (asking the user if it changes behavior) before writing the plan. The delta always leads.

### 6. Write The Plan

Create or update `docs/features/<id>/plan.md` using `references/feature-templates.md`: repository research, technical approach, expected file changes, visual design impact, durable documentation impact, ordered implementation steps and tasks, verification plan mapped to the delta's scenarios, and evidence to capture in `progress.md`.

For UI changes, use the Visual Design Impact section to identify affected screens and states, unresolved design decisions, and how the user can preview the result. When revising an open feature at the orchestrator’s explicit request, incorporate the requested changes and repeat client summary confirmation if the agreed behavior changes. Record agreed visual decisions in the plan.

Keep it operational. A good default target is 80-200 lines.

### 7. Update State

- In `feature_list.json`, set the entry's `status` to `specified` and make `areas` match the specs the delta touches (including a new spec's file name).
- Append an entry to `progress.md`: date, "feature specified", open questions, next step (implement).

### 8. Quality Gate

Before finishing, check:

- The delta could be applied to `docs/specs/` mechanically: every operation names its spec, IDs are correct and unused, modified requirements carry their full new text.
- Every added or modified requirement has scenarios, and every scenario maps to at least one verification step in the plan.
- The client summary was confirmed by the user, matches the delta and has no technical terms.
- A future implementer knows exactly what to build without reading this chat; a future validator can decide pass/fail from the acceptance criteria.
- The plan names concrete files or directories where possible, and says so when paths are provisional (pre-bootstrap).
- Tasks are ordered and executable.
- Verification uses commands or manual checks that exist in the repo today. If a persistent E2E command exists and the feature changes user-visible behavior, auth, routing or API flows, the plan adds or updates focused E2E coverage or justifies why not.
- For `init.sh`, the plan states what it must do; the default rule is that it runs non-blocking startup/verification checks and never starts long-running servers.
- Non-goals prevent scope creep, and unknowns are explicit.
- `docs/specs/` was not modified, and status was written only in `feature_list.json`.

If the gate fails, revise before reporting completion.

## Output Summary

Report:

- selected feature id and the files written,
- delta in one line per spec (e.g. `scoring: +SCO-003, ~SCO-001`),
- the confirmed client summary,
- whether the feature looked correctly sized,
- open questions and key implementation risks,
- next suggested action: usually hand the feature to an implementation agent.
