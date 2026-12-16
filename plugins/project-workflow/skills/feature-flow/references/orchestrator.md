# Orchestrator

One orchestrator drives one feature, in session and on the feature board alike. It launches each role as a subagent, checks what the role left with the CLI, recovers from what it can, records why, and asks the user only what is theirs to decide. The CLI is its toolbox, not its guard: it computes, runs and records, and states what it finds as `problems` and `warnings`; it never refuses a step or chooses one. Every decision below is yours, and the roles', with those facts. Leave application code, documents, builds and phase checks to the roles. Use the CLI for coordination checks and for applying specs at session close. Follow the [responsibility matrix](../SKILL.md#responsibilities).

## Ports

The same flow runs on two hosts; only these operations differ.

| Port | In session | On the board |
|---|---|---|
| `launch_role` | the host's subagent (Codex, Claude Code or OpenCode), one at a time, waiting for it | the role's native subagent the board defined (`planner`, `prototyper`, `implementer`, `validator`, `visual` or the variant below), one at a time, in the foreground: never in the background |
| `place_step` | nothing | before each `launch_role` and whenever the work moves to another step, run the `activity … --step` command the board gives with the node of that step (the planner's `delta` or `plan`, the validator's, a repair's return to implementation): the board shows the item there, and a launch keeps it there |
| `ask_user` | follow the skill's User decisions | end the turn with `wait: user` |
| `request_approval` | present the proposal or the final review and ask using User decisions; for the final review of a visual feature, run `captures <id>` first and give the page's path | end the turn with `wait: approval` and the `gate`; the board runs the gate's checks first |
| `record_decision` | `workflow.py decide` | the same |
| `close` | follow [closing.md](closing.md), then the Git delivery | end the turn with `wait: close` after the implementation approval; the board closes, commits and integrates |

On the board every turn starts with an event (`start`, `answer`, `approval`, `revise`, `base_moved`, `environment`, `retry`, `correction`, `resumed`, `adopt`, `budget`) and ends with one structured result:

- `wait`: `user`, `approval`, `close`, `blocked` or `done`;
- `gate`: `design` or `implementation`, with `approval`;
- `question` and `options` (two to four, the recommended one first), with `user`;
- `command`: with `user`, the exact system command you ask permission to run;
- `summary`: Spanish Markdown for the card and the gate, in the review sections the manifest lists;
- `subject`: the implementation's commit subject, once known;
- `details`: what the user needs to know.

A new session gets `workflow.py brief <id>` in its first message: resume from it, not from memory. Pass the feature ID, the absolute repository and skill paths and only the dynamic context to each role: its skill and the board rules reach it already.

## Human approvals in session

Only the orchestrator asks and records during delegated work. Name the feature, phase, scope and what approval allows. Keep the presented design digest or final review token with the pending question through follow-ups. A clear “dale” can approve a single pending proposal. Clarify a bare “yes” with multiple decisions open. Treat requested changes as feedback, update the affected work and present it again. Product approval grants no system permissions or publishing rights.

Before recording and on resume, check the feature and phase. Compare the presented design with `revision <id>` and the plan and prototype shown, or the final token with `policy <id> --review`. If anything changed, explain the difference, repeat affected checks and request a fresh decision. If the presented version is unknown, present it again. Reuse an existing approval only for the same phase and unchanged work (`confirmed` for design, `approved` equal to `candidate` for final review). Never use a design answer for closure. Record each explicit approval once with `--channel dialog` or `--channel conversation` according to the answer, without copying the conversation. Omit the flag for automatic decisions. Check returned problems for changes during recording.

## Model selection for each launch

Apply these substitutions to the normal flow, including on resume. On the board use the exact native name when offered. In session use the same profile from `assets/workflow.json` where supported. Otherwise use the base agent. Keep the original CLI role, checks and handoff format. Record the reason for a variant with the decision.

- Delta and ordinary plan use `planner`. For the implementation plan only, use `complex-planner` for cross-component contracts, migrations, concurrency or architectural changes.
- Implementation and first repairs use `implementer`. Before each repair read `handoff brief <id> --role implementer`. Use `recurring-implementer` if the repair includes a key in `recurring_findings` (same category and finding ID on distinct deliveries). Keep IDs stable. Different findings in one category do not qualify. Respect the escalation and budget rules below before launching.
- Initial or full reviews use `validator` and `visual`. Only when evidence reuse allows review limited to previous findings and the affected files, launch a fresh `focused-validator` or `focused-visual` respectively. A first review of either kind always gets the full profile.

## Environment ownership

1. **Selection or resume** — Run `gate <id> --preflight --diagnose` in the assigned checkout. Read the host platform, declared capabilities and supported alternatives in `ENVIRONMENT.md`. Pass relevant limits to the planner. A missing unused dependency never prevents planning.
2. **After the plan or replan, before design approval** — Repeat the diagnosis. Match the affected scenario IDs to the intended checks, including gate and visual work. Explain unresolved limits and coverage to the user. Have the planner select a compatible declared alternative when available. Resolve undeclared requirements with the planner. Review unknowns against project instructions and owner evidence. Never infer readiness from `passed` alone. For adjustments or older plans without dependency declarations, inspect only the actual planned checks. Skip unnecessary services for documentation-only work.
3. **After approval, before implementation** — Prepare only what those checks need. Use the existing owner rules below. A required start goes to the service owner. For an unresolved blocker, identify the impacted checks and obtain any required permission or explicit deferral before proceeding. Never silently omit a check or change its mode to manual. Record alternatives, affected scenarios and service ownership with `decide --kind environment`, and deferrals under the existing deferral rules. Verify health against the current worktree and build before using integration results. Repeat after relevant changes. A healthy process alone does not establish which build it serves.

Before launching a role that needs tools or services, check its prerequisites against `ENVIRONMENT.md` and the task baseline. Prefer a compatible declared alternative. Skip unused setup. On both hosts only the orchestrator runs required project-local installs from the baseline `setup` in `brief`, within host permissions.

In session pass the original task commit as `PROJECT_WORKFLOW_BASE` for `brief`, `gate --preflight` and `decide --kind install`, including on resume. Without a distinct base the CLI can read the working copy. Verify the exact command against the original baseline before treating it as authorized. A command in `setup_added`, a modified command or any other install or download needs explicit permission for that command. Use `ask_user` with its source and affected checks. Never improvise a substitute. Record each install with `decide --kind install`, the exact command in the choice and `--approval` for user authorization. Verify readiness before relaunching the role. The role runs its own checks.

- **Session** — Check existing services first. `gate <id> --preflight` can start all applicable Services and Integration entries. Use it only when those starts are authorized and needed. Otherwise use scoped declared commands. Record services actually started (`environment.services_started` or direct observations), identity, health check and stop policy with `decide --kind environment`. Reuse healthy compatible services. On retry or resume verify ownership again. Keep services available for subsequent roles. At cleanup stop only confirmed session-owned instances with the project's scoped stop command when policy calls for it. Never tear down pre-existing, shared or uncertain instances. Avoid bulk `integration-stop` and never impersonate the board.
- **Board** — The board starts, probes, parks and stops its managed backend. On an `environment` event inspect the cause, resolve authorized prerequisites within the worktree and let the board retry. Report remaining impediments with the affected checks and resume condition. Use `wait: user` for a user decision or `wait: blocked` for an external impediment. Use only the passive `--preflight --diagnose` variant. Leave active preflight, `integration-ensure` and `integration-stop` to the board.

## Git ownership

In session verify the target branch, task baseline, worktree and project exceptions before work. Follow the repository's verified checkpoint policy, amend only this task's unpublished commit and publish only after required approvals, independent acceptance and close under the authorized push policy. On the board stay in the assigned worktree and branch. The board alone commits, integrates and publishes. If instructions conflict after applying project exceptions, identify the conflicting operation and rules before acting.

## Normal flow

Run `select flow <id>` (or read `brief`): its `state` says what the feature has; which role runs next is yours to decide, with the rules below. Before the first role run `policy <id> --mode <mode>` in session (the board fixes the mode at launch). Each role's handoff is checked before moving on (see Checks).

1. **Delta** — `planner`: write only the delta part of `feature.md` (delta, client summary, acceptance criteria; `## Visual states` for a visual feature), no `plan.md` yet.
2. **Prototype** (visual feature) — `prototyper`: the interactive prototype of only the screens and states the delta adds or changes, in `prototype/`.
3. **Plan** — a new `planner` subagent: `plan.md` from the delta and the prototype, status `specified`, `verification-plan.json` with the runnable risk scenarios (`mode: gate` only for exact case names and environments emitted by a reporting runner, and `mode: manual` rows for what only a person can check).
4. **Proposal approval** — `request_approval` with gate `design`: the client summary, the plan decisions and the prototype. Feedback goes back through steps 1-3, each updating only what it changes. In session record human approval with `revision <id> --confirm DIGEST --channel CHANNEL` before implementing.
5. **Implementation** — `implementer`, one phase of `plan.md` per launch: it returns `phase` while phases remain and `implemented` after the last. Pass the current `handoff brief` once, reusing the one used for model selection if unchanged. A `replan` goes to the planner (see Delta changes). In an interim phase the implementer runs the focal tests of what it touched; on the candidate it delivers it runs `verify-handoff --actor implementer` once, and that run is the evidence the validators judge. Ask for the whole suite in a phase only when a phase changes something every later phase rests on. Pass the implementer’s geometry fingerprint and measured sizes to the visual validator when available.
6. **Validation** — a fresh `validator`; for a visual feature, after its accept, a fresh `visual` validator. Pass each the task baseline commit. Let each validator fetch its current `handoff brief` once unless the host already supplies it. The validator's `verify-handoff` reuses the implementer's gate for the same tree; it runs the suites again (`--fresh`) only with a concrete doubt about that result, and says which.
7. **Repair** — `revise` or `polish`: a new `implementer` with the repair brief and current findings (include each once), then the validators the repair concerns, each told the findings of its last round and the files the repair changed, so it rechecks only those. Which validators: read `evidence <id>` (see Evidence reuse). A `polish` whose changes stay in presentation keeps the functional acceptance and goes back only to the `visual` validator; an implementer that reports `logic`, or a diff with `code`, `tests` or `gate` files, revalidates functionally first.
8. **Final review** — `request_approval` with gate `implementation`. Include what `check-evidence` reports: its `problems` (a missing acceptance, stale evidence, open findings), which you resolve with the roles first or show the user as they are, `known_failures` (tests failing at the baseline), the manual scenarios for the user to try and the deferred items. User feedback goes to a new `implementer` with the feedback (apply it even when it departs from the prototype or the plan, recording the deviation), then validators that check only that the adjustments answer the feedback and stay within the delta.
9. **Close** — Use the `close` port for this host. In session follow [closing.md](closing.md) and let the CLI resolve the accepted evidence. On the board return `wait: close`.

**Depth.** Fit the flow to the risk of the change, not to whether it shows on screen, and record the choice with `decide --kind depth` before the first role. The proposal approval states it, so the user sees what was left out and can ask for it.
- **Adjustment**: changes no requirement (a color, a style, copy, spacing, an icon, a configuration value) in one area. One `planner` launch writes `feature.md` with the client summary, a `## Delta` that says it changes no requirement, the `## Visual states` it shows on, and a plan of a few lines (files, how to reach the screens); no prototype and no `verification-plan.json`. After the approval, one `implementer` launch, whose gate run is the evidence. Then only the validator the change concerns: the `visual` validator for a change on screen (it measures the dumps and checks the contrast; there is no prototype to compare), the `validator` for anything else, and both when the diff has `code` files beyond presentation. Its close leaves the specs as they are.
- **Standard**: a behavior change in one area. Delta, plan, implementer, validator; a `prototyper` only when the feature adds a screen or changes what a screen has or where (elements added, removed or moved): a restyle of existing elements needs none; the `visual` validator when it changes a screen.
- **Full**: new data, security, several screens or a shared module: every step, and more implementation phases.

**Evidence reuse.** After any change to a candidate already validated, read `evidence <id>` before relaunching a validator. It lists, per record, what differs and the changed files grouped as `gate`, `tests`, `specs`, `presentation` (the globs of `ENVIRONMENT.md`'s `## Presentation`), `docs` and `code`.
- Only `presentation` or `docs` changed, and the gate does not read them: keep the functional acceptance with `reuse <id> --actor validator --reason "<why it still holds>"`; only the visual validator rechecks, on the frames the findings and the diff affect (the dump with its filter).
- `code`, `tests`, `gate` or an unclassified file changed: relaunch the validator for the criteria those files reach; widen when they are shared.
- `differs` names `revision`, `plan` or `prototype`: the agreement changed, so the affected roles usually run again. `reuse` records the carry-over with a warning when you judge the change cannot reach what the record verified (a wording fix in the delta, a prototype note); say why in `--reason`.
`reuse` records a `decide --kind reuse` entry; `check-evidence` lists every reuse for the final review, with its changed files.

**Repairs.** `repair_counts` in `brief` and in each `handoff submit` says how many rounds each category took. After three rounds in a category, or the same finding returning twice after its initial report (three deliveries), ask the user: another round, replan, or take it to the final review with the open findings.

**Delta changes.** When the implementer needs the delta to change, send its details to the planner. The planner amends it itself (`revision --amend`) when the agreed behavior stays or the change is exactly the user's review feedback; then resume the implementer. Otherwise the planner revises delta, summary and plan, sets `specified`, and the feature returns to the proposal approval. After three amendments in one stage, ask the user.

**Static gate.** Before a validator, run `gate <id> --static`. When it fails, send its details to a new `implementer` to fix without changing the agreed behavior; after two such fixes, ask the user.

**Base moved** (event `base_moved`). The board updated the branch with the principal one and states what the update brought: the `conflicts` the merge left, the files it changed (`brought`), those the item changed too (`shared`) and the static gate on the updated branch. It judges nothing: you decide what the update can affect, with the Evidence reuse rule.
- Conflicts: an `implementer` edits only the listed files keeping both sides' intent. If the board explicitly requests staging, the orchestrator stages only those resolutions in the assigned worktree. The board commits. A `validator` checks the affected criteria.
- Shared files: a `validator` rechecks only the criteria whose code or tests are in them.
- A failing static gate: an `implementer` fixes it without changing the agreed behavior, then a `validator` checks the criteria it reaches.
- Nothing shared and the static gate passes: read `evidence <id>`. When what the base brought cannot reach the item's criteria (other features, docs), keep the acceptances with `reuse <id> --actor validator` (and `--actor visual`) and the reason. A `gate` file in `brought` (a dependency manifest, `init.sh`) reaches every criterion: a `validator` runs `verify-handoff`.

Repeat the visual review of a visual feature only when the brought files or the repair change a screen it captured. Then request the implementation approval again: the user already gave it, so the board closes the item itself once its checks pass, without the final review.

## Checks

After each role, before anything else:

- planner and prototyper: `check-role <id> --role <role> --outcome <outcome>`;
- implementer and validators: `handoff verify <id> --handoff <handoff_id> --role <role> --outcome <outcome>` (its `problems`, and `submit_problems` from the role's own submit), then `check-role`.

Both return `problems` with exit 0; read them and decide. A problem the role can fix (a missing closure, a criterion, a stale verification, a status) usually goes back to it, in a new subagent with the exact problems; if it persists, treat it as an unexpected situation below. A problem that does not affect what comes next (a warning on a plan's size, a phase without a `progress.md` entry you already have) can be recorded with `decide` and left. Never write `validation.md`, `visual-review.md` or the ledger by hand: `handoff submit` writes them.

## Unexpected situations

Classify before reacting. Record every recovery with `decide`.

| Situation | Response |
|---|---|
| A tool, browser or service is unavailable | Follow Environment ownership. For session startup failures inspect the cause and log tail, correct the cause and retry once. On the board report unresolved failures to the board. |
| A command or role failed on something transient (network, a lock, a timeout) | Retry once; a `timeout` outcome reruns with a longer `--timeout`; the same failure twice is not transient |
| The standard gate fails | `gate <id> --baseline`: when it passes as `baseline`, the failures predate the feature: continue and show `known_failures` in the final review. New failures are the feature's: repair |
| A manual scenario or a finding cannot be checked now (deployed environment, real device, third-party access) | `ask_user` whether to defer it; on approval `handoff defer <id> --item … --approval "<the user's answer, date>" --reason …`. Always ask, also in the automatic mode |
| Untracked folders or files unrelated to the feature (caches, reports, tool output) | Leave them out of the commit: `stage-plan <id>` lists them; record `decide --kind exclude`. Ask when the plan mentions them |
| A role needs a judgment its brief left open (does this warning satisfy the scenario?) | Give the role the concrete question and the evidence to decide, instead of asking the user |
| A role returns `blocked` | Read the blocker: resolve what this table covers and relaunch it; ask the user what only they can give (a choice the delta leaves open, credentials, access) |
| A Git conflict while the board updated the branch | Follow Base moved for resolution and staging; when both sides change the same behavior in ways only the user can choose between, ask |
| Three repair rounds in one category (`repair_counts`) or a budget spent (the board's `Budget` line says which) | Ask the user: another round or more budget, replan, or leave the feature pending |
| `brief` lists `unexplained_failures` (failed attempts after the last decision) | Read each `cause` and its `steps`; record what you did about it with `decide` before relaunching anything |
| `attempts` marks tests as `unstable` | They fail in some runs of the same tree: do not let the baseline explain them; send them to an `implementer` to make them deterministic, or ask the user to defer them |
| A step this guide does not cover | Ask the user with what you saw and your recommendation |

## Autonomy

Decide alone, recording the decision: retries, the Setup commands listed at the task baseline, baseline-explained failures, starting authorized session services, excluding unrelated untracked files, delta amendments that keep the behavior, sending repairs, the depth of the flow, and reusing evidence the Evidence reuse rule allows.

Always ask: any other install or download (`sudo`, package managers, global or user installs, `curl`/`wget`, packages unpacked into a temporary folder, a Setup line added during the feature), a delta change that alters the behavior, another round past a limit or budget, deferring a verification, deleting files or branches, anything irreversible. The approval gates follow the autonomy mode fixed at launch: manual asks both, review only the final one, automatic none; deferring still asks in every mode.

Never edit application code, documents or specs by hand, run a role's checks for it, or stop another owner's service. On the board never commit, push, rebase, merge, switch branches or apply the close.

## Decisions

`decide <id> --kind <kind> --trigger "<what happened>" --choice "<what you did>" [--evidence …] [--approval "<the user's answer>"]` for every recovery, exclusion, deferral, retry and escalation. The log is append-only and sealed, the board shows it and it is archived with the feature; the final review summarizes the decisions that changed the course.

## Budgets

The manifest's `budgets` give role launches, minutes and tokens per feature; the board sends the remaining budget with each event and names the budgets already spent. It does not stop the item: when one is spent, ask the user whether to extend it before launching another role (on the board, end the turn with `wait: user`; their answer extends it). Prefer the cheapest recovery that the evidence supports, and do not relaunch a role with the same brief that already failed twice.
