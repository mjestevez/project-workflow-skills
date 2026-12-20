# Visual Review

A feature is visual when its index entry has `visual: true`, agreed in `feature-propose`. A visual feature gets a prototype before implementation and a visual validation after it.

## Approval modes and project references

For every new prototype write `prototype/visual.json` beside the HTML. Use these modes:

- `project` by default in an existing app. The user approves structure and finish against actual project screens, with the named kit variants, colors, type, icons, spacing and interaction states. Capture one or two relevant existing screens at the default viewport with synthetic data or reuse current project captures. Use approved project tooling only. Record the screen, state, theme, viewport and revision in `source`. Keep PNGs under `prototype/assets/`. Never use private data or a render of the prototype as a reference.
- `visual` for a new design or when a real reference is unavailable. The rendered prototype sets structure and finish. Explain a missing reference before approval. A specifically required reference cannot be silently dropped.
- `wireframe` only for an explicitly structural review. Approval covers flow, hierarchy and copy. Derive finish from the kit and named project references. Do not copy placeholder colors or claim approval of appearance.

Example for a family of registration forms:

```json
{"mode":"project","references":[
  {"source":"Pañal · inicio · claro · 390 × 844 · e32d95e","image":"assets/diaper.png",
   "frames":["actividad/inicio","salud/selector"],"criteria":"Selector de categoría, título y acción principal"}
]}
```

Each frame belongs to exactly one reference in project mode. Other modes can omit references. Use stable PNG names with letters, digits, underscores or hyphens. Explain the scope in the HTML notes and approval message. Keep the existing prototype and approval intact for legacy work without this file. Changes to the mode, HTML or references require a new design review.

## Before implementation: prototype with the proposal

The planner (`feature-delta`) writes the delta and client summary first. The prototyper (`feature-prototyper`) then builds an interactive HTML prototype of only the screens and states the feature adds or changes, with the app's own assets, in `docs/features/<id>/prototype/` (`prototype.html` with a frame per screen and state, a `data-id` on every fixed element and its notes on what is fixed and what is indicative; no images besides its `assets/`), from the agreed scope and that delta, and the planner writes the plan last, pointing to the prototype. Run `check-visual <id> --stage design` before asking.

- Present the client summary, the plan's decisions and the prototype together: the prototype as its page for the user to open and move through (the board's Prototipo tab, or the file path to open in a browser), never as rendered images, with its notes on what is approximate. Offer “Confirmar y continuar” and “Revisar cambios”, with free-text feedback, following [confirmation.md](../../feature-delta/references/confirmation.md).
- Send feedback through the same order, planner (delta), prototyper and planner (plan), each updating only what the feedback changes; present everything again when all three are back.
- Record the pending review before asking and the approved revision afterwards in `progress.md`. Approval follows the declared mode. Include the reference paths and what remains indicative. Preserve essential decisions and allowed adaptations in the plan after close.

## After implementation: two validators

The validator (`feature-validator`) reviews the implementation first; only after its `accept` does the visual validator (`feature-visual-validator`) review the screens, each in a fresh session, so the screens are not judged on code that still fails. The visual validator reuses a complete run with a matching precheck fingerprint or runs the project's [screen dump command](#screen-dumps) once, takes the measured findings from `verify-handoff <id> --actor visual` (the same as `check-visual <id> --stage implementation`, recorded with the dumps), checks structure, integrity, legibility, coverage and fidelity within eight images including references, and returns `accept` (no blocking finding), `polish` or `block`; suggestions never fail the review. Save its record as `docs/features/<id>/visual-review.md`; `check-visual <id> --stage implementation` checks it, the dumps and the captures.

