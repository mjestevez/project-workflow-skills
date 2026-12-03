# Feature Implementer Rules

All paths are relative to the repository root.

## What Each Artifact Is For

| Artifact | Implementer may change it? | When |
|---|---|---|
| `docs/specs/<area>.md` | **No** | Only on close, by the orchestrator, applying the delta. |
| `docs/features/<id>/feature.md` | **No** | Hand any delta change to the planner, as "When The Delta Is Wrong" says. |
| `docs/features/<id>/plan.md` | Yes | When the technical approach has to change; record why in `progress.md`. |
| `docs/features/<id>/progress.md` | Yes, append only | Every session. |
| `docs/features/feature_list.json` | Only the selected entry's `status`, with `status <id> <status> --role implementer` | `specified` → `in_progress` → `implemented` / `blocked`. |
| `AGENTS.md` | Rarely | Only if the agent workflow, startup path, verification path or repo-wide rules change. Keep it short. |
| `ARCHITECTURE.md` | Yes | Create/update when layers, runtime surfaces, dependency direction, adapters or architectural boundaries are established or changed. |
| `ENVIRONMENT.md` | Yes | Add a tool the feature needs, a service it needs running (`## Services`, with check and start commands), how the user tries the app (`## Try`, with its run command), or a new environment problem and its fix. Never host-specific paths: the preflight resolves them. |
| `CONSTRAINTS.md` | Yes | Create/update when a durable MUST / MUST NOT rule appears that future agents must obey, with a short reason. |

Functional behavior never goes into `ARCHITECTURE.md` or `CONSTRAINTS.md`: it reaches `docs/specs/` through the delta. Do not create docs just to look complete.

## Feature Status

- `specified` — ready to implement.
- `in_progress` — implementation underway or incomplete. At most one feature per checkout; the feature board runs each feature in its own worktree.
- `implemented` — every scenario and acceptance criterion self-verified with evidence in `progress.md`. Ready for independent validation; **not** accepted.
- `blocked` — cannot continue with the current contract; reason in `progress.md`.
- `done` — set only by the orchestrator when closing after validator `accept`. Implementers never set it.

## `progress.md` Entry

One per session, newest last, under 1,500 characters: every later role reads it in full, and `log` warns above that. Point to the plan, the code and the tests instead of describing them. `log <id> --title "<short goal>"` writes the heading with today's date; pass the rest as the body:

```md
## YYYY-MM-DD — [short goal]

- Done: [what changed, by requirement ID]
- Verification run: [rows of the plan's verification table this session ran, by ID: `ABC-001`, `ABC-003` pass]; one line per row that failed or did not run, with why
- Standard gate: `gate <id>` — [result, or "run by the board"]
- Evidence: [commands and pass/fail counts; no pasted output or test lists]
- Decisions or deviations: [plan or delta changes and why]
- Blockers: [none / blocker]
- Next step: [the exact next action]
```

## `init.sh` Rule

Once the repository has a runnable baseline, `init.sh` is an executable non-blocking gate, not a help screen:

- execute the standard checks that run without long-lived external services (format, lint, typecheck, tests, build or the stack's equivalent),
- fail fast on errors (`set -euo pipefail`),
- never start blocking commands such as a dev server,
- optionally print manual follow-up commands after checks pass.

An informational-only `init.sh` is allowed only while the repo is explicitly pre-bootstrap.

## Scope Rules

- One feature per implementation session.
- No opportunistic adjacent features.
- No false `implemented` status.
- If the feature grows beyond its delta, stop: hand the delta change to the planner or ask for a split with `feature-propose`.
