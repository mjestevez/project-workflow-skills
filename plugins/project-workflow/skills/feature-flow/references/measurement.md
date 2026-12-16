# Session timing

The orchestrator owns one clock per active feature. On the board leave it to the board owner. Never ask for telemetry.

- Switch with `measure <id> --phase PHASE [--role ROLE] [--kind KIND]`. Use proposal, delta, prototype, plan, implementation, validation, visual or close. Use the dispatched role or flow (default).
- Use active (default) or repeat for work. Switch before waits to approval (planned), product (decision), permission, service, environment or channel (missing interaction tool). Switch back on resume. Use `--stop` before unrelated breaks or `--discard` for a lost endpoint.
- Each switch or stop can report observed deltas for the ending interval via `--input-tokens`, `--output-tokens`, `--bytes-read` and its byte-identical subset `--repeated-bytes`. Omit missing counters. Never estimate tokens.
- Time each close check. Before applying, run `measure <id> --stop --ready yes` when both ready and ok, otherwise use `--ready no`. Skip measurement during recovery.

`metrics <id>` sums completed intervals. Never add verification durations to phase times, which may overlap them.
