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
- `implemented` — implementation and planned test coverage complete; awaiting independent validation.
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

## Related features

An initiative uses one stable slug across at least two entries. Each declares `writes`, a nonempty array of exact repository-relative file paths using forward slashes. Include likely shared code, documentation and tests. Omit automatically managed feature records. Paths must be unique ignoring case, without wildcards, absolute roots or dot segments. Standalone entries may also declare writes.

For example, the first entry could add these fields to the normal draft for `salud`.

```json
{"initiative":"registrar","writes":["web/Selector.tsx","DESIGN.md"]}
```

Exactly one member carries `initiative_plan` and directly depends on every other member. Preserve external prerequisites. For a two-member example, add these fields to `comida`.

```json
{
  "initiative": "registrar",
  "writes": ["web/Comida.tsx", "DESIGN.md"],
  "depends_on": ["salud"],
  "initiative_plan": {
    "goal": "Registrar salud y comida desde el mismo selector",
    "shared": ["Salud crea el selector y Comida reutiliza sus estados de carga y error"],
    "checks": {"REG-ALL": "Ambas opciones guardan un registro y vuelven al mismo selector"}
  }
}
```

Each check maps a unique scenario ID to its exact expected result. The final member supplies the automated verification. Keep the plan and all memberships in the index through archival.
