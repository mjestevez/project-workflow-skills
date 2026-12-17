# Migrations

One entry per Project Workflow version that changed what projects contain, newest first; the oldest supported version is 0.2.0, the first release. Every version bump adds its entry, even when projects need nothing (`- Steps: none`). Entries are idempotent: each step says how to tell it is already done.

Fields:

- `Released`: the release date, used to estimate the version of a project set up before 0.10.0, which has no record.
- `Changes`: what changed for projects, in one or two lines.
- `Automatic`: the CLI steps `migrate --apply` runs (names in backticks), or `none`. Steps on feature files act on the open features of the checkout they run in.
- `Steps`: what the agent adapts, at project level (main checkout) and per open feature (in the worktree that holds it).
- `Ask`: what needs the user, or `none`. A step that would change a feature's delta, acceptance criteria or approved prototype always goes back to the planner instead.

## 1.3.0

- Released: 2026-12-17
- Changes: Optional initiative plans, declared file writes and joint checks for related features. Reopen the board after updating both plugins.
- Automatic: none
- Steps: none
- Ask: none

## 1.2.0

- Released: 2026-12-17
- Changes: New prototypes declare approval scope and shared references. Existing prototypes and approvals keep their previous meaning. Reopen the board after updating both plugins.
- Automatic: none
- Steps: none
- Ask: none

## 1.1.3

- Released: 2026-12-17
- Changes: Finalize a committed feature alongside local drafts. New attempts measure repeated successes and classify busy test ports.
- Automatic: none
- Steps: none
- Ask: none

## 1.1.2

- Released: 2026-12-16
- Changes: Board implementers and visual validators can inspect the approved HTML and sampled images under contract 10. Reopen the board after updating the workflow.
- Automatic: none
- Steps: none
- Ask: none

## 1.1.1

- Released: 2026-12-16
- Changes: Review approved visual intent alongside geometry and contrast. Existing prototypes, dumps, approvals and handoffs remain valid. Measured fidelity attributes are optional for new designs.
- Automatic: none
- Steps: none
- Ask: none

## 1.1.0

- Released: 2026-12-16
- Changes: Session approvals support conversation. The orchestrator coordinates setup and closing uses accepted evidence. Role context and preflight use declared scenario prerequisites. New closures summarize coverage, timing and delivery metrics.
- Automatic: the main checkout normalizes indexed closed features during version application, after any required approval below.
- Steps:
  - Project: review tool, service and integration declarations in `ENVIRONMENT.md`. Follow the integrated archive decision in workflow-migrate. Confirm zero remaining archive changes before recording the version.
  - Open features: for each existing verification plan run `gate <id> --preflight --diagnose` in its checkout. Report missing or undeclared prerequisites to the planner. Add `requires` when planning new or revised scenarios. Existing plans remain readable. Preserve approvals, evidence and sealed handoffs. Record coverage and timing prospectively only.
- Ask: when the preview includes a non-null `archive.confirmation`, request a single cleanup decision covering all affected closures before applying. If declined, leave the version pending.

## 1.0.0

- Released: 2026-12-13
- Changes: First stable release. Projects already on 0.34.0 need no structural changes.
- Automatic: none
- Steps: none
- Ask: none

## 0.34.0

- Released: 2026-12-12
- Changes: UI work reuses and maintains the project's visual inventory throughout planning, implementation and review.
- Automatic: none
- Steps: in UI projects only, follow the [visual inventory](../feature-flow/references/visual-inventory.md). If missing, add a pointer in `AGENTS.md` to reuse and maintain the inventory in `DESIGN.md`. Link an existing catalog there or seed missing entries from current shared UI. Preserve existing guidance, approved plans and prototypes. No application changes.
- Ask: none

## 0.33.0

- Released: 2026-12-12
- Changes: intensive implementation and validation, strong complex planning and recurring repairs, standard focused reviews and a light operator. The ledger reports recurring open findings across deliveries.
- Automatic: none
- Steps: use Workflow Board 0.31.0 or later for native role variants and operator selection. Review local model overrides. Existing ledgers need no conversion.
- Ask: none

## 0.32.0

- Released: 2026-12-12
- Changes: gate scenarios require executed test evidence. Visual work can reuse measured frames. Repeated submissions remain in the ledger without consuming another repair round.
- Automatic: none
- Steps: for each open gate scenario, use exact test names and the environment emitted by the suite into PROJECT_WORKFLOW_GATE_REPORT (see the feature-flow CLI reference). Where the runner cannot report results, use a focused command with a nonempty selection. Regenerate evidence for changed plans. Leave archived ledgers intact.
- Ask: none

## 0.31.0

