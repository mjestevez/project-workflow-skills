# Workflow CLI

`workflow.py` in `../scripts/`, run with Python 3 from the target root (or `--root <path>`). Every command prints compact JSON; a failure prints `{"error": ...}` and exits non-zero. This page is the whole interface: do not run `--help`.

| Command | Arguments | Used by |
|---|---|---|
| `select` | `{flow,delta,implementer,validator} [id] [--all]` | every role, to pick and load the feature |
| `context` | `<id> --role {implementer,validator,prototyper,visual} [--phase N]` | implementer (`--phase` with the phase it implements), validator, prototyper, visual validator; prints the reduced feature documents, the prototype's text outline (implementer, visual validator) and the code map (implementer, validator): changed and anchored files with declaration line ranges, measured from the merge base with `$PROJECT_WORKFLOW_BASE`, `develop`, `main` or `master` |
| `check-delta` | `<id>` or `--next-id PREFIX` | planner |
| `check-tests` | `[<id>] [--list]` | implementer and validator with `<id>`: the tests the feature added must name a requirement ID or `TECH`, and every requirement its delta adds or modifies needs a test that names it (exit 2 with the `problems`). Without `<id>`, the whole project: tests and named counts, `untested` requirements, `unknown` IDs, `unnamed_by_file`; `--list` adds every test with its `file`, `line`, `name` and `ids` (workflow-migrate, test-prune) |
| `check-visual` | `<id> --stage {design,implementation}` | planner, prototyper, visual validator |
| `captures` | `<id>` | orchestrator, before the final review of a visual feature: builds `screenshots/captures.html`, one page that shows the final captures one frame at a time (screen and state, with a button per size), and returns its path; nothing for a feature that is not visual |
| `status` | `<id> <status> --role {planner,implementer}` | planner (`specified`), implementer (`in_progress`, `implemented`, `blocked`) |
| `revision` | `<id> [--confirm DIGEST \| --amend REASON]` | planner; without options it reports the current revision |
| `log` | `<id> --title TITLE [--input FILE]` | every role that writes `progress.md` |
| `check-role` | `<id> --role {planner,prototyper,implementer,validator,visual} [--outcome OUTCOME]` | orchestrator (artifact checks only; the board uses `handoff`) |
| `handoff` | `{brief,submit,verify,defer,migrate} <id> [--role {implementer,validator,visual}] [--outcome OUTCOME] [--input FILE] [--handoff ID] [--candidate TREE] [--since UNIX_TIME] [--contract N] [--item KEY] [--approval TEXT] [--reason TEXT]` | implementer and validators (`brief`, `submit`); orchestrator (`verify`, `defer`); board (`migrate`) |
| `check-evidence` | `<id>` | orchestrator |
| `verify-handoff` | `<id> --actor {implementer,validator,visual} [--partial] [--timeout SECONDS] [--baseline COMMIT]` | implementer and validators |
| `attempts` | `<id> [--since UNIX_TIME]` | board and orchestrator: normalized `verify-handoff` attempts |
| `policy` | `<id> [--mode MODE] [--review] [--approve TOKEN]` | session orchestrator |
| `gate` | `[id] [--status] [--fresh] [--preflight] [--static] [--timeout SECONDS] [--baseline [COMMIT]]` | validator, implementer, orchestrator (`--status` / `--preflight` / `--baseline`) |
| `decide` | `<id> --kind KIND --trigger TEXT --choice TEXT [--evidence TEXT] [--approval TEXT]` | orchestrator: records a decision in `decisions.jsonl` |
| `brief` | `<id>` | orchestrator and board: resume context (next step, findings, decisions, attempts, known failures, manual scenarios, setup) |
| `stage-plan` | `<id>` | board: the untracked files to commit and the unrelated folders left out |
| `integration-ensure` | — | board, before each role: starts each `## Integration` item within its `start_timeout` and probes `health`; reports `ready` or the cause (`slow_start`, `start_failed`, `health_failed`) with time, exit and log tail |
| `integration-stop` | — | board only (`WORKFLOW_BOARD_ENV_OWNER=1`, refused otherwise), from a worktree it removes: runs the `stop:` command of each `## Integration` item |
| `check-index` | `[--candidate FILE] [--folders] [--dependents ID]` | feature-propose |
| `scaffold` | `{feature,harness} [id] [--input FILE] [--agents FILE] [--summary TEXT] [--language {en,es}] [--init FILE] [--pre-bootstrap]` | harness-starter, feature-propose |
| `close` | `[id] (--check \| --apply \| --resume \| --finish) [--approved-revision R] [--input FILE] [--board-approved]` | orchestrator |
| `migrate` | `[--apply \| --record] [--from VERSION]` | workflow-migrate |

- `log --input` takes a file path, not the text. Omit it and pass the body on stdin with a heredoc: `workflow.py log <id> --title "..." <<'EOF'`.
- `status` checks the transition: the planner may set `specified` from `draft`, `specified`, `in_progress`, `implemented` or `blocked`.

