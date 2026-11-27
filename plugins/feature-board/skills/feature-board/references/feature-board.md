# Feature board

The board is a local web page where the user follows features through the workflow and gives the two approvals. A local server dispatches each stage to a noninteractive agent CLI and owns commits, closing and integration.

## Open the board

Run [feature-board.py](../scripts/feature-board.py) from the target checkout:

```sh
python3 /path/to/feature-board/scripts/feature-board.py --workflow /path/to/feature-flow --executor claude --base develop open
```

- `--workflow`: the folder of the skill whose flow the board runs, such as Project Workflow's `feature-flow`. The board takes the whole flow from its manifest, `assets/workflow.json`: the item index, the skill's CLI commands, the nodes it draws, the roles, the steps of each action with their transitions, loop limits, the checks before each gate, the close, the branch and commit policy and the final review order. The Flow and Role sessions sections below describe the flow that Project Workflow publishes. The board refuses a manifest whose contract version it does not support or that is inconsistent; update both plugins then.
- `--base`: the principal branch resolved from the project's instructions. Without it, the board uses `develop`, then `main`, then `master`.
- `--executor`: the agent CLI of the current host (`codex`, `claude` or `opencode`). `codex` runs `codex exec` in a workspace-write sandbox, `claude` runs `claude -p` in auto permission mode and `opencode` runs `opencode run --auto`. The CLI must be installed and authenticated. On Windows, the board starts Codex in standalone mode and excludes Codex Desktop's bundled PowerShell from the executor's search path so Codex can use PowerShell installed on the system.
- `--push`: push the principal branch after each integration. Pass it when the project's push policy pushes after final checks.
- `--worktrees`: folder for the feature worktrees. Defaults to a sibling folder named after the checkout with a `-worktrees` suffix.
- `--jobs` (2), `--agents` (4) and `--timeout` (3600 s) limit concurrent stages, parallel branches across the board and the duration of each stage.
- `--browser`: also open the board in the system browser.

`open` starts the server in the background when needed and prints JSON with the URL and its access token, the PID and the log path. Show the URL in the host's built-in browser when there is one, such as the Claude desktop browser pane. Otherwise pass `--browser`. A running board keeps its startup settings; run `stop` and `open` again to change them.

Close the board with *Cerrar tablero* or `stop`. With no agent working it closes at once. Otherwise *Esperar y cerrar* blocks new stages and closes when the running ones finish, and can be cancelled meanwhile. *Detener ahora*, which `stop` also uses, stops the running executors with their subagents and closes. Those features keep their worktree and show an error, and *Reintentar* resumes them when the board is opened again. State lives under `project-workflow-board/` in the repository's common Git directory.

## Flow

The board shows drafts registered on the principal branch in the proposal node. The user starts the ones without unfinished dependencies with *Iniciar*; the others wait there until their dependencies are integrated. A draft without the `visual` field also waits, until `feature-propose` settles whether it changes anything visible. Starting a feature creates the worktree and the `feature/<id>` branch from the principal branch.

1. **Delta, plan and prototype.** The planner writes the delta, client summary and plan; for a visual feature, the prototyper builds the prototype at the same time, in its own branch. The feature waits at the proposal approval with a warning.
2. **Proposal approval.** The user reads the summary with the plan decisions, the *Prototipo* tab and the diff. *Pedir cambios* sends the feedback to both roles again. *Aprobar propuesta* confirms the contract and starts the implementation.
3. **Implementation and validation.** The implementer works, then a fresh validator and, for a visual feature, a fresh visual validator review at the same time. A `revise` or a visual score under 9 (`polish`) sends both briefs to the implementer and both validators run again. Three `revise` rounds block the feature; three `polish` rounds take it to the final review with the score.
4. **Final review.** The summary includes the visual review and its score; the *Capturas* tab shows the real screens and *Prototipo* the target. *Pedir cambios* goes back to implementation, or to the planner when the agreed behavior changes. If the principal branch moved, the board updates the branch and revalidates before asking again. *Aprobar y cerrar* records the approval and closes the feature.
5. **Close.** The board applies the close, rebases the branch onto the principal branch, squashes the feature into one commit with its implementation subject, fast-forwards the principal branch, pushes when configured and removes the worktree and branch. The prototype and screenshots are deleted at close, so they never reach the principal branch.

Within a stage the board only moves a feature forward and ignores earlier nodes reported by the agent. The exception is the implementer-validator repair loop: a `reparacion` report, or the feature returning to `in_progress` after reaching `implemented`, moves it back from validation to implementation, shows *⟳ reparación N* on the card and adds the loop to the history. Besides the reported activity, it follows the feature status the roles write in the worktree (`specified` and `in_progress` → implementation, `implemented` → validation). The board also follows the agent itself: it records the executor's event stream (`codex exec --json`, `claude -p --output-format stream-json` or `opencode run --format json`) of each role session in `project-workflow-board/<id>.agent.jsonl`. Each step becomes a short line (which role works and what it does), the board reports each role's node when it starts it, and an implementer after a validator in the same stage counts as a repair. The card shows the latest step and the *Agente* tab lists the recent ones. While a role works, its card shows the pixel character the manifest gives the role (`avatar`, a robot by default), animated by what the agent is doing: editing, reading, running a command, searching, thinking or blocked. Code edits in the worktree during the stage also count as implementation. A resumed stage starts from the worktree's current status and changes. While a stage runs, the card shows the last edited file, how long ago and how many files changed, and after five minutes without activity or edits it shows how long it has been quiet. A feature moves back only when the user requests changes, the agent replans because the agreed behavior changes, or the principal branch moved before closing. The feature then shows *↺ cambios* with the reason, and the *Historial* tab lists every node it went through.

