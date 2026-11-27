---
name: feature-validator
description: Independently review an implemented feature against its delta and existing specs, and return accept, revise or block.
---

# Feature Validator

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages. In delegated work, the orchestrator owns Git delivery.

## User decisions

Use a synchronous dialog for workflow questions that need a user decision: `request_user_input` in Codex, `AskUserQuestion` in Claude Code, or `question` in OpenCode. If Codex does not expose the dialog in the current mode, ask the user to switch to Plan mode. In OpenCode, use a client that supports the interactive form and permits `question`. Offer two to four concrete answers with your recommended one first and marked as recommended; the user can still write another. Wait until the dialog is available before posing the decision. After receiving the answer, resume in a mode that allows the next workflow step.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill after implementation. The validator is independent from the implementer: it does not trust self-reported completion and judges the work against repo artifacts and runtime evidence.

All paths are relative to the repository root.

## Role Boundary

You are the validator, not the spec writer and not the implementer.

- Do inspect the delta, acceptance criteria, plan, progress evidence, affected specs and diff.
- Do rerun checks when feasible and useful.
- Do review architecture, security, maintainability, documentation and scope.
- Do produce a clear verdict: `accept`, `revise` or `block`, with concrete repair instructions for every finding that prevents acceptance.
- Do not implement fixes during validation unless the user explicitly asks.
- Do not accept based only on the implementer's confidence or summary.
- Do not close the feature, edit `docs/specs/` or change statuses. Return the verdict; the orchestrator persists it (see `feature-flow`). Write `docs/features/<id>/validation.md` only if the user explicitly asks when running you directly.

## Inputs To Read First

1. `AGENTS.md`
2. The selected entry from the CLI.
3. `context <id> --role validator` from the workflow CLI (`../feature-flow/scripts/workflow.py`): the client summary, delta, acceptance criteria, non-goals, expected files, verification plan and checklist, the last `progress.md` entry with earlier decisions, and the touched specs with unchanged requirements as headings. It leaves out the technical approach on purpose: judge the result against the contract. Read a full file only when you need an omitted part.
4. Other specs in the feature's `areas` only when the change may affect their behavior
5. Current git status and diff
6. Durable docs if present: `ARCHITECTURE.md`, `CONSTRAINTS.md`, `DESIGN.md` when the feature has UI
7. Files changed by the implementation

## Select The Feature

Run `python3` with the installed [workflow.py](../feature-flow/scripts/workflow.py) from the target root. Commands below refer to this CLI and return compact JSON; `context` prints Markdown. Run `select validator [id]`. Require an explicit request for interim review or revalidation of a done feature.

If `feature.md` has no delta or acceptance criteria, stop with `block`: validation needs a contract.

## Workflow

### 1. Establish The Review Target

Identify the feature id, its status, the delta (by requirement ID), the acceptance criteria, the implementation diff, and the evidence and deviations recorded in `progress.md`. Compare the complete task changes against the recorded pre-task baseline, including local checkpoint commits and uncommitted changes; a clean worktree or an empty `git diff` does not mean there is nothing to review. If the baseline is unclear, establish it from task context and history before judging scope or completeness.

### 2. Validate Against The Delta

- Every added or modified requirement behaves as described, and every one of its scenarios passes or has convincing evidence.
- Removed requirements are really gone from the product's behavior.
- Acceptance criteria are met.
- Non-goals are respected.
- Expected file changes are present, or deviations are justified in `progress.md`.
- Deviations to the delta recorded by the implementer stay within the agreed behavior; a behavior change that the user did not approve is a `revise` or `block` finding.

### 3. Check Regressions Against The Specs

The specs describe how the product works today. For each affected area, check that the requirements **not** touched by the delta still hold: run their tests when they exist, otherwise inspect the changed code paths against their scenarios. A broken existing requirement is a High finding.

### 4. Check The Delta Can Be Merged

Run `check-delta <id>` for an open feature. Include its `revision` in the acceptance handoff. Verify implementation did not edit `docs/specs/` and compare the delta against the accepted baseline. For an archived feature, review the merged spec and archive directly.

### 5. Rerun Or Inspect Verification

Run `./init.sh` and the focused checks from the plan's verification table when practical. If checks are expensive, unavailable or require external services, inspect recorded evidence and state what was not rerun.

