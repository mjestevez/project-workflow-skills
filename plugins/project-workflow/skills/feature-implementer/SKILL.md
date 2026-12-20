---
name: feature-implementer
description: Implement one specified feature from its existing delta and plan, and prepare the handoff for independent validation.
---

# Feature Implementer

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator. Run your phase checks using the prepared environment and clean up only your own temporary processes. Never improvise a missing tool. When delegated, report missing prerequisites as a blocker, including the affected checks, observed failure, required remedy if known and condition for resuming. Even on retry, delegates must leave `gate --preflight`, `integration-ensure` and `integration-stop` to the environment owner. When invoked directly outside the board, you may run required project-local `## Setup` commands already authorized at the task baseline. For other installs or downloads, report the exact command and obtain explicit permission first. Respect project and host permissions. Leave pre-existing services running. Standalone work never authorizes early publication.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

## Autonomy on the board

Follow the board's recorded autonomy mode. When `PROJECT_WORKFLOW_SKIP_VISUAL=1`, plan, implement and validate applicable acceptance criteria without a prototype, prototype IDs or the visual-review handoff. Keep the feature's actual visual classification. When `PROJECT_WORKFLOW_AUTO_CONFIRM` is set, the board records the current contract revision before implementation and handles any subsequent contract revision using the selected mode. Independent functional validation still applies.

Use this skill to implement one already-specified feature. The implementer writes code and test coverage, records the handoff and leaves the repository ready for an independent validator. Work may span several sessions: `progress.md` is the resume point.

All paths are relative to the repository root.

## Role Boundary

You are the implementer, not the spec writer and not the validator.

- Do implement the selected feature as described by its delta, acceptance criteria and plan.
- Run the project's tests once per candidate you deliver, with `verify-handoff` (step 5): the validators judge that run instead of repeating it. Judging whether the feature meets its criteria stays with them.
- Do update the feature's status, `progress.md` and required durable docs.
- Do not broaden the scope beyond the delta and its non-goals.
- Do not edit `docs/specs/`. The delta is applied to the specs only when the feature is closed after validation.
- Do not silently redesign the feature. If the delta is wrong or blocked, follow "When The Delta Is Wrong" instead of improvising.
- Follow User decisions for unresolved choices or missing prerequisites such as a tool to install, credentials or access, a choice between behaviors, an unrelated repair. Never stop to ask whether to continue, to confirm a step these rules already settle, or to finish unverified work: do it.
- Never set a feature to `done` and never archive it. Return your handoff for independent validation.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. Run `context <id> --role implementer --phase <N>` (omit `--phase` on repairs and review adjustments). Use its scope, contract, phase, progress, specs, environment and code map. Check omitted sections at the source only when needed. Use the outline for text and render only selected frames.
4. Other specs in the feature's `areas` only when the change may affect their behavior
5. Durable docs if present and relevant: `ARCHITECTURE.md`, `CONSTRAINTS.md`, `DESIGN.md` when the feature has UI
6. Application files named in the plan. Each phase task and each repair step anchors its change to a file and a symbol: take its line range from the code map and read that range, not the file; use `rg -n` only for a symbol the map does not list. If the anchor is missing or does not fit, search as below and record the deviation in `progress.md`. For anything else, locate what you need with search (`rg`, `grep`) and read only the relevant ranges: a whole file only when it is under about 200 lines or you will change most of it. Avoid repeated reads. Review the consolidated diff before delivery and inspect affected callers when a contract changes or a defect recurs. Read code with the read tool, not with `cat` or `sed`. Fixtures, generated files and long data files are searched, never read whole.

## Select The Feature

Run the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root using the Python command supplied by the board or an available Python 3 interpreter. On Windows, verify the interpreter with `--version` rather than using a Microsoft Store alias. Commands below refer to this CLI and return compact JSON; its commands and arguments are in [cli.md](../feature-flow/references/cli.md), but the context already lists this role's commands: open cli.md only for an argument the context does not show, and do not run `--help`. Run `select implementer [id]`.

- If the selected feature is `draft` or has no `plan.md`, report that `feature-delta` must run first.
- If another feature is already `in_progress` in this checkout, stop and report it: at most one feature is in progress per checkout. On the feature board each feature has its own worktree and branch, so features in other worktrees never block this one.
- If the plan looks stale (the code it describes changed significantly), say so and recommend refreshing it with `feature-delta` before implementing.

## Related features

Follow the shared decisions and declared writes in context. Reuse integrated components. Report newly discovered shared files to the orchestrator before changing them so concurrent work can be coordinated. Leave index coordination fields to the proposal owner.

## Workflow

### 1. Confirm The Contract

From `feature.md` and `plan.md`, identify the delta (requirements added, modified, removed, with their scenarios), acceptance criteria, non-goals, expected file changes, durable documentation impact, implementation phases, verification plan and evidence to capture.

When resuming, start from the "Next step" of the last `progress.md` entry. For UI work, including repairs, read [visual implementation](references/visual-implementation.md) before editing and follow its precheck before delivery. Leave visual acceptance to the visual validator.

For a repair, match the assigned findings by category and ID in the supplied `handoff brief`. Fetch it only if missing or stale. Use the repair instructions and evidence, report discrepancies and leave closure to the independent validators.

If the contract is too vague to implement, stop with a concise blocker and recommend revising it with `feature-delta`.

Keep scenario commands and screen dump filters in the feature verification plan. Extend the project's capture runner through feature-local data or a module imported by the feature test. Do not append per-feature recipes to root documentation or hard-code feature branches in a shared helper. Only edit shared infrastructure for reusable behavior. Recheck a failing prerequisite in the current worktree before reporting a blocker, including an actual browser launch for browser failures.

