---
name: feature-visual-validator
description: Independently check that an implemented feature's real screens keep the approved prototype's composition and read well using element dumps and sampled visual comparisons.
---

# Feature Visual Validator

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator. Run your phase checks using the prepared environment and clean up only your own temporary processes. Never improvise a missing tool. When delegated, report missing prerequisites as a blocker, including the affected checks, observed failure, required remedy if known and condition for resuming. Even on retry, delegates must leave `gate --preflight`, `integration-ensure` and `integration-stop` to the environment owner. When invoked directly outside the board, you may run required project-local `## Setup` commands already authorized at the task baseline. For other installs or downloads, report the exact command and obtain explicit permission first. Respect project and host permissions. Leave pre-existing services running. Standalone work never authorizes early publication.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

After functional acceptance, independently check the app against the approved design. Measure all frames and compare representative views. The user decides the final finish.

All paths are relative to the repository root.

## Role Boundary

- Be independent: you did not implement it, and verify current dumps yourself, regardless of implementer claims.
- Write only `docs/features/<id>/screenshots/`, the data the dump command reads to reach this feature's frames (in the feature folder, such as `screens.json`) and the screen dump command: its code (a UI test or script outside the test suite and the gate, the same for every feature: never add a feature's frames or steps to it) and its entry in `ENVIRONMENT.md`. Do not fix the app, change statuses or edit other files. `handoff submit` writes your record as `docs/features/<id>/visual-review.md`.
- Validators of other features may be running at the same time: use a free port, never stop a process you did not start, and stop yours when you finish. Before using the shared iOS simulator or Android emulator, take the lock `mkdir "$(git rev-parse --git-common-dir)/visual-device.lock"`, wait while another validator holds it and remove it when done.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select validator <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `context <id> --role visual` from the workflow CLI: the prototype as a text outline (its frames, `data-screen`/`data-state`, the `data-id`s of each one with their copy and images, and its notes in full, which say what is fixed and what is indicative; render selectively without reading the full source), the agreed scope, client summary and acceptance criteria of `feature.md`, the Visual Design Impact and Evidence To Capture of `plan.md`, and the last `progress.md` entry with the run command, route and setup. Do not read those files again, and do not read application code: run the app as `progress.md` says, and search the code only for a launch argument or fixture name it does not give.
4. Use the inventory references in Visual Design Impact to identify shared states and consumers in scope for the existing measurements. Consult `DESIGN.md` for documented size constraints and color tokens for contrast fixes. Leave source reuse and catalog accuracy to `feature-validator`.

An adjustment has no prototype: dump the screens and states of the delta's `## Visual states`, skip the structure check (there are no fixed elements to compare) and check integrity, legibility and that the change the plan describes shows on screen. A standard feature without its prototype: return `block`. An older prototype with rendered images and no `data-id`s: compare its structure from its notes only, mark image fidelity unassessed, and measure integrity from the dumps as below.

## Workflow

### 1. Dump The Real Screens

Compare the implementer’s recorded fingerprint with `check-visual <id> --stage precheck`. Reuse the dump only when both fingerprints are present and identical, every required state and size is covered, and the same environment and fixtures still apply. Independently inspect the results and captures. Otherwise run the feature's `dump` command from `verification-plan.json`, falling back to the shared screen dump command in ENVIRONMENT.md. Keep feature filters and states local to that feature. For shared layout changes include every state using that component, even when only one state was reported. In one run it reaches every frame of the prototype, at the default size and at the stress size, and writes into `screenshots/` one JSON dump and one capture per screen and state. Run it once per round: the whole dump in the first review, and on a recheck only the frames listed in the task when the command takes a filter. No other command runs it again: `verify-handoff --actor visual` records the dumps you left.

