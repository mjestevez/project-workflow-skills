# Feature Backlog Templates

Write in the language of the repository's docs. All paths are relative to the repository root.

## `docs/features/feature_list.json`

Index of every feature, open and closed, and the only source of feature status. Valid JSON only.

```json
[
  {
    "id": "short-kebab-case-id",
    "title": "Short feature title",
    "areas": ["area-file-name"],
    "depends_on": [],
    "status": "draft",
    "path": "docs/features/short-kebab-case-id",
    "created": "YYYY-MM-DD",
    "closed": null
  }
]
```

Status values:

- `draft` — registered; delta not written yet.
- `specified` — delta, acceptance criteria and plan written by `feature-delta`; ready once dependencies are `done`.
- `in_progress` — being implemented. At most one feature at a time.
- `implemented` — implementer self-verified it with evidence in `progress.md`; waiting for independent validation.
- `blocked` — cannot continue; the reason is in the feature's `progress.md`.
- `done` — validated and closed by `feature-flow`: delta applied to the specs and folder moved to `docs/features/archive/`.

Rules:

- `id` is stable, unique across the list and the archive, and is the folder name.
- `areas` values are spec file names without `.md`. A new area that does not have a spec yet is allowed; its spec is created when the feature closes.
- `depends_on` values are feature ids from this file. A dependency is satisfied when that feature is `done`.
- The array order is the preferred plan order: when several features are ready, take the first. No priority fields.
- `path` is `docs/features/<id>` while open and `docs/features/archive/<id>` once `done`.
- Closed features stay in the list: it is also the index of the product's history.

## `docs/features/<id>/feature.md` (stub)

`feature-delta` later adds job story, permissions, non-goals, delta, acceptance criteria and open questions. Status is never written here.

```md
# [Feature title]

- Id: `short-kebab-case-id` (metadata, dependencies and status live in `feature_list.json`)

## Summary

[What changes for the user or the system when this feature is done, in two or three sentences.]

## Motivation

[Why it exists and where it comes from: user request, brief section, known defect in `docs/specs/<area>.md`, ADR…]

## Impact On Specs

[Areas touched and existing requirement IDs expected to change or be removed, as found when proposing. `feature-delta` turns this into the exact delta.]

## Delta

_Pending: written with `feature-delta`._

## Acceptance Criteria

_Pending: written with `feature-delta`._
```

## `docs/features/<id>/progress.md`

Session log to pause and resume the feature. Newest entry last.

```md
# Progress — [feature title]

<!--
Append one entry per working session:

## YYYY-MM-DD — [short goal]

- Done: [what changed]
- Verification run: [commands / manual checks and their result]
- Evidence: [test names, output, screenshots]
- Decisions or deviations: [anything that changed the plan or the delta]
- Blockers: [none / blocker]
- Next step: [the exact next action]
-->
```
