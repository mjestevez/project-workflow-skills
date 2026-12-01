// Runs the feature board's read guard (scripts/read_guard.py) before every OpenCode tool call of a board session.
// The board sets FEATURE_BOARD_GUARD_COMMAND to the guard's [python, script]; without it the plugin does nothing.
// OpenCode 2 plugin format: a default definition with an id and a setup function.
import { spawnSync } from "node:child_process";

export function check(event, environment = process.env) {
  let command;
  try {
    command = JSON.parse(environment.FEATURE_BOARD_GUARD_COMMAND || "null");
  } catch {
    return;
  }
  if (!Array.isArray(command) || command.length < 2) return;
  const payload = { tool_name: event.tool, tool_input: event.input, session_id: event.sessionID, cwd: process.cwd() };
  const result = spawnSync(command[0], command.slice(1), {
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 30000,
    env: environment,
  });
  if (result.status === 2) throw new Error((result.stderr || "Blocked by the feature board's read guard.").trim());
}

export default {
  id: "feature-board.read-guard",
  async setup(context) {
    await context.tool.hook("execute.before", (event) => check(event));
  },
};