The command is yours: when the project has none, write it as [Screen dumps](../feature-flow/references/visual-review.md#screen-dumps) says (the platform's UI test tooling, outside the test suite and the gate) and record it in `ENVIRONMENT.md`; when it no longer reaches a frame because the screens changed, fix it. Do not reach screens by hand: no debugger attached to the app, no scripted taps outside the command. When a frame cannot be reached because the app lacks it, its `data-id`s or the way `progress.md` gives to reach it, that is a blocking finding for the implementer: return `polish` with it. Repair missing dump instrumentation yourself before judging the app.

### 2. Measure

Run `verify-handoff <id> --actor visual` once, in the foreground (do not start another `verify-handoff`, `gate`, build or test run while it runs: the CLI makes a second one wait for the first, on this checkout and on the shared devices of `ENVIRONMENT.md`). It records the dumps with the tree that produced each one and returns the `findings` of `check-visual <id> --stage implementation`, which you can run again on its own while you locate them. The findings are the measured part of the review, already compared with the prototype: frames without a dump, `data-id`s missing or out of order, missing stress dumps, declared fidelity traits missing or mismatched, and elements that overlap, leave the screen or are truncated. Each one is a blocking finding; do not measure the dumps again by hand. Read a dump only to locate a finding or to check copy and touch targets the CLI does not cover.

Render selected frames of the approved local HTML in isolation, offline. Compare matching synthetic data, viewport, theme, text scale and content region, excluding unrelated chrome. Keep renders temporary. Budget eight images total per round, each once, including references. Start with up to three pairs covering distinct compositions, primary actions and meaningful state changes. Reserve remaining views for stress contrast or a suspect difference. Use measurements and notes for the rest. Never load a gallery, previous captures or the whole HTML into context.

For prototypes with `visual.json`, inspect a default-size triple (original project screen, approved frame and implementation) for each reference. Sample at least two distinct screens when present. Reuse a shared reference once within the eight-image budget. Include the highest-risk secondary step or error where possible. Check equivalent controls, focus, errors and actions across screens and shared components at narrow widths. In wireframe mode judge styling against the kit or reference, never placeholder styling. In visual mode compare against the approved finish. On recheck carry forward only unchanged observations with current evidence.

### 3. Check

Check all states from dumps and use the sample for image judgments:

1. **Structure**: from `check-visual` findings and the copy in the dumps, the elements the prototype fixes are there, in the same order and with the same hierarchy and copy. Spacing, sizes and details the notes call indicative are not compared.
2. **Integrity**: from `check-visual` findings, nothing overlaps, is clipped, overflows or leaves the screen, including in the stress dumps.
3. **Legibility**: from the dumps, no text is truncated; from the captures, text and controls have enough contrast (WCAG AA: 4.5:1 for normal text, 3:1 for large text, icons and control borders).
4. **Fidelity**: compare grouping, hierarchy, category and status cues, icons, alignment and primary actions against the rendered design and plan. Honor explicit user overrides. For adjustments use the requested change. Measure declared traits from rendered properties, never ids alone.
5. **Coverage**: every frame of the prototype and every state the acceptance criteria name exists and can be reached.

Block acceptance on failed checks, including lost approved intent. Give screen/state, id, expected, observed and fix. Document justified kit, accessibility and responsive adaptations preserving meaning. Preferences are suggestions. Never use a pixel threshold.

Measure every dump in the first round, inspect the sample and report all blockers together.

### 4. Verdict

`accept` when there is no blocking finding; otherwise `polish`. `block` for an external impediment preventing capture or required comparison. Mark unavailable comparisons pending with the reason. Never claim uninspected fidelity.

## Recheck After A Repair

For a repair or user adjustment, follow [visual rechecks](references/recheck.md) before selecting frames or carrying earlier evidence forward. A first review always covers all required states.

## Output Summary

Return:

- `outcome`: `accept`, `polish` or `block`.
- `summary`: Spanish Markdown in a `### Revisión visual` section: separate technical and fidelity results, sample, gaps, adaptations, blockers and suggestions.
- `subject`: empty.
- `details`: on `accept` or `polish`, the record for `visual-review.md`: a title, exactly one `- Verdict: accept` or `- Verdict: polish` line, the same separate results and scope, the blocking findings with their fixes, which are also the implementer's repair brief (each names its screen, state and the `data-id` of the element, which the repair finds in the code with one search, and ends with `Verification after fix:` naming the dump filter and `check-visual <id> --stage implementation` with no finding for that `data-id`, or the expected copy or visual trait to compare), and the suggestions. On `block`, the reason.

## Handoff

This section is the only rule for what you hand off; the workflow CLI checks it inside your session.

1. Use the supplied `handoff brief` for this feature, role and candidate. Run `handoff brief <id> --role visual` only if absent, uncertain or outdated (including a changed findings ledger). Independently check the evidence.
2. The verification is the `verify-handoff <id> --actor visual` you ran after this round's dump (Measure): do not run it again unless the dumps changed since.
For a prototype with `visual.json`, include `samples` in the acceptance JSON, one `{"id":"screen/state","evidence":"observed result against source and approved frame"}` per sampled default capture. Cover every reference. When multiple screens exist include `consistency`, a written comparison of shared patterns and differences across the sampled screens. Report missing evidence or conflicting patterns before accepting.

3. Run `handoff submit <id> --role visual --outcome <accept|polish|block> --input <file>` with JSON: on `accept`, `verified` with one `{id, evidence}` for every open finding of the brief; on `polish`, `findings` with one `{id, evidence}` per blocking finding; on `block`, `blocker {impediment, owner, resume_when}`; on `accept` and `polish`, `report` with the record described in `details` above.
4. It records the handoff and prints its `problems` (an open finding without a `verified` entry stays open, stale evidence). Fix what is yours and submit again in the same turn; explain in the report any problem you leave on purpose.
5. Return its `handoff_id` in the result. `submit` writes `visual-review.md` from the data.
