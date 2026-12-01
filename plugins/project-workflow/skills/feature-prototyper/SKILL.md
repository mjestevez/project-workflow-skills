---
name: feature-prototyper
description: Build a small visual prototype of how one feature's screens are laid out, with the app's own assets, rendered as images for the user's approval before implementation.
---

# Feature Prototyper

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill, as a UI/UX expert, for a feature whose index entry has `visual: true`. It shows the user how the screens the feature adds or changes are laid out, so they can approve the structure before implementation: which elements each screen has, where they go, their hierarchy and their main copy. It is not a pixel-exact replica and does not cover every state and size: the implementer owns the finish, and the visual validator checks that the structure holds and that nothing looks wrong. It runs after the delta part of `feature-delta` and before its plan, from the scope agreed in `feature-propose` and that delta; the plan then points to the prototype.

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
5. The application code of the affected screens and the closest existing ones: layout, components, copy, styles, tokens and assets (images, icons, fonts).

## Workflow

### 1. Pick The Screens

List the screens the feature adds and those whose structure changes. Draw each once, in its main state, at one size: a phone (the `DESIGN.md` breakpoint, otherwise 390×844), or a desktop (1440×900) for a desktop-only web app. Add a state only when it changes the structure the user approves (an empty state that replaces the list with a message and an action); describe every other state in the notes. Do not draw text-size, theme or breakpoint variants: the implementer and the visual validator cover them.

Aim for three images and do not pass six. A feature that needs more is usually too big: say so in the summary.

### 2. Reuse What The App Has

When the app already has screens and assets, build from them: its real tokens, colors, fonts, components, icons, images and copy, so the prototype looks like the same app and the implementer can reuse what it shows. Read the existing screen's code; capture it only when that is cheap (one screenshot per changed screen, into `prototype/current/`, as a reference, never compared pixel by pixel). If the app cannot run, work from the code.

When the app has no assets for what the feature needs, create the basic ones (an illustration, an icon, a cover) in `prototype/assets/`, sized for the screen, so the implementer can ship or refine them. Say in the notes which ones are final and which are placeholders.

### 3. Build The Prototype

Write `prototype/prototype.html`: one self-contained page with no external requests and no scripts, using the real tokens, fonts (with fallbacks), components and copy, and the assets by relative path. Each screen goes in a frame of its real size, labelled with its name, with what changes marked. Draw it with care: it is small, not rough, and whatever it shows the implementer may take as is.

End with a notes section in two lists:

- **Fixed**: the structure, hierarchy, copy and assets the user approves.
- **Indicative**: what the implementer finishes following `DESIGN.md` and the existing components: exact spacing and sizes, the states and sizes not drawn (each in one line: what it shows), interactions and motion.

### 4. Render The Images

Render every frame to `prototype/NN-<screen>-<state>-<size>.png` (`01-lista-vacia-movil.png`) with a headless browser at device scale 2:

- **Web**: Playwright, or Chrome `--headless --screenshot --window-size=W,H`.
- **Native**: the same headless browser on the HTML frames; use the simulator or emulator only for the optional capture of the current screen.

Look at each image once. Fix only what is broken (overlapping, clipped or unreadable content, a missing element) in one more round at most; do not chase small differences from the current app. Run `check-visual <id> --stage design`.

## Output Summary

Return:

- `outcome`: `done`, or `blocked` with the question in `details`.
- `summary`: Spanish Markdown in a `### Prototipo` section: the screens shown, what is fixed and what is indicative, the assets reused or created, and what was rebuilt from code.
- `subject`: empty. `details`: empty unless blocked.
