---
name: feature-implementer
description: Implement one specified feature from its existing delta and plan, and record verification evidence.
---

# Feature Implementer

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to implement one already-specified feature. The implementer writes code, runs the required checks, records evidence and leaves the repository ready for an independent validator. Work may span several sessions: `progress.md` is the resume point.

All paths are relative to the repository root.

## Role Boundary

You are the implementer, not the spec writer and not the validator.

- Do implement the selected feature as described by its delta, acceptance criteria and plan.
- Do self-verify with the checks required by the plan and the repo harness.
- Do update the feature's status, `progress.md` and required durable docs.
- Do not broaden the scope beyond the delta and its non-goals.
- Do not edit `docs/specs/`. The delta is applied to the specs only when the feature is closed after validation.
- Do not silently redesign the feature. If the delta is wrong or blocked, follow "When The Delta Is Wrong" instead of improvising.
- Ask the user only what the delta, the plan and this skill leave open, or what only the user can provide: a tool to install, credentials or access, a choice between behaviors, an unrelated repair. Never stop to ask whether to continue, to confirm a step these rules already settle, or to finish unverified work: do it.
- Never set a feature to `done` and never archive it; closing belongs to the orchestrator after validator `accept`.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. `context <id> --role implementer --phase <N>` from the workflow CLI (`../feature-flow/scripts/workflow.py`), with `N` the phase you implement (leave `--phase` out for a repair or a review adjustment): the delta, acceptance criteria, non-goals, the plan without its research, the last `progress.md` entry with earlier decisions, the touched specs with unchanged requirements as headings, `ENVIRONMENT.md` with what this host has of it, for a visual feature the prototype as a text outline, and the code map: the files the feature changed and the files the phase anchors, with each declaration's line range, recomputed from the worktree. It is the feature's documentation for this session: do not read `feature.md`, `plan.md`, `progress.md`, `prototype.html` or `feature_list.json` again, and read an omitted section only when you need it.
4. Other specs in the feature's `areas` only when the change may affect their behavior
5. Durable docs if present and relevant: `ARCHITECTURE.md`, `CONSTRAINTS.md`, `DESIGN.md` when the feature has UI
6. Application files named in the plan. Each phase task and each repair step anchors its change to a file and a symbol: take its line range from the code map and read that range, not the file; use `rg -n` only for a symbol the map does not list. If the anchor is missing or does not fit, search as below and record the deviation in `progress.md`. For anything else, locate what you need with search (`rg`, `grep`) and read only the relevant ranges: a whole file only when it is under about 200 lines or you will change most of it. Never reread a file you already read, and never reread one after editing it: the edit's result shows the change, and every read stays in the context of every later call. Read code with the read tool, not with `cat` or `sed`. Fixtures, generated files and long data files are searched, never read whole.

## Select The Feature

Run the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root using the Python command supplied by the board or an available Python 3 interpreter. On Windows, verify the interpreter with `--version` rather than using a Microsoft Store alias. Commands below refer to this CLI and return compact JSON; its commands and arguments are in [cli.md](../feature-flow/references/cli.md): do not run `--help`. Run `select implementer [id]`.

- If the selected feature is `draft` or has no `plan.md`, stop and ask the user to run `feature-delta` first.
- If another feature is already `in_progress` in this checkout, stop and report it: at most one feature is in progress per checkout. On the feature board each feature has its own worktree and branch, so features in other worktrees never block this one.
- If the plan looks stale (the code it describes changed significantly), say so and recommend refreshing it with `feature-delta` before implementing.

## Workflow

### 1. Confirm The Contract

From `feature.md` and `plan.md`, identify the delta (requirements added, modified, removed, with their scenarios), acceptance criteria, non-goals, expected file changes, durable documentation impact, implementation phases, verification plan and evidence to capture.

