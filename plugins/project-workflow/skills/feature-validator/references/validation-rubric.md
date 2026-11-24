# Feature Validation Rubric

Use this rubric after implementation and before closing the feature. All paths are relative to the repository root.

Status and verdict convention:

- `implemented` in `feature_list.json` means the implementer self-verified the feature and recorded evidence in `progress.md`. It is not acceptance.
- `accept`, `revise` and `block` are validator verdicts. The orchestrator persists `accept` by closing the feature (`done`).

| Category | Question | Pass Signal | Fail Signal |
| --- | --- | --- | --- |
| Correctness | Does the implementation match the delta? | Every added/modified requirement's scenarios pass or have strong evidence; removed behavior is gone. | Behavior missing, fake or materially different from the delta. |
| Regressions | Do the untouched requirements of the affected specs still hold? | Their tests pass, or the changed paths clearly preserve their scenarios. | An existing requirement no longer behaves as its spec says. |
| Mergeability | Can the delta be applied to `docs/specs/` on close? | Specs exist or are declared new; added IDs free; modified/removed IDs exist; modified requirements carry full text; specs untouched. | Unknown spec, ID collision, partial modified text, or specs edited during implementation. |
| Verification | Did required checks actually run with evidence? | Exact commands/results per scenario recorded in `progress.md` and rerunnable. | No evidence, hidden failures, or only verbal confidence. |
| E2E coverage | For observable user/API flows, was persistent E2E updated when available? | Repo E2E covers the changed flow, or the plan justifies why not. | Only manual smoke evidence after an E2E harness exists for an E2E-testable flow. |
| Scope discipline | Did implementation stay inside the delta and non-goals? | No unrelated feature work or broad refactors. | Adjacent features implemented opportunistically. |
| Architecture | Does code respect documented boundaries and patterns? | Dependencies and layers match `ARCHITECTURE.md` / repo patterns. | Ad hoc architecture, boundary violations, tangled coupling. |
| Security/access | Does the diff avoid obvious security/privacy regressions? | Auth, secrets, input, data exposure and external calls handled for this feature. | Secrets committed, auth bypass, unchecked input, private data exposure. |
| Maintainability | Can a fresh agent understand and extend this? | Clear structure, small files, tests named by requirement where useful. | Obscure logic, oversized files, duplicated rules, unclear ownership. |
| Durable docs | Did durable knowledge land in the right artifact? | `AGENTS.md`, `ARCHITECTURE.md`, `CONSTRAINTS.md` updated only when warranted; behavior only in the delta. | Important rules only in chat/code, behavior documented outside the delta, stale docs. |
| Handoff readiness | Can the next session continue safely? | `progress.md` and the feature's status reflect the actual state and next step. | State lies, omits blockers or requires oral context. |

## `init.sh` Validation Rule

After the repo has a runnable baseline, `init.sh` is expected to execute the non-blocking standard gate. It should not merely print the commands.

Acceptable:

- runs lint/typecheck/tests/build or the repo-equivalent non-blocking checks,
- exits non-zero when those checks fail,
- prints manual commands such as `pnpm dev` only after checks pass.

Not acceptable after bootstrap:

- only echoes "run pnpm lint && pnpm test",
- starts a long-running dev server,
- reports success without executing any check.

If this rule is violated, use verdict `revise` unless the repository is still explicitly pre-bootstrap.

## Severity Guidance

- Critical: unsafe, data-loss, security, build cannot run, or feature is fundamentally wrong.
- High: a scenario fails, an existing requirement regressed, the delta cannot be merged, required verification missing, or major architecture violation.
- Medium: maintainability/doc gap likely to hurt future sessions.
- Low: polish, naming, small clarity issue.

## Verdict Guidance

- `accept`: no critical/high findings, no regressions, delta mergeable; evidence is adequate.
- `revise`: fixable critical/high/medium findings with clear next actions.
- `block`: cannot validate, wrong feature, missing delta, unsafe state, or implementation must be rethought.

## Required Finding Format

Every finding that prevents acceptance must be actionable enough for an implementer to execute.

```md
### Finding: <short title>

- Severity: Critical/High/Medium/Low
- Evidence: <file path, command output, diff detail, requirement ID>
- Why it matters: <impact on correctness, harness reliability, security, architecture, or handoff>
- Required change: <concrete outcome required>
- Suggested implementation:
  1. <specific step>
  2. <specific step>
  3. <specific step>
- Verification after fix:
  - <command or scenario>
  - <expected result>
```

## Implementation Repair Brief

When the verdict is `revise`, include a compact section that can be pasted into the implementer's next session:

```md
## Implementation Repair Brief

Goal: <what must be corrected>

Do:
1. <ordered implementation step>
2. <ordered implementation step>
3. <ordered implementation step>

Do not:
- <scope boundary>
- <scope boundary>

Run:
- <verification command>
- <verification command>

Update:
- <state/doc artifact>
- <state/doc artifact>
```

The repair brief should not be vague. Prefer "change `init.sh` so it executes `pnpm lint`, `pnpm typecheck`, `pnpm test`, and `pnpm build`, but does not start `pnpm dev`" over "improve init.sh".

## Validation Record

On `accept`, return this record for the orchestrator to save as `docs/features/<id>/validation.md` (it is archived with the feature):

The feature board reads the verdict line. Write it exactly as `- Verdict: accept`, once, with no bold, code or trailing notes. Fill in the bracketed placeholders; keep the rest of the structure.

```md
# Validation — [feature title]

- Date: YYYY-MM-DD
- Verdict: accept

## Client Summary

- [What changed for the user, in plain words, as built and verified.]
- [Differences from the summary confirmed before implementation, or "Sin diferencias".]

## Scenarios

| Requirement / scenario | Check | Result |
|---|---|---|
| `ABC-003` — [scenario] | [rerun / evidence inspected] | pass |

## Regressions

- `[area].md`: [requirements checked and how] — no regressions.

## Checks Rerun

- `./init.sh` — [result]
- [other command] — [result]

## Notes

- [Low findings accepted, things not rerun and why, security notes.]
```
