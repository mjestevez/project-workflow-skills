# Workflow manifest

`assets/workflow.json` describes the flow that the optional feature board runs. The board reads it at startup and has no flow of its own: changing a role, adding a step or a new agent only needs this file and the role's skill. The board owns Git, worktrees, closing, integration, executors and diagnosis.

Update the manifest whenever a role's skill changes its outcomes, the result it returns or the files it leaves. Placeholders such as `{id}` are replaced when used; `<id>` in a task is also replaced with the feature ID.

## Fields

- `contract`: the manifest format version. The board refuses a version it does not support.
- `nodes`: the steps the page draws, in order. Each has `id`, `label`, an SVG `icon` and a `kind`:
  - `work`: an agent works there. Roles report these nodes.
  - `gate`: a user approval. It lists its `stages` and the `approve` button label.
  - `rest`: a resting place, such as the proposal.

  `stages` says where a feature rests in each stage: `new`, `integration` and `done` belong to the board, and every gate adds its own. `statuses` maps the feature status the roles write in the index to the node it shows during a stage. `edits: true` marks the node that code edits in the worktree reveal.
- `repair`: the loop drawn as going back. `node` is the pseudo-node a repair step reports, `from` and `to` the nodes it goes between, and `reason` the history line, with `{count}`.
- `roles`: one entry per agent role. `skill` is the sibling skill it reads, `label` its name on the board, `node` where its launch shows when a single agent orchestrates, `match` the words that recognize it among subagents, `fresh: true` for a new session every time, `task_suffix` text added to every task (with `{baseline}`, the task baseline commit) and `result` the fields it returns (with `{subject_rule}`). Every role returns `outcome`, `summary`, `subject` and `details`.
- `review`: the order of the sections in the final review summary.
- `actions`: what the board runs for each user action. The board calls `plan` when a feature starts, and `<stage>:approve` and `<stage>:revise` at each gate.
  - `start`: the candidate first steps, the first one whose `status` or `not_status` matches the feature status. `task` replaces that step's task for this action.
  - `confirm_contract`: confirm the reviewed contract revision before running.
  - `update_base`: update the feature with the principal branch first. With `revalidate`, run that action instead when the branch moved.
  - `close`: record the `progress` line (`{date}`, `{head}`) and close the feature with no agent.
- `steps`: one role session each, with `role`, `node`, the activity `text`, the `task` and `on`, the transition for each outcome. A transition does one of:
  - `next`: run another step. Its task can use `{details}`, `{summary}` and the counters of the result that led there.
  - `end`: stop at a gate stage. `summary` lists the parts of the review (`result`, or a part saved with `save`) and `reason` explains a return in the history.
  - `block`: stop and show the role's question or blocker.

  A transition can also count a loop (`count`, `max` and `limit`, blocking the feature with `blocks: true` instead of failing), `require` a check, take the result's `subject` for the commit, `save` or `append` its summary under a name, and `write` its details to a file.
- `checks`: what the board verifies before showing each gate: `check-delta` (with `record: "validation"` for the revision the close needs), `only-paths`, `status`, `accepted` (a validation record with one accept verdict) and `contract-confirmed`.
- `artifacts`: where the page finds the `sketch` and the `screenshots`, and in which stages it shows them.
