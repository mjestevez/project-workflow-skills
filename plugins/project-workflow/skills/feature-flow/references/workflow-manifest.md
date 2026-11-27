# Workflow manifest

`assets/workflow.json` describes the flow that the optional feature board runs. The board reads it at startup and has no flow of its own: changing a role, adding a step or a new agent only needs this file and the role's skill. Any other skill can publish its own manifest in the same place and run on the board with `--workflow <its folder>`. The board owns worktrees, commits, integration, executors and diagnosis; Git is required.

Update the manifest whenever a role's skill changes its outcomes, the result it returns or the files it leaves. Placeholders such as `{id}`, `{folder}` (the item's folder) and `{index}` are replaced when used; `<id>` in a task is also replaced with the item ID.

## Fields

- `contract`: the manifest format version. The board refuses a version it does not support.
- `ui`: the board's `title` and the `ready` text of an item that can start.
- `items`: the registry. `index` is the JSON list of items in the repository, `folder` each item's folder, `fields` the names of its `id`, `title`, `status` and `depends_on` fields, `ready` the statuses that can start and `done` the ones that count as finished. `require` lists `fields` an entry must have before it can start and the `message` the board shows while they are missing (with `{fields}`). The board merges concurrent edits to different entries of the index.
- `cli`: the skill's `script`, run with the worktree as working directory, and its `commands` as argument lists with placeholders. Checks, `before` steps and the close refer to them by name; their JSON output can be read.
- `git`: the `branch` pattern (with `{id}`), `squash` the item into one commit, `integrate` it into the principal branch (otherwise the closed branch stays) and the commit `subject` `pattern` and `rule` the roles must follow. Without a pattern any one-line subject is valid.
- `protected`: paths only the close may change. The board tells the roles and checks every stage.
- `edits`: the work `node` that code edits reveal, and the paths to `ignore` as documents.
- `rules`: extra rules every role receives, after the board's own.
- `close`: how an approved item closes. `record` appends a `line` (`{date}`, `{head}`) to a `file`; it must be the only change before closing. `verify` runs a command and requires one of its fields to equal a recorded value. `input` maps names to files whose contents go, as JSON, in the `{input}` file. `run` lists the commands that close the item and `finish` the ones run after its commit. `paths` limits what the close may change, `status` is the item's status afterwards and `removes` a folder that must be gone.
- `nodes`: the steps the page draws, in order. Each has `id`, `label`, an SVG `icon` and a `kind`:
  - `work`: an agent works there. Roles report these nodes.
  - `gate`: a user approval. It lists its `stages` and the `approve` button label.
  - `rest`: a resting place, such as the proposal.

  `lane` stacks consecutive nodes that share it in one column, so parallel branches show side by side. `stages` says where an item rests in each stage: `new`, `integration` and `done` belong to the board, and every gate adds its own. `statuses` maps the item status the roles write in the index to the node it shows during a stage.
- `repair`: the loop drawn as going back. `node` is the pseudo-node a repair step reports, `from` the node or list of nodes it can start from (one per validator that can ask for changes) and `to` the node it goes back to, and `reason` the history line, with `{count}`.
- `roles`: one entry per agent role. `skill` is the sibling skill it reads, `label` its name on the board, `node` where its launch shows when a single agent orchestrates, `match` the words that recognize it among subagents, `avatar` the pixel character its cards show while it works (`developer`, `planner`, `designer`, `inspector`, `photographer`, `doctor`, `archivist` or the default `robot`), `fresh: true` for a new session every time, `task_suffix` text added to every task (with `{baseline}`, the task baseline commit) and `result` the fields it returns (with `{subject_rule}`). Every role returns `outcome`, `summary`, `subject` and `details`, plus `options`, the suggested answers when it asks the user.
- `review`: the order of the sections in the final review summary.
- `actions`: what the board runs for each user action. The board calls `plan` when an item starts, and `<stage>:approve` and `<stage>:revise` at each gate.
  - `start`: the candidate first steps or parallel blocks (`{"parallel": "design"}`), the first one whose `status` or `not_status` matches the item status. `task` replaces that step's task for this action.
  - `before`: commands run before the first step; `save` keeps fields of their output for later commands.
  - `share_feedback`: give the user's feedback to every step of the action, not only the first, so each one can update what the feedback changes.
  - `update_base`: update the item with the principal branch first. With `revalidate`, run that action instead when the branch moved.
  - `close`: close the item as `close` declares, with no agent.