- Released: 2026-12-12
- Changes: the depth of the flow follows the risk of the change. An adjustment that changes no requirement (a color, a style, copy, an icon, a configuration value) goes planner (one launch) → implementer → the one validator it concerns, with no prototype and no `verification-plan.json`; `check-delta` accepts a delta with no spec operations and its close leaves the specs as they are, and `check-visual` measures an adjustment's dumps without a prototype (only their geometry). A restyle never needs a prototype. The prototype fixes, with `data-id`, only what the feature adds, changes or moves. The screen dump command is the same for every feature: a feature's frames, steps and sizes go in data in its folder (such as `screens.json`).
- Automatic: none
- Steps: a project whose screen dump command lists features or frames in its code moves them to each feature's data the next time the visual validator runs it.
- Ask: none

## 0.30.1

- Released: 2026-12-12
- Changes: no role installs or downloads anything (system packages, user installs, package managers, `curl`/`wget`, packages unpacked into a temporary folder) except a `## Setup` command `ENVIRONMENT.md` listed at the task baseline: a missing tool stops the role with `blocked` and the exact command, and the orchestrator asks the user. `brief` and `gate --preflight` give `setup` as the task baseline listed it and `setup_added` for lines added during the feature; `decide --kind install` records who allowed it in `authorized` (`user`, `setup` or `null`, with a problem).
- Automatic: none
- Steps: none
- Ask: none

## 0.30.0

- Released: 2026-12-12
- Changes: the CLI no longer refuses or requires any step. `check-role`, `check-tests <id>`, `check-evidence`, `handoff submit/verify/defer`, `policy`, `revision`, `close`, `reuse`, `status`, `migrate --record` and `integration-stop` return `problems` (and `warnings`) with exit 0, and only unreadable input is an error. `handoff submit` always records the handoff with its problems (it prints `recorded`, no longer `accepted`), and an implementer `phase` needs no verification: it runs the focal tests of what it touched. `verify-handoff` returns `passed: false` with the cause instead of failing. `--actor visual` no longer runs the screen dump: it records the dumps the visual validator left and their findings, so `verification-plan.json` needs no `dump` and `--keep-dumps` changes nothing. Approvals are recorded as given, with any mismatch in `problems`. `--report` is accepted and changes nothing. Needs feature-board 0.26.0, which shows the `problems` of `check-evidence` in the final review and no longer stops at a spent budget.
- Automatic: none
- Steps:
  - Project, visual: when a `verification-plan.json` of an open feature has a `dump` command that `ENVIRONMENT.md` does not name, add it to `ENVIRONMENT.md` under the words "screen dump", with its filter if it takes one. It is done when `ENVIRONMENT.md` names the command. The `dump` key can stay: nothing reads it.
- Ask: none

## 0.29.1

- Released: 2026-12-12
- Changes: the implementer only implements and passes the project's tests: it takes no captures or screen dumps and does not run `check-visual`. The screen dump command is the visual validator's: it writes it when the project has none, keeps it working and is the only role that runs it. The planner no longer plans the command, and `check-delta` no longer warns about it.
- Automatic: none
- Steps: none. A project whose screen dump command does not exist yet gets it from the visual validator in its next review.
- Ask: none

## 0.29.0

- Released: 2026-12-12
- Changes: `gate` and `verify-handoff` reuse the result recorded for the same tree and host also when the project declares services, and each result names the `services` it ran with; the manifest drops `verify-candidate`, which feature-board 0.25.0 no longer runs.
- Automatic: none
- Steps: none
- Ask: none

## 0.28.1

- Released: 2026-12-12
- Changes: the orchestrator guide follows feature-board 0.25.0: `base_moved` carries facts (`conflicts`, `brought`, `shared`, `static`) instead of a reason, and the orchestrator decides what to revalidate, keeping with `reuse` what the update leaves valid; new board events `environment` and `retry`.
- Automatic: none
- Steps: none
- Ask: none

## 0.28.0

- Released: 2026-12-12
- Changes: the CLI stops choosing the flow. `select flow` and `brief` return the feature's `state` as facts instead of `next`; `handoff submit` reports `repair_counts` and no longer marks `escalated`, and the manifest drops `handoffs.functional_limit`/`visual_limit`; `status` checks only which role declares which status and that a closed feature never changes; new `reuse` command, which carries a verification over to a new code tree or host with the orchestrator's reason; `decide` kinds `reuse` and `depth`. The orchestrator guide gains Depth, Evidence reuse and Repairs; the implementer runs the tests once per delivered candidate and the validators judge that run; the visual recheck uses the dump's filter and `--keep-dumps`; harness-starter writes `## Presentation` in ENVIRONMENT.md.
- Automatic: none
- Steps: at project level, add `## Presentation` to `ENVIRONMENT.md` with the globs of the stylesheets or theme files no test reads, when there are any (ask when unsure).
- Ask: which files are presentation only, when the project has any and it is unclear.

