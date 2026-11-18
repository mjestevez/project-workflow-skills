---
name: harness-starter
description: Prepare a repository for spec-driven work with coding agents, for new projects after product discovery and for projects that already have code. Creates AGENTS.md (with CLAUDE.md as a symlink), init.sh and an empty docs/features/feature_list.json, then delegates the functional specs to spec-baseline and, for new projects, the initial MVP backlog to feature-propose. Use when the user says to use harness-starter, prepare the repo harness, set up AGENTS.md/init.sh, or move from discovery docs (or an existing codebase) to an agent-ready repository. It must not reopen discovery, implement product code, initialize frameworks or install dependencies.
---

# Harness Starter

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

Use this skill to set up the smallest useful harness so any agent (Codex or Claude) can answer: what is this project, how does each part of it work today, how do I start it, what feature comes next, and how do I verify work.

It owns the repo-level files and orchestrates the rest:

| Piece | Owner |
|---|---|
| `AGENTS.md`, `CLAUDE.md` symlink, `init.sh`, empty `docs/features/feature_list.json` | this skill |
| `docs/specs/<area>.md` | `spec-baseline` |
| Initial backlog in `feature_list.json` and `docs/features/<id>/` | `feature-propose` (new projects only) |

To delegate, read the other skill's `SKILL.md` (`../<name>/SKILL.md`) and follow its workflow, including its confirmations with the user.

All paths are relative to the repository root.

## Working Model

- **Functional specs** (`docs/specs/<area>.md`): living documents, one per functional area. They describe how the product works **as built today**.
- **Features** (`docs/features/<id>/`): units of change. Each one states what it adds, modifies or removes from the specs (`feature.md`), how it will be built (`plan.md`) and its session log (`progress.md`).
- **Feature list** (`docs/features/feature_list.json`): index of every feature, open and closed, and the only place where feature status lives.
- Lifecycle: `feature-propose` (draft) → `feature-delta` (specified) → implementation → close: the delta is applied to the specs, the folder moves to `docs/features/archive/` and the entry becomes `done`.

## Hard Rules

- Do not implement product code, initialize frameworks, install dependencies or modify application source.
- Do not reopen product discovery unless the discovery docs are missing (new project) or contradictory enough to block the harness.
- This skill itself writes only `AGENTS.md`, the `CLAUDE.md` symlink, `init.sh` and `docs/features/feature_list.json` (as `[]` when it does not exist). Everything else is written by the delegated skills.
- `AGENTS.md` is the single source of truth for agent instructions; `CLAUDE.md` is always a symlink to it, never a separate file.
- Do not create a root `PROGRESS.md`, `ARCHITECTURE.md`, implementation plans or extra docs unless the user explicitly asks after this skill finishes.
- Keep `AGENTS.md` short and routing-oriented. It is a landing page, not an encyclopedia.
- Write generated documents in the language of the discovery docs or existing docs; ask only if there is no evidence.
- If any target file already exists, read it first and update conservatively. Do not overwrite useful human-authored content.

## Workflow

### 1. Detect The Project Type

- **New project**: no application code yet. Discovery docs are required: `CONTEXT.md`, `docs/build-brief.md` (or `docs/product-brief.md`), `docs/domain-model.md`, `docs/risks-and-open-questions.md`. If they are missing, stop and tell the user to run `build-brief` first.
- **Existing project**: application code exists (package manifests, source directories, tests). Discovery docs are optional; use them if present.

Tell the user which type you detected and confirm.

### 2. Inspect Current State

Check which target files exist (`AGENTS.md`, `CLAUDE.md`, `init.sh`, `docs/specs/`, `docs/features/feature_list.json`). In existing projects, also look for current agent instructions (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `README` sections for contributors) and for the real install, build, test and run commands (manifests, scripts, CI config).

If `CLAUDE.md` exists as a regular file, do not delete it: merge its useful content into `AGENTS.md`, show the user what was moved, and ask before replacing it with the symlink.

### 3. Write The Repo-Level Files

Using `references/artifact-templates.md`:

- `AGENTS.md`: what the project is, what to read, the working model, how to pick and resume work, how to close a feature. List only docs that exist.
- `CLAUDE.md`: `ln -s AGENTS.md CLAUDE.md` from the repo root.
- `init.sh`:
  - new project: the pre-bootstrap variant, honest about bootstrap being pending;
  - existing project: the bootstrapped variant with the commands found in the repo. Never invent commands; if a command could not be found, say so in the script and in the summary. It runs non-blocking checks and never starts long-running servers.
- `docs/features/feature_list.json`: `[]` if it does not exist.

### 4. Delegate The Specs

Run `spec-baseline`. It detects skeleton mode (new project) or as-built mode (existing project) and confirms the functional areas with the user.

In an existing project the as-built baseline may take several sessions. Continue once at least the areas are agreed and their skeletons written; the rest can be completed later with `spec-baseline` (the specs' status lines are the resume point). Say so in the summary.

### 5. Delegate The Initial Backlog (New Projects Only)

Run `feature-propose` in MVP backlog mode to turn the MVP of the build brief into `draft` features.

In an existing project, leave `feature_list.json` empty unless the user wants to register features now (then run `feature-propose` in single-request mode).

### 6. Quality Check

Before finishing, verify:

- `AGENTS.md` answers: what is the project, where the specs, features and feature list live, how to start, how to pick or resume a feature, how to verify, how to close a feature.
- `CLAUDE.md` is a symlink to `AGENTS.md` (`ls -l CLAUDE.md`).
- `init.sh` is executable (or tell the user to run `chmod +x init.sh`) and contains only real commands.
- `docs/features/feature_list.json` is valid JSON.
- The delegated skills passed their own quality gates.
- No extra files were created.

## Output Summary

Report the project type, files written, functional areas and their status, number of features registered, anything pending (areas still to baseline, commands not found), and the next step: usually `feature-delta` for the first ready feature, or `spec-baseline` to continue the baseline.

## Teaching Note

New project: `build-brief → harness-starter (spec-baseline skeletons + feature-propose MVP) → feature-delta → implementation → close`.

Existing project: `harness-starter (spec-baseline as-built) → feature-propose → feature-delta → implementation → close`.

The specs grow only as features close, so at any moment they describe the app as it really is.
