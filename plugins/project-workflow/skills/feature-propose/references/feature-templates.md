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
    "visual": false,
    "path": "docs/features/short-kebab-case-id",
    "created": "YYYY-MM-DD",
    "closed": null
  }
]
```

Status values:

- `draft` — registered; delta not written yet.
- `specified` — delta, acceptance criteria and plan written by `feature-delta`; ready once dependencies are `done`.
- `in_progress` — being implemented. At most one feature at a time per checkout; on the feature board each feature has its own worktree.
- `implemented` — implementer self-verified it with evidence in `progress.md`; waiting for independent validation.
- `blocked` — cannot continue; the reason is in the feature's `progress.md`.
- `done` — validated and closed by `feature-flow`: delta applied to the specs and folder moved to `docs/features/archive/`.

Rules:

- `id` is stable, unique across the list and the archive, and is the folder name.
- `areas` values are spec file names without `.md`. A new area that does not have a spec yet is allowed; its spec is created when the feature closes.
- `visual` is `true` when the feature changes anything the user sees. It is agreed in `feature-propose` and required before the feature starts: a visual feature gets a prototype before implementation and a visual review after it.
- `depends_on` values are feature ids from this file. A dependency is satisfied when that feature is `done`.
- The array order is the preferred plan order: when several features are ready, take the first. No priority fields.
- `path` is `docs/features/<id>` while open and `docs/features/archive/<id>` once `done`.
- Closed features stay in the list: it is also the index of the product's history.