## 0.27.0

- Released: 2026-12-12
- Changes: `verify-handoff` reuses the gate result recorded for the same tree and host (`--fresh` runs it again) and records the seal of the results it rests on under `gates`; `verify-handoff --actor visual --keep-dumps` keeps the dumps the visual validator refreshed with the filter; each dump in a record keeps the hash of its JSON and PNG and the tree that produced it; new `evidence` command; `--report` on `check-role`, `check-tests`, `check-evidence`, `handoff` and `close`; `brief` lists `unexplained_failures`; ENVIRONMENT.md may declare `## Presentation` globs.
- Automatic: visual records made before 0.27.0 keep comparing only the JSON hashes until the next visual verification.
- Steps: none
- Ask: none

## 0.26.2

- Released: 2026-12-12
- Changes: the gate names unittest failures (`FAIL:`/`ERROR:`), runs the baseline only when it names a failing test and keeps a baseline-explained result apart per baseline commit; the environment key covers the content of `BASH_ENV`; `gate --preflight` runs Git, this Python and the workflow script in the gate's Bash; each `verify-handoff` attempt records its cause and the time and failures of each step, and `attempts` marks the tests that fail only in some runs of a tree as `unstable`; the ledger's lock moves to the Git directory and the file locks work on Windows.
- Automatic: none
- Steps: per open feature, delete an empty `handoff-ledger.json.lock` from the feature folder (no verification may be running) and leave it out of its commit.
- Ask: none

## 0.26.1

- Released: 2026-12-11
- Changes: `check-tests` recognizes `TECH` after a test framework's `test` prefix (`testTECH_DumpsScreens`).
- Automatic: none
- Steps: none
- Ask: none

## 0.26.0

- Released: 2026-12-11
- Changes: `gate` and `verify-handoff` hold a run lock per checkout, and one per device of the new `ENVIRONMENT.md` section `## Shared devices` across every checkout and repository of the host; a second run waits for the first instead of running beside it, and a gate that waited reuses the other's result for the same tree. The validators run `verify-handoff` once, in the foreground.
- Automatic: none
- Steps:
  - Project: if the checks drive a host-wide device that two runs cannot share (an iOS simulator, an Android emulator, a phone), add `## Shared devices` to `ENVIRONMENT.md` before `## Known Issues` with one `` `name` `` per device (for example `` `ios-simulator` ``); done when the section is there, or when the checks use no such device.
  - Features: none
- Ask: none

## 0.25.0

- Released: 2026-12-11
- Changes: a scenario of `verification-plan.json` proved by tests the standard gate already runs sets `"mode": "gate"` and names them in `tests` instead of a `command`; it passes with the gate without running them again. The planner no longer writes commands that rerun part of the gate's suite.
- Automatic: none
- Steps: none (existing plans keep their commands; the planner uses `gate` in new plans)
- Ask: none

## 0.24.1

- Released: 2026-12-11
- Changes: the screen dump is the visual validator's tool: only `verify-handoff --actor visual` runs it, once per review round; the implementer's verification no longer does, and the implementer runs it only for the frames it changed. The dump stays out of the test suite, the gate and the scenarios of `verification-plan.json`.
- Automatic: none
- Steps:
  - Project: if `init.sh` or the default test command runs the screen dump (a UI test that only dumps screens), move it to its own command or scheme and name it under `## Screen dumps` in `ENVIRONMENT.md`; done when the gate runs no dump.
  - Features: none
- Ask: none

## 0.24.0

