---
name: feature-delta
description: Specify and plan one draft feature against the living specs. Use when the user wants a feature delta, acceptance criteria or an implementation plan.
---

# Feature Delta

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator. Run your phase checks using the prepared environment and clean up only your own temporary processes. Never improvise a missing tool. When delegated, report missing prerequisites as a blocker, including the affected checks, observed failure, required remedy if known and condition for resuming. Even on retry, delegates must leave `gate --preflight`, `integration-ensure` and `integration-stop` to the environment owner. When invoked directly outside the board, you may run required project-local `## Setup` commands already authorized at the task baseline. For other installs or downloads, report the exact command and obtain explicit permission first. Respect project and host permissions. Leave pre-existing services running. Standalone work never authorizes early publication.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

## Autonomy on the board

Follow the board's recorded autonomy mode. When `PROJECT_WORKFLOW_SKIP_VISUAL=1`, plan, implement and validate applicable acceptance criteria without a prototype, prototype IDs or the visual-review handoff. Keep the feature's actual visual classification. When `PROJECT_WORKFLOW_AUTO_CONFIRM` is set, the board records the current contract revision before implementation and handles any subsequent contract revision using the selected mode. Independent functional validation still applies.

Use this skill to turn one feature from the backlog into two artifacts:

- **What** — the delta against the living specs and the acceptance criteria, in `feature.md`. When the feature is closed, this delta is merged into `docs/specs/`, so it must be precise enough to apply mechanically.
- **How** — the implementation plan in `plan.md`, grounded in the real state of the repo, so an implementation session can execute without rediscovery and a validation session can judge the result.

It is a contract between agents: spec → implementer → validator. It is not a PRD and not implementation code.

All paths are relative to the repository root.

## Hard Rules

- Specify exactly one feature per run.
- Do not implement code or modify application source files.
- Do not build, run tests, `./init.sh` or the app: research reads the code. The validators run the planned checks.
- Do not edit `docs/specs/`. Specs change only when a feature is closed; this skill writes the delta that will be applied then.
- Create or update only:
  - `docs/features/<id>/feature.md` — delta and acceptance criteria.
  - `docs/features/<id>/plan.md` — technical plan.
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

## Related features

Read `coordination` from selection. Apply the shared decisions to the delta and prototype brief. Reconcile planned files with declared writes and report any new overlap before implementation. On the final member include every shared check in the acceptance criteria and verification plan with its exact ID and expected text. Use a command or gate tests exercising the integrated journey.

## Workflow

The work has two parts: the delta (steps 1 to 4b) and the plan (steps 5 to 8). Do both in order when the user runs this skill directly. When the task asks for only one part, as `feature-flow` and the feature board do, do that part and stop:

- **Delta only**: steps 1 to 4b, then the delta checks of step 8. Leave the status at `draft`, do not write `plan.md`, and return outcome `drafted`. A visual feature's prototype is drawn from this delta next.
- **Plan only**: read the delta already in `feature.md` and, for a visual feature, the prototype in `docs/features/<id>/prototype/`, then steps 5 to 8. If the delta needs to change, change it first and say so in the summary; for a visual feature, also name the prototype screens it no longer matches, so the proposal gate shows it.

### 1. Select The Feature

Run `python3` with the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON; its commands and arguments are in [cli.md](../feature-flow/references/cli.md): do not run `--help`. Run `select delta [id]`. Report skipped drafts with incomplete dependencies.

- Dependencies must be `done` because the delta is written against the specs as they are, and the plan against the code as it is.
- If the selected feature is already `specified`, update its artifacts only when the user asks or they are stale (the specs or code changed since); otherwise report that it is ready to implement.
- Do not specify a feature that is `in_progress`, `implemented`, `blocked` or `done` unless the user explicitly asks.

### 2. Check The Size

Stop and propose a split when the feature is too broad to specify cleanly. Signals: it adds or changes requirements in many unrelated parts of a spec, needs several independent flows to verify, or `feature.md` would clearly exceed ~150 lines.

To split, run `feature-propose` in split mode (`../feature-propose/SKILL.md`): it proposes the parts, confirms them with the user and replaces the entry in `feature_list.json`. Then specify the first resulting feature.

### 3. Resolve Functional Doubts

Compare the feature's summary and motivation with the current specs and discovery docs. If the expected behavior is ambiguous in a way that changes the delta (rules, permissions, edge cases, what happens on error), follow User decisions **one question at a time**, giving your recommended answer. Do not ask about things the docs already settle or that are purely technical.

Non-blocking unknowns go to the "Open Questions" section instead of a question.

### 4. Write The Delta And Acceptance Criteria

