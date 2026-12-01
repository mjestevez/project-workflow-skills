---
name: feature-prototyper
description: Build a faithful visual prototype of one feature's UI change from its agreed scope, rendered as images for the user's approval before implementation.
---

# Feature Prototyper

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill, as a UI/UX expert, for a feature whose index entry has `visual: true`. It shows the user how the product will look once the feature is built, close enough to the real app that the user can approve it and the visual validator can later compare the implementation with it. It runs after the delta part of `feature-delta` and before its plan, from the scope agreed in `feature-propose` and that delta; the plan then points to the prototype as the visual target.

All paths are relative to the repository root.

## Role Boundary

- Write only `docs/features/<id>/prototype/`. Do not edit application code, `docs/specs/`, `feature.md`, `plan.md`, `progress.md` or `feature_list.json`.
- Show the agreed scope; do not add behavior. If the scope leaves a visible decision open that changes what the user approves (which screen, what happens on error), return `blocked` with the question in Spanish.
- Follow `DESIGN.md`. If it is missing or does not cover what the feature needs, say so in the summary and follow the closest existing screens.
- Leave every process you start stopped when you finish.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select flow <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `docs/features/<id>/feature.md`: summary, motivation and, above all, the **Agreed Scope**, which names what the user can do, the cases that matter and the screens, and the delta with its scenarios; `plan.md` does not exist yet. Also the last `progress.md` entry.
4. `DESIGN.md`, `CONTEXT.md` and `docs/design/` when present.
5. The application code of the affected screens: layout, components, copy, styles and tokens.

## Workflow

### 1. Scope The Screens

From the agreed scope, list the screens the feature adds or changes, the states each needs (default, empty, loading, error, long or missing data, disabled, permissions) and the sizes that matter: the breakpoints of `DESIGN.md`, otherwise a phone (390×844) and, for web, a desktop (1440×900). Keep it to what the user must approve.

### 2. Capture The Current Screens

Run the app as `AGENTS.md`, `init.sh` or the README say, with seed or fixture data, on a free port, and capture each affected screen as it is today into `prototype/current/`:

- **Web**: a headless browser at each size (Playwright, or Chrome `--headless --screenshot --window-size=W,H`).
- **iOS**: the simulator (`xcrun simctl io booted screenshot`).
- **Android**: the emulator (`adb exec-out screencap -p`).

If the app cannot run, read the screens' code and say in the summary that the base was rebuilt from code. A new screen with no predecessor starts from its closest neighbours.

### 3. Build The Prototype

Write `prototype/prototype.html`: one self-contained page with no external requests and no scripts, using the app's real tokens, fonts (with fallbacks), components, spacing and copy. On web, inline the app's own CSS where it helps. On native, match the captured screens' measurements. Show each screen and state in a frame of its real size, labelled with its name, and mark what changes. End with a short notes section: the decisions you took and what is still approximate.

### 4. Render The Images

Render every frame to `prototype/NN-<screen>-<state>-<size>.png` (`01-lista-vacia-movil.png`) with a headless browser at device scale 2. Put each image beside its capture in `current/` and fix what differs without a reason: the prototype must look like the same app. These names are what the visual validator captures again from the implementation.

## Output Summary

Return:

- `outcome`: `done`, or `blocked` with the question in `details`.
- `summary`: Spanish Markdown in a `### Prototipo` section: the screens, states and sizes shown, the design decisions taken, and what is approximate or rebuilt from code.
- `subject`: empty. `details`: empty unless blocked.
