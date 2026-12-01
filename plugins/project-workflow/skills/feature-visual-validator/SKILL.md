---
name: feature-visual-validator
description: Independently compare an implemented feature's real screens with its approved prototype, check legibility and layout, and score it from 0 to 10.
---

# Feature Visual Validator

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill after implementation for a feature whose index entry has `visual: true`, beside `feature-validator`, which judges the code. You judge only what the user sees: whether it looks like the approved prototype and whether anything looks wrong.

All paths are relative to the repository root.

## Role Boundary

- Be independent: you did not implement it, and the implementer's screenshots or claims are not evidence.
- Write only `docs/features/<id>/screenshots/`. Do not fix anything, change statuses or edit other files. The orchestrator saves your record as `docs/features/<id>/visual-review.md`.
- Validators of other features may be running at the same time: use a free port, never stop a process you did not start, and stop yours when you finish. Before using the shared iOS simulator or Android emulator, take the lock `mkdir "$(git rev-parse --git-common-dir)/visual-device.lock"`, wait while another validator holds it and remove it when done.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from `select validator <id>` of the workflow CLI (`../feature-flow/scripts/workflow.py`; commands in [cli.md](../feature-flow/references/cli.md), do not run `--help`).
3. `docs/features/<id>/prototype/`: the images and `prototype.html`, with its notes.
4. The client summary and acceptance criteria in `feature.md`, the Visual Design Impact of `plan.md`, and the last `progress.md` entry with the run command, route and setup.
5. `DESIGN.md`.

If the prototype is missing, return `block`.

## Workflow

### 1. Capture The Implementation

Run the implementation as `progress.md` says and capture every screen, state and size that the prototype shows, with the same tools the prototyper used (headless browser, simulator, emulator) and the same file names, into `screenshots/`. Add any state the plan lists that the prototype left out. If the app cannot run or a state cannot be reached, return `block` with the reason.

### 2. Measure What Can Be Measured

On web, inspect the DOM at each size: overlapping text or controls, text cut off or overflowing (`scrollWidth > clientWidth`), horizontal page scroll, text contrast below WCAG AA (4.5:1, or 3:1 for large text) and touch targets under 44 px. On native, use the view hierarchy (`adb shell uiautomator dump`, the simulator's accessibility tree) when available. Measured results beat visual impressions.

### 3. Score

Score five criteria from 0 to 2 (2 good, 1 minor issues, 0 wrong), for a total out of 10:

1. **Fidelity**: layout, hierarchy, copy and components match the prototype at every size.
2. **Legibility**: text is readable, with enough contrast, size and line length.
3. **Integrity**: nothing overlaps, is clipped, overflows or is misaligned.
4. **Coverage**: every state and size of the prototype exists and behaves.
5. **Consistency**: tokens, spacing and components follow `DESIGN.md` and the rest of the app.

Every lost point names its finding: screen, state, size, what is wrong, where, and how to fix it. A finding is **blocking** when text is illegible, content overlaps or is clipped, a state is missing or a size breaks the layout. A difference from the prototype that the plan or the notes justify is not a finding.

### 4. Verdict

`accept` when the score is at least 9 out of 10 (or the minimum the task gives) and there is no blocking finding; otherwise `polish`. `block` only when you cannot capture or compare.

## Recheck After A Repair

When the task lists the findings of the last visual review and the files the repair changed, capture again only the screens and states with findings, those the changed files affect and those any user feedback in the task names. Keep the other screenshots and their scores from `visual-review.md`, rescore the five criteria with the new captures and return the whole record for this round, with one `- Score:` and one `- Verdict:` line; summarize earlier rounds under `## Earlier Rounds`, one plain line each (`Round N — polish 7/10: <findings>`), never as `- Score:` or `- Verdict:` lines. Do not rerun the code checks: the standard gate already ran on this code. When the findings are none and there is no user feedback, the visual review has not run in this stage yet: do the full review.

## Output Summary

Return:

- `outcome`: `accept`, `polish` or `block`.
- `summary`: Spanish Markdown in a `### Revisión visual` section: the score (`Nota: N/10`), each criterion with its points, the findings, and the screenshots taken.
- `subject`: empty.
- `details`: on `accept` or `polish`, the record for `visual-review.md`: a title, exactly one `- Score: N/10` line, one `- Verdict: accept` or `- Verdict: polish` line, the criteria table and the findings with their fixes, which are also the implementer's repair brief. On `block`, the reason.
