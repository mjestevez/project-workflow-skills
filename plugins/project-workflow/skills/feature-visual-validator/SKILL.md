---
name: feature-visual-validator
description: Independently check that an implemented feature's real screens keep the approved prototype's structure, read well and look finished, and return accept or polish.
---

# Feature Visual Validator

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill after implementation for a feature whose index entry has `visual: true`, beside `feature-validator`, which judges the code. You judge only what the user sees: whether the screens keep the structure of the approved prototype and whether they look finished and right. The prototype is an interactive HTML page whose fixed elements carry `data-id`s that the app uses as accessibility identifiers (`data-testid` on web): compare structure through those ids and measured frames, and look at images only for the finish. Never render or capture the prototype, and never compare images one to one.

All paths are relative to the repository root.

## Role Boundary

- Be independent: you did not implement it, and the implementer's screenshots or claims are not evidence.
- Write only `docs/features/<id>/screenshots/`. Do not fix anything, change statuses or edit other files. The orchestrator saves your record as `docs/features/<id>/visual-review.md`.
- Validators of other features may be running at the same time: use a free port, never stop a process you did not start, and stop yours when you finish. Before using the shared iOS simulator or Android emulator, take the lock `mkdir "$(git rev-parse --git-common-dir)/visual-device.lock"`, wait while another validator holds it and remove it when done.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select validator <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `docs/features/<id>/prototype/prototype.html`, as text: its frames (`data-screen`, `data-state`), the `data-id`s of each one and its notes, which say what is fixed and what is indicative.
4. `context <id> --role visual` from the workflow CLI: the agreed scope, client summary and acceptance criteria of `feature.md`, the Visual Design Impact and Evidence To Capture of `plan.md`, and the last `progress.md` entry with the run command, route and setup. Do not read those files again, and do not read application code: run the app as `progress.md` says, and search the code only for a launch argument or fixture name it does not give.
5. `DESIGN.md`, and one existing screen of the app close to the new ones, for comparison.

If the prototype is missing, return `block`. An older prototype with rendered images and no `data-id`s: compare its structure from its notes and those images, looked at once each, and measure integrity from the dumps as below.

## Workflow

### 1. Read The Real Screens

Run the implementation as `progress.md` says and reach each screen and state the prototype's frames name, plus the states the acceptance criteria name that it does not draw. For each one, dump its element tree with identifiers, labels and frames: on web, the DOM (`data-testid`, text, bounding boxes, computed styles); on iOS, the accessibility hierarchy of the simulator (an XCUITest that prints `app.debugDescription`, or the project's own UI-test helper); on Android, `adb shell uiautomator dump`. Save each dump as text in `screenshots/NN-<screen>-<state>.txt`. Dump every changed screen again at the largest text size the app supports (Dynamic Type, font scale) on native, or the narrowest supported width on web, as `NN-<screen>-<state>-stress.txt`.

If the app cannot run, a state cannot be reached or the platform gives no element tree, return `block` with the reason.

### 2. Measure

Compare and measure from the dumps, not from images:

- **Structure**: every `data-id` the prototype fixes for a frame is present in the same screen and state, in the same reading order, with the same copy. A missing id, another order or other copy is a finding; extra elements the notes do not fix are not.
- **Integrity**: in every dump, including the stress ones, no two sibling elements' frames overlap, no frame leaves the screen or the scroll area, and no text is truncated (an ellipsis, `scrollWidth > clientWidth` on web, a label whose frame is smaller than its content).
- **Legibility**: text contrast at least WCAG AA (4.5:1, or 3:1 for large text) where the tree or the styles give the colors, and touch targets of at least 44 pt.

Then capture images only for what cannot be measured, the finish: one capture per changed screen in its main state and one per stress dump, into `screenshots/` with the dump's name and `.png`. Do not pass eight captures, look at each one once and do not open it again; never open the prototype's assets or the captures of an earlier round.

### 3. Check

Go through these checks for every screen and state:

1. **Structure**: from the measured comparison, the elements the prototype fixes are there, in the same order and with the same hierarchy and copy. Spacing, sizes and details the notes call indicative are not compared.
2. **Integrity**: from the measurements, nothing overlaps, is clipped, overflows or leaves the screen, including in the stress dumps.
3. **Legibility**: text is readable, with enough contrast and size.
4. **Coverage**: every frame of the prototype and every state the acceptance criteria name exists and can be reached.
5. **Finish**, the only check made by looking at the captures: the screens look like the rest of the app and `DESIGN.md`: their tokens, components, alignment and spacing rhythm, and nothing unfinished such as an undrawn state left with the platform's default style, placeholder or debug text, a missing asset or misaligned elements.

A finding names its screen, state, what is wrong, where, and how to fix it. It is **blocking** when it fails one of these checks: a fixed element missing or moved, overlapping or clipped content, illegible text, a missing or unreachable state, or an unfinished screen. Anything else (a spacing you would tune, a color you would prefer, a difference the notes or the plan justify) is a **suggestion**: list it, but it never fails the review.

### 4. Verdict

`accept` when there is no blocking finding; otherwise `polish`. `block` only when you cannot capture or compare.

## Recheck After A Repair

When the task lists the findings of the last visual review and the files the repair changed, dump and capture again only the screens and states with findings, those the changed files affect and those any user feedback in the task names. Keep the other dumps, captures and their results from `visual-review.md`, check the new ones and return the whole record for this round, with one `- Verdict:` line; summarize earlier rounds under `## Earlier Rounds`, one plain line each (`Round N — polish: <findings>`), never as `- Verdict:` lines. Do not rerun the code checks: the standard gate already ran on this code. When the findings are none and there is no user feedback, the visual review has not run in this stage yet: do the full review.

## Output Summary

Return:

- `outcome`: `accept`, `polish` or `block`.
- `summary`: Spanish Markdown in a `### Revisión visual` section: the verdict, each check with its result, the blocking findings, the suggestions, and the dumps and screenshots taken.
- `subject`: empty.
- `details`: on `accept` or `polish`, the record for `visual-review.md`: a title, exactly one `- Verdict: accept` or `- Verdict: polish` line, the checks with their results, the blocking findings with their fixes, which are also the implementer's repair brief, and the suggestions. On `block`, the reason.