1. Any `block` stops the feature. Otherwise a `revise` from the validator or a `polish` from the visual validator sends its repair brief to the implementer, then the validator runs the standard gate and rechecks the affected behavior before visual review. Give each validator the findings of its last round and the files the repair changed.
2. How many rounds is the orchestrator's call ([orchestrator.md](orchestrator.md), Repairs): after three rounds in one category or the same finding returning twice it asks the user, and may take the feature to the final review with the findings for the user to decide.
3. In the final review, show the validator's summary, the visual review, the prototype's page and the final captures ([Final captures](#final-captures)): distinguish measured results from sampled fidelity, adaptations and gaps. The user judges the finish. Offer “Aprobar y cerrar” and “Pedir ajustes” with free-text feedback, and record the decision in `progress.md`. Adjustments go back to the implementer, the gate and then to the validators in order, each rechecking only the adjustments and the files they changed, not the whole feature; a change to the agreed behavior or the approved prototype goes back to the planner and the proposal gate.
4. On resume, reuse a validator verdict and a visual review only if they still match the implementation.

## Screen dumps

A visual project has one screen dump command. The visual validator creates and maintains it. When available the implementer runs it for geometry and fidelity before delivery. The visual validator independently checks the outputs and regenerates any stale or incomplete set. Keep it out of the test suite and the gate (`init.sh`), and out of the scenarios of `verification-plan.json`. In one run it reaches every frame of the current prototype (each `data-screen` and `data-state`) through launch arguments or fixtures, at the default size and at the stress size (the largest text size on native, the narrowest supported width on web), plus any extra size the plan requires (for example `desktop` on web), and writes into `docs/features/<id>/screenshots/`, per screen, state and size:

- `NN-<screen>-<state>[-<size>].json` (no suffix for `default`), the dump;
- the same name with `.png`, the capture, sampled within each role’s image budget; the user sees them all in the final review ([Final captures](#final-captures)).

For elements with approved `data-fidelity`, include a `fidelity` object on the leaf, e.g. `{"accent":"feeding","group":"joined"}`. Derive observations independently from the rendered UI. Resolve computed backgrounds against active theme tokens, inspect shared borders and separators, measure action width relative to its content area. Never copy expected values or infer them from element names. Specify project selectors and token mappings in fixture data. Missing or unequal traits produce findings. Older designs need no new fields.

The dump lists the leaf elements on screen (texts, images, controls; no containers) in reading order:

```json
{"screen": "captura", "state": "lista", "size": "default",
 "viewport": {"width": 390, "height": 844},
 "elements": [{"id": "captura.pie.anadir", "label": "Añadir", "frame": [16, 780, 358, 48], "truncated": false}]}
```

`id` is the accessibility identifier (`data-testid` on web), `frame` is `[x, y, width, height]` in points on screen, `size` is `default`, `stress` or the plan's extra size name (lowercase, such as `desktop`; every frame needs `default` and `stress`, an extra size is checked the same way except for element order), elements the layout hides at that size are left out or given a zero width or height (they count as absent), and `truncated` is true when the platform reports clipped text. Build it with the platform's UI test tooling: an XCUITest that walks the states and writes `XCUIElement` identifiers, labels and frames on iOS, an instrumented test with UI Automator or Compose testing on Android, Playwright on web. Write it once, for every feature: what one feature needs (its frames, the steps to reach each one, its sizes) goes in data in the feature folder, such as `screens.json`, never in the command's code. Record the generic runner and filter syntax once in `ENVIRONMENT.md` under "screen dump". Keep each invocation in the feature’s `verification-plan.json` top-level `dump` field. A feature-specific test module can import the common measurement utility. Keep individual selectors, routes and state setup out of shared helpers.

`check-visual <id> --stage implementation` compares the dumps with the prototype and returns `findings`: frames without a dump, missing or reordered `data-id`s, unmeasured or mismatched fidelity traits, screens without a stress dump, and overlapping, off-screen or truncated elements. The visual validator sends blocking findings in the app back to the implementer for repair and checks the repaired screens again.

## Final captures

The captures of the last screen dump run are the user's view of the result. Before the final review of a visual feature, `workflow.py captures <id>` builds `docs/features/<id>/screenshots/captures.html` from them: one self-contained page like the prototype's, with a bar that lists every frame (screen and state, in the prototype's order) and shows one capture at a time, a button per size (`default`, `stress` and any extra size) and the arrow keys to move between frames. The board runs it among the final review's checks and shows the page in its *Capturas* tab beside *Prototipo*; outside the board, give the user the page's path to open in a browser. The roles never open it: it is only for the user.

A feature that is not visual has no captures: its tests and the gate are its evidence.
