---
name: harness-starter
description: Prepare a new or existing repository for spec-driven agent work with startup checks, agent instructions and initial specs.
---

# Harness Starter

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to set up the smallest useful harness so any agent (Codex or Claude) can answer: what is this project, how does each part of it work today, how do I start it, what feature comes next, and how do I verify work.

It owns the repo-level files and orchestrates the rest:

| Piece | Owner |
|---|---|
| `AGENTS.md`, `CLAUDE.md` symlink, `init.sh`, `ENVIRONMENT.md`, empty `docs/features/feature_list.json` | this skill |
| `DESIGN.md` visual inventory (UI projects only) | this skill |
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

In the Board, use its decision cards and final confirmation instead of native dialogs. During confirmed execution, skip all interview and confirmation prompts, including delegated ones.

- Do not implement product code, initialize frameworks, install dependencies or modify application source.
- Reuse approved product decisions. Ask only about contradictions or missing facts that block the harness, during the interview.
- This skill itself writes only `AGENTS.md`, the `CLAUDE.md` symlink, `init.sh`, `ENVIRONMENT.md`, `DESIGN.md` and explicitly requested images under `docs/design/concepts/` for UI projects and `docs/features/feature_list.json` (as `[]` when it does not exist). For incomplete new-project discovery, step 1 also permits restoring the three companion documents. Everything else is written by the delegated skills.
- `AGENTS.md` is the single source of truth for agent instructions; `CLAUDE.md` is always a symlink to it, never a separate file.
- Do not create a root `PROGRESS.md`, `ARCHITECTURE.md`, implementation plans or extra docs unless the user explicitly asks after this skill finishes.
- Keep `AGENTS.md` short and routing-oriented. It is a landing page, not an encyclopedia.
- Write generated documents in the language of the discovery docs or existing docs; ask only if there is no evidence.
- If any target file already exists, read it first and update conservatively. Do not overwrite useful human-authored content.

## Workflow

### 1. Detect The Project Type

- **New project**: no application code yet. Require an approved `docs/build-brief.md` or `docs/product-brief.md`. If neither exists, request `build-brief` first. If only companion documents are missing, continue the harness interview. Include the missing files in its summary. After confirmation, before scaffolding, derive only the missing `CONTEXT.md`, `docs/domain-model.md` and `docs/risks-and-open-questions.md` from the approved brief using the [discovery templates](../build-brief/references/output-documents.md). Preserve existing documents, record unknowns explicitly and never repeat discovery for missing files alone.
- **Existing project**: application code exists (package manifests, source directories, tests). Discovery docs are optional; use them if present.

Tell the user which type you detected and confirm.

### 2. Inspect Current State

Check which target files exist (`AGENTS.md`, `CLAUDE.md`, `init.sh`, `docs/specs/`, `docs/features/feature_list.json`). In existing projects, also look for current agent instructions (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `README` sections for contributors) and for the real install, build, test and run commands (manifests, scripts, CI config).

If `CLAUDE.md` exists as a regular file, do not delete it: merge its useful content into `AGENTS.md`, show the user what was moved, and ask before replacing it with the symlink.

### 3. Confirm The Harness And Write The Repo-Level Files

Before writing, settle the project type, file merges, language, startup checks, functional areas and any initial backlog decisions required by delegated skills. Include the following design decisions only for UI projects.

Review the brief, existing interface, design assets and catalog. Preserve authoritative sources. Where direction is missing, agree on the foundations and whether optional concept images are wanted. Default to written guidance alone. Offer generation only when available. Resolve tool limitations before confirmation. Use the [design guide](references/design.md) for the template and image rules.

Present one summary covering files, decisions, checks, delegated work and, for UI projects, the visual inventory and any explicitly requested concepts. A confirmed Board summary covers these decisions for this skill and its delegates. Apply only that plan without another interview. Report unexpected blockers without choosing new scope or asking follow-up questions.

For UI projects create or update `DESIGN.md` with the agreed foundations. Only when explicitly approved, use `imagegen` for one to three concepts, save them in `docs/design/concepts/` and link them with their prompts as inspiration. Do not infer approval of a generated image from approval to generate it.

Before scaffolding a UI project, establish the [visual inventory](../feature-flow/references/visual-inventory.md) in `DESIGN.md` from the existing interface or agreed brief. Preserve existing guidance and link the canonical catalog. When merging existing or custom agent instructions, include a short pointer to reuse the inventory and keep it current. Skip this for projects without a UI.

When the runner exposes case results, append actual outcomes to PROJECT_WORKFLOW_GATE_REPORT when set, using the JSONL format in the feature-flow CLI reference. Document the exact environment label in ENVIRONMENT.md. Check a passing selection, a skip and an empty filter. Never infer case success from suite exit alone. Without reporting, use focused commands that reject empty selections for risk scenarios.

Run `python3` with the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON; its commands and arguments are in [cli.md](../feature-flow/references/cli.md).

