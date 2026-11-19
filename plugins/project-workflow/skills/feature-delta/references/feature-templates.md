# Feature Templates

Two artifacts per feature, both under `docs/features/<id>/`. Write them in the language of the repository's docs. All paths are relative to the repository root.

## `feature.md` — what changes

Starts from the stub written by `feature-propose` (title, id, summary, motivation, impact on specs). This skill replaces "Impact On Specs" with the exact delta and fills the rest. Never write status here: it lives in `feature_list.json`.

```md
# [Feature title]

- Id: `short-kebab-case-id` (metadata, dependencies and status live in `feature_list.json`)

## Summary

[What changes for the user or the system when this feature is done, in two or three sentences.]

## Motivation

[Why it exists: MVP item, risk or decision it comes from, with a reference to the source doc.]

## Client Summary

The delta explained for someone who is not technical. Confirmed by the user before planning.

- [Ahora puedes… / Antes pasaba X, ahora pasa Y / Ya no se puede…]
- [De momento no… (limit that could surprise)]

## Job Story

When [situation],
I want to [action],
so I can [outcome].

## Users And Permissions

- [Actor/role]: [what they can and cannot do in this feature]

## Non-Goals

- [Behavior explicitly outside this feature.]
- [Adjacent feature that must not be pulled in: `feature-id`.]

## Delta

### `docs/specs/[area].md`

#### Added

##### [ABC]-00N — [Short name]

[What the system does, stated as current behavior once built.]

- **Scenario: [happy path]**
  - Given [context]
  - When [action]
  - Then [observable result]
- **Scenario: [error or edge case]**
  - Given [context]
  - When [action]
  - Then [observable result]

#### Modified

##### [ABC]-00M — [Short name]

> Change: [one line: what changes and why].

[Full new text of the requirement.]

- **Scenario: [name]**
  - Given [context]
  - When [action]
  - Then [observable result]

#### Removed

- `[ABC]-00K` — [reason].

### New spec: `docs/specs/[new-area].md`

Only when the feature introduces a functional area with no spec yet.

- Prefix: `[XYZ]`
- Purpose: [two or three sentences]
- Requirements: listed under "Added" for this file, as above.

## Acceptance Criteria

- [ ] Every scenario in the delta passes.
- [ ] [Non-functional criterion that applies: performance, accessibility, security, design fidelity…]
- [ ] Persistent E2E coverage added or updated for the user/API flows, or justified in `plan.md` why not.
- [ ] Evidence recorded in `progress.md`.
- [ ] The repo still starts from `./init.sh`.

## Open Questions

- [Non-blocking unknown and the assumption taken meanwhile.]
```

Rules:

- Omit empty operation headings (no "Removed" section if nothing is removed).
- Requirement IDs follow the spec's prefix and are never reused: check the spec, every open feature's delta and `docs/features/archive/` before picking the next number.
- Modified requirements carry their full new text, not a diff, so they can be pasted into the spec on close.
- Requirements describe observable behavior. Classes, tables and endpoints stay out unless they are part of the observable contract.

On close, the delta is applied to each spec (Added appended under "Requirements", Modified replaced, Removed deleted, New spec created from the spec template) and a line is added to each spec's "History" table.

## `plan.md` — how to build it

Written against the repo as it is when the feature is specified. If the code changes significantly before implementation starts, refresh it.

```md
# Plan — [feature title]

## Repository Research

### Files Inspected

- `[path]` — [why it matters]

### Existing Patterns To Follow

- [Pattern, convention, command or architectural choice found in the repo.]

### Current Gaps

- [Missing infrastructure, command, table, integration…]

## Technical Approach

[Implementation strategy at a level another agent can execute without re-planning.]

## Expected File Changes

- `[path]` — create/modify; [reason]

If paths are provisional because the app is not bootstrapped yet, say so.

## Visual Design Impact

- UI involved: yes/no
- Design source: `DESIGN.md` / design asset / not applicable
- Screens or states affected: [list]
- Early design review: [unresolved decisions that need the user’s input, and the sketch, reference or prototype to review; otherwise none]
- Implemented preview: [route, run command, setup, and relevant screen sizes and states, if UI is visibly affected]

If UI is involved, follow `DESIGN.md` and list the feature-specific visual states (empty, loading, error…). If `DESIGN.md` is missing but needed, mark it as a gap instead of letting the implementer invent a style.

## Durable Documentation Impact

- `AGENTS.md`: update/not needed — [reason]
- `ARCHITECTURE.md`: create/update/not needed — [reason]
- `CONSTRAINTS.md`: create/update/not needed — [reason]
- Other docs: [path or none] — [reason]

Rules:

- Functional behavior is not documented here: it reaches `docs/specs/` through the delta when the feature closes.
- Update `AGENTS.md` only when the agent workflow, startup path or repo-wide rules change.
- Create or update `ARCHITECTURE.md` when the feature establishes or changes layers, runtime surfaces, dependency direction, adapters or other architectural boundaries.
- Create or update `CONSTRAINTS.md` when the feature introduces a durable MUST / MUST NOT rule for future agents.

## Implementation Steps

1. [First step.]
2. [Next step.]
3. [Final integration step.]

## Tasks

- [ ] [Small executable task.]
- [ ] [Small executable task.]

## Verification Plan

| Scenario / criterion | How it is verified | Expected result |
|---|---|---|
| `[ABC]-00N` — [scenario name] | [test name / command / manual check] | [result] |

- Standard gate: `./init.sh` [and any other command].
- E2E: [command and specs to add or update, or why not needed].

For `init.sh`: it runs non-blocking startup/verification checks, never starts long-running processes (e.g. a dev server), and may print follow-up commands.

## Evidence To Capture

Record in `progress.md`:

- [Command output, test names, screenshots or manual results.]

## Validator Checklist

- [ ] Implementation stays within the delta and the non-goals.
- [ ] Every scenario in the delta passes, with evidence.
- [ ] Acceptance criteria in `feature.md` are met.
- [ ] E2E coverage added or updated, or justified.
- [ ] `docs/specs/` untouched until close; `progress.md` and `feature_list.json` updated.
- [ ] No unrelated behavior or extra feature work added.
```
