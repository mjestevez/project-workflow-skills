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
| `check-role` | `<id> --role {planner,prototyper,implementer,validator,visual} [--outcome OUTCOME] [--input FILE]` | orchestrator |
| `check-evidence` | `<id>` | orchestrator |
| `verify-handoff` | `<id> --actor {implementer,validator,visual} [--partial] [--timeout SECONDS]` | implementer and validators |
| `attempts` | `<id> [--since UNIX_TIME]` | board and orchestrator: normalized `verify-handoff` attempts |
| `policy` | `<id> [--mode MODE] [--review] [--approve TOKEN]` | session orchestrator |
| `gate` | `[id] [--status] [--fresh] [--preflight] [--static] [--timeout SECONDS]` | validator, implementer and board (`--static`), orchestrator (`--status` / `--preflight`) |
| `integration-stop` | — | board, from a worktree it removes: runs the `stop:` command of each `## Integration` item |
| `check-index` | `[--candidate FILE] [--folders] [--dependents ID]` | feature-propose |
| `scaffold` | `{feature,harness} [id] [--input FILE] [--agents FILE] [--summary TEXT] [--language {en,es}] [--init FILE] [--pre-bootstrap]` | harness-starter, feature-propose |
| `close` | `[id] (--check \| --apply \| --resume \| --finish) [--approved-revision R] [--input FILE]` | orchestrator |
| `migrate` | `[--apply \| --record] [--from VERSION]` | workflow-migrate |

- `log --input` takes a file path, not the text. Omit it and pass the body on stdin with a heredoc: `workflow.py log <id> --title "..." <<'EOF'`.
- `status` checks the transition: the planner may set `specified` from `draft`, `specified`, `in_progress`, `implemented` or `blocked`.

`verify-handoff <id> --actor implementer|validator|visual` records the current code tree, delta and plan digests, executor identity and successful exit statuses. Use `--partial` for an interim implementation phase. Independent roles run the command in their own session. Each run appends `started` and `finished` events to `verification-attempts.jsonl` under a file lock; Ctrl-C, SIGTERM and `SystemExit` finish as `cancelled`. `attempts <id> [--since T]` is the only reader: it returns one row per attempt with `outcome` `passed`, `failed`, `cancelled` or `interrupted` (a `started` without `finished`, or a legacy entry without `passed`). The legacy `verification-attempts.json` is read as is and converted on the next write, keeping the original as `verification-attempts.json.v1`. `check-role <id> --role <role> --outcome <outcome>` checks the corresponding artifacts and evidence.

Gate and handoff evidence identify the Bash executable and the project tools resolved from `PATH`, plus the platform and shell settings. A `PATH` entry that leaves those executables unchanged preserves the evidence. Rerun verification for records produced with the previous fingerprint format.