- Run `scaffold harness --summary "<project summary>" --language es|en`, or supply a prepared document with `--agents <file>` for other languages or project-specific instructions. Merge any existing agent instructions separately.
- Pass `--pre-bootstrap` for a new project or `--init <file>` with the repository's existing non-blocking verification commands. Supply an init file for languages other than Spanish or English.
- The CLI fills missing files, including an `ENVIRONMENT.md` skeleton and `.project-workflow.json` with the installed skills version, and creates the relative `CLAUDE.md` link. A project that already uses Project Workflow is brought up to date with `workflow-migrate`, not with this skill. Reconcile an existing regular `CLAUDE.md` using step 2 before running it.
- Write or update `ENVIRONMENT.md` from the manifests, scripts and CI config found in step 2, with these sections: `## Required` (one item per tool the checks need: `` `tool` >= version — check: `tool --version` ``), `## Optional` (tools that enable extra checks, and what is lost without them), `## Setup` (project-local install commands authorized at the task baseline, run only by the orchestrator during delegated work, one `` `command` `` per item with what it provides, such as `` `npm ci` `` or `` `npx playwright install chromium` ``; never system packages, `sudo` or global installs), `## Services` (processes the checks need running, such as the Docker engine or a database: `` `docker` — check: `docker info` — start: `open -a Docker` ``; the preflight runs the start command when the check fails and waits for it) `## Static checks` (the cheap commands that need no service, in order: format, lint, typecheck, build, each `` `command` ``; `gate --static` runs them before every validator and the implementer at the end of each phase), `## Integration` (how a worktree gets its own backend for the live suite: `` `start: command` ``, `` `health: command` `` that also proves the migration applied, the seed or test user, `` `stop: command` `` that removes its containers, volumes and networks (`down -v --remove-orphans`), the variable with the URL the live suite reads and, when the defaults do not fit, `start_timeout: seconds` (total deadline of `start`, default 600), `health_interval: seconds` (default 5), `health_failures: N` (failed probes in a row before it counts as down, default 2), `` logs: `command` `` and `` project: `name-{worktree}` `` (the Compose project; the board prunes only its prefix). The commands get `WORKFLOW_INTEGRATION_STATE` (a state folder outside `/tmp`), `WORKFLOW_INTEGRATION_PROJECT` and a leased `WORKFLOW_INTEGRATION_PORT`; `start` runs in its own process group, killed whole at the deadline, so it must not leave a lock to a background child; leave it out only when the project has no backend, and make the migration fail with its cause visible, or record that under Known Issues), `## Shared devices` (only when the checks drive a host-wide device that two runs cannot share, such as an iOS simulator or an Android emulator: one `` `name` `` per device, for example `` `ios-simulator` ``; every gate and `verify-handoff` on the host, from any checkout or repository, waits for the one using it), `## Presentation` (globs of the files that only change how the product looks and that no test reads, such as `` `*.css` `` or a theme folder: a change confined to them lets the orchestrator keep a functional acceptance; leave it out when unsure) and `## Known Issues` (environment problems and their fix). Each `## Required` item is a tool with a version and its version check, for the platforms that run the checks: never a test command or a tool of another platform (`powershell` on Linux). Keep host-specific paths out: the preflight (`gate --preflight`) resolves them on each host and reports what is present, missing or too old.

### 4. Delegate The Specs

Run `spec-baseline`. It detects skeleton mode (new project) or as-built mode (existing project) and confirms the functional areas with the user.

In an existing project the as-built baseline may take several sessions. Continue once at least the areas are agreed and their skeletons written; the rest can be completed later with `spec-baseline` (the specs' status lines are the resume point). Say so in the summary.

### 5. Delegate The Initial Backlog (New Projects Only)

Run `feature-propose` in MVP backlog mode to turn the MVP of the build brief into `draft` features.

In an existing project, leave `feature_list.json` empty unless the user wants to register features now (then run `feature-propose` in single-request mode).

### 6. Quality Check

Before finishing, verify:

- For a new project, verify the approved brief and its three companion documents are present.
- `AGENTS.md` answers: what is the project, where the specs, features and feature list live, how to start, how to pick or resume a feature, how to verify, how to close a feature.
- `CLAUDE.md` is a symlink to `AGENTS.md` (`ls -l CLAUDE.md`).
- `init.sh` is executable (or tell the user to run `chmod +x init.sh`) and contains only real commands.
- `docs/features/feature_list.json` is valid JSON.
- `gate --preflight` lists every tool of `ENVIRONMENT.md` as present on this host, or the user knows what to install.
- For UI projects, verify the inventory in `DESIGN.md` and the links to any approved sources and requested concepts. Skip design files entirely for non-UI projects.
- The delegated skills passed their own quality gates.
- No extra files were created.

## Output Summary

Report the project type, files written, functional areas and their status, number of features registered, anything pending (areas still to baseline, commands not found), and the next step: usually `feature-delta` for the first ready feature, or `spec-baseline` to continue the baseline.

## Teaching Note

New project: `build-brief → harness-starter (spec-baseline skeletons + feature-propose MVP) → feature-delta → implementation → close`.

Existing project: `harness-starter (spec-baseline as-built) → feature-propose → feature-delta → implementation → close`.

The specs grow only as features close, so at any moment they describe the app as it really is.

Keep Required and Optional entries to one executable per bullet, with optional `>= version`, a named `check: command` and `platform: windows`, `platform: linux` or `platform: macos` when the requirement is specific to a platform. Keep complete build and test commands in Static checks, `init.sh` or verification plans. Declare runtime availability probes in Services or Integration. Check preflight and the gate from the executor's actual environment.
