# Visual Review

A feature is visual when its index entry has `visual: true`, agreed in `feature-propose`. A visual feature gets a prototype before implementation and a visual validation after it.

## Before implementation: prototype with the proposal

The planner (`feature-delta`) writes the delta and client summary first. The prototyper (`feature-prototyper`) then builds an interactive HTML prototype of only the screens and states the feature adds or changes, with the app's own assets, in `docs/features/<id>/prototype/` (`prototype.html` with a frame per screen and state, a `data-id` on every fixed element and its notes on what is fixed and what is indicative; no images besides its `assets/`), from the agreed scope and that delta, and the planner writes the plan last, pointing to the prototype. Run `check-visual <id> --stage design` before asking.

- Present the client summary, the plan's decisions and the prototype together: the prototype as its page for the user to open and move through (the board's Prototipo tab, or the file path to open in a browser), never as rendered images, with its notes on what is approximate. Offer “Confirmar y continuar” and “Revisar cambios”, with free-text feedback, following [confirmation.md](../../feature-delta/references/confirmation.md).
- Send feedback through the same order, planner (delta), prototyper and planner (plan), each updating only what the feedback changes; present everything again when all three are back.
- Record the pending review before asking and the approved revision afterwards in `progress.md`. The prototype fixes the structure for the implementer and the visual validator, not every pixel: the implementer owns the finish; the close deletes it, so visual decisions that must outlive it go into the plan.

## After implementation: two validators

The validator (`feature-validator`) reviews the implementation first; only after its `accept` does the visual validator (`feature-visual-validator`) review the screens, each in a fresh session, so the screens are not judged on code that still fails. The visual validator runs the project's screen dump command ([Screen dumps](#screen-dumps)), takes the measured findings from `check-visual <id> --stage implementation`, looks at most at eight captures only for contrast, checks structure, integrity, legibility and coverage, and returns `accept` (no blocking finding), `polish` or `block`; suggestions never fail the review. Save its record as `docs/features/<id>/visual-review.md`; `check-visual <id> --stage implementation` checks it, the dumps and the captures.

1. Any `block` stops the feature. Otherwise a `revise` from the validator or a `polish` from the visual validator sends its repair brief to the implementer, then the validator runs the standard gate and rechecks the affected behavior before visual review. Give each validator the findings of its last round and the files the repair changed.
2. The round limits are those of the repair loop in `feature-flow`. After three `polish` rounds the feature goes to the final review anyway, showing the findings for the user to decide.
3. In the final review, show the validator's summary, the visual review and the prototype's page, never the captures, and let the user try the app by hand ([Trying the app](#trying-the-app)): the user judges the finish there. Offer “Aprobar y cerrar” and “Pedir ajustes” with free-text feedback, and record the decision in `progress.md`. Adjustments go back to the implementer, the gate and then to the validators in order, each rechecking only the adjustments and the files they changed, not the whole feature; a change to the agreed behavior or the approved prototype goes back to the planner and the proposal gate.
4. On resume, reuse a validator verdict and a visual review only if they still match the implementation.

## Screen dumps

A visual project has one screen dump command, written by the implementer the first time a visual feature needs it and kept working afterwards. In one run it reaches every frame of the current prototype (each `data-screen` and `data-state`) through launch arguments or fixtures, at the default size and at the stress size (the largest text size on native, the narrowest supported width on web), plus any extra size the plan requires (for example `desktop` on web), and writes into `docs/features/<id>/screenshots/`, per screen, state and size:

- `NN-<screen>-<state>[-<size>].json` (no suffix for `default`), the dump;
- the same name with `.png`, the capture, which only the visual validator opens, and only for contrast.

The dump lists the leaf elements on screen (texts, images, controls; no containers) in reading order:

```json
{"screen": "captura", "state": "lista", "size": "default",
 "viewport": {"width": 390, "height": 844},
 "elements": [{"id": "captura.pie.anadir", "label": "Añadir", "frame": [16, 780, 358, 48], "truncated": false}]}
```

`id` is the accessibility identifier (`data-testid` on web), `frame` is `[x, y, width, height]` in points on screen, `size` is `default`, `stress` or the plan's extra size name (lowercase, such as `desktop`; every frame needs `default` and `stress`, an extra size is checked the same way except for element order), elements the layout hides at that size are left out or given a zero width or height (they count as absent), and `truncated` is true when the platform reports clipped text. Build it with the platform's UI test tooling: an XCUITest that walks the states and writes `XCUIElement` identifiers, labels and frames on iOS, an instrumented test with UI Automator or Compose testing on Android, Playwright on web. Record the command and its filter for a subset of frames, if any, in `ENVIRONMENT.md` under the words "screen dump". The planner of a visual feature in a project without one plans its creation in the first phase that builds a screen; `check-delta` warns when neither `ENVIRONMENT.md` nor the plan mentions it.

`check-visual <id> --stage implementation` compares the dumps with the prototype and returns `findings`: frames without a dump, missing or reordered `data-id`s, screens without a stress dump, and overlapping, off-screen or truncated elements. The visual validator sends blocking findings back to the implementer for repair and checks the repaired screens again.

## Trying the app

No role but the visual validator opens images, and it only for contrast; the user judges how the screens look by trying the real app in the final review. `ENVIRONMENT.md` lists the ways to start it under `## Try`, one line per platform, with a run command and, for a web app, the URL to open:

```markdown
## Try

- `web` — run: `npm run dev -- --port 5173` — open: `http://localhost:5173`
- `ios` — run: `scripts/try-ios.sh`
```

The run command starts from the repository root of the feature's worktree, with no input, and either keeps running (a dev server, which the board stops later) or launches the app and exits (a script that builds, boots the simulator, installs and launches it). It uses the app's normal data, or fixtures and launch arguments that leave it at a useful start; it never needs credentials typed in. The implementer adds the entry the first time a visual feature needs it and keeps it working; `check-delta` warns on a visual feature when there is none and the plan does not add one. `workflow.py try <id>` lists the entries; the board shows one *Probar* button per entry in the final review, runs it in the worktree, opens its URL and stops it when the review ends. Outside the board, give the user the commands.

A feature that is not visual has no captures and no button: its tests and the gate are its evidence.