Use the tools, fixes and paths from `ENVIRONMENT.md` and the host context. Report missing optional checks as `not run (missing <tool>)`. For required tools or services follow [Responsibilities](#responsibilities). When you find and solve a new environment problem (line endings, a path, a flag), record the problem and its fix under Known Issues in `ENVIRONMENT.md`, not in `progress.md`, and prefer fixing it in the repository (for example `.gitattributes`) over working around it.

### 2. Set Feature State

Before code changes, run `status <id> in_progress --role implementer` if it is not already in progress. Do not edit `feature_list.json` by hand.

### 3. Implement Only This Feature

Make the smallest coherent set of changes that satisfies the delta.

Work through the plan's implementation phases in order. When the task asks for one phase, as the feature board does, implement only the next pending phase, the one the last `progress.md` entry names as its next step, check that its implementation tasks are complete by inspecting the changes, and stop: the next phase starts in a new session. The pending phase is the first one whose implementation is not recorded as complete in `progress.md`. Return `phase` once the phase is implemented, even when its verification rows are pending. A plan without phases is a single phase. Record each finished phase in `progress.md`, never by ticking `plan.md`.

- Follow existing repository patterns and the plan.
- Do not implement adjacent features from the list.
- Keep existing requirements of the affected specs working, except those the delta modifies or removes.
- Add regression, unit, integration or smoke tests where they fit. Every test you add or rename starts its name with the requirement ID it verifies, then the scenario (`SCO-003 rejects a photo without a scoreboard`; in an identifier, `testSCO_003RejectsPhotoWithoutScoreboard`). A test that verifies no requirement (schema, startup, protocol) starts with `TECH` instead. Before you hand off, run `check-tests <id>` and clear its `problems`: every test you added names an ID or `TECH`, and every requirement the delta adds or modifies has a test that names it. One you leave (a requirement only a manual scenario can prove) goes in `progress.md` with the reason.
- Before adding a test, look for one that already names the same requirement and scenario (`check-tests --list`): extend it instead of repeating it in another layer. Prove a rule in the lowest layer that can; an E2E test covers the user's flow, not every case of the rule.
- If the repo has a persistent E2E command and the feature changes user-visible behavior, auth, routing or API flows, add or update focused E2E coverage unless the plan justifies not doing so.
- Follow `references/implementation-rules.md` for durable documentation and `init.sh`.

### 4. When The Delta Is Wrong

For plan deviations, user adjustments or a delta mismatch, follow [replanning](references/replan.md). Never edit `feature.md`. Return `replan` before changing code that needs a different contract.

### 5. Prepare The Validation Handoff

For each risk, check the actual input, distinguishing fixture and observable assertion. Confirm the selected cases ran in the intended environment. A test name alone cannot prove coverage. When fixing a recurring defect, reproduce it, explain why the last change missed it and exercise sibling states of the same component. For retries, control response order and check persisted state after recovery.

Review the diff for incomplete implementation and coverage. Run `verify-handoff <id> --actor implementer` once on the candidate you deliver: after the last phase, after a repair that touches code, tests or gate files, and when resuming before delivery. It runs the static and standard gates and the required risk commands, reuses a gate already recorded for the same tree, and returns `passed` with the `cause` and the `steps` when one fails. After a repair that only touches presentation files (`ENVIRONMENT.md`'s `## Presentation`), the orchestrator may keep the functional acceptance: still run it, which reuses or reruns the gate as the tree requires. In an interim phase do not run it: run the focal tests of what the phase touched (the test files and requirement IDs it changed), and the whole suite only when the phase changes something every later phase rests on and you say why in `progress.md`. Correct failed or omitted checks and rerun after changes. Record the observable results and any self-corrections made before the first handoff in `progress.md`. Return `blocked` only with an external impediment, its evidence, its owner and the observable condition for resuming.

After updating state (step 6) and before answering, run `handoff submit <id> --role implementer --outcome <outcome> --input <file>` with JSON `{"summary": "…"}` (on `blocked`, also `blocker {impediment, owner, resume_when}`). It records the handoff and returns `problems`: evidence missing or stale for the candidate (not looked for on `phase`), no new `progress.md` entry, a `feature.md` that changed after the approval. Fix what you can and submit again in the same turn; explain in the summary any problem you leave. Return its `handoff_id` in the result. `handoff brief <id> --role implementer` shows the formats.

Record the verification rows and reproduction details the validators need. If the feature creates or updates `init.sh`, follow the rule in [implementation-rules.md](references/implementation-rules.md).

### 6. Update State

At the end of every session, finished or not:

- add an entry to `progress.md` with `log <id> --title "<short goal>" --input <file>` (body template in `references/implementation-rules.md`), with what changed, pending verification and reproduction details, deviations, blockers and the exact next step;
- update durable docs required by the plan or discovered during implementation;
- set the status with `status <id> <status> --role implementer`:
  - `implemented` — implementation and planned test coverage complete; ready for independent validation;
  - `in_progress` — partial implementation, including a finished phase with more phases pending (return outcome `phase`, with the next phase as the entry's next step);
  - `blocked` — cannot continue; reason in `progress.md`.

After a repair from the visual validator, report whether it changed only presentation (layout, styles, copy, assets) or also behavior code (state, data, validation, navigation): return outcome `logic` for the latter, so the validator rechecks it.

### 7. Leave Validator-Ready State

Before finishing, ensure a fresh validator can review without this chat: changes saved, temporary files removed, evidence in `progress.md`, docs and state consistent, `docs/specs/` untouched.

## Output Summary

Report:

- feature id and status set,
- what was implemented (by requirement ID),
- verification pending and reproduction details,
- files changed,
- delta or plan deviations,
- whether the feature is ready for independent validation, or the next step if not.
