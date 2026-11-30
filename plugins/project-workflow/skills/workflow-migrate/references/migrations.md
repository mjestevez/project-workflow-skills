# Migrations

One entry per released version of Project Workflow, newest first. Every version bump adds its entry, even when projects need nothing (`- Steps: none`). Entries are idempotent: each step says how to tell it is already done.

Fields:

- `Changes`: what changed for projects, in one or two lines.
- `Automatic`: the CLI steps `migrate --apply` runs in the main checkout (names in backticks), or `none`.
- `Steps`: what the agent adapts, at project level (main checkout) and per open feature (in the worktree that holds it).
- `Ask`: what needs the user, or `none`. A step that would change a feature's delta, acceptance criteria or approved prototype always goes back to the planner instead.

## 0.10.0

- Changes: projects record the skills version they are migrated to in `.project-workflow.json`, and `workflow-migrate` adapts them on each upgrade.
- Automatic: none
- Steps: none beyond recording the version.
- Ask: none

## 0.9.5

- Changes: the implementer verifies at two levels, keeps command output out of the session and takes the environment as ready; plans size their phases and say which verification rows each one closes; the project lists its toolchain in `ENVIRONMENT.md`, which the preflight checks.
- Automatic: `environment-skeleton`
- Steps:
  - Project: fill `ENVIRONMENT.md` (done when its Required section lists every tool `init.sh` and the plans' verification commands use). Take the tools and minimum versions from `init.sh`, the manifests and the CI config, as `` `tool` >= version — check: `tool --version` ``. Move the environment workarounds recorded in the `progress.md` of open features (missing PATH entries, line endings, temporary installs, JDK or Node versions) to Known Issues, and fix them in the repository when you can (for example line endings in `.gitattributes`). Run `gate --preflight` and report what this host is missing.
  - Each open feature with a `plan.md` (`specified`, `in_progress`, `blocked`): add a `- Verifies:` line to every phase not yet finished, naming the verification rows it closes (done when every pending phase has one). Give each visual or layout row of the verification plan its trigger (layout of a screen, color tokens, palette or theme). Run `check-delta <id>` and split a pending phase it warns about along areas (backend, web), keeping the order by dependency. Leave finished phases and the phase in progress as they are, and do not edit `feature.md`.
  - `implemented` features: nothing; validation does not read the phases.
- Ask: none