- Released: 2026-12-11
- Changes: every test starts its name with the requirement ID it verifies (`BEB-001 rejects an empty name`, `testBEB_001…` in an identifier), or `TECH` when it verifies none; specs no longer carry a `Tests`/`Pruebas` line and the close no longer takes `tests`. New `check-tests [<id>] [--list]`: the implementer and the validator run it per feature; without an ID it measures the whole project. New skill `test-prune` to review the tests that repeat a requirement and scenario.
- Automatic: `spec-tests-lines` (drops the `Tests`/`Pruebas` lines of the specs' requirements; a spec without them is already done)
- Steps:
  - Project: rename the existing tests so each starts with its requirement ID, one functional area (spec) per commit. Run `check-tests` first: `unnamed_by_file` lists what is left and `untested` the requirements no test names yet; the step is done when `unnamed_by_file` is empty. Take the link between a requirement and its tests from the `Tests`/`Pruebas` lines the automatic step removed (`git show HEAD:docs/specs/<area>.md` before the migration commit), from the test's code and from the spec's scenarios. Change only the test's name or title (and its `@DisplayName`), never its body or what it asserts. A test that checks no requirement gets `TECH`; one that seems to check behavior no requirement describes keeps `TECH` and is listed in the output summary as a possible missing requirement, for the user to decide. Do not add, delete or merge tests here: redundancy is `test-prune`'s job. Run the project's test command after each area, as renaming can break a filter or a snapshot keyed by name.
  - Features: none (their tests follow the new rule from the next implementer session; `check-tests <id>` reports only the tests they add).
- Ask: none

## 0.23.0

- Released: 2026-12-11
- Changes: the manifest declares `verify-candidate` (`verify-handoff <id> --actor <actor>`), with which the board verifies itself, without agents, a candidate the principal branch updated without touching the item's files; the feature index no longer counts as a shared file. The orchestrator revalidates a moved base only as far as the reason the board gives (`conflicts`, `shared`, `static_gate`, `verification`). `verify-handoff` runs the static gate and the screen dump before the suites. Needs feature-board 0.24.0.
- Automatic: none
- Steps: none
- Ask: none

## 0.22.0

- Released: 2026-12-10
- Changes: workflow contract 10. The manifest states the connections between nodes in `edges` (`next`, `optional`, `repair`) and the board draws only those, the repair loop from the validators back to Implementación included; branch nodes keep only their position (`after`) and `repair` only its `reason`. The orchestrator places the item on each step's node with the board's `activity … --step`. Needs feature-board 0.23.0.
- Automatic: none
- Steps: none
- Ask: none

## 0.21.0

- Released: 2026-12-09
- Changes: the feature board runs the same orchestrator as the session (workflow contract 9: no `actions` or `steps`; roles run as native subagents). New CLI commands `decide`, `brief`, `stage-plan` and `handoff defer`; `gate --baseline` explains failures that predate the feature; `mode: manual` scenarios; deferred items close into `docs/PENDING.md`; `ENVIRONMENT.md` gains `## Setup` for project-local installs; the gate's environment fingerprint is the tool path and version only. Repairs show on Implementación (the Reparación node is gone). The final review of a visual feature shows the final captures in one page like the prototype's (`workflow.py captures <id>` builds `screenshots/captures.html`, the board's *Capturas* tab) instead of the *Probar* buttons: `workflow.py try` and `ENVIRONMENT.md`'s `## Try` are no longer used.
- Automatic: `environment-setup-section`
- Steps: run `migrate --apply`. Move project-local install commands (dependencies, test-runner browsers) that `ENVIRONMENT.md` or `progress.md` mention into `## Setup`, one `` `command` `` per item; done when every such command is there. Rerun `verify-handoff` before handing off any candidate whose evidence predates this version. Open features need no file changes: the board adopts them with an orchestrator. `## Try` in `ENVIRONMENT.md` may stay or be removed; nothing reads it (done either way).
- Ask: none

## 0.20.2

- Released: 2026-12-07
- Changes: the revalidation after the base moves during closing runs on the validation node instead of the close node.
- Automatic: none
- Steps: none
- Ask: none

## 0.20.1

- Released: 2026-12-07
- Changes: gate and handoff evidence stays valid across auxiliary `PATH` entries that leave Bash and the project's tools unchanged.
- Automatic: none
- Steps: rerun verification before handing off any candidate whose evidence was generated with the previous fingerprint format. No project files need adapting.
- Ask: none

## 0.20.0

- Released: 2026-12-07
- Changes: workflow contract 7 pins autonomy, checks role handoffs against the candidate and requires independent functional and visual evidence before closure.
- Automatic: `environment-tool-fields`
- Steps: run `migrate --apply` and resolve `environment_diagnostics`. Keep individual executables under Required and Optional. Move full test or build commands into Static checks or the feature verification plan, and add `platform: windows`, `platform: linux` or `platform: macos` where appropriate. Ensure executable projects have a working `init.sh`. For open features preserve the selected mode and prior review records. Add `verification-plan.json` and explicit prototype states for work still in progress. Run the new handoffs and renew final approval for an old candidate without current evidence.
- Ask: when a legacy command could belong to more than one check, or changing the approved delta or design needs a planner decision.

## 0.19.1

- Released: 2026-12-06
- Changes: `workflow.py integration-stop` runs the `stop:` command of each `## Integration` item; the board runs it before removing a worktree and removes the networks of Docker Compose projects left without containers, so finished features no longer exhaust Docker's address pools.
- Automatic: none
- Steps: project with `## Integration`: give each item a `` stop: `command` `` that removes its containers and networks (done when every item has one and `workflow.py integration-stop` reports it under `stopped` from a worktree whose backend runs).
- Ask: none

## 0.19.0

- Released: 2026-12-06
- Changes: the implementer runs the static gate (`gate <id> --static`, from `ENVIRONMENT.md`'s new `## Static checks`) and the tests of the files it touched before every handoff, and the board runs it again before any validator. `ENVIRONMENT.md` gains `## Integration` (the per-worktree backend for the live suite), which `gate --preflight` starts and checks, and `## Required` lists only tools with a version check. `gate` no longer caches environment failures. A presentation-only repair goes back to the visual review without a functional revalidation, up to five repair rounds; on close the validator reviews again only after a conflict, an update that touches the feature's files or a failing static gate. Every autonomy mode keeps the prototype and the visual review.
- Automatic: none
- Steps: project: add `## Static checks` to `ENVIRONMENT.md` after `## Services`, one `` `command` `` per item, in order (format, lint, typecheck, build), none needing a service (done when the section lists the commands and `workflow.py gate <id> --static` runs them). Project with a backend: add `## Integration` with `` `start: command` ``, `` `health: command` `` that proves the migration applied, the seed or test user, `` `stop: command` `` and the variable with the URL the live suite reads (done when `gate <id> --preflight` starts it and the health check passes). Remove from `## Required` any item that is not `` `tool` >= version — check: `tool --version` `` for the platforms that run the checks, such as test commands or `powershell` on Linux (done when every item has that form).
- Ask: how to start an isolated backend per worktree, when the repository does not show it.

## 0.18.0

- Released: 2026-12-03
- Changes: only the visual validator opens images, and only a few captures to check contrast; the finish is judged by the user, who tries the real app in the final review. `ENVIRONMENT.md` has a `## Try` section with one line per way to start the app (`` `web` — run: `npm run dev` — open: `http://localhost:5173` ``), `workflow.py try <id>` lists them, `check-delta` warns on a visual feature without one, and the board shows a *Probar* button per entry instead of the *Capturas* tab. On the board the implementer, planner and prototyper may no longer read images.
- Automatic: none
- Steps: project with a visual interface: add `## Try` to `ENVIRONMENT.md` before `## Known Issues`, with one item per platform whose run command starts the app from the repository root without input (a dev server with its URL under `open:`, or a script that builds, boots the simulator or emulator, installs and launches the app) (done when the section lists at least one entry and `workflow.py try <id>` returns it). Project without one: add the empty section (done when it exists).
- Ask: which run command fits each platform when the repository does not show how to start the app.

## 0.17.1

- Released: 2026-12-03
- Changes: `context` adds a code map for the implementer and the validator (the files the feature changed and the files the phase anchors, with each declaration's line range, measured from the merge base with the principal branch) and a text outline of the prototype for the implementer and the visual validator. On the board those roles may no longer read `feature_list.json`, and the implementer and the visual validator may no longer read `prototype.html`. Nothing changes in projects.
- Automatic: none
- Steps: none
- Ask: none

## 0.17.0

- Released: 2026-12-02
- Changes: `ENVIRONMENT.md` has a `## Services` section for processes the checks need running (`` `docker` — check: `docker info` — start: `open -a Docker` ``); `gate --preflight` starts a stopped service with its start command, waits for its check and fails before any agent session when it stays down. The implementer runs only its phase's focused checks until the last phase, which runs the full matrix once. The first visual review reports every blocking finding; a recheck blocks only on measured findings, unfixed ones and those the repair caused.
- Automatic: none
- Steps: project: add `## Services` to `ENVIRONMENT.md` before `## Known Issues`, with one item per service the checks or the plans' verification commands need running (the Docker engine, a database, an emulator), each with its check command and, when it can be started without the user, its start command (done when the section exists, even empty, and `gate --preflight` passes with the services running).
- Ask: which start command fits each service on this host when the repository does not show one.

## 0.16.4

- Released: 2026-12-02
- Changes: the implementer finishes and verifies a phase left unfinished or unverified instead of asking, starts the installed services its checks need (Docker, containers, database, API) instead of blocking, and every role returns `blocked` only for a choice its skill, the delta and the plan leave open or for something only the user can provide. Nothing changes in projects.
- Automatic: none
- Steps: none
- Ask: none

## 0.16.3

- Released: 2026-12-02
- Changes: the `standard` model profile, the default of roles and steps that name none, runs Codex on `gpt-6.1-terra` instead of `gpt-6.2-sol`; the `strong` profile of the plan step keeps `gpt-6.2-sol` and `opus`. Nothing changes in projects.
- Automatic: none
- Steps: none
- Ask: none

## 0.16.2

- Released: 2026-12-02
- Changes: the plan of a visual feature names the project's screen dump command, or plans its creation in the first phase that builds a screen, and `check-delta` warns when neither the plan nor `ENVIRONMENT.md` mentions it; the board stops an implementer, validator or visual validator step whose `feature.md` no longer matches the approved revision; the read guard no longer applies its line limit to binary files.
- Automatic: none
- Steps: in a visual project whose screen dump command exists but is not in `ENVIRONMENT.md`, add it there under the words "screen dump" (done when `check-delta` of an open visual feature gives no screen dump warning).
- Ask: none

## 0.16.1

- Released: 2026-12-01
- Changes: board fixes only; the board turns a result field that a model returns as a list or null into text instead of failing the stage, and every role's prompt insists that each field is a single string. Nothing changes in projects.
- Automatic: none
- Steps: none
- Ask: none

## 0.16.0

- Released: 2026-12-01
- Changes: every task in a plan phase anchors its change to a file and a symbol (or, for new code, the existing symbol or file it sits next to), never to a line number, and visual tasks name their prototype screen; the implementer reads the anchored range instead of searching the file and records an anchor that does not fit as a deviation. The validator's repair brief anchors each step the same way, and each visual finding names the element's `data-id`.
- Automatic: none
- Steps: none. Plans written before this version keep working: the implementer searches as before where a task has no anchor.
- Ask: none

## 0.15.0

- Released: 2026-12-01
- Changes: a visual project has one screen dump command that writes a JSON dump and a capture per prototype frame and size into `screenshots/`, and `check-visual <id> --stage implementation` returns the measured `findings` (missing frames or `data-id`s, order, stress dumps, overlaps, off-screen and truncated elements); the implementer clears them before handing off and the visual validator runs the command instead of reaching screens by hand. The code validator no longer runs the app or reads images on a visual feature. On the feature board, roles with `max_read_lines` or `deny_read` run with a read guard in every executor that blocks whole reads of long files, rereads of unchanged lines and denied files.
- Automatic: none
- Steps: none. A visual project without a screen dump command gets one from the implementer of its next visual feature; a visual review that finds it missing returns `polish` for it.
- Ask: none

## 0.14.1

- Released: 2026-12-01
- Changes: board fixes only; the wires keep flowing while the board updates and the recommended label sits above each button's text. Nothing changes in projects.
- Automatic: none
- Steps: none
- Ask: none

## 0.14.0

- Released: 2026-12-01
- Changes: a Modified requirement in the delta carries only what changes (the new statement if any, changed or new scenarios, `- Removed scenario:` lines and one `- Unchanged scenarios:` line), and the close merges it by scenario; `check-delta` fails unless every current scenario is named once. `context` serves the prototyper and the visual validator and gives the implementer one phase with `--phase`; `log` warns about entries over 1,500 characters.
- Automatic: none
- Steps: per open feature with a `#### Modified` block in its delta, run `check-delta <id>` in its worktree (done when it passes). When it fails, report the feature for the planner (`feature-delta`): for each requirement it names, add `- Removed scenario: <current name>` for each scenario the full text renamed or dropped and `- Unchanged scenarios: <names>` for those it copied unchanged, delete the copies, and record it with `revision <id> --amend "Compact delta"`, since the agreed behavior does not change.
- Ask: none

## 0.13.0

- Released: 2026-12-01
- Changes: the prototype is one interactive HTML page with only the screens and states the feature adds or changes, a `data-id` on every fixed element and no rendered images; the implementer uses those ids as accessibility identifiers (`data-testid` on web), and the visual validator compares element dumps with them and captures at most eight images for the finish. The board runs the prototype in its Prototipo tab and accepts its token only in a header for changes.
- Automatic: none
- Steps: none. Prototypes with rendered images stay valid for features already past the prototype; a new prototype or a revision of one is built as HTML.
- Ask: none

## 0.12.0

- Released: 2026-12-01
- Changes: the feature board can pause an item by hand, has an operator chat with a permissions selector, shows each card's agent time and tokens and the remaining quota; it stores the operator's conversations in `project-workflow-board/bot/`, under the Git common directory.
- Automatic: none
- Steps: none
- Ask: none

## 0.11.0

- Released: 2026-12-01
- Changes: prototypes draw only the main state of each screen the feature adds or changes, with notes on what is fixed and what is indicative; the visual review checks structure, integrity, legibility, coverage and finish and returns a verdict without a score; user feedback in the final review is applied without a new approval; the planner can send an implemented feature back to `specified` when a replan changes its behavior.
- Automatic: none
- Steps: none. Existing prototypes and `visual-review.md` records with a `- Score:` line stay valid.
- Ask: none

## 0.10.1

- Released: 2026-11-30
- Changes: migrations cover every version since 0.2.0, and a project without a record migrates with `migrate --from <version>`.
- Automatic: none
- Steps: none
- Ask: none

## 0.10.0

- Released: 2026-11-30
- Changes: projects record the skills version they are migrated to in `.project-workflow.json`, and `workflow-migrate` adapts them on each upgrade.
- Automatic: none
- Steps: none beyond recording the version.
- Ask: none

## 0.9.5

- Released: 2026-11-30
- Changes: the implementer verifies at two levels, keeps command output out of the session and takes the environment as ready; plans size their phases and say which verification rows each one closes; the project lists its toolchain in `ENVIRONMENT.md`, which the preflight checks.
- Automatic: `environment-skeleton`
- Steps:
  - Project: fill `ENVIRONMENT.md` (done when its Required section lists every tool `init.sh` and the plans' verification commands use). Take the tools and minimum versions from `init.sh`, the manifests and the CI config, as `` `tool` >= version — check: `tool --version` ``. Move the environment workarounds recorded in the `progress.md` of open features (missing PATH entries, line endings, temporary installs, JDK or Node versions) to Known Issues, and fix them in the repository when you can (for example line endings in `.gitattributes`). Run `gate --preflight` and report what this host is missing.
  - Each open feature with a `plan.md` (`specified`, `in_progress`, `blocked`): add a `- Verifies:` line to every phase not yet finished, naming the verification rows it closes (done when every pending phase has one). Give each visual or layout row of the verification plan its trigger (layout of a screen, color tokens, palette or theme). Run `check-delta <id>` and split a pending phase it warns about along areas (backend, web), keeping the order by dependency. Leave finished phases and the phase in progress as they are, and do not edit `feature.md`.
  - `implemented` features: nothing; validation does not read the phases.
- Ask: none

## 0.9.1

- Released: 2026-11-28
- Changes: `validation.md` and `visual-review.md` hold only the current round, with one `- Verdict:` line (and one `- Score: N/10` line in the visual review); earlier rounds go under `## Earlier Rounds`, one plain line each.
- Automatic: none
- Steps:
  - Each open feature whose `validation.md` or `visual-review.md` has more than one `- Verdict:` or `- Score:` line: keep the latest round as the record and rewrite each earlier round as one line under `## Earlier Rounds` (`Round N — revise: <findings>`, or `Round N — polish 7/10: <findings>`), without the `- Verdict:` or `- Score:` prefix (done when `check-role <id> --role validator`, or `--role visual`, no longer reports the "exactly one" error). The format changes, never the verdict.
- Ask: none

## 0.6.1

- Released: 2026-11-28
- Changes: `AGENTS.md` limits work to one feature at a time per checkout, because the feature board runs features in parallel, each in its own worktree.
- Automatic: `agents-one-feature-per-checkout`
- Steps:
  - Project: if the user reworded the bullet and the automatic step did not match it, adjust only its "one feature at a time" part (done when `AGENTS.md` says one feature at a time per checkout).
- Ask: none

## 0.5.25

- Released: 2026-11-27
- Changes: `feature.md` has an `## Agreed Scope` section (`## Alcance acordado`) between Motivation and Client Summary; the planner and the prototyper work from it.
- Automatic: none
- Steps:
  - Each open `draft` feature: add `## Agreed Scope` after Motivation with three to seven plain-language bullets agreed with the user through `feature-propose`; never invent them (done when `feature.md` has the heading).
  - Other statuses: nothing; the approved delta and client summary already hold the contract.
- Ask: the agreed scope of each `draft` feature without one.

## 0.5.22

- Released: 2026-11-27
- Changes: every index entry has a boolean `visual` field (`select flow` sends an entry without it back to `propose`). The planner's `sketch.html` / `sketch.md` became `docs/features/<id>/prototype/` (`prototype.html` and its images), checked by `check-visual`; a visual feature ends with `screenshots/` and a `visual-review.md`. The plan's Visual Design Impact names the `Prototype:` and the `Visual review:` setup. The close deletes only `prototype/` and `screenshots/`, so a leftover sketch would be archived.
- Automatic: none
- Steps:
  - Project: give every open entry of `docs/features/feature_list.json` a boolean `visual`, settled with the user through `feature-propose` (done when every non-`done` entry has one). `done` entries can stay without it.
  - Each open `draft` or `specified` feature with `visual: true`: have `feature-prototyper` build `prototype/` from the delta and the decisions of any approved sketch, then delete `sketch.*` and present the prototype at the proposal gate (done when `check-visual <id> --stage design` passes and no `sketch.*` is left).
  - Each open `in_progress`, `implemented` or `blocked` feature with `visual: true`: copy the approved sketch's decisions into the plan's Visual Design Impact, rewrite its sketch and screenshot lines as `Prototype:` and `Visual review:` (format only) and delete `sketch.*` (done when the plan has the `Prototype:` line and no `sketch.*` is left). The visual validator blocks without a prototype: see Ask.
  - Each open feature with `visual: false` that still has `sketch.*`: delete it once its decisions are in the plan (done when no `sketch.*` is left).
- Ask: the `visual` value of each open entry; approval of prototypes built for features already approved with a sketch; for a visual feature already implemented without a prototype, whether to build one now from the base branch's screens and the sketch decisions, or to set `visual: false`.

## 0.5.12

- Released: 2026-11-24
- Changes: `validation.md` has exactly one plain `- Verdict: <value>` line (no bold, code or trailing notes); `select flow` and `check-role` read it.
- Automatic: `validation-verdict-line`
- Steps:
  - Each open feature with a `validation.md` that still has several `Verdict:` lines: see 0.9.1 (done when it has exactly one line matching `- Verdict: <value>`). Never change the value.
- Ask: none

## 0.5.0

- Released: 2026-11-24
- Changes: the opt-in GitHub pull request runner (`github-review.py`, `github-flow`) was replaced by the local feature board.
- Automatic: none
- Steps:
  - Project: stop any running `github-review.py watch`, delete `<git common dir>/project-workflow-pr/` (done when it is gone) and remove from `AGENTS.md` any line that selects GitHub worktree delivery or points to `github-review.md` or `github-flow` (done when `AGENTS.md` does not mention them).
  - Project: the board keeps its state in `<git common dir>/project-workflow-board/`. If state from the 0.5.x board does not load in the current one, clear that folder while no feature is mid-stage.
  - Each open feature in a runner worktree (`codex/feature-<id>` branch): leave it and list it with its pull request.
- Ask: for each runner worktree and draft pull request, whether to continue it on the main checkout or the feature board (`feature/<id>`), or to close the pull request and discard the branch.

## 0.2.7

- Released: 2026-11-19
- Changes: the CLI parses deltas and specs and the agents change project files only through it. A delta uses English structural headings (`## Delta`, `` ### `docs/specs/<area>.md` `` or `` ### New spec: `docs/specs/<area>.md` ``, `#### Added/Modified/Removed`, `##### ABC-001 — title`, `- Prefix:`, `- Purpose:`); a spec has `- Prefix:`, its requirements as `### ABC-001 …` under Requirements and a History table. A proposal approval counts only as the `progress.md` line `` - Client summary approved (YYYY-MM-DD): `<digest>` ``. `AGENTS.md` became a short template; an interrupted close lives in `project-workflow/closing.json`.
- Automatic: none
- Steps:
  - Project: in `AGENTS.md`, replace the sections of the old long template ("Working Model", "Startup Workflow", "Working Rules", "Closing A Feature", "End Of Session") with the current Workflow bullets that `scaffold harness` writes, in the document language; keep the summary, the references and project-specific rules (done when none of those sections is left).
  - Project: if `$(git rev-parse --git-path project-workflow/closing)` exists, it is an interrupted close the CLI no longer resumes (done when it does not exist).
  - Each open feature with a delta: run `check-delta <id>`; if it fails only on structure (translated operation or metadata headings, a spec heading without backticks, a requirement heading without ` — title`), rewrite the format of `feature.md` without touching requirement text or scenarios (done when `check-delta` passes or fails only because of a spec).
  - Each `specified` feature: done when `revision <id>` returns `confirmed: true`; otherwise `select flow` sends it back to the proposal approval.
- Ask: re-approval of each `specified` feature without a valid stamp; what to do with an interrupted old close (finish it by hand or discard it); spec fixes `check-delta` asks for, made through a feature or `spec-baseline`, never by editing `docs/specs/` directly.

## 0.2.2

- Released: 2026-11-18
- Changes: `init.sh` only runs non-blocking checks; the branch that started the app (`RUN_START_COMMAND`) was removed, and the standard gate runs `init.sh` as it is.
- Automatic: `init-start-command`
- Steps:
  - Project: if `init.sh` still mentions `RUN_START_COMMAND` (a variant the automatic step did not match), remove the block that starts the app and keep the checks (done when it does not mention it).
- Ask: none
