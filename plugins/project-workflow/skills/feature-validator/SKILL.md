---
name: feature-validator
description: Independently validate one implemented feature against its delta and acceptance criteria (docs/features/<id>/feature.md), its plan, its progress.md evidence, the current living specs and the current diff. Use when the user asks to validate, review, QA, evaluate, or accept/reject a feature after implementation. It checks behavior per scenario, regressions against the existing requirements of the affected specs, that the delta can be merged into the specs on close, verification evidence, scope, architecture, security, durable docs and handoff, then returns accept/revise/block.
---

# Feature Validator

## Shared standards

When `work-standards` is available and applicable, use it for autonomy, scope, verification and Git delivery; this skill defines artifact ownership and feature gates. Honor explicit user or project exceptions already agreed without asking again. Keep generated artifacts in the chosen document language and user-facing messages in the configured communication language.

When delegated by an orchestrator, return at the role boundary without committing or pushing; the orchestrator owns Git checkpoints and final delivery. A role handoff is not task completion.

## Path resolution

Resolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.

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
2. `docs/features/feature_list.json`
3. `docs/features/<id>/feature.md` — delta, acceptance criteria, non-goals
4. `docs/features/<id>/plan.md` — expected files, verification table, validator checklist
5. `docs/features/<id>/progress.md` — evidence and deviations
6. The specs in the feature's `areas` (`docs/specs/<area>.md`) — current requirements
7. Current git status and diff
8. Durable docs if present: `ARCHITECTURE.md`, `CONSTRAINTS.md`, `DESIGN.md` when the feature has UI
9. Files changed by the implementation

## Select The Feature

If a feature id is provided, use it. Otherwise choose the first feature with status `implemented`. Validate an `in_progress` feature only if the user asks for an interim review. Do not validate `done` features unless the user explicitly asks to revalidate. If ambiguous, ask for the feature id.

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

On close the delta is applied to `docs/specs/` mechanically. Check that:

- every spec the delta names exists, or is declared as a new spec with prefix and purpose;
- added IDs are free in the spec (and not used by another open feature's delta or the archive);
- modified and removed IDs exist in the spec, and modified requirements carry their full new text;
- `docs/specs/` was not edited by the implementation.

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
- UI follows `DESIGN.md` and any agreed visual decisions recorded in the plan. For visible changes, identify the screens and states verified and any limitations relevant to the user preview. The verdict covers technical acceptance; the orchestrator obtains visual approval.

### 8. Produce The Verdict

- `accept`: the delta and acceptance criteria are satisfied, no existing requirement regressed, the delta can be merged, evidence is adequate and state is consistent.
- `revise`: close but needs specific fixes.
- `block`: validation cannot continue, or the implementation is fundamentally wrong or unsafe.

For each finding that leads to `revise` or `block`, use the finding format in the rubric. For `revise`, also include an `Implementation Repair Brief` that the implementer can execute without this chat.

On `accept`, include a short validation record for the orchestrator to save as `docs/features/<id>/validation.md` (template in the rubric).

### 9. Write The Client Summary

With every verdict, write a "Client Summary": what the feature changes in the product, explained as if to a client who is not technical.

- Start from the "Client Summary" of `feature.md` (confirmed by the user before implementation) and describe what was **actually built and verified**. Features specified before this section existed have none: write it from the delta and say there was no confirmed summary to compare with.
- Say clearly what differs from that confirmed summary, and anything that could not be verified ("esto no se ha podido probar todavía"). With `revise` or `block`, say in plain words what is missing.
- 3-6 short bullets from the user's point of view ("ahora puedes…", "antes pasaba X, ahora pasa Y", "ya no se puede…"); no requirement IDs, code names or technical terms; domain words from `CONTEXT.md`; in the language of the repository's docs.
- Never describe behavior you did not verify.

On `accept`, it is part of the validation record.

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
