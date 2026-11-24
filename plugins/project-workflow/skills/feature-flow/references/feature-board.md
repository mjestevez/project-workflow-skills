# Feature board

The board is a local web page where the user follows features through the workflow and gives the two approvals. A local server dispatches each stage to a noninteractive agent CLI and owns commits, closing and integration.

## Open the board

Run [feature-board.py](../scripts/feature-board.py) from the target checkout:

```sh
python3 /path/to/feature-flow/scripts/feature-board.py --executor claude --base develop open
```

- `--base`: the principal branch resolved from the project's instructions. Without it, the board uses `develop`, then `main`, then `master`.
- `--executor`: the agent CLI of the current host (`codex`, `claude` or `opencode`). `codex` runs `codex exec` in a workspace-write sandbox, `claude` runs `claude -p` in auto permission mode and `opencode` runs `opencode run --auto`. The CLI must be installed and authenticated. On Windows, the board starts Codex in standalone mode and excludes Codex Desktop's bundled PowerShell from the executor's search path so Codex can use PowerShell installed on the system.
- `--push`: push the principal branch after each integration. Pass it when the project's push policy pushes after final checks.
- `--worktrees`: folder for the feature worktrees. Defaults to a sibling folder named after the checkout with a `-worktrees` suffix.
- `--jobs` (2) and `--timeout` (3600 s) limit concurrent stages and the duration of each one.
- `--browser`: also open the board in the system browser.

`open` starts the server in the background when needed and prints JSON with the URL and its access token, the PID and the log path. Show the URL in the host's built-in browser when there is one, such as the Claude desktop browser pane. Otherwise pass `--browser`. A running board keeps its startup settings; run `stop` and `open` again to change them.

Close the board with *Cerrar tablero* or `stop`. With no agent working it closes at once. Otherwise *Esperar y cerrar* blocks new stages and closes when the running ones finish, and can be cancelled meanwhile. *Detener ahora*, which `stop` also uses, stops the running executors with their subagents and closes. Those features keep their worktree and show an error, and *Reintentar* resumes them when the board is opened again. State lives under `project-workflow-board/` in the repository's common Git directory.

## Flow

The board shows drafts registered on the principal branch in the proposal node. The user starts the ones without unfinished dependencies with *Iniciar*; the others wait there until their dependencies are integrated. Starting a feature creates the worktree and the `feature/<id>` branch from the principal branch.

1. **Delta and sketch.** The planner writes the delta, client summary and any sketch. The feature waits at the sketch approval with a warning.
2. **Sketch approval.** The user reads the summary, sketch and diff. *Pedir cambios* sends the feedback to the planner. *Aprobar boceto* confirms the contract, and the planner completes the technical plan before implementation.
3. **Implementation and validation.** The implementer works and a fresh validator reviews. The feature waits at the final review.
4. **Final review.** The *Capturas* tab shows the screenshots of the real implementation; the sketch is no longer shown. *Pedir cambios* goes back to implementation, or to the planner when the agreed behavior changes. If the principal branch moved, the board updates the branch and revalidates before asking again. *Aprobar y cerrar* records the approval and closes the feature.
5. **Close.** The board applies the close, rebases the branch onto the principal branch, squashes the feature into one commit with its implementation subject, fast-forwards the principal branch, pushes when configured and removes the worktree and branch. The sketch and screenshots are deleted at close, so they never reach the principal branch.

