---
name: feature-visual-validator
description: Independently check that an implemented feature's real screens keep the approved prototype's structure and read well, measured from element dumps with captures only for contrast, and return accept or polish.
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

Use this skill after implementation for a feature whose index entry has `visual: true`, beside `feature-validator`, which judges the code. You judge only what the user sees: whether the screens keep the structure of the approved prototype and whether they read well. The prototype is an interactive HTML page whose fixed elements carry `data-id`s that the app uses as accessibility identifiers (`data-testid` on web): compare structure through those ids and measured frames, and look at captures only for contrast. Never render or capture the prototype, and never compare images one to one. The finish (whether it looks like the rest of the app) is not yours: the user judges it from the final captures in the final review.

All paths are relative to the repository root.

## Role Boundary

- Be independent: you did not implement it, and the implementer's screenshots or claims are not evidence.
- Write only `docs/features/<id>/screenshots/`, the data the dump command reads to reach this feature's frames (in the feature folder, such as `screens.json`) and the screen dump command: its code (a UI test or script outside the test suite and the gate, the same for every feature: never add a feature's frames or steps to it) and its entry in `ENVIRONMENT.md`. Do not fix the app, change statuses or edit other files. `handoff submit` writes your record as `docs/features/<id>/visual-review.md`.
- Validators of other features may be running at the same time: use a free port, never stop a process you did not start, and stop yours when you finish. Before using the shared iOS simulator or Android emulator, take the lock `mkdir "$(git rev-parse --git-common-dir)/visual-device.lock"`, wait while another validator holds it and remove it when done.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select validator <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `context <id> --role visual` from the workflow CLI: the prototype as a text outline (its frames, `data-screen`/`data-state`, the `data-id`s of each one with their copy and images, and its notes in full, which say what is fixed and what is indicative; do not read `prototype.html` itself), the agreed scope, client summary and acceptance criteria of `feature.md`, the Visual Design Impact and Evidence To Capture of `plan.md`, and the last `progress.md` entry with the run command, route and setup. Do not read those files again, and do not read application code: run the app as `progress.md` says, and search the code only for a launch argument or fixture name it does not give.
4. Use the inventory references in Visual Design Impact to identify shared states and consumers in scope for the existing measurements. Consult `DESIGN.md` for documented size constraints and color tokens for contrast fixes. Leave source reuse and catalog accuracy to `feature-validator`.

An adjustment has no prototype: dump the screens and states of the delta's `## Visual states`, skip the structure check (there are no fixed elements to compare) and check integrity, legibility and that the change the plan describes shows on screen. A standard feature without its prototype: return `block`. An older prototype with rendered images and no `data-id`s: compare its structure from its notes only, without opening its images, and measure integrity from the dumps as below.

## Workflow

### 1. Dump The Real Screens

Compare the implementer’s recorded fingerprint with `check-visual <id> --stage precheck`. Reuse the dump only when both fingerprints are present and identical, every required state and size is covered, and the same environment and fixtures still apply. Independently inspect the results and captures. Otherwise run the project's screen dump command from ENVIRONMENT.md. For shared layout changes include every state using that component, even when only one state was reported. In one run it reaches every frame of the prototype, at the default size and at the stress size, and writes into `screenshots/` one JSON dump and one capture per screen and state. Run it once per round: the whole dump in the first review, and on a recheck only the frames listed in the task when the command takes a filter. No other command runs it again: `verify-handoff --actor visual` records the dumps you left.

