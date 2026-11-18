# Harness Artifact Templates

Templates for the repo-level files this skill owns. Adapt content to the repository's docs and write it in their language. Keep the generated files concise. All paths are relative to the repository root.

## `AGENTS.md`

Purpose: short landing page for any agent. `CLAUDE.md` is a symlink to this file.

```md
# Project Agent Instructions

This repository contains [one-sentence project summary].

`AGENTS.md` is the single source of truth for agent instructions. `CLAUDE.md` is a symlink to it: edit only `AGENTS.md`.

## Read First

<!-- List only docs that exist in the repo. -->

- `CONTEXT.md` — domain language.
- `docs/build-brief.md` — product goals and MVP.
- `docs/domain-model.md` — core entities, relationships and states.
- `docs/specs/` — how each functional area of the app works today.

Read only when relevant:

- `docs/risks-and-open-questions.md` — current risks and unresolved questions.
- `docs/technical-discovery.md` — when touching stack, integrations, deployment or operations.
- `DESIGN.md` — when touching the user interface.
- `docs/adr/` — when a decision might contradict an accepted one.

## Working Model

- `docs/specs/<area>.md` — living functional specs. They describe the app **as built**. After the initial baseline is created or completed with `spec-baseline`, requirements are only added, changed or removed by closing a feature.
- `docs/features/feature_list.json` — index of every feature, open and closed, and the only source of feature status. Its order is the preferred plan order.
- `docs/features/<feature-id>/` — one folder per open feature:
  - `feature.md` — summary, delta against the specs and acceptance criteria.
  - `plan.md` — technical plan.
  - `progress.md` — session log to pause and resume the feature.
- `docs/features/archive/<feature-id>/` — closed features.

Feature status (only in `feature_list.json`): `draft` → `specified` → `in_progress` → `implemented` → `done`, or `blocked` at any point.

Skills for each step (installed Project Workflow plugin):

- `spec-baseline` — create or complete the specs (from discovery docs or from existing code).
- `feature-propose` — analyze a new idea against the specs and register it as `draft`.
- `feature-delta` — write the delta, acceptance criteria and plan; sets `specified`.
- `feature-implementer` — implement and self-verify; sets `implemented`.
- `feature-validator` — independent verdict: `accept` / `revise` / `block`.
- `feature-flow` — orchestrate the three roles and close the feature on `accept`.

## Startup Workflow

Before writing code:

1. Confirm the working directory with `pwd`.
2. Read `docs/features/feature_list.json`.
3. If a feature is `in_progress`, resume it: read its `feature.md`, `plan.md` and the last entry of its `progress.md`.
4. Otherwise pick the first feature in list order that is ready: status `specified` and every `depends_on` id `done`. If the first ready one is still `draft`, write its delta first with `feature-delta`.
5. Read the specs listed in the feature's `areas`.
6. Run `./init.sh`. If baseline verification fails, establish its cause and record evidence. Fix in-scope regressions; consult the user before unrelated repairs. Under the applicable verification policy, demonstrated unrelated failures may remain if feature verification is still adequate.

## Working Rules

- Work on one feature at a time. At most one feature is `in_progress`.
- Stay inside the feature's delta and consult the user before including unrelated fixes; record authorized deviations in `progress.md`.
- Do not edit `docs/specs/` while implementing. If the delta turns out wrong, update the delta in `feature.md` and note why in `progress.md`.
- Do not silently change acceptance criteria during implementation.
- Keep durable state in the repo, not in chat summaries.

## Closing A Feature

A feature is closed only after an independent validator returns `accept` (`feature-validator`). After the initial baseline, closing is the only moment `docs/specs/` changes. Follow the installed `feature-flow` skill and its closing reference:

1. Save the validation record as `validation.md` in the feature folder.
2. Apply the delta to each affected spec (add, modify or remove requirements; create new specs it declares) and add a row to each spec's history.
3. Move the folder to `docs/features/archive/<feature-id>/` and set the entry to `done` in `feature_list.json`.
4. Create or amend the task commit, run final checks and follow the applicable Git delivery policy. Delegated roles do not commit or push.

## End Of Session

Before ending a session, append an entry to the active feature's `progress.md` (what was done, what ran, what failed, next step) and update its status in `feature_list.json` if it changed. Leave the repo ready for `./init.sh`.
```

## `CLAUDE.md`

Never write content into it. Create it from the repo root with:

```bash
ln -s AGENTS.md CLAUDE.md
```

## `init.sh`

Purpose: canonical start/verification path. Use a real script once the stack exists; use the pre-bootstrap version if it does not.

### Pre-bootstrap variant

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "Repository: $(pwd)"
echo "Harness status: pre-bootstrap"
echo "Application stack is not initialized yet."
echo "Next step: specify and implement the bootstrap feature under docs/features/."
echo "Expected future commands should be recorded here after bootstrap."
```

### Bootstrapped variant

```bash
#!/usr/bin/env bash
set -euo pipefail

INSTALL_CMD="[replace]"
VERIFY_CMD="[replace]"
START_CMD="[replace]"

echo "Repository: $(pwd)"
echo "Installing dependencies..."
$INSTALL_CMD

echo "Running baseline verification..."
$VERIFY_CMD

echo "Startup command: $START_CMD"

```

## `docs/features/feature_list.json`

Create it empty when it does not exist:

```json
[]
```

Its schema and rules belong to `feature-propose` (`../feature-propose/references/feature-templates.md`). The spec template belongs to `spec-baseline` (`../spec-baseline/references/spec-template.md`).
