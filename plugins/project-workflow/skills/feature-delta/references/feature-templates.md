# Feature Templates

Two artifacts per feature, both under `docs/features/<id>/`. Write them in the language of the repository's docs. All paths are relative to the repository root.

## `feature.md` — what changes

Starts from the stub written by `feature-propose` (title, id, summary, motivation, agreed scope, impact on specs). This skill keeps the agreed scope, replaces "Impact On Specs" with the exact delta and fills the rest. Never write status here: it lives in `feature_list.json`.

```md
# [Feature title]

- Id: `short-kebab-case-id` (metadata, dependencies and status live in `feature_list.json`)

## Summary

[What changes for the user or the system when this feature is done, in two or three sentences.]

## Motivation

[Why it exists: MVP item, risk or decision it comes from, with a reference to the source doc.]

## Agreed Scope

[Kept from `feature-propose`: the plain-language bullets the user agreed. The delta covers each one.]

## Client Summary

The delta explained for someone who is not technical. Confirmed by the user, with the plan, before implementation.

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

[New statement of the requirement, only when it changes; otherwise leave it out.]

- **Scenario: [exact current name of a changed scenario, or the name of a new one]**
  - Given [context]
  - When [action]
  - Then [observable result]
- Removed scenario: [exact current name of a scenario that goes; a renamed one is removed and added]
- Unchanged scenarios: [exact current names of the scenarios that stay as they are, separated by `;`]

#### Removed

- `[ABC]-00K` — [reason].

### New spec: `docs/specs/[new-area].md`

Use this heading instead of the ordinary spec heading for a new area. Put its `#### Added` block directly below the declaration.

- Prefix: `[XYZ]`
- Purpose: [two or three sentences]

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
- Keep the structural headings and metadata keys used by the CLI (`Delta`, the spec paths, `Added`, `Modified`, `Removed`, `New spec`, `Prefix`, `Purpose`). Write the prose in the project language.
- Modified requirements carry only what changes: the close merges them into the spec, keeping the statement when none is given and every scenario the delta does not name, replacing the scenarios it changes, dropping those under `Removed scenario` and appending the new ones. Every current scenario is named once: changed, removed or in `Unchanged scenarios`.
- Requirements describe observable behavior. Classes, tables and endpoints stay out unless they are part of the observable contract.

## `plan.md` — how to build it

Written against the repo as it is when the feature is specified. If the code changes significantly before implementation starts, refresh it.

Every role reads the plan, so keep it short: about 120 lines. Point to files and patterns instead of pasting code, and do not restate the delta or its scenarios. A plan that does not fit usually means the feature should be split.

