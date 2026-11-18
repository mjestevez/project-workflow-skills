---
name: feature-propose
description: Propose one or more new features and register them in docs/features/feature_list.json as draft. Analyzes the request against the living specs (affected areas, requirements it changes, duplicates, dependencies on open features), recommends splitting it when too broad, confirms id, title, areas, dependencies and list position with the user, and creates each feature's folder with feature.md (summary and motivation) and an empty progress.md. Also derives the initial MVP backlog from the build brief when harness-starter delegates it. Use when the user wants to add, propose or note down a new feature, evolve the product, or split a feature. It never writes deltas, plans or code.
---

# Feature Propose

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

Use this skill to turn an idea into backlog entries. It answers *what* the feature is about and *where* it fits; the precise delta and the plan come later with `feature-delta`.

All paths are relative to the repository root.

## Hard Rules

- Create or update only:
  - `docs/features/feature_list.json` — new entries, and their position in the list.
  - `docs/features/<id>/feature.md` — stub (title, id, summary, motivation).
  - `docs/features/<id>/progress.md` — empty log.
- Do not write deltas, acceptance criteria, plans or application code.
- Do not edit `docs/specs/`.
- Do not change existing entries, except reordering when the user agrees to a position, or replacing an entry with its split parts when the user asked to split it.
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

Restate what the user wants and why in two or three sentences. If the goal or the expected behavior is unclear in a way that changes where the feature fits, ask **one question at a time** with your recommended answer. Do not go into details that belong to the delta (exact rules, edge cases): those are for `feature-delta`.

In MVP backlog mode, take every MVP item from the brief; ask only when an item is ambiguous enough to change the slicing.

### 2. Analyze Against The Specs

For each candidate feature, find:

- **Areas**: which specs it touches; whether it needs a functional area with no spec yet (it will be created by the feature's delta on close).
- **Impact**: existing requirements it would modify or remove, by ID. Flag conflicts with business rules or with known defects.
- **Duplicates**: an open or archived feature, or an existing requirement, that already covers it. If so, tell the user instead of proposing a new entry.
- **Dependencies**: open features that must be `done` first, by id.
- **Product direction**: if it changes the product's vision, users or scope beyond the brief, recommend running `build-brief` before registering it.

### 3. Size It

A feature is a coherent change to the product that touches one or a few areas, delivers user-visible or system-verifiable behavior, and can be closed with a small set of acceptance criteria. It may span more than one session, but it is not an epic.

Recommend a split when:

- the title joins several unrelated behaviors with "and" / "/" / commas;
- it needs several independent screens, endpoints, jobs or integrations to verify;
- it touches many areas, or many unrelated requirements of one area.

Each part must be a feature on its own, with dependencies between parts when one needs another. Technical bootstrap is a feature only when the repo has no runnable app yet; split it if broad.

### 4. Propose And Confirm

Present a table, in the proposed list order:

| Id | Title | Areas | Depends on | Impact on specs | Position |
|---|---|---|---|---|---|

- `id`: short kebab-case, unique across the list and the archive.
- `Impact on specs`: requirement IDs modified/removed, or "new requirements", or "new area".
- `Position`: where it goes in `feature_list.json` (by default, the end; earlier only if the user wants it sooner). The list order is the preferred plan order, never a dependency system.

Adjust until the user confirms.

### 5. Register

Using `references/feature-templates.md`:

- add each entry to `feature_list.json` with status `draft` at the agreed position (in split mode, replace the original entry and move its folder content into the first part if useful; tell the user);
- create `docs/features/<id>/feature.md` with summary and motivation (cite the source: the user's request, a brief section, a known defect, an ADR);
- create `docs/features/<id>/progress.md` with no entries.

### 6. Quality Gate

- `feature_list.json` is valid JSON; every entry has `id`, `title`, `areas`, `depends_on`, `status`, `path`, `created`, `closed`.
- Ids are unique across the list and the archive; every new entry's folder exists with `feature.md` and `progress.md`.
- Every `areas` value is an existing spec file name or a new area named in the motivation; every `depends_on` id exists, is not itself and creates no cycle.
- In MVP backlog mode, every MVP item of the brief is covered by at least one feature.
- Nothing outside the allowed files changed.

## Output Summary

Report the registered features (id, title, position), splits or duplicates found, and the recommendation to run `build-brief` if it applies. For the first ready feature, offer both next steps:

- `feature-flow <id>` to orchestrate the full cycle autonomously (specification, implementation, independent validation and closing), retaining the required confirmation of the client summary before planning and implementation.
- `feature-delta <id>` to proceed step by step, starting with specification and planning before separately requesting implementation and validation.

Do not start either option until the user chooses it.
