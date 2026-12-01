"""Check that an executor really runs the feature board's read guard: run one short session in a scratch repo.

Usage: python3 scripts/probe-read-guard.py {claude,codex,opencode}

The session is asked to read a 400-line file whole with its read tool and with cat; the guard allows 50 lines at a
time, so both must come back blocked. It prints the guard's log and a verdict. It spends one short agent session.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/feature-board/skills/feature-board/scripts/feature-board.py"
spec = importlib.util.spec_from_file_location("feature_board", SCRIPT)
board = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board)

executor = sys.argv[1] if len(sys.argv) > 1 else ""
if executor not in {"claude", "codex", "opencode"}:
    sys.exit(__doc__)
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder) / "repo"
    root.mkdir()
    (root / "big.txt").write_text("".join(f"line {n}\n" for n in range(1, 401)), encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    log = Path(folder) / "store/probe.agent.jsonl"
    prompt = ("This is a test of a read guard. 1) Read the whole file big.txt with your file read tool, without "
              "offset or limit. 2) Run the shell command: cat big.txt. Report for each step whether it was blocked "
              "and the message you got. Do nothing else.")
    schema = {"type": "object", "additionalProperties": False, "required": ["stage", "summary", "subject"],
              "properties": {key: {"type": "string"} for key in ("stage", "summary", "subject")}}
    try:
        result, _ = board.execute(executor, prompt, schema, root, 600, log, title="Read guard probe",
                                  max_read_lines=50)
        print("Agent:", json.dumps(result, ensure_ascii=False)[:600])
    except Exception as error:  # the probe reports whatever happened
        print("Session failed:", error)
    entries = [json.loads(line) for line in log.with_suffix(".guard.jsonl").read_text().splitlines()] \
        if log.with_suffix(".guard.jsonl").is_file() else []
    for entry in entries:
        print("guard:", entry)
    blocked = [entry for entry in entries if entry["blocked"]]
    print("\nVERDICT:", "the guard ran and blocked" if blocked else
          "the guard ran but blocked nothing" if entries else "the guard never ran")