`verify-handoff <id> --actor implementer|validator|visual` records the current code tree, delta and plan digests, executor identity and successful exit statuses. It runs the static gate first, so its failure does not wait for the suites, then the standard gate and the scenarios. Only `--actor visual` runs the screen dump and its comparison with the prototype, and nothing else: the dump runs once per visual review round. Use `--partial` for an interim implementation phase. Independent roles run the command in their own session. Each run appends `started` and `finished` events to `verification-attempts.jsonl` under a file lock; Ctrl-C, SIGTERM and `SystemExit` finish as `cancelled`. `attempts <id> [--since T]` is the only reader: it returns one row per attempt with `outcome` `passed`, `failed`, `cancelled` or `interrupted` (a `started` without `finished`, or a legacy entry without `passed`). The legacy `verification-attempts.json` is read as is and converted on the next write, keeping the original as `verification-attempts.json.v1`. `check-role <id> --role <role> --outcome <outcome>` checks the corresponding artifacts and evidence.

Handoff contract v8. `handoff-ledger.json` in the feature folder holds the findings (`functional:ID`, `visual:ID`, open or closed with their evidence) and the sealed handoffs; only these commands write it, atomically under a file lock.
- `handoff brief <id> --role R` prints the open findings of the role's category, the criteria to report, the outcomes, the JSON format for each one and the current candidate. The board puts it in the task as `{handoff_brief}`.
- `handoff submit <id> --role R --outcome O --input handoff.json` checks the handoff before the session ends. `accept` needs `verified` to list exactly the open findings of its category, each with evidence, and (validator) `criteria` with one `{id, result}` per verified scenario, plus current evidence for the unchanged candidate; `revise`/`polish` need `findings` with unique IDs and evidence; `block`/`blocked` need `blocker {impediment, owner, resume_when}`; the implementer needs current evidence, a `progress.md` entry and an unchanged `feature.md`. A rejection prints `{"accepted": false, "problems": [...]}` and exits 2: fix the problems and submit again in the same turn. An accepted handoff prints `{"accepted": true, "handoff_id", "seal"}`, writes `validation.md` or `visual-review.md` from the data and closes or opens the findings. Return the `handoff_id` in the result. For one version `--input` also takes a markdown report with `- Finding:`, `- Verified:` and `- Criterion:` lines.
- `handoff verify <id> --handoff H [--role R] [--outcome O] [--since T] [--candidate TREE]` recomputes the seal and checks that the handoff is the role's latest, matches the result and the current candidate; exit 2 with `problems` otherwise.
- `handoff migrate <id> [--input STATE.json] [--contract N]` imports the findings of a contract < 8 feature from `workflow-policy.json` and the board state into the ledger.

Gate and handoff evidence identify the Bash executable and the project tools resolved from `PATH`, plus the platform and shell settings. A `PATH` entry that leaves those executables unchanged preserves the evidence. Rerun verification for records produced with the previous fingerprint format.

`gate` and `verify-handoff` hold a run lock while they run the project's commands: one per checkout, plus one per device of `ENVIRONMENT.md`'s `## Shared devices`, held across every checkout and repository of the host. A second run waits for the first (up to its `--timeout`) and reports the seconds waited in `lock_wait`; a gate that waited reuses the result the other run recorded for the same tree. Never start a second run because the first seems slow: it only queues behind it.

`gate` outcomes: `pass`, `fail`, `baseline`, `environment` (a missing tool or PATH: fix the host), `timeout` (rerun with a longer `--timeout`) and `missing`. Only `pass` and `baseline` are recorded. With `--baseline [COMMIT]` (default: the merge base with the principal branch), a failing standard gate runs `init.sh` again at that commit in a temporary worktree and passes as `baseline` when every failing test it names also fails there; it lists them in `known_failures`, and otherwise the new ones in `new_failures`. Failing tests are identified by name in pytest, Go, Gradle/JUnit, Vitest/Jest and Playwright output; a failure the output does not name is never explained by the baseline. `verify-handoff` always applies it, records `known_failures` in its evidence, and `check-evidence` reports them with the deferred items and the manual scenarios for the final review. The static gate has no baseline.

`verification-plan.json` scenarios with `"mode": "gate"` have no `command` but `tests` (requirement IDs, test file stems, suite or class names, or test names, each matching at least one declared test): they pass with the standard gate in the same `verify-handoff`, and fail only when one of their tests is among its `known_failures`. Scenarios with `"mode": "manual"` have no `command`: the user checks them in the final review, or they are deferred. `handoff defer <id> --item functional:ID|visual:ID|manual:SCENARIO --approval "<who, when>" --reason "<what is pending>"` marks an open finding or a manual scenario `deferred` only with the user's recorded approval; deferred items no longer block `policy --review` or `close`, and `close` appends them to `docs/PENDING.md` (created when missing) in the same transactional close.

With `workflow-policy.json` in the feature folder, `close` needs the final approval `policy --approve` recorded for the current candidate. The board's close passes `--board-approved` instead: the board records that approval and checks the approved candidate itself.

`decide` kinds: `retry`, `environment`, `install`, `baseline`, `defer`, `exclude`, `repair`, `replan`, `escalate`, `budget`, `conflict`, `other`. Each entry is sealed and chained to the previous one; the file is archived with the feature.

`stage-plan` lists the untracked files that belong to the feature (its folder, files in folders the repository already has, paths that `plan.md` or `progress.md` names) and the untracked folders and top-level files nothing in the feature accounts for, which stay out of the commit.
