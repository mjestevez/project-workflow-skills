---
name: feature-propose
description: Register a draft feature, split an existing draft, or derive the initial MVP backlog.
---

# Feature Propose

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to turn an idea into backlog entries. It answers *what* the feature is about and *where* it fits; the precise delta and the plan come later with `feature-delta`.

All paths are relative to the repository root.

## Hard Rules

- Create or update only:
  - `docs/features/feature_list.json` — new entries, and their position in the list.
  - `docs/features/<id>/feature.md` — stub (title, id, summary, motivation, agreed scope).
  - `docs/features/<id>/progress.md` — empty log.
- Do not write deltas, requirement IDs, Given/When/Then scenarios, plans or application code. The agreed scope is plain language.
- Do not edit `docs/specs/`.
- Preserve existing entries except for reordering agreed with the user and the entry replacement and dependency updates confirmed in split mode.
- New entries always start as `draft`.
- Nothing is written before the user confirms the proposal.
- Write in the language of the repository's docs.

## Inputs To Read First

1. `AGENTS.md`
2. `docs/features/feature_list.json` (if missing, treat it as empty for analysis; create it only after proposal confirmation when `docs/features/` exists)
3. `docs/specs/*.md`
4. `CONTEXT.md`, `docs/build-brief.md` or `docs/product-brief.md`, `docs/domain-model.md` and other discovery docs as needed
5. `feature.md` of open features that look related, and `docs/features/archive/` when checking for duplicates

If `docs/specs/` does not exist, stop and tell the user to run `harness-starter` (or `spec-baseline`) first.

## Modes

- **Single request** (default): the user describes a feature or an improvement.
- **MVP backlog**: `harness-starter` delegates, or the user asks to build the initial backlog. The input is the MVP section of the build brief (and `docs/mvp-scope.md` if present); the output is the whole initial backlog.
- **Split**: `feature-delta` or the user finds an existing `draft` feature too broad. The input is that entry; its parts replace it in the list.

## Workflow

### 1. Understand The Request

Restate what the user wants and why. Use a focused interview to test whether the user, outcome, scope boundary and smallest useful slice are actually agreed. Inspect the specs and backlog early so questions build on existing evidence. Evaluate the proposal even when it sounds clear, including whether it bundles multiple outcomes, overlaps with another feature or relies on an unresolved prerequisite.

Settle whether the feature changes anything the user sees (screens, layout, copy, visual states): it decides whether a prototype is built and the result is reviewed visually. Ask when the evidence leaves it open.

Ask the most consequential open decision first, **one question at a time**. Use a concrete example when useful, explain what the answer would change, recommend an option when supported, then wait. Follow the implications of the answer before moving on. Reuse decisions already agreed. Leave exact rules and detailed edge cases for `feature-delta` unless one changes scope, slicing or dependencies now.

In MVP backlog mode, account for every agreed MVP item and interview the user about ambiguities affecting coverage, boundaries, slicing or dependencies. In split mode, resolve why the pieces stand on their own and which ones incoming dependents actually need.

### 2. Analyze Against The Specs

For each candidate feature, find:

