---
name: spec-baseline
description: Create or complete living functional specs for a project from discovery documents or existing code.
---

# Spec Baseline

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to create the starting point of the living specs: the documents that explain how each functional area of the product works **as built**. From then on, specs only change by closing features (their deltas are merged into the specs).

All paths are relative to the repository root.

## Hard Rules

- Create or update only `docs/specs/<area>.md`.
- Do not write features, plans, `feature_list.json` or application code.
- Requirements describe behavior that exists **today**. Without code, no requirements are written. With code, each requirement carries evidence in the code.
- Never record a suspected bug as a requirement: ask, and if it is a defect, list it under "Known Defects".
- If a spec already exists, read it first and update conservatively. Do not overwrite human-authored content; never renumber existing requirement IDs.
- Write in the language of the repository's docs; if there are none, ask.

## Inputs To Read First

1. `AGENTS.md` if present.
2. Discovery docs if present: `CONTEXT.md`, `docs/build-brief.md` or `docs/product-brief.md`, `docs/domain-model.md`, `docs/user-and-access-model.md`, `docs/technical-discovery.md`, `docs/mvp-scope.md`, `docs/risks-and-open-questions.md`, `docs/adr/*.md`.
3. Existing `docs/specs/*.md`.
4. With code: the application source, enough to map its surface (see step 2).

If there is neither code nor discovery docs, stop and tell the user to run `build-brief` first.

## Workflow

### 1. Detect The Mode

- **Skeleton mode**: there is no application code (or the user says to ignore it).
- **As-built mode**: there is application code. Signals: package manifests (`package.json`, `build.gradle(.kts)`, `pubspec.yaml`, `Podfile`, `Package.swift`, `pyproject.toml`, `pom.xml`…), source directories, tests.

If the specs already exist with status `baseline in progress`, resume: continue with the first area still marked `baseline in progress` (areas already filled are `active`).

### 2. Map The Surface (As-Built Mode Only)

Build an inventory of what the product exposes before grouping it: screens and routes, API endpoints, jobs and schedulers, events and queues, data models and their states, roles and permission checks, integrations with third parties, configuration flags that change behavior. Note `file:line` for each. Keep the inventory in your working context; it is not a deliverable.

For large repos, delegate the inventory to a read-only subagent per top-level module when available, and keep only its summary.

### 3. Propose The Functional Areas

Group the product into functional areas. An area is a part of the product a person would explain on its own ("how scoring works", "how game modules work"), not a technical layer ("API", "database") and not a single screen.

- Sources: the domain model and brief (both modes) and the inventory (as-built mode). Every inventory item must belong to an area.
- Each area gets a short kebab-case file name and a short uppercase prefix for requirement IDs (e.g. `scoring.md` → `SCO`).
- Prefer a handful of cohesive areas over many tiny ones. If two candidate areas always change together, merge them.

Present the areas (name, prefix, one-line purpose and, in as-built mode, the main inventory items each one covers) and confirm before writing.

### 4. Write The Skeletons

Create every `docs/specs/<area>.md` from `references/spec-template.md`: purpose, domain concepts, business rules agreed in discovery, related areas, empty history.

- Skeleton mode: status `no requirements implemented yet`; the requirements section keeps the empty marker. **Done** — go to step 6.
- As-built mode: status `baseline in progress`; continue with step 5.

### 5. Fill Each Area From The Code (As-Built Mode)

For existing permission, recovery and navigation rules, cite the observable invariant and a representative test when one exists. Flag untested boundaries without inventing requirements.

Work one area at a time, in the order agreed with the user. For each area:

1. **Draft requirements** from the code: what the system does, as observable behavior. Each requirement gets the next ID of the prefix, one or more Given/When/Then scenarios (happy path, errors, limits that the code enforces), and an `Evidence` line with `file:line` references. Do not list the tests in the spec: when an existing test covers the requirement, rename it to start with the requirement ID (or leave that to `workflow-migrate`'s renaming step).
2. **Interview** the user one question at a time, giving your reading of the code and a recommended answer. Ask only what the code cannot settle:
   - intent or defect: behavior that looks wrong or inconsistent;
   - gaps: cases the code does not handle (what *should* happen is not a requirement yet — record it as an open question or a candidate feature);
   - business rules that live outside the code (manual processes, client agreements);
   - naming: domain terms that differ between code and docs.
3. **Write** the requirements, the known defects (with evidence and, if the user wants them fixed, a note to propose them as features with `feature-propose`) and the open questions.
4. Set the area's status to `active` and tell the user which area comes next. If the session must stop, the statuses in the specs are the resume point.

Do not invent requirements for behavior you could not trace in the code. If a part was not inspected, say so in the spec's open questions.

### 6. Quality Gate

Before finishing (or before pausing in as-built mode), check:

- Every spec has a unique prefix, a purpose and a valid status.
- In skeleton mode, no spec has requirements.
- In as-built mode, every requirement in an `active` area has scenarios and evidence; every inventory item belongs to an area; suspected bugs are under "Known Defects", not requirements.
- Requirement IDs are unique within each spec and follow its prefix.
- Only files under `docs/specs/` were created or changed.

## Output Summary

Report the mode, the areas with their prefix and status, the number of requirements and known defects per area (as-built mode), open questions, and the next step: the next area to fill, or `feature-propose` to start the backlog.