```md
# Plan — [feature title]

## Repository Research

[About 15 lines in total: one line per file, pattern or gap.]

### Files Inspected

- `[path]` — [why it matters]

### Existing Patterns To Follow

- [Pattern, convention, command or architectural choice found in the repo.]

### Current Gaps

- [Missing infrastructure, command, table, integration…]

## Technical Approach

[Implementation strategy at a level another agent can execute without re-planning: the decisions and their reasons, in about 40 lines. No code listings.]

## Expected File Changes

- `[path]` — create/modify; [reason]

List each write as a separate exact repository-relative path in backticks, including root files and dotfiles. Keep inspected dependencies in Files Inspected. The board reserves these paths before implementation.

If paths are provisional because the app is not bootstrapped yet, say so.

## Visual Design Impact

- UI involved: yes/no (the entry's `visual` field)
- Design source: `DESIGN.md` / design asset / not applicable
- Inventory (UI only): [source → reuse / extend / add / retire, rationale, affected consumers and checks]
- Screens or states affected: [list]
- Prototype: `docs/features/<id>/prototype/prototype.html`, the layout approved with this plan: its notes say what is fixed and what is indicative, and its `data-id`s are the accessibility identifiers (`data-testid` on web) the implementation gives those elements. Keep essential relationships, permitted variations and checks here after close.
- Visual review: how each frame of the prototype is reached (route, launch arguments or fixtures), so the visual validator dumps the screens the implementer built with its screen dump command. The dump is not a scenario of `verification-plan.json` nor part of the gate.

If UI is involved, follow `DESIGN.md` and list the feature-specific visual states (empty, loading, error…). If `DESIGN.md` is missing but needed, mark it as a gap instead of letting the implementer invent a style.

## Durable Documentation Impact

- `DESIGN.md` and linked catalog or examples: create/update/not needed — [affected entries or reuse only]
- `AGENTS.md`: update/not needed — [reason]
- `ARCHITECTURE.md`: create/update/not needed — [reason]
- `CONSTRAINTS.md`: create/update/not needed — [reason]
- `ENVIRONMENT.md`: update/not needed — [new required or optional tools]
- Other docs: [path or none] — [reason]

Rules:

- Functional behavior is not documented here: it reaches `docs/specs/` through the delta when the feature closes.
- Update `AGENTS.md` only when the agent workflow, startup path or repo-wide rules change.
- Create or update `ARCHITECTURE.md` when the feature establishes or changes layers, runtime surfaces, dependency direction, adapters or other architectural boundaries.
- Create or update `CONSTRAINTS.md` when the feature introduces a durable MUST / MUST NOT rule for future agents.
- Update `ENVIRONMENT.md` when the feature needs a tool, runtime or browser the project does not list yet; the user installs it before implementation.

## Implementation Phases

### Phase 1 — [goal]

- [ ] `[path]` › `[symbol]` — [what changes there].
- [ ] `[path]` (new) next to `[existing symbol or file it follows]` — [what it adds].
- Verifies: [verification rows the validator checks for this phase, by ID].
- Done when: [implementation and test coverage present at the end of this phase].

### Phase 2 — [goal]

- [ ] `[path]` › `[symbol]` — [what changes there].
- Verifies: [verification rows the validator checks for this phase, by ID].
- Done when: [implementation and test coverage present at the end of this phase].

Anchor every task where research found it, so the implementer reads that range instead of searching the file again: the file and the symbol it changes (type, function, view, test, selector, `data-id`), never a line number, which the earlier phases shift. New code names the existing symbol or file it sits next to or follows. A task that spans several places lists each anchor; keep each task to one line. For a visual task, name the prototype screen it implements.

One phase for a small feature. Each phase runs in its own implementer session, so size it to fit one: one area (for example backend, then web), about two requirements, ten files and six tasks at most. Split anything larger into two to four phases, ordered by dependency, each leaving a coherent implementation for the validator to check after the last phase. More than four phases is a sign the feature may be too big: consider proposing a split, but a longer plan is allowed.

## Verification Plan

| Scenario / criterion | How it is verified | Expected result |
|---|---|---|
| `[ABC]-00N` — [scenario name] | [test name / command / manual check] | [result] |

One row per scenario or criterion, referenced by ID: the scenario text stays in `feature.md`. A visual or layout row names the change that triggers it (layout of a screen, color tokens, palette or theme); the implementer skips it when the diff does not touch that trigger.

- Standard gate: `./init.sh` [and any other command].
- E2E: [command and specs to add or update, or why not needed].

For `init.sh`: it runs non-blocking startup/verification checks, never starts long-running processes (e.g. a dev server), and may print follow-up commands.

## Evidence To Capture

Record in `progress.md`:

- [Commands, test names and pass/fail counts, or manual results; no pasted command output.]

## Validator Checklist

- [ ] Implementation stays within the delta and the non-goals.
- [ ] Every scenario in the delta passes, with evidence.
- [ ] Acceptance criteria in `feature.md` are met.
- [ ] E2E coverage added or updated, or justified.
- [ ] `docs/specs/` untouched until close; `progress.md` and `feature_list.json` updated.
- [ ] No unrelated behavior or extra feature work added.
```
