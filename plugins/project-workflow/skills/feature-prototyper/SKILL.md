---
name: feature-prototyper
description: Build a small interactive HTML prototype of only the screens and states one feature adds or changes, with the app's own assets and element ids shared with the implementation, for the user's approval before implementation.
---

# Feature Prototyper

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator. Run your phase checks using the prepared environment and clean up only your own temporary processes. Never improvise a missing tool. When delegated, report missing prerequisites as a blocker, including the affected checks, observed failure, required remedy if known and condition for resuming. Even on retry, delegates must leave `gate --preflight`, `integration-ensure` and `integration-stop` to the environment owner. When invoked directly outside the board, you may run required project-local `## Setup` commands already authorized at the task baseline. For other installs or downloads, report the exact command and obtain explicit permission first. Respect project and host permissions. Leave pre-existing services running. Standalone work never authorizes early publication.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

After the delta and before the plan, design only the changed screens and states for user approval. Declare the approval mode and follow its scope for composition, hierarchy, grouping, category identity, icons, status signals and action prominence. Preserve intent across sizes and themes.

Use one interactive HTML page. The implementer and visual validator receive its outline and render selected frames locally.

All paths are relative to the repository root.

## Role Boundary

- Write only `docs/features/<id>/prototype/`. Do not edit application code, `docs/specs/`, `feature.md`, `plan.md`, `progress.md` or `feature_list.json`.
- Show the agreed scope; do not add behavior. If the scope leaves a visible decision open that changes what the user approves (which screen, what happens on error), return `blocked` with the question in Spanish.
- Follow the [visual inventory](../feature-flow/references/visual-inventory.md) in `DESIGN.md`. Name the reused components and variants in the prototype notes. Mark gaps as proposals and explain why existing options fall short. Leave the inventory unchanged. If it is missing or does not cover what the feature needs, say so in the summary and follow the closest existing screens.
- Never capture the prototype as a reference. Use existing synthetic captures or the prepared local project capture tooling for the original screens. Keep temporary output outside the checkout. Clean up your temporary processes when you finish.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select flow <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `context <id> --role prototyper` from the workflow CLI: the summary and, above all, the **Agreed Scope** of `feature.md`, which names what the user can do, the cases that matter and the screens, the delta with its scenarios, the client summary, the last `progress.md` entry and the touched specs. `plan.md` does not exist yet. Do not read those files again.
4. `DESIGN.md`, `CONTEXT.md` and `docs/design/` when present. Read their text; open a design image only when no text covers what you need, once.
5. The application code of the affected screens and the closest existing ones: layout, components, copy, styles, tokens and asset names (images, icons, fonts). Search first and read by range; never read a file twice.

## Workflow

### 1. Bound The Prototype

List the screens the feature adds and those whose structure changes, and for each one the states the agreed scope and the delta name (empty, filled, error, a choice made…). That is the whole prototype: no other screens of the app, no navigation outside the feature, no states nobody asked for. Where the feature starts from or leads to another screen, show a disabled control labelled with its destination instead of drawing it.

Aim for three screens and do not pass six. A feature that needs more is usually too big: say so in the summary. Do not draw text-size, theme or breakpoint variants: the implementer and the visual validator cover them.

### 2. Reuse What The App Has

Build from what the app has: its real tokens, colors, fonts, components, icons, images and copy, so the prototype looks like the same app and the implementer can reuse what it shows. Write `prototype/visual.json` following [approval modes and references](../feature-flow/references/visual-review.md#approval-modes-and-project-references). Prefer project mode. Inspect the chosen original screens and their code. State the mode, sources, approval scope and any missing evidence in the summary and HTML notes.

When the app has no assets for what the feature needs, create the basic ones (an illustration, an icon, a cover) in `prototype/assets/`, sized for the screen, so the implementer can ship or refine them. Say in the notes which ones are final and which are placeholders. Assets are the only image files in `prototype/`.

### 3. Build The Prototype

In the existing notes describe how shared panels, long labels and fixed controls adapt to narrow widths and enlarged text. State which actions must remain reachable across the affected states.

Write `prototype/prototype.html`: one self-contained page with no external requests, using the real tokens, fonts (with fallbacks), components and copy, and the assets by relative path (`assets/portada.png`), never inlined as `data:` URIs. Keep it small and readable: plain HTML and CSS, one short inline script, no frameworks and no generated or minified markup; it should stay under 60 KB.

- **Frames.** One `<section data-screen="<screen>" data-state="<state>">` per screen and state, at its real size (a phone at the `DESIGN.md` breakpoint, otherwise 390×844; 1440×900 for a desktop-only web app), labelled with its name. Mark what the feature changes.
- **Navigation.** A bar at the top lists every screen and state and shows one frame at a time. Controls inside a frame that change the state or screen (a tap on “Empezar”, choosing a color) switch to the frame they lead to, so the user can walk the feature's flow. Keep it to an inline script that only toggles frames: no data, storage or network.
- **Element ids.** Fix only what the feature adds, changes or moves. The app's existing elements you draw around it for context (a navigation bar, the other tabs) get no `data-id` and are not fixed: the feature does not touch them, so neither the implementer nor the visual validator has anything to do with them. Give every element the notes call fixed a `data-id` that names its screen, area and role in the app's identifier style (`preparacion.pie.empezar`, `catalogo.tarjeta.catan.portada`). The same element keeps its id in every state. These ids are the contract: the implementer uses them as the accessibility identifier (native) or `data-testid` (web), and the visual validator looks them up in the real screens.
- **Notes.** End with a `<section id="notes">` in two lists:
  - **Fixed**: per screen and state, the `data-id`s of what the feature adds, changes or moves, in reading order with their copy, the hierarchy and the assets the user approves. Copy that must appear word for word goes in the element itself with `data-copy` (`<p data-id="agenda.aviso" data-copy>Hora prevista ya pasada</p>`), only in the states where it shows: `check-visual` compares it with the real screen, so a message that appears in one state only is drawn in that state only. When the delta's scenarios quote a message for the same element, use that exact text. For an element that only shows with certain data (an allergen list, a second session), add `data-fixture` with the data the screen dump needs to reach it (`data-fixture="food with one family allergen"`).
    State essential visual relationships once per composition, by id. For a few invariants measurable by the project's dump command across all sizes and themes, optionally add `data-fidelity="accent:feeding group:joined"` on the fixed element. Use unique space-separated `key:value` pairs (lowercase slugs), never pixels or raw colors. Leave other checks to visual comparison.
  - **Indicative**: what the implementer finishes following `DESIGN.md` and the existing components: exact spacing and sizes, the sizes not drawn, interactions and motion.

For a wireframe label placeholder styling explicitly. For visual and project modes render the intended finish.

Run `check-visual <id> --stage design`, fix its `problems` (no frames or ids, states that differ from the delta's `## Visual states`) and look at its warnings and the inventory it returns.

## Output Summary

Return:

- `outcome`: `done`, or `blocked` with the question in `details`.
- `summary`: Spanish Markdown in a `### Prototipo` section: the screens and states shown and how to move between them, what is fixed and what is indicative, the assets reused or created, and what was rebuilt from code.
- `subject`: empty. `details`: empty unless blocked.
