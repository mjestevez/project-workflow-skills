# Functional Spec Template

Use this structure for every `docs/specs/<area>.md`. Write the prose in the repository's document language. For new specs, use the structural headings and keys below. The workflow CLI also recognizes `Requisitos`, `Defectos conocidos`, `Historial`, and `Prefijo` in existing specs and preserves those labels when applying a delta.

```md
# [Area name]

- Prefix: `[ABC]`
- Status: [no requirements implemented yet | baseline in progress | active]

## Purpose

[What this area is for and who uses it, in two or three sentences.]

## Domain Concepts

- **[Concept]** — [meaning in this area; link to `docs/domain-model.md` / `CONTEXT.md` terms].

## Business Rules

Domain rules agreed in discovery or confirmed by the user. They describe the domain, not the implementation.

- [Rule.]

## Requirements

_No requirements implemented yet._

### [ABC]-001 — [Short name]

[What the system does, stated as current behavior.]

- **Scenario: [name]**
  - Given [context]
  - When [action]
  - Then [observable result]
- Evidence: `[path:line]`, `[path:line]`

## Known Defects

- **[Short name]** — [what happens vs. what should happen]. Evidence: `[path:line]`. [Candidate feature: yes/no.]

## Open Questions

- [What is unknown or was not inspected.]

## Related Areas

- `[other-area].md` — [how they relate].

## History

| Date | Source | Change |
|---|---|---|
| YYYY-MM-DD | spec-baseline | Baseline created |
```

Rules:

- Keep the "_No requirements implemented yet._" marker only while there are no requirements; remove it with the first one.
- Omit "Known Defects" and "Open Questions" when empty.
- Requirement IDs are `<PREFIX>-<NNN>` and are never reused after removal.
- Requirements describe observable behavior. Classes, tables and endpoints stay out unless they are part of the observable contract; they belong in `Evidence`.
- `Evidence` is required for requirements written from code. Requirements added later by closing a feature may omit it: the tests that name their ID are the evidence.
- Specs do not list their tests. Each test starts its name with the requirement ID it verifies (`[ABC]-001 rejects an empty name`), or `TECH` when it verifies none; `check-tests` derives the coverage from the test names.
- Every later change adds a row to "History" with the feature id as source.
- After the baseline, the `Status` line is `active` (or `no requirements implemented yet` until the first feature closes it, which sets it to `active`).