- `steps`: one role session each, with `role`, `node`, the activity `text`, the `task` and `on`, the transition for each outcome. `fresh: true` starts a new session for that step even when its role resumes, and later steps of the role resume that new session. A transition does one of:
  - `next`: run another step. Its task can use `{details}`, `{summary}` and the counters of the result that led there.
  - `end`: stop at a gate stage. `summary` lists the parts of the review (`result`, or a part saved with `save`) and `reason` explains a return in the history.
  - `block`: stop and show the role's question or blocker.
  - `parallel`: run several branches at the same time and continue when all of them join. It names a block of the `parallel` section or writes one inline.
  - `join`: end a parallel branch with a verdict (`true` is `done`). Only branch steps use it, and branches only use `next`, `join` and `block`.

  A transition can also count a loop (`count`, `max` and either a `limit` message, blocking the item with `blocks: true` instead of failing, or an `over` transition taken once the count passes `max`), `require` a check, take the result's `subject` for the commit, `save` or `append` its summary under a name, and `write` its details to a file. With `when` and `else`, it goes on only for items whose index entry has the field `when` names with the value it `is` (`{"field": "visual", "is": true}`); the rest take the `else` transition, after the transition's own effects such as `write`. `keep` stores the role's details under a name that later tasks of the action read as a placeholder (`{code_findings}`, `none` until a role returns some). `mark` takes a snapshot of the worktree under a name or list of names, and later tasks read `{changed_<name>}`, the files changed since that snapshot, leaving out the files the board writes with `write`.
- `parallel`: named blocks of parallel branches that transitions and actions refer to.
  - `branches` names fixed branches (`{"api": "implement-api"}`). A branch can run only `when` a field of the item's index entry `is` a value (`{"step": "prototype", "when": {"field": "visual", "is": true}}`); at least one branch must apply. `each` instead runs one `step` per part that the role lists, as a JSON string, in the result field `from` (`[{"id": "api", "task": "…", "paths": ["src/api/"]}]`, up to `max`).
  - After the join, `then` names the next step, `end` stops at a gate (with `summary` and `reason` as above), or `on` maps the branches' verdicts to transitions: the first verdict in `on` that any branch returned wins, so list them from the most to the least severe (`block`, `revise`, `accept`). Their tasks receive the joined `{details}`, each line prefixed with its branch.
  - `status` sets the item's status in the index, `union` lists append-only files whose concurrent additions are kept, `save` keeps the joined summaries under a name.

  Each branch works in its own worktree and branch (`<branch>--<part>`), started from everything the item had so far, with its own role sessions and agent log. A branch may only change its `paths` (or the `scope` of a fixed branch's first step, with placeholders) and never the protected paths; a branch's change to the item's status in the index is discarded, since the board sets it at the join, and its other edits to the item's entry are kept. Branches receive `{part}` and `{part_task}` and their part's task. The board commits each branch on its own branch, merges them into the item's worktree and leaves the result as uncommitted changes, so the item still ends in one commit. A question in one branch waits for the others and shows all questions together; a failure or a conflict leaves the branches' worktrees for *Reintentar*, which reruns only the branches that did not finish.
- `checks`: what the board verifies before showing each gate: `command` (runs a cli command, can `expect` output fields and `record` them for the close), `only-paths`, `status` and `accepted` (a validation record with one accept verdict).
- `artifacts`: the documents the page shows as tabs, each with an `id`, its tab `label`, the `stages` it serves, and the first existing of its `files` (HTML in a sandboxed frame, otherwise Markdown) and/or a `folder` of images.