Stage commits stay on the feature branch and are rebased before integration. If updating the branch conflicts, the board falls back to a merge and resolves concurrent edits to different entries of the feature index. Any other conflict pauses the feature with an error: resolve it in the worktree and press *Reintentar*. A stage that fails or is interrupted keeps its worktree. *Reintentar* resumes the same stage on top of the changes already in the worktree, so review them first.

*Diagnosticar y arreglar* hands the error to a diagnostician instead: a fresh agent session of the same executor in the feature's worktree, given the error, the recent agent steps and the path of the agent log. It finds the root cause and fixes it when it lies in the feature's code, documents or worktree, without doing the stage's work, and the board then retries the failed stage on its own. For a conflict with the principal branch the board starts the merge again and leaves it in progress; the diagnostician resolves and stages the files, and the board commits the merge. When the cause is outside the worktree (executor CLI, authentication, network, the board or the main checkout) the diagnostician changes nothing and the card shows what the user has to do. The card keeps the latest diagnosis until the feature moves on, and shows the diagnostician as a doctor while it works. After two diagnoses in a row without a successful stage only *Reintentar* remains.

## Role sessions

The board orchestrates each stage itself and runs every role in its own session of the executor CLI. No agent orchestrates, so no context accumulates between roles:

- **Planner** (`feature-delta`): writes the delta, client summary and plan, and stops at the proposal gate. It revises them on *Pedir cambios*.
- **Prototyper** (`feature-prototyper`): for a visual feature, captures the current screens and builds `prototype/` with `prototype.html` and its images.
- **Implementer** (`feature-implementer`): implements following the plan and the prototype and sets `implemented`. It applies the validators' repair briefs and the user's review.
- **Validator** (`feature-validator`): reviews the code independently and returns `accept`, `revise` or `block`. The board saves the accepted record as `validation.md`.
- **Visual validator** (`feature-visual-validator`): for a visual feature, captures the real screens into `screenshots/`, compares them with the prototype, scores them out of 10 and returns `accept`, `polish` or `block`. The board saves its record as `visual-review.md`.

The final review summary joins the roles' sections: what changes for the user and the acceptance criteria (validator), what was done technically (implementer), the decisions taken during implementation (implementer) and amendments of the plan (planner), the validation (validator), the visual review (visual validator) and how to try it (implementer).

The board resumes the planner's and implementer's previous sessions (`claude -p --resume`, `codex exec resume`, `opencode run --session`) so a revision or a repair does not reload the feature. It starts a fresh one after four uses. The validators always get a new session. The board itself confirms the reviewed contract digest with `revision --confirm` on *Aprobar propuesta*, records the implementation approval in `progress.md` on *Aprobar y cerrar* without running an agent, and stops a repair loop after three `revise` verdicts.

Each role's prompt points to its skill and adds the board rules:
- The user reviews and approves on the board, which replaces interactive dialogs. A role that needs a user decision returns `blocked` with the question in Spanish; the board shows it, and the answer arrives with the same stage.
- Roles never commit, switch branches, integrate or edit `docs/specs/`. They leave checked changes in the worktree.
- Roles work only in their feature's worktree, whose path and branch the board gives them, and never in the main checkout. Every executor runs in the worktree, also as its `PWD`, and is kept out of the main checkout: Codex by its `workspace-write` sandbox, Claude by a rule denying file edits there (skipped when the worktrees folder is inside it) and OpenCode, run with `--standalone` so its configuration applies, by denying the main checkout as an external directory.
- Every role returns `outcome`, `summary`, `subject` and `details`:
  - The planner returns `design`, `amended` or `blocked`; the prototyper `done` or `blocked`.
  - The implementer returns `implemented`, `replan` or `blocked`. It never edits `feature.md`: `replan` hands any needed delta change to the planner. The planner amends the delta itself when the change keeps the agreed behavior, recording it with `revision --amend` and listing it in the plan decisions, and the implementer continues. When the change alters that behavior or needs a user decision, the planner stops at the proposal gate for a new approval. The board stops a stage after three amendments.
- `subject` must be `type(scope): summary` with a functional scope. An invalid subject never replaces the last valid one from the same stage; when the stage ends without a valid one, the board resumes the role that wrote it once to correct it, and only then stops with an error that quotes the rejected subject.
- A visible feature without screenshots of the real result stays blocked. The board requires exactly one `- Verdict: accept` line in `validation.md`.