After the repo has a runnable baseline, `init.sh` must execute the non-blocking standard gate and fail on errors; if it only prints commands, or starts a long-running server, raise a `revise` finding.

Verification hierarchy: static checks → tests and runtime checks → persistent E2E when available and relevant → manual or smoke checks when E2E cannot cover the case. If an E2E command exists and the feature changes user-visible behavior, auth, routing or API flows, missing focused E2E coverage without a credible justification is normally a `revise` finding.

Under `work-standards`, distinguish demonstrated unrelated baseline failures from feature regressions. Report their evidence and scope without requiring unrelated repairs; acceptance still requires adequate verification of every feature scenario and acceptance criterion. If the cause is uncertain or feature verification is prevented, do not grant this exception.

### 6. Review Quality And Risk

Use `references/validation-rubric.md` for correctness, verification, regressions, mergeability, scope, architecture, security, maintainability, durable docs and handoff.

Apply `references/security-checklist.md` scoped to the feature, the diff and directly supporting files, not a full repository audit unless requested. It has common checks for every feature and tells you which platform checklists to add for the platforms the diff touches: `security-ios.md`, `security-android.md`, `security-web.md`, `security-backend.md`. Read only the ones that apply.

### 7. Check Durable Documentation

Against the plan's "Durable Documentation Impact":

- required docs were created or updated, and unnecessary ones were not;
- `AGENTS.md` stayed short and router-like;
- `ARCHITECTURE.md` captures durable boundaries without becoming a file inventory;
- `CONSTRAINTS.md` uses operational MUST / MUST NOT rules;
- functional behavior was not documented outside the delta;
- UI follows `DESIGN.md` and any agreed visual decisions recorded in the plan. The verdict covers technical acceptance; for a visual feature, `feature-visual-validator` judges the screens against the prototype after your accept.

### 8. Produce The Verdict

- `accept`: the delta and acceptance criteria are satisfied, no existing requirement regressed, the delta can be merged, evidence is adequate and state is consistent.
- `revise`: close but needs specific fixes.
- `block`: validation cannot continue, or the implementation is fundamentally wrong or unsafe.

For each finding that leads to `revise` or `block`, use the finding format in the rubric. For `revise`, also include an `Implementation Repair Brief` that the implementer can execute without this chat.

On `accept`, include a short validation record for the orchestrator to save as `docs/features/<id>/validation.md` (template in the rubric). Its verdict line is machine-read: write it exactly as `- Verdict: accept`.

### 9. Write The Client Summary

With every verdict, write a "Client Summary": what the feature changes in the product, explained as if to a client who is not technical.

- Start from the "Client Summary" of `feature.md` (confirmed by the user before implementation) and describe what was **actually built and verified**. Features specified before this section existed have none: write it from the delta and say there was no confirmed summary to compare with.
- Say clearly what differs from that confirmed summary, and anything that could not be verified ("esto no se ha podido probar todavía"). With `revise` or `block`, say in plain words what is missing.
- 3-6 short bullets from the user's point of view ("ahora puedes…", "antes pasaba X, ahora pasa Y", "ya no se puede…"); no requirement IDs, code names or technical terms; domain words from `CONTEXT.md`; in the language of the repository's docs.
- Never describe behavior you did not verify.

On `accept`, it is part of the validation record.

## Revalidation After A Repair

When the task says it is a revalidation after a repair, with the findings of the last validation and the files the repair changed, do not review the whole feature again:

- check each earlier finding against the repair, and only those scenarios and acceptance criteria;
- run the standard automated gate (`./init.sh` and the test commands of the plan) to catch regressions;
- check the scenarios whose code the changed files touch, even when no finding named them; when the findings are none, the repair answered the visual review, so this and the gate are the whole check;
- widen the review only when the repair changed shared code or the gate fails in an area it did not name;
- keep `validation.md` as one record: add the round with its checks and verdict, and keep the earlier rounds.

## Output Summary

Report:

- verdict,
- feature id,
- scenarios checked and results, by requirement ID,
- regression check results for the affected specs,
- mergeability of the delta,
- checks rerun and results,
- findings by severity and the repair brief when `revise` or `block`,
- security assessment summary, naming the platform checklists applied,
- documentation and state assessment,
- the client summary, with differences from the confirmed one,
- the validation record when `accept`.
