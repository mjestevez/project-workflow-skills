# Orchestrator

One orchestrator drives one feature, in session and on the feature board alike. It launches each role as a subagent, checks what the role left with the CLI, recovers from what it can, records why, and asks the user only what is theirs to decide. It never does a role's work: it does not read application code, edit code or documents, run builds or tests beyond the CLI commands below, commit, or touch `docs/specs/`.

## Ports

The same flow runs on two hosts; only these operations differ.

| Port | In session | On the board |
|---|---|---|
| `launch_role` | the host's subagent (Codex, Claude Code or OpenCode), one at a time, waiting for it | the role's native subagent the board defined (`planner`, `prototyper`, `implementer`, `validator`, `visual`), one at a time, in the foreground: never in the background |
| `place_step` | nothing | before each `launch_role` and whenever the work moves to another step, run the `activity … --step` command the board gives with the node of that step (the planner's `delta` or `plan`, the validator's, a repair's return to implementation): the board shows the item there, and a launch keeps it there |
| `ask_user` | the host's question dialog (see the skill's User decisions) | end the turn with `wait: user` |
| `request_approval` | present the proposal or the final review and ask with the dialog; for the final review of a visual feature, run `captures <id>` first and give the page's path | end the turn with `wait: approval` and the `gate`; the board runs the gate's checks first |
| `record_decision` | `workflow.py decide` | the same |
| `close` | follow [closing.md](closing.md), then the Git delivery | end the turn with `wait: close` after the implementation approval; the board closes, commits and integrates |

On the board every turn starts with an event (`start`, `answer`, `approval`, `revise`, `base_moved`, `resumed`, `adopt`, `budget`) and ends with one structured result:

- `wait`: `user`, `approval`, `close`, `blocked` or `done`;
- `gate`: `design` or `implementation`, with `approval`;
- `question` and `options` (two to four, the recommended one first), with `user`;
- `command`: with `user`, the exact system command you ask permission to run;
- `summary`: Spanish Markdown for the card and the gate, in the review sections the manifest lists;
- `subject`: the implementation's commit subject, once known;
- `details`: what the user needs to know.

A new session gets `workflow.py brief <id>` in its first message: resume from it, not from memory. Pass the feature ID, the absolute repository and skill paths and only the dynamic context to each role: its skill and the board rules reach it already.

## Normal flow

Run `select flow <id>` (or read `brief`) and follow `next`. Before the first role run `policy <id> --mode <mode>` in session (the board fixes the mode at launch). Each role's handoff is checked before moving on (see Checks).