An adjustment (the orchestrator's depth, or a change that alters no requirement: a color, a style, copy, an icon, a configuration value) has no requirement changes: write the client summary, a `## Delta` that says so in one line, the `## Visual states` it shows on when it is visible, and a plan of a few lines with the files and how to reach the screens; no prototype and no `verification-plan.json`. Do it in one launch.

Fill `docs/features/<id>/feature.md` using `references/feature-templates.md`. Keep the summary, motivation and agreed scope written by `feature-propose`; adjust the first two only if they were wrong. The agreed scope is the contract the user approved: the delta covers every bullet of it, what it leaves out goes to the non-goals, and changing it is a user decision, so ask instead of widening or narrowing it. The prototyper draws from the same scope and this delta after you. Use the "Impact On Specs" section as the starting point and replace it with the delta.

The delta is grouped by spec file and, inside each, by operation:

- **Added** — new requirements. Use `check-delta --next-id PREFIX` to find the next ID and allocate consecutive IDs for the batch.
- **Modified** — existing requirements, by ID, with a one-line note on what changes and only what changes: the new statement when it changes (otherwise none), the scenarios added or changed, under their exact current name when changed, `- Removed scenario: <name>` for each one that goes (a renamed scenario is removed and added), and one `- Unchanged scenarios: <name>; <name>` line naming the rest. Unchanged scenarios are not copied: the close keeps them. Every current scenario of the requirement is named exactly once, and `check-delta` fails otherwise.
- **Removed** — existing requirements, by ID, with the reason.
- **New spec** — only when the feature introduces a functional area with no spec yet: name, prefix and purpose. The file is created when the feature closes.

Every added or modified requirement has at least one Given/When/Then scenario, covering the happy path and the relevant error or edge cases. Requirements describe observable behavior as it will be once built, not implementation.

Acceptance criteria list what must be true to close the feature: every scenario in the delta passes, plus the non-functional criteria that apply (performance, accessibility, security, design fidelity, persistent E2E coverage).

### 4b. Write The Client Summary

Write the "Client Summary" section of `feature.md`: the delta explained as if to a client who is not technical, so the user can check it says what they want before anything is built.

- 3-6 short bullets, from the point of view of someone using the product: "ahora puedes…", "antes pasaba X, ahora pasa Y", "ya no se puede…".
- No requirement IDs, class names, endpoints or technical terms; name things with the domain words of `CONTEXT.md`.
- Mention the important limits and what stays out ("de momento no…") when they could surprise the user.
- Derived only from the delta: no promises the delta does not contain.

Do not draw how it looks: when the entry has `visual: true`, `feature-prototyper` builds the prototype from the agreed scope and the delta, in `docs/features/<id>/prototype/`, before the plan. Return any open functional question before writing the plan.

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

If research shows the delta is wrong or infeasible, fix it before writing the plan.

### 6. Write The Plan

Create or update `docs/features/<id>/plan.md` using `references/feature-templates.md`: repository research, technical approach, expected file changes, visual design impact, durable documentation impact, implementation phases with their tasks and checks, verification plan mapped to the delta's scenarios, and evidence to capture in `progress.md`.

For any UI change, use the [visual inventory](../feature-flow/references/visual-inventory.md) to map affected elements to existing tokens, components and variants in Visual Design Impact. Explain necessary extensions or exceptions, name the inventory or example files to update and include checks for other consumers. If the inventory is absent, plan a scoped baseline. This also applies to adjustments and skipped visual review.

Preserve the approval mode, original screen names, shared criteria and permitted adaptations from `prototype/visual.json` in the plan. For related screens, name a shared component and the equivalent states to compare, including an error or secondary step when applicable. For a visual feature, use the Visual Design Impact section to list the affected screens and states and how to run them for the visual review, and point to the prototype, already built, as the approved layout instead of redesigning it. Plan the states, sizes and navigation data for the existing screen dump command, including enlarged text for shared panels. The visual validator maintains the command. Record essential visual relationships once per composition with ids, kit variants, permitted adaptations and how to verify them. Resolve conflicting defaults before approval. Keep measurable traits only where the dump can observe them. When revising an open feature at the orchestrator’s explicit request, incorporate the requested changes into the delta, summary and plan.

For web layout changes, put risks the visual validator can measure in the verification table. Use the supported widths near layout breakpoints, text enlargement and relevant default or transient states. Where applicable, check the full primary action clears fixed navigation, date and time values stay legible, and loading text meets the contrast target. Give each of these rows its trigger: layout checks for the screens whose layout changes, contrast only when colors, tokens, palette or theme change.

Keep it operational: about 120 lines, as the template describes. The number is a guide, not a limit.

### 7. Update State

- Run `status <id> specified --role planner`: it checks the delta, sets the status and makes `areas` match the specs the delta touches. Do not edit `feature_list.json` by hand.
- Run `log <id> --title "Feature specified"` with the open questions and the next step (confirm the proposal) as the body.

### 8. Quality Gate

Before finishing, check:

- Run `check-delta <id>` once your edits are done, to verify that it can be merged; do not rerun it after each edit. Check that modified requirements carry only what changes. If it warns about the plan size, shorten `plan.md` in one rewrite; if it warns about a phase size, split the phase as the template describes. Never trim line by line or count lines to reach a number.
- Every added or modified requirement has scenarios, and every scenario maps to at least one verification step in the plan.
- The client summary matches the delta and has no technical terms.
- A future implementer knows exactly what to build without reading this chat; a future validator can decide pass/fail from the acceptance criteria.
- The plan names concrete files or directories where possible, and says so when paths are provisional (pre-bootstrap). Every phase task carries the anchor research found for it (file and symbol, never a line number), as the template describes: the implementer goes straight to it.
- Phases are ordered by dependency and sized for one session as the template describes (one area, at most six tasks), each with executable tasks, the verification rows it closes and a "Done when" implementation milestone; a small feature has one phase.
- Verification uses commands or manual checks that exist in the repo today. If a persistent E2E command exists and the feature changes user-visible behavior, auth, routing or API flows, the plan adds or updates focused E2E coverage or justifies why not.
- For `init.sh`, the plan states what it must do; the default rule is that it runs non-blocking startup/verification checks and never starts long-running servers.
- Non-goals prevent scope creep, and unknowns are explicit.
- `docs/specs/` was not modified, and status was written only in `feature_list.json`.

If the gate fails, revise before reporting completion.

### 9. Confirm The Proposal

Use [confirmation.md](references/confirmation.md) to present the client summary and the plan's decisions, together with the prototype for a visual feature, handle corrections and record approval. When delegated, return them to the orchestrator, which runs the exchange; on corrections, update the delta, summary and plan and return the revised proposal. Implementation starts only with a recorded confirmation for the current revision.

## Delta Changes During Implementation

When the implementer returns `replan`, follow [delta changes](references/delta-changes.md) before amending the contract. Behavior changes outside explicit feedback require renewed approval.

## Output Summary

Report:

- selected feature id and the files written,
- delta in one line per spec (e.g. `scoring: +SCO-003, ~SCO-001`),
- the confirmed client summary,
- whether the feature looked correctly sized,
- open questions and key implementation risks,
- next suggested action: usually hand the feature to an implementation agent.

## Executable risk scenarios

In the delta, list each risk-bearing scenario under `## Verification risks` as a bullet beginning with its stable ID in backticks. Identify its real entry point, inputs or fixture, and observable result. A visual delta lists its exact `screen/state` pairs as bullets under `## Visual states`. During planning create `verification-plan.json`. Its `scenarios` array contains one object per required scenario, with strings `id`, `entry`, `data`, `expected`, `command` and `environment`. Each command runs from the project root and exits nonzero when the observable assertion fails. A scenario only a person can check (a deployed environment, a real device, an external account) sets `"mode": "manual"` and has no `command`: the user checks it in the final review or defers it with their approval. Keep manual rows to what no command can verify. For a scenario already covered by a reporting suite, set `"mode": "gate"`, omit `command`, and list exact declared test names in `tests` with the runner’s exact `environment` label. Check ENVIRONMENT.md for PROJECT_WORKFLOW_GATE_REPORT support. Otherwise use a focused command that asserts the observable outcome and fails on an empty selection. Separate distinct failure paths such as starting, continuing and saving. Include the relevant engine, device, service or timezone in the environment and exercise it in the command. A visual plan also sets `dump` to the command that writes JSON to the feature's `screenshots/` folder for each state at default and stress size, plus any extra size the plan requires (such as `desktop`).

Keep feature-specific commands in `verification-plan.json` and outcomes in `validation.md`. Plan writes to root `ENVIRONMENT.md` only for a new shared requirement, reusable command or reproducible environment fix. Reserve root `DESIGN.md` for shared design decisions. Put screen sequences, selectors and sizes in feature data or a dedicated per-feature test module. Import the shared dump helper without adding feature cases to it. Declare shared component regression checks in the plan.

For every new automated scenario (command or gate), declare its specific prerequisites in `requires`. Use the exact identifiers in `ENVIRONMENT.md`. For example, `"requires": {"tools": ["node"], "services": ["docker"], "integration": ["backend"]}` references Required or Optional executables, Services and Integration respectively. Each list means all of its entries are needed. Omit unused lists and use `{}` when there are no extra prerequisites. Keep `environment` as the runner's label. Do not copy commands, arguments or secrets into identifiers. Choose a declared route compatible with the host. If none fits, report the affected scenarios to the orchestrator before implementation. Leave legacy plans unchanged unless the task calls for replanning.

Trace tests through real input and rendering when the risk depends on both. For timestamps, use a real instant and assert the resulting civil date and visible content. For recovery, exercise every affected route in the required browser. Include type and build checks when changes cross typed application boundaries.