Within a stage the board only moves a feature forward and ignores earlier nodes reported by the agent. The exception is the implementer-validator repair loop: a `reparacion` report, or the feature returning to `in_progress` after reaching `implemented`, moves it back from validation to implementation, shows *⟳ reparación N* on the card and adds the loop to the history. Besides the reported activity, it follows the feature status the roles write in the worktree (`specified` and `in_progress` → implementation, `implemented` → validation). The board also follows the agent itself: it records the executor's event stream (`codex exec --json`, `claude -p --output-format stream-json` or `opencode run --format json`) in `project-workflow-board/<id>.agent.jsonl` and, with OpenCode, reads the sessions of the subagents it launches. Each step becomes a short line (who works and what they do), the role of a launched subagent moves the feature to its node, and a new implementer after a validator counts as a repair. The card shows the latest step and the *Agente* tab lists the recent ones. Code edits in the worktree during the stage also count as implementation. A resumed stage starts from the worktree's current status and changes. While a stage runs, the card shows the last edited file, how long ago and how many files changed, and after five minutes without activity or edits it shows how long it has been quiet. A feature moves back only when the user requests changes, the agent replans because the agreed behavior changes, or the principal branch moved before closing. The feature then shows *↺ cambios* with the reason, and the *Historial* tab lists every node it went through.

Stage commits stay on the feature branch and are rebased before integration. If updating the branch conflicts, the board falls back to a merge and resolves concurrent edits to different entries of the feature index. Any other conflict pauses the feature with an error: resolve it in the worktree and press *Reintentar*. A stage that fails or is interrupted keeps its worktree. *Reintentar* resumes the same stage on top of the changes already in the worktree, so review them first.

## Noninteractive executor contract

The board passes a feature ID, the stage instruction, the reviewed commit and the user's feedback. Apply the relevant role skills and the project's instructions. The decisions submitted on the board replace the interactive dialog for the sketch and final approvals. If a new user decision is required, return `blocked` with the question in Spanish. The board shows it, and the user's answer arrives with the same instruction.

Report progress when each role starts and at relevant milestones with the `activity` command given in the prompt. Run it from the worktree. Use the node of the work in progress (`delta`, `plan` for the technical plan after the sketch approval, `implementacion`, `validacion` or `cierre`) and a short Spanish phrase, such as `"Escribiendo el delta de la exportación"`. The approval gates belong to the user: never report them, even when the work is ready for review. Return the stage result instead. When the validator returns `revise` and you send the repair brief to the implementer, report `reparacion` with a short phrase about what is being fixed.

- Run every role in its own subagent: planner, implementer and validator. The executor only coordinates: it does not read application code, edit it or run builds and tests itself, so its context stays small during long stages. It checks each role's result through the artifacts, status and `git diff --stat`.
- When the request has `resume_sessions`, continue those planner or implementer sessions (in OpenCode, the subagent tool's `sessionID`) instead of launching new ones, so they do not reload the feature. Send only what changed: the review feedback or repair brief and, for a planner after implementation, to check the current diff first. Launch a fresh one if resuming fails. Never resume a validator.
- At proposal review, use an independent planner and leave the feature ready for contract confirmation. Write the sketch to `docs/features/<id>/sketch.html` (self-contained, no external requests) or `sketch.md`. The board renders it. Record the pending review in the feature artifacts.
- On proposal approval, confirm the reviewed `feature.md` digest with `revision --confirm` and record the approved sketch when applicable. In this same run, complete planning through the planner, implement through the implementer and use a fresh validator. Save the validator's accepted record in `validation.md` unchanged: the board requires exactly one `- Verdict: accept` line and stops the feature otherwise. For visible changes, save screenshots of the actual implementation in `docs/features/<id>/screenshots/` (PNG, JPEG or WebP; the board shows them) and add the preview route and steps when there is one. A visible feature without screenshots of the real result remains blocked.
- On implementation revision, route in-scope adjustments through implementation and independent validation. A changed contract or design returns to the planner and requires approval of the new proposal. Leave application code untouched when returning that proposal revision.
- On implementation approval, record the reviewed revision and the approval in the progress log and return the integration summary. The board checks the stored delta fingerprint and validator record, applies and commits the close, then integrates.
- During refresh, recheck the contract and sketch against the updated base. Obtain fresh independent validation before returning to implementation review. Return to the proposal gate if the contract or design has changed.
- Never commit, switch branches or integrate. Return a structured stage (`design`, `implementation`, `integration` or `blocked`), a Spanish Markdown review summary and a scoped English Conventional Commit subject for the checked change. The summary is what the user reviews on the board: what changes for the user, acceptance criteria, decisions, evidence and how to try it.
