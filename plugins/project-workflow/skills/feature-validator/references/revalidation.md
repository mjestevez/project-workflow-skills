# Revalidation after a repair

When the task says it is a revalidation, with the findings of the last validation and the files that changed, do not review the whole feature again:

- judge the gate under the Standard gate rules in SKILL.md and rerun the failing focused checks for the earlier findings;
- check the scenarios whose code the changed files touch, even when no finding named them; when the findings are none, that is the whole check;
- for user adjustments after the final review, also check that they answer the user's feedback and stay within the delta and its non-goals;
- widen the review only when the changes touch shared code or the gate fails in an area no finding named;
- return one record for this round as the Handoff section in SKILL.md describes, with the earlier rounds summarized in its `report` under `## Earlier Rounds`, one plain line each (`Round N — revise: <finding IDs>`).
