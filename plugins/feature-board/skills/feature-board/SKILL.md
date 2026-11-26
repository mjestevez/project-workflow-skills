---
name: feature-board
description: Open the feature board, a local web page that runs work items through the agent roles of a workflow skill such as Project Workflow's feature-flow, with the approvals given on the web. Use when feature-flow or another skill with a board manifest offers the board, or the user asks for the board.
---

# Feature Board

The board is an optional interface for workflow skills, starting with `feature-flow` of the Project Workflow plugin. It runs each role of the workflow in its own noninteractive session of the host's agent CLI, shows the features moving through the flow's steps, and collects the user's approvals on the web. It owns commits, closing and integration.

The whole flow comes from the manifest that the skill publishes (`assets/workflow.json` in its folder): the item registry, the skill's CLI, nodes, roles, steps, transitions, checks, closing and Git policy. New roles or steps appear on the board without changing it. The board needs the folder of that skill; the skill that hands over gives it. For `feature-flow`, if it did not hand over, Otherwise resolve it from the installed Project Workflow plugin; if Project Workflow is not installed, stop and say the board needs it.

## Open the board

Follow [feature-board.md](references/feature-board.md). Run [feature-board.py](scripts/feature-board.py) from the target checkout with `--workflow <skill folder>`, the project's principal branch, the agent CLI of the current host as executor and `--push` when the project's push policy pushes after final checks. Show the URL in the host's built-in browser when available, such as the Claude desktop browser pane; otherwise pass `--browser`. Give the user the URL and end the turn: the user starts items on the board, the board dispatches each stage, and the user approves on the web.

On the board there is no orchestrating agent: do not run roles in this session while the board drives a feature.
