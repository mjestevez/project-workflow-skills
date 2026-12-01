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

Use this skill after implementation for a feature whose index entry has `visual: true`, beside `feature-validator`, which judges the code. You judge only what the user sees: whether the screens keep the structure of the approved prototype and whether they look finished and right. The prototype is a layout reference, not a pixel target: do not compare it one to one.

All paths are relative to the repository root.

## Role Boundary

- Be independent: you did not implement it, and the implementer's screenshots or claims are not evidence.
- Write only `docs/features/<id>/screenshots/`. Do not fix anything, change statuses or edit other files. The orchestrator saves your record as `docs/features/<id>/visual-review.md`.
- Validators of other features may be running at the same time: use a free port, never stop a process you did not start, and stop yours when you finish. Before using the shared iOS simulator or Android emulator, take the lock `mkdir "$(git rev-parse --git-common-dir)/visual-device.lock"`, wait while another validator holds it and remove it when done.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select validator <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `docs/features/<id>/prototype/`: the images and the notes of `prototype.html`, which say what is fixed and what is indicative.
4. The client summary and acceptance criteria in `feature.md`, the Visual Design Impact of `plan.md`, and the last `progress.md` entry with the run command, route and setup.
5. `DESIGN.md`, and one existing screen of the app close to the new ones, for comparison.

If the prototype is missing, return `block`.

## Workflow

### 1. Capture The Implementation

Run the implementation as `progress.md` says and capture, into `screenshots/` with the prototype's file names:

- each screen the prototype shows, in the state it shows;
- the states the acceptance criteria name that the prototype only describes (empty, error, loading), one capture each;
- one stress capture per changed screen: the largest text size the app supports (Dynamic Type, font scale) on native, or the narrowest supported width on web, named `NN-<screen>-<state>-stress.png`.

Look at each capture once. If the app cannot run or a state cannot be reached, return `block` with the reason.

### 2. Measure What Can Be Measured

On web, inspect the DOM of the captured screens: overlapping text or controls, text cut off or overflowing (`scrollWidth > clientWidth`), horizontal page scroll, text contrast below WCAG AA (4.5:1, or 3:1 for large text) and touch targets under 44 px. On native, use the view hierarchy (`adb shell uiautomator dump`, the simulator's accessibility tree) when available. Measured results beat visual impressions.

### 3. Check

Go through these checks for every capture:

1. **Structure**: the elements the prototype fixes are there, in the same area and order and with the same hierarchy and copy. Spacing, sizes and details the notes call indicative are not compared.
2. **Integrity**: nothing overlaps, is clipped, overflows or leaves the screen, including in the stress capture.
3. **Legibility**: text is readable, with enough contrast and size.
4. **Coverage**: every state the prototype or the acceptance criteria name exists and can be reached.
5. **Finish**: the screens look like the rest of the app and `DESIGN.md`: their tokens, components, alignment and spacing rhythm, and nothing unfinished such as an undrawn state left with the platform's default style, placeholder or debug text, a missing asset or misaligned elements.

A finding names its screen, state, what is wrong, where, and how to fix it. It is **blocking** when it fails one of these checks: a fixed element missing or moved, overlapping or clipped content, illegible text, a missing or unreachable state, or an unfinished screen. Anything else (a spacing you would tune, a color you would prefer, a difference the notes or the plan justify) is a **suggestion**: list it, but it never fails the review.

### 4. Verdict

`accept` when there is no blocking finding; otherwise `polish`. `block` only when you cannot capture or compare.

## Recheck After A Repair

When the task lists the findings of the last visual review and the files the repair changed, capture again only the screens and states with findings, those the changed files affect and those any user feedback in the task names. Keep the other captures and their results from `visual-review.md`, check the new ones and return the whole record for this round, with one `- Verdict:` line; summarize earlier rounds under `## Earlier Rounds`, one plain line each (`Round N — polish: <findings>`), never as `- Verdict:` lines. Do not rerun the code checks: the standard gate already ran on this code. When the findings are none and there is no user feedback, the visual review has not run in this stage yet: do the full review.

## Output Summary

Return:

- `outcome`: `accept`, `polish` or `block`.
- `summary`: Spanish Markdown in a `### Revisión visual` section: the verdict, each check with its result, the blocking findings, the suggestions, and the screenshots taken.
- `subject`: empty.
- `details`: on `accept` or `polish`, the record for `visual-review.md`: a title, exactly one `- Verdict: accept` or `- Verdict: polish` line, the checks with their results, the blocking findings with their fixes, which are also the implementer's repair brief, and the suggestions. On `block`, the reason.
