# Workflow CLI

`workflow.py` in `../scripts/`, run with Python 3 from the target root (or `--root <path>`). Every command prints compact JSON; a failure prints `{"error": ...}` and exits non-zero. This page is the whole interface: do not run `--help`.

| Command | Arguments | Used by |
|---|---|---|
| `select` | `{flow,delta,implementer,validator} [id] [--all]` | every role, to pick and load the feature |
| `context` | `<id> --role {implementer,validator,prototyper,visual} [--phase N]` | implementer (`--phase` with the phase it implements), validator, prototyper, visual validator; prints the reduced feature documents, the prototype's text outline (implementer, visual validator) and the code map (implementer, validator): changed and anchored files with declaration line ranges, measured from the merge base with `$PROJECT_WORKFLOW_BASE`, `develop`, `main` or `master` |
| `check-delta` | `<id>` or `--next-id PREFIX` | planner |
| `check-visual` | `<id> --stage {design,implementation}` | planner, prototyper, visual validator |
| `try` | `<id>` | orchestrator: the `## Try` entries of `ENVIRONMENT.md` (name, run command, URL to open) for the final review |
| `status` | `<id> <status> --role {planner,implementer}` | planner (`specified`), implementer (`in_progress`, `implemented`, `blocked`) |
| `revision` | `<id> [--confirm DIGEST \| --amend REASON]` | planner; without options it reports the current revision |
| `log` | `<id> --title TITLE [--input FILE]` | every role that writes `progress.md` |
| `check-role` | `<id> --role {planner,prototyper,implementer,validator,visual} [--outcome OUTCOME]` | orchestrator (artifact checks only; the board uses `handoff`) |
| `handoff` | `{brief,submit,verify,migrate} <id> [--role {implementer,validator,visual}] [--outcome OUTCOME] [--input FILE] [--handoff ID] [--candidate TREE] [--since UNIX_TIME] [--contract N]` | implementer and validators (`brief`, `submit`); board (`brief`, `verify`, `migrate`) |
| `check-evidence` | `<id>` | orchestrator |
| `verify-handoff` | `<id> --actor {implementer,validator,visual} [--partial] [--timeout SECONDS]` | implementer and validators |
| `attempts` | `<id> [--since UNIX_TIME]` | board and orchestrator: normalized `verify-handoff` attempts |
| `policy` | `<id> [--mode MODE] [--review] [--approve TOKEN]` | session orchestrator |
| `gate` | `[id] [--status] [--fresh] [--preflight] [--static] [--timeout SECONDS]` | validator, implementer and board (`--static`), orchestrator (`--status` / `--preflight`) |
| `integration-ensure` | — | board, before each role: starts each `## Integration` item within its `start_timeout` and probes `health`; reports `ready` or the cause (`slow_start`, `start_failed`, `health_failed`) with time, exit and log tail |
| `integration-stop` | — | board only (`WORKFLOW_BOARD_ENV_OWNER=1`, refused otherwise), from a worktree it removes: runs the `stop:` command of each `## Integration` item |
| `check-index` | `[--candidate FILE] [--folders] [--dependents ID]` | feature-propose |
| `scaffold` | `{feature,harness} [id] [--input FILE] [--agents FILE] [--summary TEXT] [--language {en,es}] [--init FILE] [--pre-bootstrap]` | harness-starter, feature-propose |
| `close` | `[id] (--check \| --apply \| --resume \| --finish) [--approved-revision R] [--input FILE]` | orchestrator |
| `migrate` | `[--apply \| --record] [--from VERSION]` | workflow-migrate |

- `log --input` takes a file path, not the text. Omit it and pass the body on stdin with a heredoc: `workflow.py log <id> --title "..." <<'EOF'`.
- `status` checks the transition: the planner may set `specified` from `draft`, `specified`, `in_progress`, `implemented` or `blocked`.

`verify-handoff <id> --actor implementer|validator|visual` records the current code tree, delta and plan digests, executor identity and successful exit statuses. Use `--partial` for an interim implementation phase. Independent roles run the command in their own session. Each run appends `started` and `finished` events to `verification-attempts.jsonl` under a file lock; Ctrl-C, SIGTERM and `SystemExit` finish as `cancelled`. `attempts <id> [--since T]` is the only reader: it returns one row per attempt with `outcome` `passed`, `failed`, `cancelled` or `interrupted` (a `started` without `finished`, or a legacy entry without `passed`). The legacy `verification-attempts.json` is read as is and converted on the next write, keeping the original as `verification-attempts.json.v1`. `check-role <id> --role <role> --outcome <outcome>` checks the corresponding artifacts and evidence.

Handoff contract v8. `handoff-ledger.json` in the feature folder holds the findings (`functional:ID`, `visual:ID`, open or closed with their evidence) and the sealed handoffs; only these commands write it, atomically under a file lock.
- `handoff brief <id> --role R` prints the open findings of the role's category, the criteria to report, the outcomes, the JSON format for each one and the current candidate. The board puts it in the task as `{handoff_brief}`.
- `handoff submit <id> --role R --outcome O --input handoff.json` checks the handoff before the session ends. `accept` needs `verified` to list exactly the open findings of its category, each with evidence, and (validator) `criteria` with one `{id, result}` per verified scenario, plus current evidence for the unchanged candidate; `revise`/`polish` need `findings` with unique IDs and evidence; `block`/`blocked` need `blocker {impediment, owner, resume_when}`; the implementer needs current evidence, a `progress.md` entry and an unchanged `feature.md`. A rejection prints `{"accepted": false, "problems": [...]}` and exits 2: fix the problems and submit again in the same turn. An accepted handoff prints `{"accepted": true, "handoff_id", "seal"}`, writes `validation.md` or `visual-review.md` from the data and closes or opens the findings. Return the `handoff_id` in the result. For one version `--input` also takes a markdown report with `- Finding:`, `- Verified:` and `- Criterion:` lines.
- `handoff verify <id> --handoff H [--role R] [--outcome O] [--since T] [--candidate TREE]` recomputes the seal and checks that the handoff is the role's latest, matches the result and the current candidate; exit 2 with `problems` otherwise.
- `handoff migrate <id> [--input STATE.json] [--contract N]` imports the findings of a contract < 8 feature from `workflow-policy.json` and the board state into the ledger.

Gate and handoff evidence identify the Bash executable and the project tools resolved from `PATH`, plus the platform and shell settings. A `PATH` entry that leaves those executables unchanged preserves the evidence. Rerun verification for records produced with the previous fingerprint format.
