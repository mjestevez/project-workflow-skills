# Feature Validation Formats

Severities, findings, the repair brief and the validation record for `feature-validator`. `implemented` in `feature_list.json` means the implementation is ready for independent validation; only a validator `accept` persisted by the orchestrator closes the feature.

## Severity Guidance

- Critical: unsafe, data-loss, security, build cannot run, or feature is fundamentally wrong.
- High: a scenario fails, an existing requirement regressed, the delta cannot be merged, required verification missing, or major architecture violation.
- Medium: maintainability/doc gap likely to hurt future sessions.
- Low: polish, naming, small clarity issue.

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
1. `<path>` › `<symbol>` — <ordered implementation step>
2. `<path>` › `<symbol>` — <ordered implementation step>
3. `<path>` › `<symbol>` — <ordered implementation step>

Do not:
- <scope boundary>
- <scope boundary>

Validator reruns after the repair:
- <verification command>
- <verification command>

Update:
- <state/doc artifact>
- <state/doc artifact>
```

Anchor every step to the file and symbol (type, function, view, test) where you found the problem in the diff, never to a line number, so the repair session reads that range instead of searching again. The repair brief should not be vague. Prefer "change `init.sh` so it executes `pnpm lint`, `pnpm typecheck`, `pnpm test`, and `pnpm build`, but does not start `pnpm dev`" over "improve init.sh".

## Validation Record

On `accept`, return this record for the orchestrator to save as `docs/features/<id>/validation.md` (it is archived with the feature):

The feature board reads the verdict line. Write it exactly as `- Verdict: accept`, once, with no bold, code or trailing notes. After a repair, add an `## Earlier Rounds` section with one plain line per earlier round (`Round N — revise: <findings>`), never as another `- Verdict:` line. Under `## Scenarios` write one `- Criterion: ID | result` line for every scenario ID that `verify-handoff` ran, one ID per line (never `ABC-003-R1/R2` or a table): the board rejects the record otherwise. Fill in the bracketed placeholders; keep the rest of the structure.

```md
# Validation — [feature title]

- Date: YYYY-MM-DD
- Verdict: accept

## Client Summary

- [What changed for the user, in plain words, as built and verified.]
- [Differences from the summary confirmed before implementation, or "Sin diferencias".]

## Scenarios

- Criterion: ABC-003 | pass — [scenario; rerun or evidence inspected]

## Regressions

- `[area].md`: [requirements checked and how] — no regressions.

## Checks Rerun

- `gate <id>` — [pass, cached or run]
- [other command] — [result]

## Notes

- [Low findings accepted, things not rerun and why, security notes.]
```