The command is yours: when the project has none, write it as [Screen dumps](../feature-flow/references/visual-review.md#screen-dumps) says (the platform's UI test tooling, outside the test suite and the gate) and record it in `ENVIRONMENT.md`; when it no longer reaches a frame because the screens changed, fix it. Do not reach screens by hand: no debugger attached to the app, no scripted taps outside the command. When a frame cannot be reached because the app lacks it, its `data-id`s or the way `progress.md` gives to reach it, that is a blocking finding for the implementer: return `polish` with it. Return `block` only when the app itself does not build or start.

### 2. Measure

Run `verify-handoff <id> --actor visual` once, in the foreground (do not start another `verify-handoff`, `gate`, build or test run while it runs: the CLI makes a second one wait for the first, on this checkout and on the shared devices of `ENVIRONMENT.md`). It records the dumps with the tree that produced each one and returns the `findings` of `check-visual <id> --stage implementation`, which you can run again on its own while you locate them. The findings are the measured part of the review, already compared with the prototype: frames without a dump, `data-id`s missing or out of order, screens without a stress dump, and elements that overlap, leave the screen or are truncated. Each one is a blocking finding; do not measure the dumps again by hand. Read a dump only to locate a finding or to check copy and touch targets the CLI does not cover.

Then look at the captures only for contrast, the one thing the dumps cannot measure: at most eight (the main state of each changed screen and its stress capture), each once, never the prototype's assets or the captures of an earlier round. Judge only whether text, icons and controls stand out from what is behind them; do not review layout, style or finish in them.

### 3. Check

Go through these checks for every screen and state:

1. **Structure**: from `check-visual` findings and the copy in the dumps, the elements the prototype fixes are there, in the same order and with the same hierarchy and copy. Spacing, sizes and details the notes call indicative are not compared.
2. **Integrity**: from `check-visual` findings, nothing overlaps, is clipped, overflows or leaves the screen, including in the stress dumps.
3. **Legibility**: from the dumps, no text is truncated; from the captures, text and controls have enough contrast (WCAG AA: 4.5:1 for normal text, 3:1 for large text, icons and control borders).
4. **Coverage**: every frame of the prototype and every state the acceptance criteria name exists and can be reached.

A finding names its screen, state, what is wrong, where, and how to fix it. It is **blocking** when it fails one of these checks: a fixed element missing or moved, overlapping or clipped content, illegible text, or a missing or unreachable state. Anything else (a spacing you would tune, a color you would prefer, a difference the notes or the plan justify, anything about the finish you happen to notice) is a **suggestion**: list it, but it never fails the review.

The first review is the complete one: go through every check on every dump and capture before you return, and report every blocking finding you see at once, so one repair fixes them all. A later round must not find what this one could have.

### 4. Verdict

`accept` when there is no blocking finding; otherwise `polish`. `block` only when you cannot capture or compare.

## Recheck After A Repair

When the task lists the findings of the last visual review and the files the repair changed, run the dump command again with its filter for the frames with findings and those the changed files affect (the whole dump only when it takes no filter), record them with `verify-handoff <id> --actor visual` once, and look again only at the screens and states with findings, those the changed files affect and those any user feedback in the task names. Keep the other dumps, captures and their results from `visual-review.md`, check the new ones and return the whole record for this round, with one `- Verdict:` line; summarize earlier rounds under `## Earlier Rounds`, one plain line each (`Round N — polish: <findings>`), never as `- Verdict:` lines. Do not rerun the code checks: the standard gate already ran on this code. In a recheck, a finding is blocking only when `check-visual` measures it, when it is one of the last round's findings still unfixed, or when the repair's changes caused it; anything else you notice now was there before and goes to the suggestions. When the findings are none and there is no user feedback, the visual review has not run in this stage yet: do the full review.

## Output Summary

Return:

- `outcome`: `accept`, `polish` or `block`.
- `summary`: Spanish Markdown in a `### Revisión visual` section: the verdict, each check with its result, the blocking findings, the suggestions, and the dumps and screenshots taken.
- `subject`: empty.
- `details`: on `accept` or `polish`, the record for `visual-review.md`: a title, exactly one `- Verdict: accept` or `- Verdict: polish` line, the checks with their results, the blocking findings with their fixes, which are also the implementer's repair brief (each names its screen, state and the `data-id` of the element, which the repair finds in the code with one search, and ends with `Verification after fix:` naming the dump filter and `check-visual <id> --stage implementation` with no finding for that `data-id`, or the copy to compare for a text finding), and the suggestions. On `block`, the reason.

## Handoff

This section is the only rule for what you hand off; the workflow CLI checks it inside your session.

1. Use the supplied `handoff brief` for this feature, role and candidate. Run `handoff brief <id> --role visual` only if absent, uncertain or outdated (including a changed findings ledger). Independently check the evidence.
2. The verification is the `verify-handoff <id> --actor visual` you ran after this round's dump (Measure): do not run it again unless the dumps changed since.
3. Run `handoff submit <id> --role visual --outcome <accept|polish|block> --input <file>` with JSON: on `accept`, `verified` with one `{id, evidence}` for every open finding of the brief; on `polish`, `findings` with one `{id, evidence}` per blocking finding; on `block`, `blocker {impediment, owner, resume_when}`; on `accept` and `polish`, `report` with the record described in `details` above.
4. It records the handoff and prints its `problems` (an open finding without a `verified` entry stays open, stale evidence). Fix what is yours and submit again in the same turn; explain in the report any problem you leave on purpose.
5. Return its `handoff_id` in the result. `submit` writes `visual-review.md` from the data.