- **Areas**: which specs it touches; whether it needs a functional area with no spec yet (it will be created by the feature's delta on close).
- **Impact**: existing requirements it would modify or remove, by ID. Flag conflicts with business rules or with known defects.
- **Duplicates**: an open or archived feature, or an existing requirement, that already covers it. If so, tell the user instead of proposing a new entry.
- **Dependencies**: open features that must be `done` first, by id.
- **Product direction**: if it changes the product's vision, users or scope beyond the brief, recommend running `build-brief` before registering it.

### 3. Size It

For a broad redesign, identify independently useful outcomes with separate contracts. Propose separate items where each can ship and be verified alone. Keep the error, recovery and responsive states of one journey together.

A feature is a coherent change to the product that touches one or a few areas, delivers user-visible or system-verifiable behavior, and can be closed with a small set of acceptance criteria. It may span more than one session, but it is not an epic.

Recommend a split when:

- the title joins several unrelated behaviors with "and" / "/" / commas;
- it needs several independent screens, endpoints, jobs or integrations to verify;
- it touches many areas, or many unrelated requirements of one area.

Each part must be a feature on its own, with dependencies between parts when one needs another. Technical bootstrap is a feature only when the repo has no runnable app yet; split it if broad.

### Related features

When several drafts share a user journey, identify the shared entry point, components, data rules and cross-feature risks before confirming the slices. Offer one initiative using [the index format](references/feature-templates.md#related-features). Keep unrelated outcomes independent. Assign each common decision to an owner, make consumers depend on the foundation where needed and choose one existing slice to finish with automated checks of the whole journey. Include shared decisions and the final checks in the affected scopes. Inspect actual source, test helpers, screen dumps, design and environment files for likely writes. Avoid adding dependencies solely for file contention.

Show the proposed members, owners, dependencies, shared files, execution batches and joint expectations together. Validate the full candidate with `check-index --candidate` before confirmation. In a read-only board interview return the drafts for the board to check. Register the confirmed group together.

### 4. Propose And Confirm

Present a table, in the proposed list order:

| Id | Title | Areas | Depends on | Impact on specs | Visual | Position |
|---|---|---|---|---|---|---|

- `id`: short kebab-case, unique across the list and the archive.
- `Impact on specs`: requirement IDs modified/removed, or "new requirements", or "new area".
- `Visual`: yes when the feature changes anything visible; it becomes the entry's `visual` field.
- `Position`: where it goes in `feature_list.json` (by default, the end; earlier only if the user wants it sooner). The list order is the preferred plan order, never a dependency system.

Run `python3` with the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON; its commands and arguments are in [cli.md](../feature-flow/references/cli.md). In split mode, find incoming dependencies with `check-index --dependents <original-id>` and show their proposed replacements. If the evidence leaves it unclear whether a dependent needs all parts or only some, resolve that choice in the interview. Preserve its other dependencies. Carry the original prerequisites over to the parts that need them. Validate the proposed full index with `check-index --candidate <json-file>` before requesting confirmation.

Below the table, give each feature its **agreed scope**: three to seven plain-language bullets with what the user can do (or the system does) when it is done, the cases that change what is built or shown (errors, empty or missing data, permissions, limits), and what stays out. For a visual feature, name the screens it adds or changes. It is the contract the planner turns into the delta and the brief the prototyper then draws from, so settle anything either would otherwise have to guess.

Summarize the agreed outcome, boundaries and slicing alongside the table. Surface any deferred decisions that can safely wait for the delta. Resolve open decisions that could change the draft entries, then adjust until the user explicitly confirms the proposal.

### 5. Register

Use the [index schema](references/feature-templates.md). For each confirmed feature, run `scaffold feature <id> --input <json-file>` with `title`, `summary`, `motivation` (with its source), `scope` (the agreed scope as Markdown bullets) and `impact`. Optional `headings` maps those section labels and `progress` to the document language.

Write the confirmed index in one replacement after creating the feature artifacts. For splits, replace the original entry and update the agreed incoming dependencies together. Keep the original folder until the replacement is ready. On resume, compare the index and generated files with the confirmed proposal before retrying.

### 6. Quality Gate

Run `check-index --folders`. Check that proposed new areas are explained and that the MVP items are covered in backlog mode.

## Output Summary

Report the registered features (id, title, position), splits or duplicates found, and the recommendation to run `build-brief` if it applies. For the first ready feature, offer both next steps:

- `feature-flow <id>` to orchestrate the full cycle autonomously (specification, implementation, independent validation and closing), retaining the required confirmation of the client summary before planning and implementation.
- `feature-delta <id>` to proceed step by step, starting with specification and planning before separately requesting implementation and validation.

Do not start either option until the user chooses it.