When resuming, start from the "Next step" of the last `progress.md` entry. For a visual feature, the approved prototype `docs/features/<id>/prototype/prototype.html` fixes what each screen has and where: work from its outline in the context, with each frame's `data-id`s, copy and images and the notes in full (do not read, render or capture the page, and open its assets only to copy them into the app) and keep the structure, hierarchy, copy and assets its notes call fixed, and the plan's visual decisions. Give every element with a `data-id` in the prototype that same value as its accessibility identifier on native or `data-testid` on web: the visual validator finds the elements by it. Keep the project's screen dump command working for every frame of the prototype (create it the first time, as [Screen dumps](../feature-flow/references/visual-review.md#screen-dumps) says), and before you hand off a visual feature or a visual repair, run it and `check-visual <id> --stage implementation` and fix every finding it reports. Do not open its captures: the findings are measured. Name the command in your `progress.md` entry. Keep an entry under `## Try` in `ENVIRONMENT.md` that starts the app for the user to try it by hand, as [Trying the app](../feature-flow/references/visual-review.md#trying-the-app) says; add it the first time a visual feature needs it. The finish is yours: what the notes call indicative, the states and sizes it does not draw, the largest text size, interactions and motion, designed with `DESIGN.md`, the existing components and the platform's conventions so the screens look like the rest of the app. Do not copy an indicative detail as if it were a decision. A repair brief from the visual validator lists blocking findings with their screen and state: fix each one; its suggestions are optional. Leave every screen and state reproducible and record the run command, route, setup and data in `progress.md`, so the visual validator can capture them. Do not look at screenshots or other images: the screen dump command and `check-visual` measure your screens, the visual validator checks contrast and the user judges the finish by trying the app in the final review.

If the contract is too vague to implement, stop with a concise blocker and recommend revising it with `feature-delta`.

Take the environment as ready: use the tools and fixes in `ENVIRONMENT.md` and the paths the context reports for this host instead of searching for them. Do not install or download toolchains, runtimes or browsers. If a required tool is missing or too old, or the feature needs a new one, add it to `ENVIRONMENT.md` and stop with outcome `blocked`, naming what the user must install. An optional tool that is missing turns its checks into `not run (missing <tool>)`. Services listed under `## Services` in `ENVIRONMENT.md` are already running: the preflight checks and starts them before your session. A service the checks need that is not listed there goes into that section with its check and start commands (`` `docker` — check: `docker info` — start: `open -a Docker` ``); until then it is yours to start. Bring up the project's own containers, database or API as `ENVIRONMENT.md` or the repository says, and stop what you started when you finish. Block only when starting it fails or needs something only the user can give, such as credentials or access. When you find and solve a new environment problem (line endings, a path, a flag), record the problem and its fix under Known Issues in `ENVIRONMENT.md`, not in `progress.md`, and prefer fixing it in the repository (for example `.gitattributes`) over working around it.

### 2. Set Feature State

Before code changes, run `status <id> in_progress --role implementer` if it is not already in progress. Do not edit `feature_list.json` by hand.

### 3. Implement Only This Feature

Make the smallest coherent set of changes that satisfies the delta.

Work through the plan's implementation phases in order. When the task asks for one phase, as the feature board does, implement only the next pending phase, the one the last `progress.md` entry names as its next step, check its "Done when", and stop: the next phase starts in a new session. The pending phase is the first one whose "Done when" is not verified in `progress.md`: a phase left unfinished or unverified, with open findings or checks, is still the pending one, so finish and verify it without asking before moving on. Return `phase` only once that phase is verified. A plan without phases is a single phase. Record each finished phase in `progress.md`, never by ticking `plan.md`.

- Follow existing repository patterns and the plan.
- Do not implement adjacent features from the list.
- Keep existing requirements of the affected specs working, except those the delta modifies or removes.
- Add regression, unit, integration or smoke tests where they fit; name tests after the requirement ID and scenario when practical (e.g. `SCO-003 rejects a photo without a scoreboard`).
- If the repo has a persistent E2E command and the feature changes user-visible behavior, auth, routing or API flows, add or update focused E2E coverage unless the plan justifies not doing so.
- Follow `references/implementation-rules.md` for durable documentation and `init.sh`.

### 4. When The Delta Is Wrong

If implementation shows that the delta or the plan cannot be followed as written:

- **Plan only** (technical approach, files, phases, tasks): adjust `plan.md` and record the deviation and its reason in `progress.md`.
- **User feedback on the implementation** that departs from the approved prototype or the plan without changing a requirement (an image, a color, copy, spacing): apply it, since the user already decided, and record the deviation in `progress.md`.
- **Delta** (any change, even wording or a missing edge case): never edit `feature.md`. Stop and hand the proposed change, its reason and the options to the planner: return it to the orchestrator, or on the feature board return outcome `replan`. Leave application code as it is for that change. The planner decides whether it needs the user.