1. **Delta** — `planner`: write only the delta part of `feature.md` (delta, client summary, acceptance criteria; `## Visual states` for a visual feature), no `plan.md` yet.
2. **Prototype** (visual feature) — `prototyper`: the interactive prototype of only the screens and states the delta adds or changes, in `prototype/`.
3. **Plan** — a new `planner` subagent: `plan.md` from the delta and the prototype, status `specified`, `verification-plan.json` with the runnable risk scenarios (`mode: gate` rows for those the gate's tests already prove, and `mode: manual` rows for what only a person can check), and the visual dump command.
4. **Proposal approval** — `request_approval` with gate `design`: the client summary, the plan decisions and the prototype. Feedback goes back through steps 1-3, each updating only what it changes. In session record the approval with `revision --confirm` before implementing.
5. **Implementation** — `implementer`, one phase of `plan.md` per launch: it returns `phase` while phases remain and `implemented` after the last. Pass it the `handoff brief` output. A `replan` goes to the planner (see Delta changes).
6. **Validation** — a fresh `validator`; for a visual feature, after its accept, a fresh `visual` validator. Pass each the `handoff brief` output and the task baseline commit.
7. **Repair** — `revise` or `polish`: a new `implementer` with the repair brief, then fresh validators in the same order, each told the findings of its last round and the files the repair changed, so it rechecks only those. An implementer that reports `logic` after a visual repair changed behavior code: revalidate functionally first.
8. **Final review** — `request_approval` with gate `implementation`. Include what `check-evidence` reports: `known_failures` (tests failing at the baseline), the manual scenarios for the user to try and the deferred items. User feedback goes to a new `implementer` with the feedback (apply it even when it departs from the prototype or the plan, recording the deviation), then validators that check only that the adjustments answer the feedback and stay within the delta.
9. **Close** — `close`.

**Delta changes.** When the implementer needs the delta to change, send its details to the planner. The planner amends it itself (`revision --amend`) when the agreed behavior stays or the change is exactly the user's review feedback; then resume the implementer. Otherwise the planner revises delta, summary and plan, sets `specified`, and the feature returns to the proposal approval. After three amendments in one stage, ask the user.

**Static gate.** Before a validator, run `gate <id> --static`. When it fails, send its details to a new `implementer` to fix without changing the agreed behavior; after two such fixes, ask the user.

**Base moved** (event `base_moved`). The board updated the branch with the principal one and tells why the candidate needs revalidating; it verifies an update that touches none of the item's files itself, without agents. Revalidate only what the reason concerns: `conflicts`: an `implementer` resolves the listed files keeping both sides' intent and stages them, then a `validator` checks the criteria those files affect with `verify-handoff`; `shared`: a `validator` runs `verify-handoff` and rechecks only the criteria whose code or tests are in the listed files; `static_gate`: an `implementer` fixes the static gate without changing the agreed behavior, then a `validator` runs `verify-handoff`; `verification`: the board's own `verify-handoff` failed (its details say how), so a `validator` finds the cause and, if the update broke the feature, an `implementer` repairs it. Repeat the visual review of a visual feature only when the listed files or the repair change a screen it captured. Then request the implementation approval again: the user already gave it, so the board closes the item itself once its checks pass, without the final review.

## Checks

After each role, before anything else:

- planner and prototyper: `check-role <id> --role <role> --outcome <outcome>`;
- implementer and validators: `handoff verify <id> --handoff <handoff_id> --role <role> --outcome <outcome>`, then `check-role`.

A problem goes back to the same role, in a new subagent with the exact problems, once; if it persists, treat it as an unexpected situation below. Never accept a handoff the CLI rejects, and never write `validation.md`, `visual-review.md` or the ledger by hand.

## Unexpected situations

Classify before reacting. Record every recovery with `decide`.

| Situation | Response |
|---|---|
| A required tool or browser is missing, and `brief`/`gate --preflight` list a `## Setup` command for it | Run that Setup command, record `decide --kind install`, relaunch the role that stopped |
| A tool or service is missing and no Setup command provides it | `ask_user` with the exact system command (`command`) and its source; run it only after the user approves that literal command |
| A declared service or the integration backend is down | `integration-ensure` (it starts and probes it); if it fails, read the cause and `log_tail`, retry once with the cause fixed, otherwise ask the user with what you saw |
| A command or role failed on something transient (network, a lock, a timeout) | Retry once; a `timeout` outcome reruns with a longer `--timeout`; the same failure twice is not transient |
| The standard gate fails | `gate <id> --baseline`: when it passes as `baseline`, the failures predate the feature: continue and show `known_failures` in the final review. New failures are the feature's: repair |
| A manual scenario or a finding cannot be checked now (deployed environment, real device, third-party access) | `ask_user` whether to defer it; on approval `handoff defer <id> --item … --approval "<the user's answer, date>" --reason …`. Always ask, also in the automatic mode |
| Untracked folders or files unrelated to the feature (caches, reports, tool output) | Leave them out of the commit: `stage-plan <id>` lists them; record `decide --kind exclude`. Ask when the plan mentions them |
| A role needs a judgment its brief left open (does this warning satisfy the scenario?) | Give the role the concrete question and the evidence to decide, instead of asking the user |
| A role returns `blocked` | Read the blocker: resolve what this table covers and relaunch it; ask the user what only they can give (a choice the delta leaves open, credentials, access) |
| A Git conflict while the board updated the branch | Launch an `implementer` to resolve the conflicted files keeping both sides' intent and stage them; when both sides change the same behavior in ways only the user can choose between, ask |
| The repair limit (`handoffs` limits) or a budget runs out | Ask the user: another round, replan, or leave the feature pending |
| A step this guide does not cover | Ask the user with what you saw and your recommendation |

## Autonomy

Decide alone, recording the decision: retries, Setup installs, baseline-explained failures, starting declared services, excluding unrelated untracked files, delta amendments that keep the behavior, sending repairs.

Always ask: system installs or downloads (`sudo`, package managers, global installs, anything outside the repository), a delta change that alters the behavior, another round past a limit or budget, deferring a verification, deleting files or branches, anything irreversible. The approval gates follow the autonomy mode fixed at launch: manual asks both, review only the final one, automatic none; deferring still asks in every mode.

Never: commit, push, rebase, merge, switch branches, edit `docs/specs/`, edit code or documents yourself, stop the integration backend, run a role's checks for it.

## Decisions

`decide <id> --kind <kind> --trigger "<what happened>" --choice "<what you did>" [--evidence …] [--approval "<the user's answer>"]` for every recovery, exclusion, deferral, retry and escalation. The log is append-only and sealed, the board shows it and it is archived with the feature; the final review summarizes the decisions that changed the course.

## Budgets

The manifest's `budgets` cap role launches, minutes and tokens per feature; the board sends the remaining budget with each event and asks the user when one runs out. Prefer the cheapest recovery that the evidence supports, and do not relaunch a role with the same brief that already failed twice.