### 5. Self-Verify

Verify at two levels:

- **While working**, run only the narrowest check that covers what you just changed: the affected test file or spec, filtered by test name, with one browser engine and one viewport width. Do not run the whole verification table, the full E2E suite or `./init.sh` inside the edit loop.
- **At the end of a phase that is not the last, or of a repair**, once, after the last code change, run the verification rows that this phase covers (its "Verifies" line) or that the repair brief names, focused: filtered to those tests, with one browser engine, one viewport and mocked services where the project has them. Reuse recorded evidence for unaffected scenarios. When a check fails, fix it and rerun only that check until it passes, then its row once.
- **At the end of the last phase**, once, run the full rows: every browser engine, the real API or services and the persistent E2E the plan asks for. This is the only run of the whole matrix; repairs afterwards rerun only the rows their change affects, in one engine, unless the brief says otherwise.
- Do not capture screenshots or walk the states by hand to check the screens: for a visual feature, the screen dump command and `check-visual` do that once, before you hand off.

Run a check only when the diff can affect it. For visual changes, check widths, text enlargement and clipping only on screens whose layout changed, and contrast only when colors, tokens, palette or theme changed; record the others as `not run (unaffected: <reason>)`. The visual validator measures the screens afterwards: you only make sure nothing obvious is broken before handing off.

On the board, do not run `./init.sh`: the board's gate runs it after you return. In a standalone implementation, run `gate <id>` last after the final code change. Every scenario of the delta must have a result. If a required check cannot run, record exactly why and what is missing.

Send the output of builds, tests and E2E runs to a log file in the system temporary directory, never into the session, and read only the exit code, the summary and the failures: for example `<command> > "$log" 2>&1; echo "exit $?"; tail -n 30 "$log"`, then `grep` the failing tests with a few lines of context. Prefer quiet or summary reporters where the tool has them (Playwright `--reporter=line`, Gradle `-q --console=plain`). Everything printed stays in the context of every later call.

Use the strongest applicable levels available today:

1. static checks (format, lint, typecheck, build),
2. tests and runtime/startup checks,
3. persistent E2E when available and the feature affects an observable user or API flow,
4. manual user-flow or smoke checks when E2E is not available or cannot cover the case.

If the feature creates or updates `init.sh`, it must execute the non-blocking standard checks for the current repo state and never start long-running servers. An informational-only script is acceptable only while the repo is explicitly pre-bootstrap.

If a check fails because of this feature, fix it or leave the feature `in_progress` / `blocked` with a clear reason. Under `work-standards`, a demonstrated pre-existing unrelated failure may be recorded without blocking `implemented` if all feature scenarios and acceptance criteria remain verified. Consult the user before unrelated repairs. Unknown causes or failures preventing feature verification remain blockers. Do not hide failures.

### 6. Update State

At the end of every session, finished or not:

- add an entry to `progress.md` with `log <id> --title "<short goal>" --input <file>` (body template in `references/implementation-rules.md`), with what changed, the verification results per scenario, the evidence, deviations, blockers and the exact next step;
- update durable docs required by the plan or discovered during implementation;
- set the status with `status <id> <status> --role implementer`:
  - `implemented` — every scenario and acceptance criterion self-verified with evidence recorded; ready for independent validation;
  - `in_progress` — partial or unverified work, including a finished phase with more phases pending (on the feature board, return outcome `phase`, with the next phase as the entry's next step);
  - `blocked` — cannot continue; reason in `progress.md`.

After a repair from the visual validator, report whether it changed only presentation (layout, styles, copy, assets) or also behavior code (state, data, validation, navigation): on the feature board, return outcome `logic` for the latter, so the validator rechecks it.

### 7. Leave Validator-Ready State

Before finishing, ensure a fresh validator can review without this chat: changes saved, temporary files removed, evidence in `progress.md`, docs and state consistent, `docs/specs/` untouched.

## Output Summary

Report:

- feature id and status set,
- what was implemented (by requirement ID),
- verification run and results,
- files changed,
- delta or plan deviations,
- whether the feature is ready for independent validation, or the next step if not.
