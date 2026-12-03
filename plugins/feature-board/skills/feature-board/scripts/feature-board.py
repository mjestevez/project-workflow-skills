import argparse
from datetime import date
import hashlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import platform
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import parse_qs, unquote, urlparse
import urllib.request
import uuid
import webbrowser

SCRIPT = Path(__file__).resolve()
SKILL = SCRIPT.parents[1]
PAGE = SKILL / "assets/board.html"
# The board runs the flow that a workflow skill, such as Project Workflow's feature-flow, publishes in this manifest.
MANIFEST = "assets/workflow.json"
CONTRACT = 6
# Parallel branches of one item, and the most a dynamic split may ask for.
MAX_BRANCHES = 8
NODE_KINDS = {"rest", "work", "gate"}
# Stages the board owns; the manifest's gates add the review stages between them.
BOARD_STAGES = ("new", "integration", "done")
CHECKS = {"command", "only-paths", "status", "accepted"}
BACKGROUND_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
# An item, or one of its parallel branches as <item>--<branch>.
ACTIVITY_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:--[a-z0-9]+(?:-[a-z0-9]+)*)?\Z")
RESULT_FIELDS = ("stage", "summary", "subject")
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif",
          ".svg": "image/svg+xml"}
QUIET_AFTER = 300
# Stages running at once when --jobs sets no limit: in practice, every item on the board.
UNLIMITED_JOBS = 64
# Reasoning effort levels a model profile may ask for; Codex and Claude Code accept the same names.
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Subscription quota: no agent session starts while a window is at or above this percent (--pause-at). The board
# reads the quota this often while an agent works and rechecks a pause this often.
PAUSE_AT = 95
QUOTA_POLL = 8
PAUSE_CHECK = 5
# A pause without a known reset time is checked again after this long.
PAUSE_FALLBACK = 1800
# The pause of an item the user paused: it has no reset time and only the user resumes it.
MANUAL_PAUSE = {"until": None, "reason": "Pausada por ti", "manual": True}
# Executor errors that mean the subscription quota ran out.
LIMIT_ERROR = re.compile(r"usage limit|hit your limit|rate.?limit|quota", re.IGNORECASE)
QUOTA_WINDOWS = {300: "5h", 10080: "semana"}
CLAUDE_WINDOWS = {"five_hour": "5h", "seven_day": "semana"}
CHILD_POLL = 8
# Diagnoses in a row for one item before the user has to look at the error. A failed stage gets them on its
# own, without the user asking, unless the board runs with auto_diagnose off.
MAX_DIAGNOSES = 2
MOVES = ("next", "end", "block", "parallel", "join")
ROLE_FIELDS = ("outcome", "summary", "subject", "details", "options")
# Fields a role may leave out of its result; they count as empty.
OPTIONAL_FIELDS = {"options"}
# The board runs each role in its own agent session. Roles not marked fresh in the manifest resume their
# previous session, up to this many uses, so a revision does not reload the item. Fresh roles, such as the
# implementer, start a new session each time so a long one does not keep resending its whole context.
REUSE_LIMIT = 4
# A session idle longer than this has lost the executor's prompt cache: resuming it would resend its whole history
# uncached, which costs more than a new session reading the item again.
REUSE_IDLE = 10 * 60
BOARD_RULES = (
    "You run noninteractively for the board. The user reviews and approves on the board, which replaces "
    "interactive dialogs and confirmation questions. Work only in this worktree, on its branch: it is where this "
    "work belongs, not a wrong branch, and the main checkout and other worktrees are off limits. Other features run "
    "at the same time in their own worktrees: their status never blocks this one. Never commit, "
    "switch branches or integrate: the board owns Git and closing. Leave checked changes in the worktree. "
    "When you stop to ask the user, put the question in details and two to four short answers in options, one per "
    "line, your recommended answer first; otherwise leave options empty."
)
# Every result field is one string; models that return a list or null break the result.
STRING_RULE = ("Every field is a single JSON string, never a list, object, number or null: write several items "
               "as lines inside the string, and use \"\" for a field with nothing to say.")
# Without a subject rule in the manifest, any one-line subject is valid.
SUBJECT_RULE = "a one-line commit subject that summarizes the change"
# Pixel characters the board can draw for a role's agent; a role without avatar gets the robot.
AVATARS = ("developer", "planner", "designer", "inspector", "photographer", "doctor", "archivist", "mechanic", "robot")
DIAGNOSTICIAN = {
    "label": "Diagnóstico", "avatar": "doctor", "fresh": True, "match": ["diagnos"], "outcomes": {"fixed", "blocked"},
    "result": "outcome: fixed (the cause is solved in this worktree and the stage can run again) or blocked "
              "(the cause is outside your reach). summary: Spanish Markdown with the cause, the evidence and what "
              "you changed. subject: empty. details: when blocked, in Spanish, what the user has to do.",
}
INTEGRATOR = {
    "label": "Integración", "avatar": "archivist", "fresh": True, "match": ["integra"],
    "outcomes": {"resolved", "blocked"},
    "result": "outcome: resolved (every conflict is resolved and staged) or blocked (both sides change the same "
              "behavior in ways that only the user can choose between). summary: Spanish Markdown with each "
              "conflicted file and how you combined both sides. subject: empty. details: when blocked, in Spanish, "
              "the choice the user has to make.",
}
# The board's own roles, which no manifest may define.
BOARD_ROLES = {"diagnostician": DIAGNOSTICIAN, "integrator": INTEGRATOR}
INTEGRATE_TASK = (
    "Updating this item's branch with the principal branch {base} stopped on a merge conflict, and the merge is in "
    "progress in this worktree. It is the expected result of items running in parallel, not a failure to "
    "investigate. Resolve every conflicted file keeping the intent of both sides: this item's changes and what "
    "reached {base} meanwhile, usually another item closed in parallel. Read only what the conflicts need: the "
    "conflicted hunks and, when they are unclear, the commits of each side that touch those files. Stage each "
    "resolved file with git add; this is the only Git command you may run that changes the repository, and the "
    "board commits the merge. Do not build or run tests: the board revalidates the item afterwards.\n\n"
    "Conflicted files:\n{files}")
DIAGNOSE_TASK = (
    "The board's last stage of this item failed and you investigate and fix it before the board runs the stage "
    "again, with no user watching. Find the root cause from the error, the recent agent steps, the item's documents and the "
    "worktree, and fix it here when it is in the item's code, documents or the worktree's state: leave the worktree "
    "ready for the failed stage to run again, with checked changes and nothing half done. Do not do the stage's work "
    "itself. When the cause is outside this worktree (the executor CLI, its authentication, the network, the "
    "board itself or the main checkout), change nothing and return blocked with what the user has to do.")
DIAGNOSE_CONFLICT = (
    " The error is a conflict updating the item's branch with the principal branch: the board has started that merge again "
    "and left it in progress. Resolve every conflicted file keeping both sides' intent, check the result and stage "
    "the files with git add; this is the only Git command you may run that changes the repository. The board "
    "commits the merge.")

# The board's operator: a chat with an agent of the board's executor that fixes what blocks the board.
BOT_LEVELS = ("read", "board", "full")
BOT_FIELDS = ("reply", "level", "action")
BOT_RULES = (
    "You are the operator of a feature board: a local service that runs agent sessions on the items of a project. "
    "You only help with problems of the board, its projects, its agents and executors, and the machine they run "
    "on: stuck or failed items, state files, worktrees, Git, tools, PATH, Docker, authentication. Turn down "
    "anything else in one short sentence. Reply in Spanish, briefly, in Markdown. Investigate before changing "
    "anything, change only what the problem needs and check that it worked. Do not do an item's stage work "
    "yourself: leave the item ready and retry it through the board.")
BOT_ACCESS = {
    "read": "Your access this turn is read-only: look, but change nothing.",
    "board": "Your access this turn covers the project, its worktrees, its Git data and the board's state, with "
             "commands there and the network; you may not install software, use sudo or change the machine's "
             "configuration (PATH, shell startup files, system settings).",
    "full": "Your access this turn is the whole machine. Say what you changed.",
}
BOT_ESCALATE = (
    "When the fix needs more access than this turn has, do not try it: return level with the access it needs "
    "(board or full) and action with the exact change you would make and why, in Spanish; the user may allow it "
    "for one turn. Otherwise return level and action empty. reply: your answer to the user.")
# Read-only commands for the read level, and machine-wide commands the board level denies to Claude and OpenCode.
READ_COMMANDS = ("ls", "cat", "head", "tail", "grep", "rg", "find", "wc", "stat", "file", "pwd", "which", "type",
                 "env", "printenv", "echo", "uname", "sw_vers", "ps", "lsof", "df", "du", "jq", "git status",
                 "git log", "git diff", "git show", "git branch", "git worktree list", "git rev-parse", "git remote",
                 "docker ps", "docker version", "docker info")
SYSTEM_COMMANDS = ("sudo", "su", "brew", "apt", "apt-get", "dnf", "yum", "pacman", "port", "snap", "softwareupdate",
                   "installer", "launchctl", "systemctl", "chsh", "defaults write", "npm install -g", "npm i -g",
                   "pnpm add -g", "pip install", "pip3 install", "pipx install")


class WorkflowError(Exception):
    pass


class ExecutorError(WorkflowError):
    pass


class Blocked(WorkflowError):
    """A role stopped to ask the user; options are its suggested answers, the recommended one first."""

    def __init__(self, message, options=()):
        super().__init__(message)
        self.options = list(options)


def answer_options(text):
    """Up to four one-line answers from a role's options field, without list markers."""
    lines = (re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip() for line in str(text or "").splitlines())
    return [line[:200] for line in lines if line][:4]


class Conflict(WorkflowError):
    """Updating the item's branch with the principal branch conflicts beyond the item index."""


def require(condition, message):
    if not condition:
        raise WorkflowError(message)


VERDICT = re.compile(r"(?:verdict|veredicto)\s*:\s*(.*)", re.I)
ACCEPT = {"accept", "aceptar", "aceptado", "aceptada"}


def validation_verdicts(text):
    """List (line number, line, verdict) in validation.md, ignoring Markdown emphasis and fenced examples."""
    verdicts, fence = [], None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if marker:
            run = marker[1]
            fence = run if fence is None else (None if run[0] == fence[0] and len(run) >= len(fence) else fence)
            continue
        item = None if fence else re.fullmatch(r"\s*[-*+]\s+(.*)", line)
        match = item and VERDICT.fullmatch(re.sub(r"[*_`]", "", item[1]).strip())
        if match:
            word = re.match(r"[^\W\d_]*", match[1].strip().casefold())[0]
            verdicts.append((number, line.strip(), "accept" if word in ACCEPT else word or match[1].strip()))
    return verdicts


def require_accept(text):
    expected = "«- Verdict: accept»"
    verdicts = validation_verdicts(text)
    require(verdicts, f"validation.md no tiene la línea del veredicto. Esperada: {expected}")
    require(len(verdicts) == 1, f"validation.md tiene {len(verdicts)} veredictos (líneas "
            f"{', '.join(str(number) for number, _, _ in verdicts)}); debe haber uno solo: {expected}")
    number, line, verdict = verdicts[0]
    require(verdict == "accept", f"validation.md, línea {number}: «{line}»; se esperaba {expected}")


def command(*args, cwd, stdin=None, timeout=120, env=None):
    result = subprocess.run(
        args, cwd=cwd, input=stdin, capture_output=True, encoding="utf-8",
        errors="replace", timeout=timeout, creationflags=BACKGROUND_FLAGS, env=env,
    )
    require(result.returncode == 0, f"{args[0]} {args[1]}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.rstrip("\r\n")


def merge_index(base, local, incoming, key="id"):
    maps = [{entry[key]: entry for entry in version} for version in (base, local, incoming)]
    merged = []
    for ident in dict.fromkeys(ident for version in maps for ident in version):
        ancestor, ours, theirs = (version.get(ident) for version in maps)
        require(ours == ancestor or theirs == ancestor or ours == theirs,
                f"Concurrent changes to index entry {ident}")
        entry = theirs if ours == ancestor else ours
        if entry is not None:
            merged.append(entry)
    return merged


def string_fields(result, fields):
    """Turn every field of a result into the string the board expects, in place.

    Despite the schema and the prompt, some models return a field as a list or null: a list of strings becomes
    one item per line, any other list or object its JSON text, and null or a missing optional field empty."""
    if not isinstance(result, dict):
        return result
    for field in fields:
        value = result.get(field)
        if value is None and (field in result or field in OPTIONAL_FIELDS):
            result[field] = ""
        elif isinstance(value, list) and all(isinstance(item, str) for item in value):
            result[field] = "\n".join(value)
        elif isinstance(value, (list, dict)):
            result[field] = json.dumps(value, ensure_ascii=False)
    return result


def parse_result(text, fields=RESULT_FIELDS):
    decoder = json.JSONDecoder()
    for start in reversed([index for index, char in enumerate(text) if char == "{"]):
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and set(fields) - OPTIONAL_FIELDS <= value.keys():
            return value
    raise WorkflowError("Executor did not return a result object")


# How often the board relists the ways to try an item's app, and how long it waits for one to answer at its URL.
TRY_REFRESH = 15
TRY_WAIT = 180
# Executor processes by the thread that runs them, so the board can stop them when it closes.
PROCESSES = {}
# When each executor stream that is running now started, by its log, so a card can count the running session's time.
LIVE = {}
GROUP = ({"creationflags": BACKGROUND_FLAGS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
         else {"start_new_session": True})


def kill_tree(process):
    """Stop an executor and everything it started (OpenCode also stops its subagents)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True,
                       creationflags=BACKGROUND_FLAGS)
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def stream(args, cwd, timeout, log, stdin=None, env=None, recover=None):
    """Run an executor and stream its output into log so the board can follow the agent live."""
    log.parent.mkdir(parents=True, exist_ok=True)
    start = len(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else 0
    # Some executors (OpenCode) take their directory from PWD, which Popen's cwd leaves pointing at the board.
    env = {**(env if env is not None else os.environ), "PWD": str(Path(cwd).resolve())}
    started = time.time()
    timed_out = False
    answer_at = None
    with log.open("a", encoding="utf-8") as output, tempfile.TemporaryFile("w+", encoding="utf-8") as errors:
        try:
            process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                       stdout=output, stderr=errors, encoding="utf-8", errors="replace", env=env, **GROUP)
        except OSError as error:
            raise ExecutorError(f"No se pudo iniciar {args[0]}: {error}") from error
        PROCESSES[threading.get_ident()] = process
        LIVE[str(log)] = started
        try:
            if recover is None:
                process.communicate(stdin, timeout=timeout)
            else:
                deadline = time.monotonic() + timeout
                while True:
                    try:
                        process.communicate(stdin, timeout=max(0, min(1, deadline - time.monotonic())))
                        break
                    except subprocess.TimeoutExpired:
                        stdin = None
                        if answer_at is None and recover():
                            answer_at = time.time()
                            deadline = min(deadline, time.monotonic() + 10)
                        if time.monotonic() >= deadline:
                            raise
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(process)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        finally:
            PROCESSES.pop(threading.get_ident(), None)
            LIVE.pop(str(log), None)
        errors.seek(0)
        error = errors.read().strip()[-2000:]
    events = log.read_text(encoding="utf-8", errors="replace")[start:]
    recovered = timed_out and recover is not None and recover()
    parsed = list(json_lines(events))
    usage = [event["usage"] for event in parsed
             if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict)]
    record_metric(log, started=started, answer_at=answer_at, process_exited=time.time(),
                  exit=process.returncode, timed_out=timed_out,
                  recovered=recovered, usage=usage, tokens=stream_tokens(parsed),
                  session=next((event.get("thread_id") for event in parsed if event.get("type") == "thread.started"), None),
                  tools=sum(event.get("type") == "item.completed" and
                            event.get("item", {}).get("type") in {"command_execution", "mcp_tool_call", "web_search"}
                            for event in parsed))
    if timed_out and not recovered:
        raise ExecutorError(f"{args[0]}: la etapa superó {timeout} s sin un resultado válido")
    require(recovered or process.returncode == 0,
            f"{args[0]} {args[1]}: {error or stream_error(parsed) or f'terminó con el código {process.returncode}'}")
    return events


def stream_tokens(events):
    """The tokens a session spent, from its event stream: input (cached included), cached and output.

    Codex reports each turn with its input already counting the cached part; Claude reports the whole run, and
    OpenCode each step, with the cache apart."""
    total = {"input": 0, "cached": 0, "output": 0}
    for event in events:
        usage, cached = None, 0
        if event.get("type") == "turn.completed" and isinstance(event.get("usage"), dict):
            usage = event["usage"]
            total["input"] += usage.get("input_tokens") or 0
            cached = usage.get("cached_input_tokens") or 0
        elif event.get("type") == "result" and isinstance(event.get("usage"), dict):
            usage = event["usage"]
            cached = (usage.get("cache_read_input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0)
            total["input"] += (usage.get("input_tokens") or 0) + cached
        elif event.get("type") == "step_finish" and isinstance((event.get("part") or {}).get("tokens"), dict):
            usage = event["part"]["tokens"]
            cache = usage.get("cache") if isinstance(usage.get("cache"), dict) else {}
            cached = (cache.get("read") or 0) + (cache.get("write") or 0)
            total["input"] += (usage.get("input") or 0) + cached
            total["output"] += usage.get("reasoning") or 0
        if usage is not None:
            total["cached"] += cached
            total["output"] += usage.get("output_tokens") or usage.get("output") or 0
    return total


def stream_error(events):
    """The reason an executor gives in its event stream when it fails without writing to stderr."""
    for event in reversed(events):
        kind = event.get("type")
        if kind == "result" and event.get("is_error") and isinstance(event.get("result"), str) and event["result"].strip():
            return event["result"].strip()
        problem = event.get("error") if kind in {"error", "turn.failed", "session.error"} else None
        if kind == "error" and isinstance(event.get("message"), str) and event["message"].strip():
            return event["message"].strip()
        if isinstance(problem, dict):
            problem = problem.get("message") or (problem.get("data") or {}).get("message") or problem.get("name")
        if isinstance(problem, str) and problem.strip():
            return problem.strip()
    return ""


def record_metric(log, **record):
    try:
        with log.with_suffix(".metrics.jsonl").open("a", encoding="utf-8") as metrics:
            metrics.write(json.dumps(record) + "\n")
    except OSError as error:
        print(f"No se pudo guardar la métrica de {log.name}: {error}", file=sys.stderr, flush=True)


def json_lines(text):
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            yield value


def rollout_limits(path):
    """The last quota a Codex session rollout recorded, as (timestamp, windows), or None."""
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - 512 * 1024))
        lines = handle.read().decode("utf-8", errors="replace").splitlines()
    for line in reversed(lines):
        if '"rate_limits"' not in line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        limits = (event.get("payload") or {}).get("rate_limits") if isinstance(event, dict) else None
        windows = [{"name": QUOTA_WINDOWS.get(window.get("window_minutes"), f'{window.get("window_minutes")} min'),
                    "percent": float(window["used_percent"]), "resets": window.get("resets_at")}
                   for window in (limits or {}).values()
                   if isinstance(window, dict) and isinstance(window.get("used_percent"), (int, float))]
        if windows:
            return str(event.get("timestamp", "")), windows
    return None


def codex_limits(home, now=None):
    """The account's latest quota from Codex's session rollouts of today and yesterday, whichever session wrote it."""
    now = now or time.time()
    sessions = Path(home) / "sessions"
    days = {time.strftime("%Y/%m/%d", time.localtime(now - offset)) for offset in (0, 86400)}
    files = []
    for day in days:
        for path in (sessions / day).glob("rollout-*.jsonl"):
            try:
                files.append((path.stat().st_mtime, path))
            except OSError:
                pass
    readings = [reading for _, path in sorted(files, reverse=True)[:5] for reading in [rollout_limits(path)] if reading]
    return max(readings, key=lambda reading: reading[0])[1] if readings else None


def claude_limits(text, threshold):
    """The quota in the last rate_limit_event of a Claude stream. Its utilization is optional, so a warning counts as
    the threshold and a rejection as exhausted; resetsAt may come in seconds or milliseconds."""
    events = [event for event in json_lines(text)
              if event.get("type") == "rate_limit_event" and isinstance(event.get("rate_limit_info"), dict)]
    if not events:
        return None
    info = events[-1]["rate_limit_info"]
    percent = info.get("utilization")
    if isinstance(percent, (int, float)):
        percent = percent * 100 if percent <= 1 else percent
    else:
        percent = {"allowed_warning": threshold, "rejected": 100}.get(info.get("status"))
    resets = info.get("resetsAt")
    if isinstance(resets, (int, float)) and resets > 1e11:
        resets /= 1000
    return [{"name": CLAUDE_WINDOWS.get(info.get("rateLimitType"), "límite"), "percent": percent,
             "resets": resets if isinstance(resets, (int, float)) else None}]


def codex_environment():
    if os.name != "nt":
        return None
    env = os.environ.copy()
    # Start the standalone sandbox instead of requesting the Desktop package identity.
    env.pop("CODEX_WINDOWS_REGISTERED_CORE", None)
    env["PATH"] = os.pathsep.join(
        directory for directory in env.get("PATH", "").split(os.pathsep)
        if not re.search(r"[\\/]OpenAI\.CodexPrimaryRuntime\.[^\\/]+[\\/]dependencies[\\/]native[\\/]powershell[\\/]*$",
                         directory.strip('"'), re.IGNORECASE)
    )
    return env


def role_environment(env=None):
    env = dict(os.environ if env is None else env)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return env


GUARD = Path(__file__).resolve().with_name("read_guard.py")
OPENCODE_GUARD = Path(__file__).resolve().parents[1] / "assets/opencode-guard"
GUARDED_TOOLS = {"claude": "Read|Bash", "codex": "^(Bash|shell|exec_command|view_image)$"}


def guard_environment(env, guard, log):
    """The environment of a session whose reads the guard checks (see read_guard.py), or env unchanged."""
    if not guard or not (guard.get("max_lines") or guard.get("deny_read")):
        return env
    env = dict(os.environ if env is None else env)
    env["FEATURE_BOARD_GUARD"] = json.dumps({**guard, "state": str(Path(log).parent / "guard"),
                                             "log": str(Path(log).with_suffix(".guard.jsonl"))})
    env["FEATURE_BOARD_GUARD_COMMAND"] = json.dumps([sys.executable, str(GUARD)])
    return env


def guard_hook(executor):
    """The PreToolUse hook that runs the read guard, in the executor's settings shape."""
    command = f'"{sys.executable}" "{GUARD}"'
    return {"matcher": GUARDED_TOOLS[executor], "hooks": [{"type": "command", "command": command, "timeout": 30}]}


def edit_rule(folder):
    """Claude Code permission rule matching every file under an absolute folder."""
    posix = Path(folder).as_posix()
    if re.match(r"^[A-Za-z]:", posix):
        posix = f"/{posix[0].lower()}{posix[2:]}"
    return f"Edit(/{posix.rstrip('/')}/**)"


def opencode_environment(protect, deny_read=(), guarded=False):
    """Deny the main checkout to OpenCode, where it counts as an external directory of the worktree session, and
    the files a role must not read (deny_read: patterns such as `*.png`)."""
    if not protect and not deny_read and not guarded:
        return None
    env = os.environ.copy()
    try:
        config = json.loads(env.get("OPENCODE_CONFIG_CONTENT") or "{}")
    except ValueError:
        config = {}
    if not isinstance(config, dict):
        config = {}
    permission = config.get("permission")
    permission = permission if isinstance(permission, dict) else {"*": permission} if permission else {}
    if protect:
        external = permission.get("external_directory")
        external = external if isinstance(external, dict) else {"*": external} if external else {}
        external[os.path.join(str(Path(protect).resolve()), "*")] = "deny"
        permission = {**permission, "external_directory": external}
    if deny_read:
        read = permission.get("read")
        # The last matching rule wins, so the denials go after any broader rule.
        read = read if isinstance(read, dict) else {"*": read or "allow"}
        permission = {**permission, "read": {**read, **{pattern: "deny" for pattern in deny_read}}}
    config["permission"] = permission
    if guarded:
        # The plugin runs the read guard before every tool; OpenCode loads a configured local plugin from a folder.
        plugins = config.get("plugins") if isinstance(config.get("plugins"), list) else []
        config["plugins"] = [*plugins, str(OPENCODE_GUARD)]
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
    return env


def bot_access(executor, level, dirs):
    """The executor arguments and environment of an operator turn at an access level: (args, env).

    Codex enforces the levels with its sandbox; Claude and OpenCode with permission rules, which bound the
    operator's tools but not what a permitted shell command can reach."""
    dirs = [str(Path(folder).resolve()) for folder in dirs]
    if executor == "codex":
        mode = {"read": "read-only", "board": "workspace-write", "full": "danger-full-access"}[level]
        extra = (["-c", f"sandbox_workspace_write.writable_roots={json.dumps(dirs)}",
                  "-c", "sandbox_workspace_write.network_access=true"] if level == "board" else [])
        return ["-c", f'sandbox_mode="{mode}"', *extra], None
    if executor == "claude":
        if level == "full":
            return ["--permission-mode", "bypassPermissions"], None
        if level == "read":
            tools = ["Read", "Grep", "Glob", "WebFetch", "WebSearch", *(f"Bash({name}:*)" for name in READ_COMMANDS)]
            return ["--permission-mode", "dontAsk", "--allowedTools", *tools], None
        return ["--permission-mode", "acceptEdits", "--add-dir", *dirs, "--allowedTools", "Bash", "WebFetch",
                "WebSearch", "--disallowedTools", *(f"Bash({name}:*)" for name in SYSTEM_COMMANDS)], None
    env = os.environ.copy()
    if level == "read":
        bash = {"*": "deny", **{f"{name}*": "allow" for name in READ_COMMANDS}}
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {"edit": "deny", "bash": bash}})
    elif level == "board":
        bash = {"*": "allow", **{f"{name}*": "deny" for name in SYSTEM_COMMANDS}}
        external = {"*": "deny", **{os.path.join(folder, "*"): "allow" for folder in dirs}}
        env["OPENCODE_CONFIG_CONTENT"] = json.dumps(
            {"permission": {"edit": "allow", "bash": bash, "external_directory": external}})
    return [], env


def execute(executor, prompt, schema, path, timeout, log, title="Feature board", resume=None, fields=RESULT_FIELDS,
            protect=None, model=None, access=None, deny_read=(), max_read_lines=0):
    """Run one agent session, new or resumed, and return its result object and session ID.

    Sessions get the same access as the board's own process: no sandbox and no approval prompts, so they can run
    Docker, reach the network and install tools such as browsers. protect: the main checkout; Claude and OpenCode get
    permission rules that deny it, and every role is told to work only in its worktree. access: the operator's
    {"level", "dirs"}, which replaces that full access with the level's (see bot_access). deny_read: file patterns
    the role may not read (`*.png`), enforced by Claude's and OpenCode's permission rules and by the read guard.
    max_read_lines: the most lines of a file the role reads at once. Either one turns on the read guard
    (read_guard.py), which each executor runs before its tools: a PreToolUse hook in Claude and Codex, a plugin in
    OpenCode."""
    limits, limited_env = bot_access(executor, access["level"], access["dirs"]) if access else (None, None)
    guard = {"max_lines": max_read_lines, "deny_read": list(deny_read)} if (max_read_lines or deny_read) else None
    if executor == "codex":
        with tempfile.TemporaryDirectory() as temporary:
            schema_file = Path(temporary) / "schema.json"
            answer = Path(temporary) / "answer.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            output_args = ["--json", "--output-schema", str(schema_file), "--output-last-message", str(answer)]
            # The step's model profile: a model and a reasoning effort, as config overrides valid when resuming too.
            if model:
                output_args += ["-c", f'model="{model["model"]}"']
                output_args += ["-c", f'model_reasoning_effort="{model["effort"]}"'] if model.get("effort") else []
            if guard:
                hook = guard_hook("codex")
                handler = hook["hooks"][0]
                output_args += ["--dangerously-bypass-hook-trust", "-c",
                                f"hooks.PreToolUse=[{{matcher={json.dumps(hook['matcher'])}, hooks=[{{type=\"command\", "
                                f"command={json.dumps(handler['command'])}, timeout={handler['timeout']}}}]}}]"]
                output_args += ["-c", "tools.view_image=false"] if deny_read else []
            sandbox = limits or ["-c", 'sandbox_mode="danger-full-access"']
            args = ["resume", *output_args, *sandbox, resume, "-"] if resume else [*output_args, *sandbox, "-"]
            def recover():
                try:
                    result = json.loads(answer.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    return False
                return (isinstance(result, dict) and result.keys() == set(fields)
                        and all(isinstance(value, str) for value in result.values()))

            output = stream(["codex", "--ask-for-approval", "never", "exec", *args],
                            path, timeout, log, stdin=prompt,
                            env=role_environment(guard_environment(limited_env or codex_environment(), guard, log)),
                            recover=recover)
            if answer.is_file():
                record_metric(log, answer_written_at=answer.stat().st_mtime)
            session = next((event["thread_id"] for event in json_lines(output)
                            if event.get("type") == "thread.started" and event.get("thread_id")), resume)
            return json.loads(answer.read_text(encoding="utf-8")), session
    prompt += "\nEnd your reply with only the result as a JSON object with the string fields " \
              + ", ".join(fields) + ". " + STRING_RULE
    if executor == "claude":
        session = resume or str(uuid.uuid4())
        # A deny rule on the main checkout would also block a worktree nested inside it.
        nested = protect and Path(path).resolve().is_relative_to(Path(protect).resolve())
        denied = ([edit_rule(protect)] if protect and not nested else []) + [f"Read(**/{pattern})" for pattern in deny_read]
        claude_settings = {**({"permissions": {"deny": denied}} if denied else {}),
                           **({"hooks": {"PreToolUse": [guard_hook("claude")]}} if guard else {})}
        settings = ["--settings", json.dumps(claude_settings)] if claude_settings else []
        chosen = (["--model", model["model"]] + (["--effort", model["effort"]] if model.get("effort") else [])
                  if model else [])
        output = stream(["claude", "-p", *(limits or ["--permission-mode", "bypassPermissions"]), *settings, *chosen,
                         "--output-format", "stream-json", "--verbose",
                         "--json-schema", json.dumps(schema), "--resume" if resume else "--session-id", session],
                        path, timeout, log, stdin=prompt, env=role_environment(guard_environment(None, guard, log)))
        result = [event for event in json_lines(output) if event.get("type") == "result"]
        require(result, "claude -p: no result")
        require(not result[-1].get("is_error"), f'claude -p: {result[-1].get("result", "")}')
        structured = result[-1].get("structured_output")
        value = structured if isinstance(structured, dict) else parse_result(result[-1].get("result", ""), fields)
        return value, result[-1].get("session_id") or session
    # A standalone server, because the shared background service ignores this process's configuration.
    output = stream(["opencode", "run", "--standalone", "--auto", "--format", "json", "--title", title,
                     *(["--session", resume] if resume else []), prompt], path, timeout, log,
                    env=role_environment(guard_environment(
                        limited_env if access else opencode_environment(protect, deny_read, bool(guard)), guard, log)))
    events = list(json_lines(output))
    texts = [event["part"].get("text", "") for event in events
             if event.get("type") == "text" and isinstance(event.get("part"), dict)]
    session = next((event["sessionID"] for event in events if event.get("sessionID")), resume)
    return parse_result("\n".join(texts) or output, fields), session


def review_summary(sections, *parts):
    """Join role summaries into one review: known sections in the given order, the rest after them."""
    found, extra = {}, []
    for part in parts:
        pieces = re.split(r"(?m)^#{2,3}[ \t]+", (part or "").strip())
        if pieces[0].strip():
            extra.append(pieces[0].strip())
        for piece in pieces[1:]:
            title, _, body = piece.partition("\n")
            title, body = title.strip(), body.strip()
            key = next((name for name in sections if name.casefold() == title.casefold()), None)
            if key:
                found.setdefault(key, []).append(body)
            elif body:
                extra.append(f"### {title}\n\n{body}")
    known = [f"### {name}\n\n" + "\n\n".join(found[name]) for name in sections if name in found]
    return "\n\n".join(known + extra)


def clean_subject(value, pattern=None):
    """The subject without surrounding quotes or backticks, or empty when it is not a valid one."""
    value = (value or "").strip().strip("`'\"").strip()
    valid = re.fullmatch(pattern, value) if pattern else value and "\n" not in value
    return value if valid else ""


def fill(template, **values):
    """Replace {name} placeholders with the given values and leave any other text as it is."""
    return re.sub(r"\{(\w+)\}", lambda match: str(values[match[1]]) if match[1] in values else match[0], template)


class Flow:
    """The workflow the board runs, read from the manifest that its workflow skill publishes.

    The manifest declares the nodes the page draws, the roles and their skills, the steps each action runs with
    the transition for every outcome, the checks of each review stage and the order of the final review. The board
    owns Git, worktrees, closing, integration, executors and diagnosis."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        path = self.folder / MANIFEST
        require(path.is_file(), f"{self.folder} publishes no board manifest: missing {MANIFEST}")
        data = json.loads(path.read_text(encoding="utf-8"))
        require(data.get("contract") == CONTRACT,
                f'{path} uses contract {data.get("contract")} and this board supports {CONTRACT}: update both plugins')
        self.nodes, self.roles, self.steps = data.get("nodes"), data.get("roles"), data.get("steps")
        self.actions, self.checks = data.get("actions"), data.get("checks", {})
        self.review, self.repair, self.artifacts = data.get("review", []), data.get("repair"), data.get("artifacts", [])
        # How the user tries the app by hand at a gate: the stages it shows in and the cli command that lists the ways.
        self.trial = data.get("try")
        self.ui, self.items, self.cli, self.git = data.get("ui", {}), data.get("items"), data.get("cli"), data.get("git")
        self.close, self.rules = data.get("close"), data.get("rules", "")
        self.protected, self.edits = data.get("protected", []), data.get("edits", {})
        self.parallels = data.get("parallel", {})
        # Model profiles: a model and an effort per executor, chosen by each role or step.
        self.models = data.get("models") or {}
        self.profiles = self.models.get("profiles", {})
        self.link_blocks(path)
        source = (self.repair or {}).get("from")
        # The nodes a repair can start from: one, or several when more than one validator can ask for changes.
        self.repair_from = set(source) if isinstance(source, list) else {source} if source else set()
        self.check_manifest(path)
        self.order = tuple(node["id"] for node in self.nodes)
        # Nodes stacked in one lane run side by side: they share the position of the lane's first node.
        self.rank = {}
        for index, node in enumerate(self.nodes):
            previous = self.nodes[index - 1] if index else {}
            same = node.get("lane") and previous.get("lane") == node.get("lane")
            self.rank[node["id"]] = self.rank[previous["id"]] if same else index
        self.work = tuple(node["id"] for node in self.nodes if node["kind"] == "work")
        self.gates = {stage: node for node in self.nodes if node["kind"] == "gate" for stage in node["stages"]}
        self.rest = {stage: node["id"] for node in self.nodes for stage in node.get("stages", [])}
        self.status_node = {status: node["id"] for node in self.nodes for status in node.get("statuses", [])}
        self.edits_node = self.edits.get("node")
        self.fields = self.items["fields"]
        self.subject = self.git.get("subject") or {}
        self.reportable = self.work + ((self.repair["node"],) if self.repair and self.repair["node"] not in self.work else ())
        # Where an item shows while it is repaired: the repair's own node when the manifest draws it, else its target.
        self.repair_shown = (self.repair["node"] if self.repair["node"] in self.order else self.repair["to"]) if self.repair else None
        for role in self.roles.values():
            role["outcomes"] = set()
        for step in self.steps.values():
            self.roles[step["role"]]["outcomes"] |= set(step["on"])
        self.matchers = [(key, spec["label"], None) for spec in BOARD_ROLES.values() for key in spec["match"]] + [
            (key, role["label"], role.get("node")) for role in self.roles.values() for key in role.get("match", [])]
        # Findings a transition keeps for later tasks; they read "none" until a role returns some.
        self.kept = {move["keep"] for step in self.steps.values() for move in self.moves(step) if "keep" in move}
        # Worktree snapshots a transition takes; {changed_<name>} lists the files changed since the last one.
        self.marks = {name for step in self.steps.values() for move in self.moves(step)
                      for name in self.names(move.get("mark"))}
        # Files the board itself writes from results; they are not part of what a repair changed.
        self.writes = {move["write"] for step in self.steps.values() for move in self.moves(step) if "write" in move}
        self.extra_fields = {name: [move["parallel"]["each"]["from"] for move in self.moves(step)
                                    if "each" in move.get("parallel", {})] for name, step in self.steps.items()}
        self.repair_actions = {action for action in self.actions
                               if self.repair and any(self.steps[step]["node"] == self.repair["node"]
                                                      for step in self.reachable(action))}

    def check_manifest(self, path):
        def need(condition, message):
            require(condition, f"{path}: {message}")
        need(isinstance(self.nodes, list) and self.nodes, "nodes must be a non-empty list")
        for node in self.nodes:
            need(isinstance(node, dict) and all(isinstance(node.get(key), str) for key in ("id", "label", "icon"))
                 and node.get("kind") in NODE_KINDS, f"each node needs id, label, icon and a kind in {sorted(NODE_KINDS)}")
            need(node["kind"] != "gate" or (node.get("stages") and isinstance(node.get("approve"), str)),
                 f'gate {node["id"]} needs its stages and the approve button label')
        ids = [node["id"] for node in self.nodes]
        need(len(set(ids)) == len(ids), "node ids must be unique")
        kinds = {node["id"]: node["kind"] for node in self.nodes}
        main = [node["id"] for node in self.nodes if "branch" not in node]
        for node in self.nodes:
            branch = node.get("branch")
            need(branch is None or (isinstance(branch, dict) and branch.get("after") in main and all(
                isinstance(branch.get(key), list) and branch[key] and set(branch[key]) <= set(ids) for key in ("from", "to"))),
                 f'branch {node["id"]} needs after, a node of the main lane, and the from and to nodes it joins')
        stages = [stage for node in self.nodes for stage in node.get("stages", [])]
        gates = [stage for node in self.nodes if node["kind"] == "gate" for stage in node["stages"]]
        need(len(set(stages)) == len(stages) and set(stages) == set(BOARD_STAGES) | set(gates),
             f"every stage ({', '.join(BOARD_STAGES)} and each gate's) must rest on exactly one node")
        need(not self.repair or (self.repair_from and self.repair_from <= set(ids) and self.repair.get("to") in ids
                                 and isinstance(self.repair.get("node"), str)
                                 and (self.repair["node"] not in ids or kinds[self.repair["node"]] == "work")),
             "repair needs a node of its own, a pseudo-node or a work node, and the from and to nodes")
        need(isinstance(self.roles, dict) and self.roles and all(
            isinstance(role, dict) and isinstance(role.get("skill"), str) and isinstance(role.get("label"), str)
            and isinstance(role.get("result"), str) for role in self.roles.values()),
             "each role needs skill, label and result")
        for name in BOARD_ROLES:
            need(name not in self.roles, f"{name} is the board's own role")
        need(isinstance(self.profiles, dict) and all(
            isinstance(profile, dict) and all(
                isinstance(choice, dict) and isinstance(choice.get("model"), str) and choice["model"]
                and choice.get("effort", "medium") in EFFORTS for choice in profile.values())
            for profile in self.profiles.values()), f"model profiles need a model and an effort in {', '.join(EFFORTS)} per executor")
        need(self.models.get("default") in (None, *self.profiles), "models.default must name a profile")
        for name, role in self.roles.items():
            need(role.get("profile") in (None, *self.profiles), f"role {name} names an unknown model profile")
        for name, role in self.roles.items():
            need(isinstance(role.get("max_read_lines", 0), int) and role.get("max_read_lines", 0) >= 0,
                 f"role {name}: max_read_lines must be a whole number of lines")
            need(isinstance(role.get("deny_read", []), list) and all(isinstance(item, str) and item
                                                                     for item in role.get("deny_read", [])),
                 f"role {name}: deny_read must be a list of file patterns")
            need(role.get("avatar", "robot") in AVATARS, f"role {name} has an unknown avatar; use one of {', '.join(AVATARS)}")
        reportable = {node["id"] for node in self.nodes if node["kind"] == "work"} | (
            {self.repair["node"]} if self.repair else set())
        need(isinstance(self.steps, dict) and self.steps, "steps must be a non-empty object")
        checked = set()
        for name, step in self.steps.items():
            need(step.get("role") in self.roles, f"step {name} names an unknown role")
            need(step.get("avatar", "robot") in AVATARS, f"step {name} has an unknown avatar; use one of {', '.join(AVATARS)}")
            need(step.get("profile") in (None, *self.profiles), f"step {name} names an unknown model profile")
            need(step.get("node") in reportable, f"step {name} must run on a work node")
            need(all(isinstance(step.get(key), str) for key in ("task", "text")), f"step {name} needs task and text")
            need(isinstance(step.get("on"), dict) and step["on"], f"step {name} needs its outcomes in on")
            for outcome, move in step["on"].items():
                self.check_move(move, f"step {name}, outcome {outcome}", gates, need, checked)
        need(isinstance(self.actions, dict) and "plan" in self.actions, "actions must include plan, the start")
        for stage in gates:
            need({f"{stage}:approve", f"{stage}:revise"} <= set(self.actions), f"gate {stage} needs approve and revise actions")
        for name, action in self.actions.items():
            if not action.get("close"):
                need(action.get("start") and all(item.get("step") in self.steps or isinstance(item.get("parallel"), dict)
                                                 for item in action["start"]),
                     f"action {name} needs start steps or parallel blocks")
                for item in action["start"]:
                    if "parallel" in item:
                        self.check_block(item["parallel"], f"action {name}", gates, need, checked)
            need("revalidate" not in action or action["revalidate"] in self.actions, f"action {name}: unknown revalidate")
            need("mark" not in action or set(self.names(action["mark"])) <= {
                mark for step in self.steps.values() for move in self.moves(step) for mark in self.names(move.get("mark"))},
                 f"action {name}: mark names a snapshot no transition takes")
        main, blocks = set(), []
        for action in self.actions:
            steps, found = self.reach(self.actions[action].get("start", []))
            main |= set(steps)
            blocks += found
        branch = {step for block in blocks for step in self.follow(self.branch_starts(block))}
        need(not main & branch, f"steps cannot run both in and out of a parallel branch: {', '.join(sorted(main & branch))}")
        for name in main:
            need(not any("join" in move for move in self.moves(self.steps[name])),
                 f"step {name}: join only ends a parallel branch")
        for name in branch:
            need(all(set(move) & {"next", "join", "block"} for move in self.moves(self.steps[name])),
                 f"step {name}: a parallel branch only uses next, join or block")
        for block in blocks:
            verdicts = {self.verdict(move) for step in self.follow(self.branch_starts(block))
                        for move in self.moves(self.steps[step]) if "join" in move}
            need("on" not in block or verdicts <= set(block["on"]),
                 f'parallel {block["_name"]}: on has no transition for {", ".join(sorted(verdicts - set(block.get("on", {}))))}')
        need(isinstance(self.items, dict) and isinstance(self.items.get("index"), str)
             and isinstance(self.items.get("folder"), str) and self.items.get("ready") and self.items.get("done")
             and {"id", "title", "status", "depends_on"} <= set(self.items.get("fields", {})),
             "items needs index, folder, ready and done statuses and the id, title, status and depends_on fields")
        need(isinstance(self.cli, dict) and isinstance(self.cli.get("script"), str)
             and (self.folder / self.cli["script"]).is_file() and isinstance(self.cli.get("commands"), dict),
             "cli needs an existing script and its commands")
        commands = set(self.cli["commands"])
        for name, role in self.roles.items():
            need(role.get("preflight") in (None, *commands), f"role {name}: unknown preflight command")
            need("resume_evidence" not in role or isinstance(role["resume_evidence"], str),
                 f"role {name}: resume_evidence must be the path excluded from its worktree fingerprint")
        for name, action in self.actions.items():
            for item in action.get("start", []):
                need(item.get("check") in (None, *commands), f"action {name}: unknown start check")
        need(isinstance(self.git, dict) and isinstance(self.git.get("branch"), str) and "{id}" in self.git["branch"],
             "git needs a branch pattern with {id}")
        need(isinstance(self.close, dict) and isinstance(self.close.get("record"), dict)
             and isinstance(self.close["record"].get("file"), str)
             and isinstance(self.close["record"].get("line"), str) and isinstance(self.close.get("status"), str),
             "close needs the record file and line and the final status")
        need(not self.edits or self.edits.get("node") in reportable, "edits.node must be a work node")
        need(isinstance(self.checks, dict) and set(self.checks) <= set(gates)
             and all(item.get("type") in CHECKS for items in self.checks.values() for item in items),
             f"checks are per gate stage and of type {sorted(CHECKS)}")
        runs = [item["run"] for items in self.checks.values() for item in items if item.get("type") == "command"]
        runs += [item["run"] for action in self.actions.values() for item in action.get("before", [])]
        runs += [move["require"]["run"] for step in self.steps.values() for move in self.moves(step)
                 if move.get("require", {}).get("type") == "command"]
        runs += [move["verify"]["run"] for step in self.steps.values() for move in self.moves(step) if "verify" in move]
        runs += self.close.get("run", []) + self.close.get("finish", [])
        runs += [self.close["verify"]["run"]] if "verify" in self.close else []
        need(set(runs) <= commands, f"unknown cli commands: {', '.join(sorted(set(runs) - commands))}")
        need(isinstance(self.artifacts, list) and all(
            isinstance(item, dict) and ID.fullmatch(str(item.get("id", ""))) and isinstance(item.get("label"), str)
            and isinstance(item.get("stages"), list) and ("files" in item or "folder" in item) for item in self.artifacts),
             "artifacts is a list of id, label, stages and files or a folder")
        need(self.trial is None or (isinstance(self.trial, dict) and isinstance(self.trial.get("stages"), list)
                                    and self.trial.get("run") in commands),
             "try needs its stages and the cli command that lists the ways to try the app")
        require_spec = self.items.get("require", {})
        need(isinstance(require_spec, dict) and all(isinstance(field, str) for field in require_spec.get("fields", []))
             and ("fields" not in require_spec or isinstance(require_spec.get("message"), str)),
             "items.require needs the fields an item must have and the message shown when they are missing")

    def link_blocks(self, path):
        """Resolve the parallel blocks that transitions and action starts name, and give fixed branches their object form."""
        def need(condition, message):
            require(condition, f"{path}: {message}")
        need(isinstance(self.parallels, dict) and all(isinstance(block, dict) for block in self.parallels.values()),
             "parallel must map names to blocks")
        need(isinstance(self.steps, dict) and isinstance(self.actions, dict), "steps and actions must be objects")
        seen = set()

        def link(move, where):
            if not isinstance(move, dict):
                return
            if "parallel" in move:
                block = move["parallel"]
                if isinstance(block, str):
                    need(block in self.parallels, f"{where}: unknown parallel block {block}")
                    block = move["parallel"] = self.parallels[block]
                need(isinstance(block, dict), f"{where}: parallel must be a block or its name")
                block.setdefault("_name", where)
                if id(block) not in seen:
                    seen.add(id(block))
                    branches = block.get("branches", {})
                    need(isinstance(branches, dict), f"{where}: branches must be an object")
                    for key, value in branches.items():
                        branches[key] = {"step": value} if isinstance(value, str) else value
                    for verdict, inner in (block.get("on") if isinstance(block.get("on"), dict) else {}).items():
                        link(inner, f'{block["_name"]}, {verdict}')
            link(move.get("over"), f"{where}, over")
            link(move.get("else"), f"{where}, else")
            link((move.get("verify") or {}).get("else"), f"{where}, verify else")

        for name, block in self.parallels.items():
            block["_name"] = name
        for name, step in self.steps.items():
            for outcome, move in (step.get("on") if isinstance(step, dict) and isinstance(step.get("on"), dict) else {}).items():
                link(move, f"step {name}, outcome {outcome}")
        for name, action in self.actions.items():
            for item in action.get("start", []) if isinstance(action, dict) else []:
                link(item, f"action {name}")
        for name, block in self.parallels.items():
            link({"parallel": block}, name)

    def check_move(self, move, where, gates, need, checked):
        need(isinstance(move, dict) and sum(key in move for key in MOVES) == 1,
             f"{where}: use one of next, end, block, parallel or join")
        if "parallel" in move:
            self.check_block(move["parallel"], where, gates, need, checked)
        need("next" not in move or move["next"] in self.steps, f"{where}: unknown next step")
        need("end" not in move or move["end"] in gates, f"{where}: end must be a gate stage")
        need("join" not in move or move["join"] is True or (isinstance(move["join"], str) and ID.fullmatch(move["join"])),
             f"{where}: join is true or a verdict id")
        need("count" not in move or (isinstance(move.get("max"), int)
                                     and (isinstance(move.get("limit"), str) or "over" in move)),
             f"{where}: a count needs max and a limit message or an over transition")
        need("over" not in move or "count" in move, f"{where}: over needs a count")
        verify = move.get("verify")
        need(verify is None or (isinstance(verify, dict) and isinstance(verify.get("run"), str)
                                and isinstance(verify.get("field"), str) and "equals" in verify
                                and isinstance(verify.get("timeout", 0), int) and isinstance(verify.get("else"), dict)),
             f"{where}: verify needs run, field, equals and an else transition")
        need("require" not in move or move["require"].get("type") in CHECKS, f"{where}: unknown require")
        need("keep" not in move or (isinstance(move["keep"], str) and ID.fullmatch(move["keep"].replace("_", "-"))),
             f"{where}: keep needs a name")
        need("mark" not in move or (self.names(move["mark"]) and all(
            isinstance(name, str) and ID.fullmatch(name.replace("_", "-")) for name in self.names(move["mark"]))),
             f"{where}: mark needs a name or a list of names")
        when = move.get("when")
        need(("when" in move) == ("else" in move), f"{where}: when needs an else transition, and else a when")
        need(when is None or (isinstance(when, dict) and isinstance(when.get("field"), str) and "is" in when),
             f"{where}: when needs the index field and the value it is")
        if "over" in move:
            self.check_move(move["over"], f"{where}, over", gates, need, checked)
        if "else" in move:
            self.check_move(move["else"], f"{where}, else", gates, need, checked)
        if isinstance(verify, dict) and isinstance(verify.get("else"), dict):
            self.check_move(verify["else"], f"{where}, verify else", gates, need, checked)

    def check_block(self, block, where, gates, need, checked):
        if id(block) in checked:
            return
        checked.add(id(block))
        where = f'parallel {block["_name"]}'
        need(("branches" in block) != ("each" in block), f"{where}: needs branches or each")
        need(sum(key in block for key in ("then", "end", "on")) == 1, f"{where}: needs then, end or on")
        need("then" not in block or block["then"] in self.steps, f"{where}: unknown then step")
        need("end" not in block or block["end"] in gates, f"{where}: end must be a gate stage")
        for key, branch in block.get("branches", {}).items():
            need(ID.fullmatch(key), f"{where}: branch names are ids")
            need(isinstance(branch, dict) and branch.get("step") in self.steps, f"{where}: unknown branch step for {key}")
            when = branch.get("when")
            need(when is None or (isinstance(when, dict) and isinstance(when.get("field"), str) and "is" in when),
                 f"{where}: when needs the index field and the value it is")
        need(len(block.get("branches", {})) <= MAX_BRANCHES, f"{where}: at most {MAX_BRANCHES} branches")
        need("each" not in block or (isinstance(block["each"].get("from"), str) and block["each"].get("step") in self.steps),
             f"{where}: each needs the result field that lists the parts and a known step")
        if "on" in block:
            need(isinstance(block["on"], dict) and block["on"], f"{where}: on needs a transition per verdict")
            for verdict, move in block["on"].items():
                need(isinstance(move, dict) and "join" not in move, f"{where}: a verdict cannot join")
                self.check_move(move, f"{where}, verdict {verdict}", gates, need, checked)

    @staticmethod
    def names(value):
        return value if isinstance(value, list) else [] if value is None else [value]

    @staticmethod
    def verdict(move):
        return "done" if move.get("join") is True else move["join"]

    @staticmethod
    def expand(moves):
        """Transitions with the over and else transitions they fall back to."""
        found, pending = [], list(moves)
        while pending:
            move = pending.pop(0)
            if isinstance(move, dict):
                found.append(move)
                pending += [move.get("over"), move.get("else"), (move.get("verify") or {}).get("else")]
        return found

    def moves(self, step):
        return self.expand(step["on"].values())

    def outcomes(self, block):
        """The transitions a parallel block can take after its branches join."""
        if "on" in block:
            return self.expand(block["on"].values())
        if "then" in block:
            return [{"next": block["then"]}]
        return [{key: block[key] for key in ("end", "summary", "reason") if key in block}]

    def reach(self, starts):
        """Steps and parallel blocks reachable from action start items, outside the branches."""
        pending, steps, blocks = list(starts), [], []
        while pending:
            item = pending.pop()
            if "step" in item:
                if item["step"] in steps or item["step"] not in self.steps:
                    continue
                steps.append(item["step"])
                moves = self.moves(self.steps[item["step"]])
            elif isinstance(item.get("parallel"), dict):
                if any(block is item["parallel"] for block in blocks):
                    continue
                blocks.append(item["parallel"])
                moves = self.outcomes(item["parallel"])
            else:
                continue
            for move in moves:
                pending += [{"step": move["next"]}] if "next" in move else []
                pending += [{"parallel": move["parallel"]}] if isinstance(move.get("parallel"), dict) else []
        return steps, blocks

    def follow(self, starts):
        return self.reach({"step": name} for name in starts)[0]

    def reachable(self, action):
        return self.reach(self.actions.get(action, {}).get("start", []))[0]

    def blocks(self, action):
        return self.reach(self.actions.get(action, {}).get("start", []))[1]

    def block_names(self, action=None):
        """The parallel blocks an action can run, or any action when none is given."""
        actions = [action] if action else list(self.actions)
        return {block["_name"] for name in actions for block in self.blocks(name)}

    @staticmethod
    def branch_starts(block):
        return [branch["step"] for branch in block.get("branches", {}).values()] + (
            [block["each"]["step"]] if "each" in block else [])

    def node_of(self, step):
        node = self.steps[step]["node"]
        return self.repair_shown if self.repair and node == self.repair["node"] else node

    def model(self, profile, executor):
        """The model and effort a profile gives an executor, or None to leave the executor's own default."""
        return self.profiles.get(profile or self.models.get("default"), {}).get(executor)

    def override_models(self, path):
        """Replace profiles, or one executor's choice in them, from a JSON file with the manifest's models shape."""
        data = read_json(path)
        require(isinstance(data, dict) and isinstance(data.get("profiles", {}), dict),
                f"{path}: needs profiles, as in the manifest's models")
        for name, profile in data.get("profiles", {}).items():
            require(isinstance(profile, dict), f"{path}: profile {name} must be an object")
            for executor, choice in profile.items():
                require(isinstance(choice, dict) and choice.get("effort", "medium") in EFFORTS
                        and isinstance(choice.get("model", ""), str),
                        f"{path}: {name}.{executor} needs a model and an effort in {', '.join(EFFORTS)}")
                self.profiles.setdefault(name, {})[executor] = {**self.profiles.get(name, {}).get(executor, {}), **choice}
        if data.get("default"):
            require(data["default"] in self.profiles, f"{path}: default names an unknown profile")
            self.models["default"] = data["default"]
        self.models["profiles"] = self.profiles

    def closes(self, action):
        return action == "integrate" or self.actions.get(action, {}).get("close", False)

    def block_node(self, block):
        return min((self.node_of(step) for step in self.branch_starts(block)), key=self.position)

    def position(self, node):
        return self.rank[node], self.order.index(node)

    def run_node(self, action):
        """The node where an action starts."""
        if self.closes(action):
            return self.rest["integration"]
        first = self.actions[action]["start"][0]
        return self.node_of(first["step"]) if "step" in first else self.block_node(first["parallel"])

    def run_end(self, action):
        """The furthest node an action can reach, inside its parallel branches too; gates belong to the user."""
        if self.closes(action) or action not in self.actions:
            return self.rest["integration"]
        steps = self.reachable(action) + [step for block in self.blocks(action)
                                          for step in self.follow(self.branch_starts(block))]
        # Within a lane the end is its first node, so the stage never seems to wait on a sibling.
        return min((node for node in map(self.node_of, steps)
                    if self.rank[node] == max(self.rank[other] for other in map(self.node_of, steps))),
                   key=self.order.index)

    def reaches(self, action):
        """The work nodes an action's steps run on, inside its parallel branches too."""
        steps = self.reachable(action) + [step for block in self.blocks(action)
                                          for step in self.follow(self.branch_starts(block))]
        return set(map(self.node_of, steps))

    def allowed(self, action):
        if self.closes(action):
            return {"integration"}
        moves = [move for step in self.reachable(action) for move in self.moves(self.steps[step])]
        moves += [move for block in self.blocks(action) for move in self.outcomes(block)]
        return {move["end"] for move in moves if "end" in move}

    def opening(self, action, status):
        """The first step or parallel block of an action for the item's status, and the task that replaces the step's."""
        for item in self.actions[action]["start"]:
            if status in item.get("status", [status]) and status not in item.get("not_status", []):
                return item, item.get("task")
        raise WorkflowError(f"La acción {action} no tiene un paso para el estado «{status}»")

    def values(self, ident, **extra):
        """The placeholders every template of the manifest can use for one item."""
        return {"id": ident, "folder": fill(self.items["folder"], id=ident), "index": self.items["index"], **extra}

    def command(self, name, values):
        return [fill(part, **values) for part in self.cli["commands"][name]]

    def label(self, role):
        return self.role(role)["label"]

    def role(self, role):
        return BOARD_ROLES.get(role) or self.roles[role]

    def later(self, first, second):
        return first if self.rank[first] >= self.rank[second] else second

    def clamp(self, action, start, node):
        # A node the action can never reach, such as implementation edits during design, does not move the item.
        if node not in self.work or (action in self.actions and node not in self.reaches(action)):
            return start
        end = self.run_end(action)
        node = self.later(node, start)
        return node if self.rank[node] <= self.rank[end] else self.later(end, start)

    def walk(self, action, start, events):
        """Replay a stage's reported activity and observed statuses into the nodes it went through."""
        node, steps, repairs, validated = start, [], 0, False
        repair = self.repair or {}
        for event in events:
            if "status" in event:
                target, text = self.status_node.get(event["status"]), ""
                validated = validated or (target is not None and target in self.repair_from)
                again = validated and target is not None and target == repair.get("to")
            else:
                target, text = event.get("node"), event.get("text", "")
                again = bool(repair) and target == repair["node"]
            if again and action in self.repair_actions and node in self.repair_from:
                repairs += 1
                validated = False
                node = self.repair_shown
                steps.append({"at": event["at"], "event": "repair", "node": node, "kind": "back", "repair": repairs,
                              "reason": fill(repair["reason"], count=repairs) + (f" · {text}" if text else "")})
                continue
            if event.get("step"):
                # A step the board started: the item is on its node, even one before the last, as when replanning.
                if target != node:
                    steps.append({"at": event["at"], "event": "progress", "node": target,
                                  "kind": self.entry_kind(node, target), "reason": text})
                    node = target
                continue
            moved = self.clamp(action, node, target)
            if moved != node:
                node = moved
                steps.append({"at": event["at"], "event": "progress", "node": node, "kind": "forward", "reason": text})
        return node, steps, repairs

    def entry_kind(self, previous, node):
        return "back" if previous and self.rank[node] < self.rank[previous] else "forward"


def role_prompt(state, role, task, resumed, flow, path=None, ref=None):
    spec = flow.role(role)
    if resumed:
        head = f'Continue as the {role} of {state["id"]}.'
    else:
        head = (f'Read {(flow.folder.parent / spec["skill"] / "SKILL.md").as_posix()} and act'
                if "skill" in spec else "Act") \
            + f' as the {role} of {state["id"]} in this worktree.'
    head += f' The worktree is {path or state["path"]}, on branch {ref or state["branch"]}.'
    interpreter = f'& "{sys.executable}"' if os.name == "nt" else json.dumps(sys.executable)
    head += f' For the workflow CLI use this Python command: {interpreter}.'
    rules = " ".join(filter(None, [BOARD_RULES, flow.rules, f'Do not edit {", ".join(flow.protected)}: only closing '
                                                             "changes it." if flow.protected else ""]))
    return (f"{head} {rules}\n\nTask: {task.replace('<id>', state['id'])}\n\n"
            f"Return these string fields. {STRING_RULE} {fill(spec['result'], subject_rule=flow.subject.get('rule', SUBJECT_RULE))}")


# Agent activity: the executors' event streams, normalized into short Spanish steps.

CHILD = re.compile(r"(ses_[A-Za-z0-9]{12,})")


def role_of(text, matchers):
    lowered = text.lower()
    for key, who, node in matchers:
        if key in lowered:
            return who, node
    return "Subagente", None


def short_path(value):
    return Path(str(value)).name if value else ""


def describe_tool(name, data):
    name = (name or "").lower()
    data = data if isinstance(data, dict) else {}
    target = data.get("file_path") or data.get("filePath") or data.get("path") or ""
    if name in {"shell", "bash", "command_execution"}:
        command_line = str(data.get("command", "")).strip().splitlines()[0] if data.get("command") else ""
        command_line = re.sub(r"^cd \S+ && ", "", command_line)
        return "Ejecuta " + command_line[:80]
    if name in {"read", "view", "notebookread"}:
        return "Lee " + short_path(target)
    if name in {"edit", "write", "patch", "multiedit", "apply_patch", "notebookedit", "file_change"}:
        return "Edita " + (short_path(target) or "ficheros")
    if name in {"grep", "glob", "search", "list", "ls"}:
        return "Busca " + str(data.get("pattern") or target)[:50]
    if name in {"subagent", "task", "agent"}:
        return "Lanza: " + str(data.get("description", ""))[:80]
    if name in {"todowrite", "todo_list"}:
        return "Actualiza su lista de tareas"
    if name in {"webfetch", "web_search"}:
        return "Consulta " + str(data.get("url") or data.get("query") or "")[:60]
    return "Usa " + (name or "una herramienta")


def said(text):
    lines = [line.strip() for line in str(text).splitlines() if line.strip() and not line.strip().startswith(("```", "{", "}", '"'))]
    return "Escribe: " + lines[0][:80] if lines else ""


def step(at, who, what, node=None, child=None):
    return {"at": at, "who": who, "what": what.strip(), "node": node, "child": child}


def parse_agent_line(executor, event, now, roles, matchers=()):
    """Translate one line of an executor's event stream into board steps."""
    steps = []
    if executor == "opencode":
        part = event.get("part") if isinstance(event.get("part"), dict) else {}
        at = event.get("timestamp", now * 1000) / 1000
        if event.get("type") == "tool_use":
            state = part.get("state") or {}
            data = state.get("input") or {}
            if part.get("tool") in {"subagent", "task"}:
                who, node = role_of(f'{data.get("description", "")} {data.get("prompt", "")[:400]}', matchers)
                output = json.dumps(state.get("output") or state.get("content") or "")
                child = CHILD.search(output)
                steps.append(step(at, "Orquestador", f"Lanza al {who.lower()}: {data.get('description', '')}", node,
                                  {"id": child[1], "who": who} if child else None))
            else:
                steps.append(step(at, "Orquestador", describe_tool(part.get("tool"), data)))
        elif event.get("type") == "text" and part.get("text", "").strip():
            steps.append(step(at, "Orquestador", said(part["text"])))
    elif executor == "claude":
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        parent = event.get("parent_tool_use_id")
        who = roles.get(parent, ("Subagente", None))[0] if parent else "Orquestador"
        if event.get("type") == "assistant":
            for item in message.get("content") or []:
                if item.get("type") == "tool_use":
                    data = item.get("input") or {}
                    if item.get("name") in {"Task", "Agent"}:
                        role = role_of(f'{data.get("subagent_type", "")} {data.get("description", "")} {data.get("prompt", "")[:400]}', matchers)
                        roles[item.get("id")] = role
                        steps.append(step(now, who, f"Lanza al {role[0].lower()}: {data.get('description', '')}", role[1]))
                    else:
                        steps.append(step(now, who, describe_tool(item.get("name"), data)))
                elif item.get("type") == "text" and item.get("text", "").strip():
                    steps.append(step(now, who, said(item["text"])))
    elif executor == "codex" and event.get("type") in {"item.started", "item.completed"}:
        item = event.get("item") or {}
        kind = item.get("type") or item.get("item_type")
        if kind == "command_execution" and event["type"] == "item.started":
            steps.append(step(now, "Agente", describe_tool("shell", item)))
        elif kind == "file_change":
            paths = [change.get("path") for change in item.get("changes") or []]
            steps.append(step(now, "Agente", "Edita " + ", ".join(short_path(path) for path in paths[:3])))
        elif kind == "agent_message" and item.get("text", "").strip():
            steps.append(step(now, "Agente", said(item["text"])))
        elif kind == "mcp_tool_call":
            steps.append(step(now, "Agente", "Usa " + str(item.get("tool", "una herramienta"))))
    return [item for item in steps if item["what"]]


def child_steps(export, who, since):
    """Steps of an OpenCode subagent session exported after the given time."""
    steps = []
    for message in export.get("messages", []):
        at = (message.get("time") or {}).get("created", 0) / 1000
        if at <= since:
            continue
        for item in message.get("content") or []:
            if item.get("type") == "tool":
                steps.append(step(at, who, describe_tool(item.get("name"), (item.get("state") or {}).get("input"))))
            elif item.get("type") == "text" and item.get("text", "").strip():
                steps.append(step(at, who, said(item["text"])))
    return [item for item in steps if item["what"]]


def git_common(cwd):
    return command("git", "rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)


def git_store(cwd):
    store = Path(git_common(cwd)) / "project-workflow-board"
    store.mkdir(exist_ok=True)
    return store


def activity_dir(cwd):
    # Executors may only write inside their worktree and the temporary directory.
    digest = hashlib.sha1(git_common(cwd).encode("utf-8")).hexdigest()[:12]
    folder = Path(tempfile.gettempdir()) / "project-workflow-board" / digest
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


class Board:
    def __init__(self, args):
        self.root = Path(command("git", "rev-parse", "--show-toplevel", cwd=Path.cwd()))
        self.store = git_store(self.root)
        self.activity = activity_dir(self.root)
        self.args = args
        self.base = args.base
        # Every session inherits it: the workflow CLI's code map measures a feature from its merge base with it.
        os.environ["PROJECT_WORKFLOW_BASE"] = args.base
        self.flow = Flow(args.workflow)
        self.worktrees = (args.worktrees or self.root.parent / f"{self.root.name}-worktrees").resolve()
        self.locks = {}
        self.jobs = {}
        self.guard = threading.Lock()
        self.status_seen = {}
        self.pulses = {}
        self.feeds = {}
        self.roles = {}
        self.avatars = {}
        self.threads = {}
        self.branch_threads = {}
        self.saving = threading.RLock()
        self.slots = threading.BoundedSemaphore(getattr(args, "agents", 4))
        self.closing = None
        self.on_close = None
        # The app the user is trying by hand, by feature: its target, process and log; and the targets each lists.
        self.trials = {}
        self.targets = {}
        # Every item is independent: without --jobs each one runs its stage at once, in its own thread.
        self.pool = ThreadPoolExecutor(max_workers=args.jobs or UNLIMITED_JOBS)
        self.pause_at = getattr(args, "pause_at", PAUSE_AT)
        self.auto_diagnose = getattr(args, "auto_diagnose", True)
        if getattr(args, "models", None):
            self.flow.override_models(args.models)
        self.model_view = {}
        self.codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        # The executor's last quota reading, shared by every item, and the user's choices about it per item.
        self.quota = None
        self.notices = {}
        self.acknowledged = set()
        self.stopping = set()
        self.resume_now = set()
        # Pauses the user asked for on running items: "step" waits for the agent session, "now" stops it.
        self.pausing = {}
        self.spending = {}
        # While the operator may change things, the board starts nothing on its own or for the user.
        self.maintenance = False
        self.url = self.token = None
        self.bot = Bot(self)
        self.timers = {}

    def git(self, *args, cwd=None):
        return command("git", *args, cwd=cwd or self.root)

    def workflow(self, path, *args, timeout=120):
        return command(sys.executable, str(self.flow.folder / self.flow.cli["script"]), *args, cwd=path,
                       timeout=timeout,
                       env=role_environment(codex_environment() if self.args.executor == "codex" else None))

    def cli(self, path, name, values, timeout=120):
        """Run one command the manifest declares and return its JSON output, or its text when it is not JSON."""
        output = self.workflow(path, *self.flow.command(name, values), timeout=timeout)
        try:
            return json.loads(output)
        except ValueError:
            return output

    def entries(self, text):
        return json.loads(text) if text.strip() else []

    def state_path(self, feature):
        return self.store / f"{feature}.json"

    def load(self, feature):
        state = read_json(self.state_path(feature))
        require(state is not None, f"{feature} is not on the board")
        return state

    def save(self, state):
        # Parallel branches update the same state from several threads.
        with self.saving:
            write_json(self.state_path(state["id"]), state)

    def states(self):
        return [state for path in sorted(self.store.glob("*.json")) if path.name != "board.json"
                for state in [read_json(path)] if state]

    def index(self):
        try:
            return self.entries(self.git("show", f'{self.base}:{self.flow.items["index"]}'))
        except (WorkflowError, ValueError):
            return []

    def recover(self):
        for state in self.states():
            if not state.get("running"):
                self.drop_stale_branches(state, self.flow.block_names())
            if state.get("paused") and not state.get("running") and state["paused"].get("until"):
                self.schedule_resume(state["id"], state["paused"]["until"])
            if state.get("running"):
                state["error"] = "El tablero se detuvo mientras esta etapa estaba en marcha."
                checkpoint = state.get("checkpoint", {})
                step = checkpoint.get("step")
                state["halt_node"] = (self.flow.node_of(step) if step in self.flow.steps
                                      and checkpoint.get("action") == state["running"] else self.live_node(state)[0])
                state.pop("running", None)
                for info in state.get("parallel", {}).get("branches", {}).values():
                    if info["status"] == "running":
                        info.update(status="failed", error=state["error"])
                self.save(state)

    # Snapshot for the page

    def snapshot(self):
        states = {state["id"]: state for state in self.states()}
        raw = self.index()
        entries = [self.item(entry) for entry in raw]
        lacking = {entry["id"]: self.lacking(source) for entry, source in zip(entries, raw)}
        done = {entry["id"] for entry in entries if entry["status"] in self.flow.items["done"]}
        features = []
        for entry in entries:
            if entry["id"] in states or entry["status"] not in self.flow.items["ready"]:
                continue
            missing = [dep for dep in entry["depends_on"] if dep not in done]
            detail = (lacking[entry["id"]] or ("Depende de " + ", ".join(missing) if missing else ""))
            features.append({"id": entry["id"], "title": entry["title"],
                             "node": self.flow.rest["new"], "status": "waiting" if detail else "ready",
                             "detail": detail, "lacking": lacking[entry["id"]]})
        titles = {entry["id"]: entry["title"] for entry in entries}
        for state in states.values():
            running = state.get("running")
            quiet, editing, options = 0, None, []
            if running:
                node, detail = self.live_node(state)
                status = "working"
                job = self.jobs.get(state["id"])
                if job is not None and not job.running() and not job.done():
                    status, detail = "queued", f"En cola: el tablero ejecuta {self.args.jobs} etapas a la vez (--jobs)"
                if state.get("paused"):
                    status, detail = "paused", state["paused"]["reason"]
                if state["id"] in self.pausing:
                    detail = ("Pausando: deteniendo el agente" if self.pausing[state["id"]] == "now"
                              else "Se pausará al acabar la sesión del agente")
                quiet = int(time.time() - self.last_news(state))
                touched = [item for item in self.pulse(state) if item[1] >= state.get("started", 0)]
                if touched:
                    latest = max(touched, key=lambda item: item[1])
                    editing = {"file": Path(latest[0]).name, "at": latest[1], "changed": len(self.pulse(state))}
            else:
                node = self.rest_node(state)
                if state.get("error"):
                    status, detail = "error", state["error"]
                elif state.get("paused"):
                    status, detail = "paused", state["paused"]["reason"]
                elif state.get("blocked"):
                    status, detail = "blocked", state["blocked"]
                    options = state.get("options", [])
                elif state["stage"] == "done":
                    status, detail = "done", ""
                elif state["stage"] in self.flow.gates:
                    status, detail = "approval", ""
                else:
                    status, detail = "idle", ""
            features.append({
                "id": state["id"], "title": titles.get(state["id"], state.get("title", state["id"])),
                "node": node, "status": status, "detail": detail, "stage": state["stage"],
                "summary": state.get("summary", ""), "branch": state["branch"],
                "diagnosis": state.get("diagnosis", ""), "diagnoses_left": MAX_DIAGNOSES - state.get("diagnoses", 0),
                "artifacts": self.artifacts(state), "try": self.try_view(state, status),
                "updated": state.get("updated", 0),
                "trail": self.trail(state), **self.returned(state),
                "quiet": quiet // 60 if quiet >= QUIET_AFTER else 0, "repairs": self.repairs(state), "editing": editing,
                "branches": self.branch_view(state), **self.agent_view(state),
                "avatar": self.avatars.get(state["id"]) if running or status == "blocked" else None,
                "options": options, "paused_until": (state.get("paused") or {}).get("until"),
                "paused_by_user": bool((state.get("paused") or {}).get("manual")),
                "pausing": self.pausing.get(state["id"]) if running else None,
                "model": self.model_view.get(state["id"]) if running else None,
                "repair_log": state.get("repair_log", []), "spent": self.spent(state["id"]),
                "quota_notice": self.notices.get(state["id"], "") if running else "",
            })
        by_id = {entry["id"]: entry for entry in entries}
        for feature in features:
            feature["depends_on"] = [
                {"id": dep, "title": by_id.get(dep, {}).get("title", dep), "done": dep in done}
                for dep in by_id.get(feature["id"], {}).get("depends_on", [])]
            feature["blocks"] = [entry["id"] for entry in entries
                                 if feature["id"] in entry["depends_on"] and entry["status"] not in self.flow.items["done"]]
        return {"base": self.base, "executor": self.args.executor, "nodes": self.flow.nodes, "ui": self.flow.ui,
                "features": features, "closing": self.closing, "quota": self.quota, "pause_at": self.pause_at,
                "maintenance": self.maintenance, "bot": self.bot.view()}

    def spent(self, ident):
        """The agent time and tokens an item has used since it started, from its sessions' metrics, its parallel
        branches' included; since is when the session running now started."""
        total = {"seconds": 0, "input": 0, "cached": 0, "output": 0, "since": None}
        logs = [self.store / f"{ident}.agent.jsonl", *self.store.glob(f"{ident}--*.agent.jsonl")]
        paths = {log.with_suffix(".metrics.jsonl") for log in logs} | set(self.store.glob(f"{ident}--*.agent.metrics.jsonl"))
        for path in paths:
            try:
                stamp = path.stat().st_mtime
            except OSError:
                continue
            cached = self.spending.get(path)
            if not cached or cached[0] != stamp:
                sums = {"seconds": 0, "input": 0, "cached": 0, "output": 0}
                for record in json_lines(path.read_text(encoding="utf-8", errors="replace")):
                    if isinstance(record.get("started"), (int, float)) and isinstance(record.get("process_exited"), (int, float)):
                        sums["seconds"] += max(0, record["process_exited"] - record["started"])
                    tokens = record.get("tokens")
                    if not isinstance(tokens, dict) and record.get("usage"):
                        # Older Codex metrics only kept the turns' usage.
                        tokens = stream_tokens([{"type": "turn.completed", "usage": usage} for usage in record["usage"]
                                                if isinstance(usage, dict)])
                    for key in ("input", "cached", "output"):
                        sums[key] += (tokens or {}).get(key) or 0
                cached = self.spending[path] = (stamp, sums)
            for key, value in cached[1].items():
                total[key] += value
        starts = [LIVE[str(log)] for log in logs if str(log) in LIVE]
        total["since"] = min(starts) if starts else None
        total["seconds"] = int(total["seconds"])
        return total if total["seconds"] or total["since"] or total["input"] else None

    def lacking(self, entry):
        """The message for an index entry that lacks a field the manifest requires before it can start."""
        spec = self.flow.items.get("require", {})
        missing = [field for field in spec.get("fields", []) if field not in entry]
        return fill(spec["message"], fields=", ".join(missing)) if missing else ""

    def item(self, entry):
        """An index entry with the board's field names."""
        fields = self.flow.fields
        ident = entry.get(fields["id"])
        return {"id": ident, "title": entry.get(fields["title"]) or ident, "status": entry.get(fields["status"]),
                "depends_on": entry.get(fields["depends_on"]) or []}

    def entry(self, path, ident):
        """The item's own entry in the index of a worktree, with the manifest's field names."""
        entries = self.entries((path / self.flow.items["index"]).read_text(encoding="utf-8"))
        return next((entry for entry in entries if entry.get(self.flow.fields["id"]) == ident), {})

    def item_status(self, path, ident):
        return self.entry(path, ident).get(self.flow.fields["status"])

    def activity_of(self, feature):
        return read_json(self.activity / f"{feature}.json", {})

    def live_node(self, state):
        live = self.live(state)
        return live["node"], live["text"]

    def live(self, state):
        # Within a stage the board only moves forward, except for implementer-validator repairs.
        started = state.get("started", 0)
        self.observe_status(state)
        node, _, repairs = self.flow.walk(state["running"], state.get("start_node") or self.flow.run_node(state["running"]),
                                self.job_events(state, started, float("inf")))
        activity = self.activity_of(state["id"])
        return {"node": node, "repairs": repairs,
                "text": activity.get("text", "") if activity.get("at", 0) >= started else ""}

    def observe_status(self, state):
        # The roles write the feature status in the worktree: it moves the feature even when the
        # agent does not report progress, and a return to in_progress reveals a repair.
        status = self.worktree_status(state)
        if not status or status[1] < state.get("started", 0):
            return
        seen = self.status_seen.setdefault(state["id"], [])
        if not seen or seen[-1]["status"] != status[0]:
            seen.append({"at": status[1], "status": status[0]})

    def job_events(self, state, start, end):
        statuses = state.get("status_log", []) + self.status_seen.get(state["id"], [])
        activity = self.activity_of(state["id"]).get("log", [])
        steps = [dict(item) for item in activity if item.get("step") and start <= item["at"] < end]
        if steps:
            # The board started these steps itself, so their nodes are where the item is. Statuses the roles write,
            # their reports and words in their commands only guess it, and once moved the guess cannot go back.
            return sorted(steps, key=lambda item: item["at"])
        events = [dict(item) for item in statuses + activity if start <= item["at"] < end]
        if state.get("running") and end == float("inf"):
            events += [{"at": item["at"], "node": item["node"], "text": item["what"]}
                       for item in self.feed(state)["steps"] if item["node"] and item["at"] >= start]
            # Code edits during the running stage mean implementation has started.
            code = [mtime for path, mtime in self.pulse(state) if self.is_code(path) and mtime >= start]
            if code and self.flow.edits_node:
                events.append({"at": min(code), "node": self.flow.edits_node, "text": ""})
        return sorted(events, key=lambda item: item["at"])

    def feed(self, state, name=None):
        name = name or state["id"]
        feed = self.feeds.get(name)
        if not feed or feed["started"] != state.get("started", 0):
            feed = self.feeds[name] = {"started": state.get("started", 0), "offset": 0, "steps": [],
                                       "children": {}, "roles": {}, "polled": 0, "validated": False}
        return feed

    def refresh_feed(self, state):
        """Read what the agents have done since the last check: the item's and each parallel branch's."""
        if not state.get("running"):
            return
        self.refresh_log(state, state["id"])
        for key in state.get("parallel", {}).get("branches", {}):
            self.refresh_log(state, f'{state["id"]}--{key}')

    def refresh_log(self, state, name):
        """Read one agent event stream and its subagents since the last check."""
        feed = self.feed(state, name)
        log = self.store / f"{name}.agent.jsonl"
        try:
            if log.stat().st_mtime >= feed["started"]:
                with log.open("rb") as handle:
                    handle.seek(feed["offset"])
                    chunk = handle.read()
                end = chunk.rfind(b"\n") + 1
                feed["offset"] += end
                now = time.time()
                for event in json_lines(chunk[:end].decode("utf-8", "replace")):
                    for item in parse_agent_line(self.args.executor, event, now, feed["roles"], self.flow.matchers):
                        # Each role runs in its own session: its top-level steps belong to that role.
                        if item["who"] in {"Orquestador", "Agente"} and name in self.roles:
                            item["who"] = self.roles[name]
                        self.add_step(feed, item)
        except OSError:
            pass
        if feed["children"] and time.time() - feed["polled"] >= CHILD_POLL:
            feed["polled"] = time.time()
            for child_id, child in list(feed["children"].items())[-3:]:
                try:
                    export = json.loads(command("opencode", "session", "export", child_id,
                                                cwd=Path(state["path"]), timeout=30))
                except (WorkflowError, OSError, ValueError, subprocess.SubprocessError):
                    continue
                steps = child_steps(export, child["who"], child["seen"])
                for item in steps:
                    self.add_step(feed, item)
                if steps:
                    child["seen"] = max(item["at"] for item in steps)

    def add_step(self, feed, item):
        # Going back to the repair's target after its source in the same stage is a repair round.
        repair = self.flow.repair
        if repair and item["node"] == repair["to"] and feed["validated"]:
            item["node"], feed["validated"] = repair["node"], False
        elif repair and item["node"] in self.flow.repair_from:
            feed["validated"] = True
        if item.get("child"):
            feed["children"].setdefault(item["child"]["id"], {"who": item["child"]["who"], "seen": item["at"]})
        feed["steps"].append(item)
        del feed["steps"][:-300]

    def agent_view(self, state):
        feeds = [(None, self.feeds.get(state["id"]))] + [
            (key, self.feeds.get(f'{state["id"]}--{key}')) for key in state.get("parallel", {}).get("branches", {})]
        steps = sorted(({"at": item["at"], "who": f'{item["who"]} · {key}' if key else item["who"], "what": item["what"]}
                        for key, feed in feeds for item in (feed or {}).get("steps", [])), key=lambda item: item["at"])
        return {"agent": steps[-1] if steps and state.get("running") else None, "feed": steps[-40:]}

    def branch_view(self, state):
        """Where each branch of a running parallel block is, with its latest agent step."""
        if not state.get("running") or not self.current_block(state, state["running"]):
            return []
        view = []
        for key, info in state.get("parallel", {}).get("branches", {}).items():
            activity = self.activity_of(f'{state["id"]}--{key}')
            node = activity.get("node") if activity.get("at", 0) >= info.get("started", 0) else None
            node = self.flow.repair_shown if self.flow.repair and node == self.flow.repair["node"] else node
            steps = (self.feeds.get(f'{state["id"]}--{key}') or {}).get("steps", [])
            view.append({"key": key, "node": node or self.flow.node_of(info["step"]), "status": info["status"],
                         "avatar": self.avatars.get(f'{state["id"]}--{key}'),
                         "detail": info.get("question") or info.get("error") or activity.get("text", ""),
                         "agent": {"at": steps[-1]["at"], "who": steps[-1]["who"], "what": steps[-1]["what"]}
                         if steps else None})
        return view

    def pulse(self, state):
        """Changed files in the item's worktree with their modification times, cached briefly."""
        cached = self.pulses.get(state["id"])
        if cached and time.time() - cached[0] < 3:
            return cached[1]
        files = []
        root = Path(state.get("path", ""))
        try:
            entries = iter(self.git("status", "--porcelain", "-uall", "-z", cwd=root).split("\0"))
        except (WorkflowError, OSError):
            entries = iter(())
        for item in entries:
            if len(item) < 4:
                continue
            if item[0] in "RC":
                next(entries, None)
            try:
                files.append((item[3:], (root / item[3:]).stat().st_mtime))
            except OSError:
                pass
        self.pulses[state["id"]] = (time.time(), files)
        return files

    def is_code(self, path):
        return not path.startswith(tuple(self.flow.edits.get("ignore", [])))

    def worktree_status(self, state):
        index = Path(state.get("path", "")) / self.flow.items["index"]
        try:
            return self.item_status(Path(state["path"]), state["id"]), index.stat().st_mtime
        except (OSError, ValueError, KeyError):
            return None

    def resume_node(self, state, action, node):
        # A resumed stage starts where the worktree already is, not where the stage began.
        status = self.worktree_status(state)
        if status and status[0] in self.flow.status_node:
            node = self.flow.clamp(action, node, self.flow.status_node[status[0]])
        if self.flow.edits_node and any(self.is_code(path) for path, _ in self.pulse(state)):
            node = self.flow.clamp(action, node, self.flow.edits_node)
        return node

    def last_news(self, state):
        # Latest sign of life of a running stage: reported activity or edits in the worktree.
        started = state.get("started", 0)
        times = [started, self.activity_of(state["id"]).get("at", 0), *(mtime for _, mtime in self.pulse(state)),
                 *(item["at"] for item in self.feed(state)["steps"][-1:])]
        root = Path(state.get("path", ""))
        values = self.flow.values(state["id"])
        for path in [root / values["index"], *(root / values["folder"]).glob("*")]:
            try:
                times.append(path.stat().st_mtime)
            except OSError:
                pass
        return max(times)

    def rest_node(self, state):
        if (state.get("error") or state.get("blocked")) and state.get("halt_node"):
            return state["halt_node"]
        return self.flow.rest[state["stage"]]

    def shown_node(self, state):
        return self.live_node(state)[0] if state.get("running") else self.rest_node(state)

    def record(self, state, event, node, reason="", action=None):
        history = state.setdefault("history", [])
        previous = history[-1]["node"] if history else None
        if event == "start" and history:
            previous = self.rest_node(state)
        history.append({"at": time.time(), "event": event, "node": node, "action": action,
                        "kind": self.flow.entry_kind(previous, node), "reason": reason[:200]})
        del history[:-80]

    def trail(self, state):
        history = state.get("history", [])
        events = []
        for position, item in enumerate(history):
            events.append(dict(item))
            if item["event"] == "start":
                end = history[position + 1]["at"] if position + 1 < len(history) else float("inf")
                events += self.flow.walk(item.get("action"), item["node"], self.job_events(state, item["at"], end))[1]
        trail = []
        for item in events:
            if trail and trail[-1]["node"] == item["node"] and item["kind"] != "back":
                continue
            trail.append(item)
        return trail[-60:]

    def repairs(self, state):
        if state.get("running"):
            return self.live(state)["repairs"]
        history = state.get("history", [])
        starts = [position for position, item in enumerate(history) if item["event"] == "start"]
        if not starts:
            return 0
        start = history[starts[-1]]
        end = history[starts[-1] + 1]["at"] if starts[-1] + 1 < len(history) else float("inf")
        return self.flow.walk(start.get("action"), start["node"], self.job_events(state, start["at"], end))[2]

    def returned(self, state):
        history = state.get("history", [])
        if history and history[-1]["kind"] == "back":
            return {"returned": True, "reason": history[-1]["reason"]}
        return {"returned": False, "reason": ""}

    def artifact(self, state, ident):
        """The file and the images an artifact of the manifest shows in the item's current stage."""
        spec = next((item for item in self.flow.artifacts if item["id"] == ident), None)
        if spec is None or state["stage"] not in spec["stages"] or not state.get("path"):
            return None, []
        root, values = Path(state["path"]), self.flow.values(state["id"])
        file = next((root / name for name in (fill(item, **values) for item in spec.get("files", []))
                     if (root / name).is_file()), None)
        folder = root / fill(spec["folder"], **values) if "folder" in spec else None
        images = sorted(shot for shot in folder.iterdir() if shot.is_file() and not shot.is_symlink()
                        and shot.suffix.lower() in IMAGES) if folder and folder.is_dir() else []
        return file, images

    def asset(self, state, ident, name):
        """An image an artifact's page references by relative path (`assets/portada.png`), inside its folder."""
        spec = next((item for item in self.flow.artifacts if item["id"] == ident), None)
        require(spec and "folder" in spec and state["stage"] in spec["stages"] and state.get("path"), "No existe esa imagen")
        folder = (Path(state["path"]) / fill(spec["folder"], **self.flow.values(state["id"]))).resolve()
        path = folder / name
        require(".." not in Path(name).parts and not Path(name).is_absolute() and path.is_file()
                and not path.is_symlink() and path.resolve().is_relative_to(folder)
                and path.suffix.lower() in IMAGES, "No existe esa imagen")
        return path

    def artifacts(self, state):
        found = []
        for spec in self.flow.artifacts:
            file, images = self.artifact(state, spec["id"])
            if file or images:
                found.append({"id": spec["id"], "label": spec["label"], "file": file is not None,
                              "images": [image.name for image in images]})
        return found

    # Trying the app by hand

    def try_targets(self, state, fresh=False):
        """The ways to try the item's app the manifest's cli lists, cached and refreshed in the background."""
        cached = self.targets.get(state["id"])
        if fresh or cached is None:
            output = self.cli(Path(state["path"]), self.flow.trial["run"], self.flow.values(state["id"]))
            targets = [item for item in (output.get("targets", []) if isinstance(output, dict) else [])
                       if isinstance(item, dict) and item.get("name") and item.get("run")]
            self.targets[state["id"]] = {"at": time.time(), "targets": targets}
            return targets
        if time.time() - cached["at"] > TRY_REFRESH and not cached.get("refreshing"):
            cached["refreshing"] = True

            def refresh():
                try:
                    self.try_targets(state, fresh=True)
                except (WorkflowError, OSError, subprocess.SubprocessError, ValueError):
                    cached["refreshing"] = False
            threading.Thread(target=refresh, daemon=True).start()
        return cached["targets"]

    def try_view(self, state, status):
        if not self.flow.trial or state["stage"] not in self.flow.trial["stages"] or not state.get("path"):
            return None
        if status != "approval":
            return None
        trial = self.trials.get(state["id"])
        try:
            targets = self.try_targets(state)
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError):
            targets = []
        running = trial["name"] if trial and trial["process"].poll() is None else None
        if trial and not running and trial["process"].returncode:
            error = f'«{trial["name"]}» terminó con código {trial["process"].returncode}: mira {trial["log"]}'
        else:
            error = ""
        return {"targets": [{"name": item["name"], "open": item.get("open")} for item in targets],
                "running": running, "error": error} if targets or trial else None

    def try_app(self, feature, name):
        """Start one way to try the app in the item's worktree, open its URL when it answers, and keep it running."""
        require(not self.closing, "El tablero se está cerrando")
        state = self.load(feature)
        require(self.flow.trial and state["stage"] in self.flow.trial["stages"] and state.get("path")
                and state["stage"] in self.flow.gates and not state.get("running")
                and (self.jobs.get(feature) is None or self.jobs[feature].done()), "Ahora no se puede probar la app")
        target = next((item for item in self.try_targets(state, fresh=True) if item["name"] == name), None)
        require(target, f"No hay ninguna forma de probarla llamada «{name}»")
        self.stop_try(feature)
        log = self.store / f"{feature}.try.log"
        with open(log, "w", encoding="utf-8") as output:
            process = subprocess.Popen(target["run"], shell=True, cwd=state["path"], stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT, **GROUP)
        self.trials[feature] = {"name": name, "process": process, "log": str(log)}
        if target.get("open"):
            threading.Thread(target=self.open_when_ready, args=(process, target["open"]), daemon=True).start()

    @staticmethod
    def open_when_ready(process, url):
        deadline = time.time() + TRY_WAIT
        while time.time() < deadline and process.poll() in (None, 0):
            try:
                urllib.request.urlopen(url, timeout=3).close()
            except urllib.error.HTTPError:
                pass
            except (OSError, ValueError):
                time.sleep(1)
                continue
            webbrowser.open(url)
            return

    def stop_try(self, feature):
        trial = self.trials.pop(feature, None)
        if trial:
            kill_tree(trial["process"])

    def stop_trials(self):
        for feature in list(self.trials):
            self.stop_try(feature)

    def diff(self, feature):
        state = self.load(feature)
        if state["stage"] == "done":
            return self.git("diff", state["merged_from"], state["head"])
        path = Path(state["path"])
        return self.git("diff", f"{self.base}...HEAD", cwd=path)

    # Actions

    def busy(self):
        return any(not task.done() for task in self.jobs.values())

    def close(self, mode):
        """Close the board after the running stages finish, or now by stopping their agents."""
        require(mode in {"idle", "now", "cancel"}, "Modo de cierre desconocido")
        if mode == "cancel":
            self.closing = None
            return
        self.closing = mode
        if mode == "now":
            idents = list(self.threads.values()) + [ident for group in list(self.branch_threads.values())
                                                    for ident in list(group)]
            for ident in idents:
                if ident in PROCESSES:
                    kill_tree(PROCESSES[ident])
        threading.Thread(target=self.finish_closing, daemon=True).start()

    def finish_closing(self):
        while self.closing and self.busy():
            time.sleep(0.3)
        if self.closing:
            self.stop_trials()
        if self.closing and self.on_close:
            self.on_close()

    def act(self, feature, action, feedback="", auto=False, operator=False):
        require(not self.closing, "El tablero se está cerrando")
        require(operator or not self.maintenance, "El operador está trabajando en el tablero: espera a que termine")
        with self.guard:
            task = self.jobs.get(feature)
            require(task is None or task.done(), f"{feature} ya está trabajando")
            # Whatever the user decides, the app they were trying stops: the next stage may change it.
            self.stop_try(feature)
            if action == "start":
                self.register(feature)
                job = ("plan", "", False)
            elif action == "diagnose":
                state = self.load(feature)
                require(state.get("error") and state.get("last"), "No hay ningún error que diagnosticar")
                require(state.get("diagnoses", 0) < MAX_DIAGNOSES,
                        "Ya se ha diagnosticado este error varias veces: revísalo en el worktree")
                steps = [f'{item["who"]}: {item["what"]}' for item in self.feed(state)["steps"][-30:]]
                job = (*self.next_job(state, "retry", ""), {"error": state["error"], "steps": steps,
                                                            "conflict": bool(state.get("conflict"))})
                state["diagnoses"] = state.get("diagnoses", 0) + 1
                self.save(state)
            else:
                state = self.load(feature)
                job = self.next_job(state, action, feedback)
            state = self.load(feature)
            reason = {"approve": "", "start": "", "retry": "Reintento",
                      "diagnose": "Diagnóstico automático del error" if auto else "Diagnóstico del error",
                      "revise": "Cambios pedidos: " + feedback, "answer": "Respuesta: " + feedback}.get(action, "")
            self.drop_stale_branches(state, self.flow.block_names(job[0]))
            node = self.flow.run_node(job[0])
            if action in {"answer", "retry", "diagnose"}:
                checkpoint = state.get("checkpoint")
                if checkpoint and checkpoint["action"] == job[0] and checkpoint["step"] in self.flow.steps:
                    node = self.flow.node_of(checkpoint["step"])
                else:
                    node = self.resume_node(state, job[0], state.get("halt_node") or node)
            else:
                state.pop("checkpoint", None)
            self.record(state, "start", node, reason, job[0])
            state.update(running=job[0], started=time.time(), last=[job[0], job[1]], start_node=node)
            for key in ("error", "blocked", "options", "halt_node", "conflict", "finish_reason", "paused", "needs_user"):
                state.pop(key, None)
            if action not in {"retry", "diagnose"}:
                state.pop("diagnosis", None)
            self.save(state)
            record_metric(self.store / f"{feature}.agent.jsonl", action=action, step_started=time.time(),
                          node=node, resumed=job[2])
            self.jobs[feature] = self.pool.submit(self.run, feature, *job)
            # A done callback may run in this thread, under the guard, so the diagnosis starts in a thread of its own.
            self.jobs[feature].add_done_callback(
                lambda _: threading.Thread(target=self.auto_diagnosis, args=(feature,), daemon=True).start())

    def auto_diagnosis(self, feature):
        """Send a failed stage to the diagnostician, which fixes the cause and runs the stage again.

        The user only sees the error when the cause is outside the worktree, the board is closing or the item has
        used its diagnoses in a row."""
        if not self.auto_diagnose or self.closing or self.maintenance:
            return
        try:
            state = self.load(feature)
            if (state.get("error") and state.get("last") and not state.get("running") and not state.get("needs_user")
                    and state.get("diagnoses", 0) < MAX_DIAGNOSES):
                self.act(feature, "diagnose", auto=True)
        except WorkflowError as error:
            print(f"{feature}: {error}", file=sys.stderr, flush=True)

    def next_job(self, state, action, feedback):
        stage = state["stage"]
        if action == "retry":
            require((state.get("error") or state.get("paused")) and state.get("last"), "No hay nada que reintentar")
            if state["stage"] == "integration":
                return ("integrate", "", False)
            last, previous = state["last"]
            return (last, previous, True)
        if action == "answer":
            require(state.get("blocked") and state.get("last") and feedback.strip(), "Escribe una respuesta")
            last, previous = state["last"]
            return (last, f'{previous}\nPregunta: {state["blocked"]}\nRespuesta: {feedback}'.strip(), True)
        require(stage in self.flow.gates and not state.get("error") and not state.get("blocked"),
                f'{state["id"]} no está esperando una revisión')
        require(action in {"approve", "revise"}, "Acción desconocida")
        require(action == "approve" or feedback.strip(), "Describe los cambios que pides")
        return (f"{stage}:{action}", feedback, False)

    def register(self, feature):
        require(ID.fullmatch(feature), "Invalid item ID")
        require(not self.state_path(feature).exists(), f"{feature} ya está en el tablero")
        raw = {entry.get(self.flow.fields["id"]): entry for entry in self.index()}
        index = {ident: self.item(entry) for ident, entry in raw.items()}
        items = self.flow.items
        require(feature in index and index[feature]["status"] in items["ready"],
                f'Para iniciar {feature}, regístralo como {" o ".join(items["ready"])} en {self.base}')
        require(all(index.get(dep, {}).get("status") in items["done"] for dep in index[feature]["depends_on"]),
                f"{feature} tiene dependencias sin terminar")
        lacking = self.lacking(raw[feature])
        require(not lacking, lacking)
        branch = fill(self.flow.git["branch"], id=feature)
        path = self.worktrees / feature
        path.parent.mkdir(parents=True, exist_ok=True)
        self.git("worktree", "add", "-b", branch, str(path), self.base)
        head = self.git("rev-parse", "HEAD", cwd=path)
        self.save({"id": feature, "title": index[feature]["title"], "path": str(path),
                   "branch": branch, "stage": "new", "base": self.base, "initial_head": head, "head": head})

    def run(self, feature, action, feedback, resume, diagnosis=None):
        lock = self.locks.setdefault(feature, threading.Lock())
        self.threads[feature] = threading.get_ident()
        with lock:
            state = self.load(feature)
            try:
                if diagnosis:
                    self.diagnose(state, diagnosis)
                if self.flow.closes(action):
                    self.avatars[feature] = "archivist"
                if action == "integrate":
                    self.integrate(state)
                else:
                    self.advance(state, action, feedback, resume)
                node = self.flow.rest[state["stage"]]
                previous = self.live_node(state)[0]
                state.setdefault("history", []).append({
                    "at": time.time(), "event": "finish", "node": node, "kind": self.flow.entry_kind(previous, node),
                    "reason": state.pop("finish_reason", "")})
                state.pop("diagnoses", None)
                state.pop("checkpoint", None)
            except Blocked as question:
                state["blocked"] = str(question)
                state["options"] = question.options
                state["halt_node"] = self.live_node(state)[0]
            except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                pause = (None if self.closing == "now" else MANUAL_PAUSE.copy() if feature in self.pausing
                         else self.quota_pause(feature, str(error)))
                if pause:
                    state["paused"] = pause
                    if pause["until"]:
                        self.schedule_resume(feature, pause["until"])
                else:
                    state["error"] = str(error)
                    if isinstance(error, ExecutorError):
                        state["needs_user"] = True
                    state["conflict"] = isinstance(error, Conflict)
                    if self.closing == "now":
                        state["error"] = ("Detenida al cerrar el tablero. Su trabajo sigue en el worktree: "
                                          "Reintentar lo continúa.")
                    print(f"{feature}: {error}", file=sys.stderr, flush=True)
                state["halt_node"] = self.live_node(state)[0]
            self.observe_status(state)
            state["status_log"] = (state.get("status_log", []) + self.status_seen.pop(feature, []))[-100:]
            state.pop("running", None)
            self.notices.pop(feature, None)
            for choices in (self.acknowledged, self.stopping, self.resume_now):
                choices.discard(feature)
            self.pausing.pop(feature, None)
            state["updated"] = time.time()
            self.save(state)

    def agent(self, state, action, feedback):
        log = self.store / f'{state["id"]}.agent.jsonl'
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("", encoding="utf-8")
        result = self.stage(state, action, feedback)
        require(result["stage"] in self.flow.allowed(action), "Executor returned an unexpected stage")
        if not clean_subject(result["subject"], self.flow.subject.get("pattern")):
            result["subject"] = self.fix_subject(state)
        state.pop("rejected_subject", None)
        return result

    def fix_subject(self, state):
        """Ask the role that wrote the stage's commit subject, once, to correct it."""
        rejected = state.get("rejected_subject") or {}
        sessions = state.get("sessions", {})
        role = rejected.get("role") or state.get("subject_role") or next(reversed(list(sessions)), "")
        bad = rejected.get("subject", "")
        message = f"Asunto de commit no válido: «{bad}»" if bad else "El agente no devolvió asunto de commit"
        require(role in sessions, message)
        prompt = (f"The board rejected the commit subject {bad!r}" if bad else "You returned no commit subject") + \
            f'. Return only the corrected subject: {self.flow.subject.get("rule", SUBJECT_RULE)}. Do not change any file.'
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"subject": {"type": "string"}}, "required": ["subject"]}
        try:
            log = self.store / f'{state["id"]}.agent.jsonl'
            result, _ = self.agent_session(state, log, lambda: execute(
                self.args.executor, prompt, schema, Path(state["path"]), self.args.timeout, log,
                f'Feature board · {state["id"]} · {role}', resume=sessions[role]["id"], fields=("subject",),
                protect=self.root, model=self.flow.model(sessions[role].get("profile"), self.args.executor)))
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            raise WorkflowError(f"{message}. No se pudo pedir la corrección: {error}") from error
        subject = clean_subject(result.get("subject") if isinstance(result, dict) else "", self.flow.subject.get("pattern"))
        require(subject, f'{message}; la corrección tampoco es válida: «{(result or {}).get("subject", "")}»')
        return subject

    def stage(self, state, action, feedback):
        """Run one action: the steps the manifest declares, following the transition of each role's outcome."""
        ident, path = state["id"], Path(state["path"])
        spec = self.flow.actions[action]
        values = self.flow.values(ident, details="", summary="", **dict.fromkeys(self.flow.kept, "none"),
                                  **{f"changed_{name}": "none" for name in self.flow.marks})
        if spec.get("close"):
            record = self.flow.close["record"]
            with (path / fill(record["file"], **values)).open("a", encoding="utf-8") as output:
                output.write("\n" + fill(record["line"], date=date.today(), head=state["head"], **values) + "\n")
            return {"stage": "integration", "summary": state.get("summary", ""), "subject": state.get("subject", "")}
        note = f" User feedback from the board: {feedback}" if feedback else ""
        checkpoint = state.get("checkpoint")
        if checkpoint and checkpoint["action"] == action and checkpoint["step"] in self.flow.steps:
            item, task = {"step": checkpoint["step"]}, checkpoint["task"]
            values, run = checkpoint["values"], checkpoint["run"]
            added_feedback = feedback.removeprefix(checkpoint["feedback"]).strip()
            note = checkpoint["note"] + (f" User feedback from the board: {added_feedback}" if added_feedback else "")
            role = self.flow.role(self.flow.steps[item["step"]]["role"])
            if ("resume_evidence" in role and checkpoint.get("evidence")
                    and self.tree(path, exclude=fill(role["resume_evidence"], **values)) != checkpoint["evidence"]):
                # The earlier verdict describes different code or a different contract.
                state.pop("checkpoint")
                return self.stage(state, action, feedback)
        else:
            for item in spec.get("before", []):
                output = self.cli(path, item["run"], values)
                values.update({name: output[field] for name, field in item.get("save", {}).items()})
            item, task = self.flow.opening(action, self.item_status(path, ident))
            if item.get("check"):
                result = self.cli(path, item["check"], values, timeout=1860)
                self.require_ready(result)
            run = {"counts": {}, "subject": state.get("subject", "")}
            if spec.get("mark"):
                run["marks"] = dict.fromkeys(self.flow.names(spec["mark"]), self.tree(path))
            if spec.get("share_feedback"):
                run["shared_note"] = note
        run["feedback"] = feedback
        if "step" in item:
            name, move = item["step"], None
        else:
            name, move = None, {"parallel": item["parallel"]}
            result = {"summary": "", "details": "", "subject": ""}
        while True:
            if move is None:
                move, result = self.chain(state, path, name, task, values, note, run, state)
                note = ""
            if "end" in move:
                return self.finish(state, move, result, run)
            if "next" in move:
                name, task, move = move["next"], None, None
                continue
            block = move["parallel"]
            state.pop("checkpoint", None)
            node = self.flow.node_of(name) if name else self.flow.block_node(block)
            result = self.fan_out(state, path, node, block, result, feedback)
            if result["subject"] and not run.get("chosen"):
                run["subject"] = result["subject"]
            values.update(details=result["details"], summary=result["summary"])
            outcome = self.flow.outcomes(block)[0] if "on" not in block else next(
                (block["on"][verdict] for verdict in block["on"] if verdict in result["verdicts"]), None)
            require(outcome is not None, f'El bloque {block["_name"]} no tiene transición para '
                                         + ", ".join(sorted(result["verdicts"])))
            move = self.apply(state, path, outcome, result, values, run, state)
            name = None

    def chain(self, state, path, name, task, values, note, run, store, branch=None):
        """Run steps from name until a transition ends the chain (end, parallel or join) and return it."""
        while True:
            step = self.flow.steps[name]
            role = self.flow.role(step["role"])
            if branch is None and state.get("running"):
                checkpoint = {"action": state["running"], "step": name, "task": task,
                              "values": values.copy(), "run": json.loads(json.dumps(run)),
                              "feedback": run["feedback"], "note": note}
                if "resume_evidence" in role:
                    checkpoint["evidence"] = self.tree(path, exclude=fill(role["resume_evidence"], **values))
                state["checkpoint"] = checkpoint
                self.save(state)
            if role.get("preflight"):
                self.require_ready(self.cli(path, role["preflight"], values))
            values.update(run["counts"])
            template = step["task"] if task is None else task
            for mark, tree in run.get("marks", {}).items():
                if f"{{changed_{mark}}}" in template:
                    values[f"changed_{mark}"] = self.changed_since(path, tree, {fill(item, **values) for item in self.flow.writes})
            prompt = fill(template, **values) + note
            note = run.get("shared_note", "")
            result = self.role(state, step["role"], prompt, step["node"], fill(step["text"], **values),
                               branch=branch, cwd=path, extra=self.flow.extra_fields.get(name, []),
                               fresh=step.get("fresh", False), avatar=step.get("avatar"), profile=step.get("profile"))
            move = step["on"].get(result["outcome"])
            require(move, f'El {self.flow.label(step["role"]).lower()} terminó en «{result["outcome"]}», '
                          f"que el paso {name} no admite")
            values.update(details=result["details"], summary=result["summary"])
            move = self.apply(state, path, move, result, values, run, store, branch, step["role"])
            log_name = f'{state["id"]}--{branch}' if branch else state["id"]
            record_metric(self.store / f"{log_name}.agent.jsonl", transition_at=time.time(),
                          step=name, role=step["role"], outcome=result["outcome"],
                          transition=next(kind for kind in MOVES if kind in move))
            if {"end", "parallel", "join"} & set(move):
                return move, result
            name, task = move["next"], None

    @staticmethod
    def require_ready(result):
        if not result["passed"] or result.get("record_error"):
            raise ExecutorError(result.get("record_error") or result["details"])

    def apply(self, state, path, move, result, values, run, store, branch=None, role=None):
        """Carry out a transition's side effects and return the transition to follow, its over one past a count."""
        while "verify" in move:
            # A deterministic check before the transition, such as the standard gate: on failure its else goes on
            # with the command's details as the brief.
            verify = move["verify"]
            output = self.cli(path, verify["run"], values, timeout=verify.get("timeout", 120) + 60)
            if verify["run"] == "gate" and isinstance(output, dict):
                record_metric(self.store / f'{state["id"]}.agent.jsonl', gate_at=time.time(),
                              tree=output.get("tree"), cached=output.get("cached"), actor="board",
                              record_error=output.get("record_error"))
                if output.get("record_error") or output.get("outcome") == "environment":
                    raise ExecutorError(output.get("record_error") or output["details"])
            if isinstance(output, dict) and output.get(verify["field"]) == verify["equals"]:
                move = {key: value for key, value in move.items() if key != "verify"}
                break
            details = (output.get("details", "") if isinstance(output, dict) else str(output)).strip()
            result = {**result, "outcome": verify["run"], "summary": f'`{verify["run"]}` failed',
                      "details": f'`{verify["run"]}` failed:\n{details}'}
            values.update(details=result["details"], summary=result["summary"])
            move = verify["else"]
        while True:
            if move.get("block"):
                raise Blocked(result["details"] or result["summary"], answer_options(result.get("options")))
            if "count" in move:
                counts = run["counts"]
                counts[move["count"]] = counts.get(move["count"], 0) + 1
                values.update(counts)
                if counts[move["count"]] > move["max"]:
                    if "over" in move:
                        move = move["over"]
                        continue
                    message = fill(move["limit"], max=move["max"], details=result["details"] or result["summary"])
                    raise (Blocked if move.get("blocks") else WorkflowError)(message)
            break
        repair = self.flow.repair
        if repair and move.get("next") and self.flow.steps[move["next"]]["node"] == repair["node"]:
            # A validator sent the item back: keep where it failed and the brief the repair gets, for the panel.
            run["rounds"] = run.get("rounds", 0) + 1
            with self.saving:
                state["repair_log"] = (state.get("repair_log", []) + [{
                    "at": time.time(), "round": run["rounds"],
                    "who": self.flow.label(role) if role else "", "outcome": result.get("outcome", ""),
                    "summary": result.get("summary", "").strip(), "brief": result.get("details", "").strip(),
                    "stage": state.get("running", "")}])[-20:]
        if "require" in move:
            self.check(state, path, move["require"])
        if move.get("subject") and result["subject"]:
            run["subject"], run["chosen"] = result["subject"], True
            if branch is None and role:
                state["subject_role"] = role
        with self.saving:
            if "save" in move:
                store[f'{move["save"]}_summary'] = result["summary"]
            if "append" in move:
                key = f'{move["append"]}_summary'
                store[key] = review_summary(self.flow.review, store.get(key, ""), result["summary"])
        if "write" in move:
            (path / fill(move["write"], **values)).write_text(result["details"].strip() + "\n", encoding="utf-8")
        if "keep" in move:
            values[move["keep"]] = result["details"].strip() or result["summary"].strip() or "none"
        if "mark" in move:
            # What the next validation of each named kind compares with: the worktree as this verdict saw it.
            tree = self.tree(path)
            run.setdefault("marks", {}).update(dict.fromkeys(self.flow.names(move["mark"]), tree))
        # A conditional transition goes on only for items whose index field has the value; the rest take else.
        if "when" in move and self.entry(path, state["id"]).get(move["when"]["field"]) != move["when"]["is"]:
            return self.apply(state, path, move["else"], result, values, run, store, branch, role)
        return move

    def tree(self, path, exclude=None):
        """The worktree as a Git tree, untracked files included, without touching its index."""
        with tempfile.TemporaryDirectory() as temporary:
            env = {**os.environ, "GIT_INDEX_FILE": str(Path(temporary) / "index")}
            command("git", "read-tree", "HEAD", cwd=path, env=env)
            command("git", "add", "--all", cwd=path, env=env)
            if exclude:
                command("git", "rm", "-r", "--cached", "--ignore-unmatch", "--", exclude, cwd=path, env=env)
            return command("git", "write-tree", cwd=path, env=env)

    def changed_since(self, path, tree, ignore=()):
        """The files that changed in the worktree since a tree, for the task of the next validation."""
        names = [name for name in self.git("diff", "--name-only", tree, self.tree(path), cwd=path).splitlines()
                 if name not in ignore]
        if not names:
            return "none"
        return ", ".join(names[:50]) + (f" and {len(names) - 50} more" if len(names) > 50 else "")

    def finish(self, state, move, result, run):
        parts = [result["summary"] if part == "result" else state.get(f"{part}_summary", "")
                 for part in move.get("summary", ["result"])]
        state["finish_reason"] = move.get("reason", "")
        summary = review_summary(self.flow.review, *parts) if "summary" in move else result["summary"]
        return {"stage": move["end"], "summary": summary, "subject": run["subject"]}

    # Parallel branches: each runs in its own worktree from a checkpoint of the item, and the board joins them.

    def parts(self, result, each):
        field = each["from"]
        try:
            parts = json.loads(result.get(field) or "[]")
        except ValueError as error:
            raise WorkflowError(f"«{field}» no es una lista JSON de partes: {error}") from error
        limit = min(each.get("max", MAX_BRANCHES), MAX_BRANCHES)
        require(isinstance(parts, list) and 1 <= len(parts) <= limit, f"«{field}» debe listar de 1 a {limit} partes")
        found = []
        for part in parts:
            require(isinstance(part, dict) and ID.fullmatch(str(part.get("id", ""))),
                    f"Cada parte de «{field}» necesita un id en minúsculas con guiones")
            paths = part.get("paths", [])
            require(isinstance(part.get("task", ""), str) and isinstance(paths, list)
                    and all(isinstance(item, str) for item in paths), f'Parte {part["id"]}: task y paths no válidos')
            found.append({"id": part["id"], "step": each["step"], "task": part.get("task", ""), "paths": paths})
        require(len({part["id"] for part in found}) == len(found), f"«{field}» repite ids de partes")
        return found

    def fan_out(self, state, path, node, split, result, feedback):
        """Run the branches of a parallel block, each in its own worktree, and join their changes."""
        ident = state["id"]
        if "branches" in split:
            entry = self.entry(path, ident)
            parts = [{"id": key, "step": branch["step"], "task": "", "paths": self.flow.steps[branch["step"]].get("scope", [])}
                     for key, branch in split["branches"].items()
                     if "when" not in branch or entry.get(branch["when"]["field"]) == branch["when"]["is"]]
            require(parts, f'Ninguna rama de {split["_name"]} aplica a {ident}')
        else:
            parts = self.parts(result, split["each"])
        block = {"step": split["_name"], "keys": [part["id"] for part in parts]}
        known = state.get("parallel")
        if not known or known.get("block") != block:
            self.drop_branches(state)
            known = {"block": block, "branches": {}}
        # The branches start from everything the item has so far, committed apart from its branch.
        self.git("add", "--all", cwd=path)
        tree = self.git("write-tree", cwd=path)
        checkpoint = self.git("commit-tree", tree, "-p", "HEAD", "-m", f"{ident}: before parallel work", cwd=path)
        known["checkpoint"] = checkpoint
        branches = known["branches"]
        for part in parts:
            key = part["id"]
            info = branches.get(key)
            if info and info["status"] == "done" and Path(info["path"]).is_dir():
                continue
            target, ref = self.worktrees / f"{ident}--{key}", f'{state["branch"]}--{key}'
            if not (info and Path(info["path"]).is_dir()):
                if target.exists():
                    self.git("worktree", "remove", "--force", str(target))
                self.git("worktree", "add", "-B", ref, str(target), checkpoint)
                info = {"path": str(target), "branch": ref, "base": checkpoint}
            info.update(status="running", step=part["step"], task=part["task"], paths=part["paths"],
                        node=self.flow.steps[part["step"]]["node"], started=time.time())
            for key_ in ("error", "question", "options"):
                info.pop(key_, None)
            branches[key] = info
        with self.saving:
            state["parallel"] = known
            self.record(state, "fork", node, "En paralelo: " + ", ".join(block["keys"]))
            self.save(state)
        pending = [part["id"] for part in parts if branches[part["id"]]["status"] == "running"]
        with ThreadPoolExecutor(max_workers=max(1, len(pending))) as pool:
            for future in [pool.submit(self.branch, state, key, feedback) for key in pending]:
                future.result()
        for key in block["keys"]:
            if key not in pending:
                self.seal(state, key, branches[key])
        failed = {key: info["error"] for key, info in branches.items() if info["status"] == "failed"}
        blocked = {key: info["question"] for key, info in branches.items() if info["status"] == "blocked"}
        require(not failed, "Fallaron ramas en paralelo: " + "; ".join(f"{key}: {error}" for key, error in failed.items()))
        if blocked:
            # One branch asking keeps its suggested answers; several questions need a written answer.
            options = next(iter(branches[key].get("options", []) for key in blocked)) if len(blocked) == 1 else []
            raise Blocked("\n".join(f"{key}: {question}" for key, question in blocked.items()), options)
        self.join(state, path, split, known, block["keys"])
        done = [branches[key] for key in block["keys"]]
        joined = {"summary": review_summary(self.flow.review, *(info.get("summary", "") for info in done)),
                  "details": "\n\n".join(f'{key}: {branches[key].get("details", "")}' for key in block["keys"]),
                  "subject": next((info["subject"] for info in done if info.get("subject")), ""),
                  "verdicts": {info.get("verdict", "done") for info in done}}
        with self.saving:
            if "save" in split:
                state[f'{split["save"]}_summary'] = joined["summary"]
            state.pop("parallel", None)
            self.record(state, "join", node, "Unidas: " + ", ".join(block["keys"]))
            self.save(state)
        self.drop_branches(state, known)
        return joined

    def branch(self, state, key, feedback):
        """Run one branch's chain of steps in its worktree and commit its changes there."""
        ident, info = state["id"], state["parallel"]["branches"][key]
        self.branch_threads.setdefault(ident, set()).add(threading.get_ident())
        (self.store / f"{ident}--{key}.agent.jsonl").write_text("", encoding="utf-8")
        path = Path(info["path"])
        try:
            with self.slots:
                note = (f" Part {key} of this item: {info['task']}" if info["task"] else f" Part {key} of this item.")
                if info["paths"]:
                    note += " Change only " + ", ".join(info["paths"]) + "."
                note += (" Other agents work on the other parts at the same time in their own worktrees. Leave the "
                         "item's index entry as it is: the board updates it when the parts join.")
                if feedback:
                    note += f" User feedback from the board: {feedback}"
                values = self.flow.values(ident, part=key, part_task=info["task"], details="", summary="")
                run = {"counts": {}, "subject": ""}
                head = self.git("rev-parse", "HEAD", cwd=path)
                move, result = self.chain(state, path, info["step"], None, values, note, run, info, branch=key)
                require(self.git("branch", "--show-current", cwd=path) == info["branch"]
                        and self.git("rev-parse", "HEAD", cwd=path) == head,
                        "El agente cambió de rama o hizo commit en su rama")
                self.seal(state, key, info)
                info.update(status="done", summary=result["summary"], details=result["details"], subject=run["subject"],
                            verdict=self.flow.verdict(move))
        except Blocked as question:
            info.update(status="blocked", question=str(question), options=question.options)
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            info.update(status="failed", error=str(error))
        finally:
            with self.saving:
                self.save(state)
            self.branch_threads.get(ident, set()).discard(threading.get_ident())

    def seal(self, state, key, info):
        """Check what a branch changed and commit it on the branch; the item's index entry stays the board's."""
        path, values = Path(info["path"]), self.flow.values(state["id"])
        index = values["index"]
        if self.git("diff", "--name-only", info["base"], "--", index, cwd=path) or \
                self.git("ls-files", "--others", "--exclude-standard", "--", index, cwd=path):
            self.keep_index_fields(state["id"], path, info["base"], index)
        self.git("add", "--all", cwd=path)
        files = self.git("diff", "--cached", "--no-renames", "--name-only", cwd=path).splitlines()
        require(not any(name.startswith(tuple(self.flow.protected)) for name in files),
                f"La rama {key} cambió " + ", ".join(self.flow.protected) + ", que solo cambia el cierre")
        if info["paths"]:
            outside = [name for name in files if not self.within([name], info["paths"], values)]
            require(not outside, f"La rama {key} cambió ficheros fuera de su parte: " + ", ".join(outside[:5]))
        if files:
            self.git("commit", "--no-verify", "-m", f"{state['id']}: {key}", cwd=path)
        info["head"] = self.git("rev-parse", "HEAD", cwd=path)

    def keep_index_fields(self, ident, path, base, index):
        """Keep a branch's edits to its item's other index fields; the status is the board's to set at the join."""
        before = self.entries(self.git("show", f"{base}:{index}", cwd=path))
        try:
            after = self.entries((path / index).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            after = None
        fields = self.flow.fields
        mine = lambda entries: next((entry for entry in entries if entry.get(fields["id"]) == ident), None)
        old, new = mine(before), mine(after) if isinstance(after, list) else None
        others = lambda entries: [entry for entry in entries if entry.get(fields["id"]) != ident]
        if old is None or new is None or others(before) != others(after):
            self.git("checkout", base, "--", index, cwd=path)
            return
        new[fields["status"]] = old.get(fields["status"])
        if new == old:
            self.git("checkout", base, "--", index, cwd=path)
        else:
            merged = [new if entry is mine(after) else entry for entry in after]
            (path / index).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def join(self, state, path, split, known, keys):
        """Merge the branches into the item's worktree, leaving the result as its uncommitted changes."""
        original, checkpoint = self.git("rev-parse", "HEAD", cwd=path), known["checkpoint"]
        self.git("add", "--all", cwd=path)
        require(self.git("write-tree", cwd=path) == self.git("rev-parse", f"{checkpoint}^{{tree}}", cwd=path),
                "El worktree del elemento cambió mientras trabajaban las ramas")
        values = self.flow.values(state["id"])
        union = {fill(item, **values) for item in split.get("union", [])}
        self.git("reset", "--soft", checkpoint, cwd=path)
        try:
            for key in keys:
                info = known["branches"][key]
                if info["head"] == info["base"]:
                    continue
                try:
                    self.git("merge", "--no-ff", "--no-edit", "-m", f"Join {key}", info["branch"], cwd=path)
                except WorkflowError:
                    conflicts = self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
                    if not conflicts or not set(conflicts) <= union:
                        self.git("merge", "--abort", cwd=path)
                        raise WorkflowError(f"La rama {key} choca con las anteriores en " + ", ".join(conflicts or ["?"])
                                            + ". Ajusta su worktree " + info["path"] + " y pulsa Reintentar.")
                    for name in conflicts:
                        # Append-only files keep both sides.
                        sides = [self.stage_text(path, stage, name) for stage in (2, 1, 3)]
                        with tempfile.TemporaryDirectory() as temporary:
                            files = []
                            for number, text in enumerate(sides):
                                files.append(Path(temporary) / str(number))
                                files[-1].write_text(text, encoding="utf-8")
                            merged = subprocess.run(["git", "merge-file", "-p", "--union", *map(str, files)],
                                                    capture_output=True, text=True, creationflags=BACKGROUND_FLAGS)
                        (path / name).write_text(merged.stdout, encoding="utf-8")
                        self.git("add", "--", name, cwd=path)
                    self.git("commit", "--no-edit", cwd=path)
        except WorkflowError:
            self.git("reset", "--hard", checkpoint, cwd=path)
            raise
        finally:
            self.git("reset", "--soft", original, cwd=path)
        if "status" in split:
            index = path / values["index"]
            entries = self.entries(index.read_text(encoding="utf-8"))
            for entry in entries:
                if entry.get(self.flow.fields["id"]) == state["id"]:
                    entry[self.flow.fields["status"]] = split["status"]
            index.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def stage_text(self, path, stage, name):
        try:
            return self.git("show", f":{stage}:{name}", cwd=path) + "\n"
        except WorkflowError:
            return ""

    def current_block(self, state, action):
        """Whether the item's parallel block, if any, is one the action can still run."""
        known = state.get("parallel")
        return bool(known) and known.get("block", {}).get("step") in self.flow.block_names(action)

    def drop_stale_branches(self, state, names):
        """Forget the parallel branches of a block the flow no longer runs, such as one a newer manifest replaced."""
        known = state.get("parallel")
        if not known or known.get("block", {}).get("step") in names:
            return
        try:
            self.drop_branches(state)
        except WorkflowError as error:
            print(f'{state["id"]}: {error}', file=sys.stderr, flush=True)
        state.pop("parallel", None)
        self.save(state)

    def drop_branches(self, state, known=None):
        """Remove the worktrees and branches of a parallel block that is over or replaced."""
        known = known or state.get("parallel") or {}
        for info in known.get("branches", {}).values():
            if Path(info["path"]).exists():
                self.git("worktree", "remove", "--force", info["path"])
            if self.git("branch", "--list", info["branch"]):
                self.git("branch", "-D", info["branch"])

    def check(self, state, path, item, files=()):
        """Run one check the manifest declares; return the values it records, if any."""
        values, kind = self.flow.values(state["id"]), item["type"]
        if kind == "command":
            output = self.cli(path, item["run"], values)
            for field, expected in item.get("expect", {}).items():
                require(isinstance(output, dict) and output.get(field) == expected,
                        item.get("message", f'{item["run"]}: se esperaba {field} = {expected!r}'))
            return {name: output[field] for name, field in item.get("record", {}).items()}
        if kind == "status":
            current = self.item_status(path, state["id"])
            require(current == item["status"], fill(item.get("message", "Está en «{current}»; esta revisión "
                                                                       "requiere «{status}» en {index}"),
                                                    current=current, status=item["status"], **values))
        elif kind == "accepted":
            record = fill(item["file"], **values)
            require((path / record).is_file(), f"Falta {record} (registro del validador)")
            require_accept((path / record).read_text(encoding="utf-8"))
        elif kind == "only-paths":
            require(self.within(files, item["paths"], values),
                    item.get("message", "The stage changed files outside its allowed paths"))
        return {}

    def within(self, files, paths, values):
        prefixes = tuple(fill(prefix, **values) for prefix in paths)
        return all(any(name == prefix or name.startswith(prefix) for prefix in prefixes) for name in files)

    def records(self, state):
        # Boards started before contract 3 kept the validated revision under "validation".
        return state.get("records") or ({"validation": state["validation"]} if state.get("validation") else {})

    def role(self, state, role, task, node, text, branch=None, cwd=None, extra=(), fresh=False, avatar=None,
             profile=None):
        """Run one role in its own session, resuming its previous one unless the role is fresh.

        In a parallel branch the role works in the branch's worktree with a session and a log of its own."""
        path = Path(cwd or state["path"])
        spec = self.flow.role(role)
        if not (self.flow.folder / MANIFEST).is_file():
            raise ExecutorError(f"La instalación del workflow ya no está disponible en {self.flow.folder}. "
                                "Reabre el tablero con la instalación activa.")
        name = f'{state["id"]}--{branch}' if branch else state["id"]
        session_key = f"{role}--{branch}" if branch else role
        fields = ROLE_FIELDS + tuple(extra)
        with self.saving:
            sessions = state.setdefault("sessions", {})
        previous = sessions.get(session_key) if not (spec.get("fresh") or fresh) else None
        resume = previous["id"] if previous and previous.get("uses", 0) < REUSE_LIMIT and \
            time.time() - previous.get("at", 0) < REUSE_IDLE else None
        # A resumed session keeps the model it started with: changing it would resend the whole context uncached.
        profile = (previous.get("profile") if resume and "profile" in previous else None) or profile or spec.get("profile")
        model = self.flow.model(profile, self.args.executor)
        self.model_view[name] = f'{model["model"]} · {model.get("effort", "")}'.rstrip(" ·") if model else None
        if spec.get("task_suffix"):
            task += " " + fill(spec["task_suffix"], baseline=state.get("initial_head"))
        self.roles[name] = spec["label"]
        self.avatars[name] = avatar or spec.get("avatar", "robot")
        record_activity(name, node, text, self.flow.reportable, cwd=path, step=True)
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {field: {"type": "string"} for field in fields}, "required": list(fields)}
        log = self.store / f"{name}.agent.jsonl"
        result, session = self.agent_session(state, log, lambda: execute(
            self.args.executor, role_prompt(state, role, task, bool(resume), self.flow, path,
                                            state["parallel"]["branches"][branch]["branch"] if branch else None),
            schema, path, self.args.timeout, log, f"Feature board · {name} · {role}", resume=resume, fields=fields,
            protect=self.root, model=model, deny_read=tuple(spec.get("deny_read", ())),
            max_read_lines=spec.get("max_read_lines", 0)))
        if self.closing == "now" or state["id"] in self.stopping or self.pausing.get(state["id"]) == "now":
            raise ExecutorError("La sesión se detuvo antes de aplicar su resultado")
        record_metric(log, result_at=time.time(), role=role, node=node, session=session, resumed=bool(resume))
        string_fields(result, fields)
        require(all(isinstance(result.get(field), str) for field in fields),
                f'El {spec["label"].lower()} devolvió un resultado inválido')
        result["outcome"] = result["outcome"].strip().casefold()
        raw = result["subject"].strip()
        result["subject"] = clean_subject(raw, self.flow.subject.get("pattern"))
        if raw and not result["subject"] and not branch:
            # A later valid subject or one correction request replaces it; it never replaces a valid one.
            state["rejected_subject"] = {"role": role, "subject": raw}
        require(result["outcome"] in spec["outcomes"], f'El {spec["label"].lower()} devolvió «{result["outcome"]}»')
        # A fresh role never resumes for a task, but the board keeps the last session of one that writes commit
        # subjects so it can ask it once to correct a rejected subject.
        if session and (not spec.get("fresh") or any(
                move.get("subject") for step in self.flow.steps.values() if step.get("role") == role
                for move in self.flow.moves(step))):
            uses = previous.get("uses", 0) + 1 if resume and previous.get("id") == session else 1
            with self.saving:
                sessions[session_key] = {"id": session, "uses": uses, "profile": profile, "at": time.time()}
                self.save(state)
        return result

    # Subscription quota

    def read_quota(self, log=None, start=0):
        """Refresh the executor's quota: Codex's from its rollouts, Claude's from a session's stream."""
        windows = None
        try:
            if self.args.executor == "codex":
                windows = codex_limits(self.codex_home)
            elif self.args.executor == "claude" and log is not None and log.exists():
                windows = claude_limits(log.read_text(encoding="utf-8", errors="replace")[start:], self.pause_at)
        except (OSError, ValueError):
            windows = None
        if windows:
            self.quota = {"windows": windows, "at": time.time()}
        return self.quota

    def over_quota(self):
        """(until, reason) while a quota window is at or above the threshold and has not reset yet, else None."""
        quota, now = self.quota or {}, time.time()
        for window in quota.get("windows", []):
            percent = window.get("percent")
            until = window.get("resets") or quota["at"] + PAUSE_FALLBACK
            if percent is not None and percent >= self.pause_at and until > now:
                return until, f'Cuota {window["name"]} al {percent:.0f} %'
        return None

    def wait_quota(self, state):
        """Hold an item before an agent session while the quota is over the threshold, until it resets."""
        ident = state["id"]
        self.read_quota()
        while (over := self.over_quota()) and ident not in self.resume_now:
            if self.closing == "now":
                raise WorkflowError("Detenida al cerrar el tablero")
            self.hold(ident)
            until, reason = over
            if (state.get("paused") or {}).get("until") != until:
                with self.saving:
                    state["paused"] = {"until": until, "reason": reason}
                    self.save(state)
            time.sleep(min(PAUSE_CHECK, max(0.1, until - time.time())))
            self.read_quota()
        if state.get("paused"):
            with self.saving:
                state.pop("paused", None)
                self.save(state)

    def agent_session(self, state, log, call):
        """Run one agent session behind the user's pause and the quota gate, watching the quota while it works."""
        self.hold(state["id"])
        self.wait_quota(state)
        start = len(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else 0
        done = threading.Event()
        watcher = threading.Thread(target=self.watch_quota, args=(state["id"], log, start, done), daemon=True)
        watcher.start()
        try:
            return call()
        finally:
            done.set()
            watcher.join()
            self.check_quota(state["id"], log, start)

    def watch_quota(self, ident, log, start, done):
        while not done.wait(QUOTA_POLL):
            self.check_quota(ident, log, start)

    def check_quota(self, ident, log, start):
        """Read the quota and, past the threshold, ask the user what to do with the item's running session."""
        self.read_quota(log, start)
        over = self.over_quota()
        if over and ident not in self.acknowledged and ident not in self.resume_now:
            self.notices[ident] = over[1]

    def quota_choice(self, feature, choice):
        """Let a session that crossed the threshold finish, or stop it and resume the stage after the reset."""
        require(choice in {"continue", "stop"}, "Elige dejar terminar o detener")
        require(feature in self.notices, "No hay ningún aviso de cuota para esta feature")
        if choice == "stop":
            self.stopping.add(feature)
            self.stop_agents(feature)
        else:
            self.acknowledged.add(feature)
        self.notices.pop(feature, None)

    def quota_pause(self, feature, error):
        """The pause for a stage the user stopped for the quota or that failed because it ran out, else None."""
        stopped = feature in self.stopping
        if not stopped and not LIMIT_ERROR.search(error):
            return None
        self.read_quota()
        until, reason = self.over_quota() or (time.time() + PAUSE_FALLBACK, "Cuota agotada")
        return {"until": until, "reason": ("Detenida por cuota: " if stopped else "") + reason}

    def schedule_resume(self, feature, until):
        previous = self.timers.pop(feature, None)
        if previous:
            previous.cancel()
        timer = threading.Timer(max(0, until - time.time()) + 5, self.auto_resume, [feature])
        timer.daemon = True
        self.timers[feature] = timer
        timer.start()

    def auto_resume(self, feature):
        """Retry a stage paused for the quota once the quota resets; the gate waits again if it is still over."""
        self.timers.pop(feature, None)
        if self.maintenance:
            return self.schedule_resume(feature, time.time() + 25)
        try:
            state = self.load(feature)
            if state.get("paused") and not state.get("running") and not self.closing:
                self.act(feature, "retry")
        except WorkflowError as error:
            print(f"{feature}: {error}", file=sys.stderr, flush=True)

    def stop_agents(self, feature):
        job = self.jobs.get(feature)
        if job is None or not job.running():
            return
        for ident in [self.threads.get(feature), *self.branch_threads.get(feature, ())]:
            if ident in PROCESSES:
                kill_tree(PROCESSES[ident])

    def hold(self, ident):
        """Stop the stage before an agent session when the user paused the item."""
        if ident in self.pausing:
            raise WorkflowError(MANUAL_PAUSE["reason"])

    def pause(self, feature, mode):
        """Pause an item until the user resumes it: when its agent session ends, or now by stopping the agent.

        A paused stage keeps its worktree and runs again from its last step, like a quota pause, but never on its
        own."""
        require(mode in {"step", "now"}, "Elige pausar al acabar la sesión o ya")
        with self.guard:
            state = self.load(feature)
            if not state.get("running"):
                require(state.get("paused") and not state["paused"].get("manual"), f"{feature} no está trabajando")
                timer = self.timers.pop(feature, None)
                if timer:
                    timer.cancel()
                with self.saving:
                    state["paused"] = MANUAL_PAUSE.copy()
                    self.save(state)
                return
            require(self.pausing.get(feature) != "now", f"{feature} ya se está pausando")
            self.pausing[feature] = mode
        if mode == "now":
            self.stop_agents(feature)

    def resume(self, feature, operator=False):
        """Resume an item the user paused, cancel a pause still waiting for its session, or skip the quota pause
        for this item until its stage ends."""
        state = self.load(feature)
        if state.get("running") and self.pausing.get(feature) == "step":
            self.pausing.pop(feature, None)
            return
        require(state.get("paused"), f"{feature} no está en pausa")
        if not state["paused"].get("manual"):
            self.resume_now.add(feature)
        if not state.get("running"):
            timer = self.timers.pop(feature, None)
            if timer:
                timer.cancel()
            self.act(feature, "retry", operator=operator)

    def diagnose(self, state, diagnosis):
        """Investigate and fix the last error in the worktree; the failed stage then runs again."""
        path = Path(state["path"])
        conflict = diagnosis["conflict"]
        if conflict:
            try:
                self.git("merge", "--no-edit", self.base, cwd=path)
                conflict = False
            except WorkflowError:
                pass
        steps = "\n".join(f"- {step}" for step in diagnosis["steps"]) or "- (none recorded)"
        task = (f'{DIAGNOSE_TASK}{DIAGNOSE_CONFLICT if conflict else ""}\n\nFailed stage: {state["stage"]} '
                f'({state["last"][0]}).\nError: {diagnosis["error"]}\nRecent agent steps:\n{steps}\n'
                f'Full agent event log, read only: {self.store / (state["id"] + ".agent.jsonl")}')
        # A failed diagnosis of a conflict stays a conflict, so the next one starts the merge again.
        failure = Conflict if diagnosis["conflict"] else WorkflowError
        try:
            result = self.role(state, "diagnostician", task, state.get("start_node") or self.flow.work[0],
                               "Investiga el error")
        except WorkflowError as error:
            if conflict:
                self.git("merge", "--abort", cwd=path)
            raise failure(str(error)) from error
        state["diagnosis"] = result["summary"].strip()
        if result["outcome"] != "fixed":
            # The cause is outside the diagnostician's reach: only the user can solve it.
            state["needs_user"] = True
            if conflict:
                self.git("merge", "--abort", cwd=path)
            raise failure("Diagnóstico: " + (result["details"].strip() or state["diagnosis"]))
        if conflict:
            require(not self.git("diff", "--name-only", "--diff-filter=U", cwd=path),
                    "El diagnóstico dejó conflictos sin resolver")
            self.git("commit", "--no-edit", cwd=path)
        head = self.git("rev-parse", "HEAD", cwd=path)
        require(conflict or head == state["head"], "El diagnóstico hizo commits en la rama")
        state["head"] = head
        self.save(state)

    def update_base(self, state, path):
        try:
            self.git("rebase", self.base, cwd=path)
            return
        except WorkflowError:
            self.git("rebase", "--abort", cwd=path)
        try:
            self.git("merge", "--no-edit", self.base, cwd=path)
        except WorkflowError:
            index = self.flow.items["index"]
            conflicts = self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
            if conflicts != [index]:
                self.integrate_conflict(state, path, [name for name in conflicts if name != index])
                if index not in conflicts:
                    self.git("commit", "--no-edit", cwd=path)
                    return
            versions = [self.entries(self.git("show", f":{stage}:{index}", cwd=path)) for stage in (1, 2, 3)]
            merged = merge_index(*versions, key=self.flow.fields["id"])
            (path / index).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.git("add", "--", index, cwd=path)
            self.git("commit", "--no-edit", cwd=path)

    def integrate_conflict(self, state, path, files):
        """Have the integrator resolve a merge with the principal branch left in progress; the caller commits it."""
        task = INTEGRATE_TASK.format(base=self.base, files="\n".join(f"- {name}" for name in files))
        try:
            result = self.role(state, "integrator", task, self.live_node(state)[0], "Resuelve el conflicto")
        except WorkflowError as error:
            self.git("merge", "--abort", cwd=path)
            raise Conflict(f"Conflicto al actualizar con la rama base: {error}") from error
        unresolved = [name for name in self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
                      if name in files]
        if result["outcome"] != "resolved" or unresolved:
            self.git("merge", "--abort", cwd=path)
            state["needs_user"] = True
            reason = (result["details"].strip().rstrip(".") if result["outcome"] != "resolved"
                      else f'la integración dejó sin resolver {", ".join(unresolved)}')
            end = "" if reason.endswith(("?", "!")) else "."
            raise Conflict(f"Conflicto al actualizar con la rama base: {reason}{end} Resuélvelo en el worktree y reintenta.")

    def behind(self, path):
        base = self.git("rev-parse", self.base)
        return self.git("merge-base", "HEAD", base, cwd=path) != base

    def apply_close(self, state, path):
        """Run the close the manifest declares, after checking that only the approval record changed."""
        close, values = self.flow.close, self.flow.values(state["id"], **self.records(state))
        record = fill(close["record"]["file"], **values)
        changes = self.git("status", "--porcelain", "--untracked-files=all", cwd=path).splitlines()
        require(changes in ([f" M {record}"], [f"M  {record}"]), "Record the approval in the review log before closing")
        if "verify" in close:
            verify = close["verify"]
            output = self.cli(path, verify["run"], values)
            require(output[verify["field"]] == values.get(verify["equals"]),
                    verify.get("message", "The item changed since it was validated"))
            values[verify["field"]] = output[verify["field"]]
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary) / "close.json"
            data.write_text(json.dumps({name: (path / fill(file, **values)).read_text(encoding="utf-8")
                                        for name, file in close.get("input", {}).items()}), encoding="utf-8")
            values["input"] = str(data)
            for name in close.get("run", []):
                self.cli(path, name, values)

    def advance(self, state, action, feedback, resume=False):
        path = Path(state["path"])
        previous = self.git("rev-parse", "HEAD", cwd=path)
        require(previous == state["head"], "El HEAD del worktree no coincide con el último candidato")
        require(resume or self.git("status", "--porcelain", cwd=path) == "",
                "El worktree tiene cambios sin registrar. Revísalos: Reintentar continuará con ellos.")
        spec = self.flow.actions.get(action, {})
        if spec.get("update_base") and not resume and self.behind(path):
            self.update_base(state, path)
            if spec.get("revalidate"):
                action = spec["revalidate"]
                start = self.flow.run_node(action)
                state.update(running=action, last=[action, feedback], started=time.time(), start_node=start)
                self.record(state, "start", start, f"{self.base} avanzó: se revalida antes de cerrar", action)
                self.save(state)
        agent_head = self.git("rev-parse", "HEAD", cwd=path)
        result = self.agent(state, action, feedback)
        require(self.git("branch", "--show-current", cwd=path) == state["branch"]
                and self.git("rev-parse", "HEAD", cwd=path) == agent_head,
                "Executor changed the branch or committed directly")
        stage = result["stage"]
        if stage == "integration":
            self.apply_close(state, path)
        values = self.flow.values(state["id"])
        key = self.flow.fields["id"]
        entries = self.entries((path / values["index"]).read_text(encoding="utf-8"))
        previous_entries = self.entries(self.git("show", f'{agent_head}:{values["index"]}', cwd=path))
        require([entry for entry in entries if entry.get(key) != state["id"]]
                == [entry for entry in previous_entries if entry.get(key) != state["id"]],
                "Executor changed unrelated index entries")
        self.git("add", "--all", cwd=path)
        files = self.git("diff", "--cached", "--no-renames", "--name-only", cwd=path).splitlines()
        if stage != "integration":
            require(not any(name.startswith(tuple(self.flow.protected)) for name in files),
                    "Only closing may change " + ", ".join(self.flow.protected))
        records = self.records(state)
        if stage in self.flow.gates:
            # The manifest's checks for the review stage; they may record values the close needs.
            records = {}
            for item in self.flow.checks.get(stage, []):
                records.update(self.check(state, path, item, files))
        close = self.flow.close
        if stage == "integration":
            require(not close.get("paths") or self.within(files, close["paths"], values),
                    "Closing changed files outside its allowed paths")
            require(self.item_status(path, state["id"]) == close["status"] and files
                    and not ("removes" in close and (path / fill(close["removes"], **values)).exists()),
                    "Closing did not leave the item closed")

        subject = state.get("subject", result["subject"]) if stage == "integration" else result["subject"]
        if files:
            self.git("commit", "-m", subject, cwd=path)
        if stage == "integration":
            for name in close.get("finish", []):
                self.cli(path, name, values)
        head = self.git("rev-parse", "HEAD", cwd=path)
        require(head != previous, "Executor did not produce a new candidate")
        state.pop("validation", None)
        state.update(head=head, stage=stage, subject=subject, records=records,
                     summary=result["summary"] if stage != "integration" else state.get("summary", ""))
        self.save(state)
        if stage == "integration":
            self.integrate(state)

    def integrate(self, state):
        path = Path(state["path"])
        require(self.git("rev-parse", "HEAD", cwd=path) == state["head"]
                and self.git("status", "--porcelain", cwd=path) == "",
                "El worktree cambió después del cierre")
        if self.behind(path):
            self.update_base(state, path)
        merged_from = self.git("rev-parse", self.base)
        git = self.flow.git
        if git.get("squash", True):
            # One commit per item: squash the stage commits onto the updated base.
            self.git("reset", "--soft", merged_from, cwd=path)
            self.git("commit", "-m", state["subject"], cwd=path)
            state["head"] = self.git("rev-parse", "HEAD", cwd=path)
            self.save(state)
        if git.get("integrate", True):
            checked_out = {line.split(" ", 1)[1]: Path(worktree)
                           for worktree, line in self.worktree_branches()}
            target = checked_out.get(f"refs/heads/{self.base}")
            if target is None:
                self.git("fetch", ".", f'refs/heads/{state["branch"]}:refs/heads/{self.base}')
            else:
                require(self.git("status", "--porcelain", "--untracked-files=no", cwd=target) == "",
                        f"El checkout de {self.base} tiene cambios sin commit")
                self.git("merge", "--ff-only", state["branch"], cwd=target)
            if self.args.push:
                self.git("push", "origin", self.base)
        self.git("worktree", "remove", str(path))
        self.drop_part_branches(state["branch"])
        if git.get("integrate", True):
            # `branch -d` checks against the main checkout's HEAD, which need not be the base: check the base itself.
            require(self.merged(state["branch"]), f'{state["branch"]} no está integrada en {self.base}')
            self.git("branch", "-D", state["branch"])
        # Without integration the closed branch stays for the user to publish or merge.
        state.update(stage="done", merged_from=merged_from, path=str(self.root))
        state.pop("last", None)
        self.save(state)

    def merged(self, branch):
        try:
            self.git("merge-base", "--is-ancestor", f"refs/heads/{branch}", f"refs/heads/{self.base}")
            return True
        except WorkflowError:
            return False

    def drop_part_branches(self, branch):
        """Remove the worktrees and branches of parallel parts (`<branch>--<part>`) left behind at close."""
        prefix = f"refs/heads/{branch}--"
        for worktree, line in list(self.worktree_branches()):
            if line.split(" ", 1)[1].startswith(prefix):
                self.git("worktree", "remove", "--force", worktree)
        for ref in self.git("for-each-ref", "--format=%(refname:short)", prefix + "*").splitlines():
            self.git("branch", "-D", ref)

    def worktree_branches(self):
        worktree = None
        for line in self.git("worktree", "list", "--porcelain").splitlines():
            if line.startswith("worktree "):
                worktree = line[len("worktree "):]
            elif line.startswith("branch ") and worktree:
                yield worktree, line

    def archive(self, feature):
        state = self.load(feature)
        require(state["stage"] == "done", "Solo se puede quitar del tablero lo que ya está cerrado")
        self.state_path(feature).unlink()
        (self.activity / f"{feature}.json").unlink(missing_ok=True)


class Bot:
    """The board's operator: a chat with an agent of the board's executor that investigates and fixes what blocks
    the board, from its state files to the machine's tools, at the access level the user picks.

    Each conversation keeps one executor session in <store>/bot/<id>.json, with its event stream, which records
    every command, in <id>.agent.jsonl. A turn above read-only puts the board in maintenance."""

    def __init__(self, board):
        self.board = board
        self.folder = board.store / "bot"
        self.lock = threading.RLock()
        self.worker = None
        self.ident = None
        self.offset = 0
        self.stopped = False
        self.steps = (None, [])

    def path(self, conversation, suffix=".json"):
        return self.folder / f"{conversation}{suffix}"

    def current(self):
        ident = (read_json(self.folder / "current.json") or {}).get("id")
        chat = read_json(self.path(ident)) if ident else None
        return chat or {"id": time.strftime("%Y%m%d-%H%M%S"), "level": "board", "session": None, "messages": [],
                        "request": None}

    def save(self, chat):
        self.folder.mkdir(parents=True, exist_ok=True)
        write_json(self.path(chat["id"]), chat)
        write_json(self.folder / "current.json", {"id": chat["id"]})

    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def view(self):
        chat = self.current()
        return {"id": chat["id"], "level": chat["level"], "messages": chat["messages"][-60:],
                "request": chat.get("request"), "busy": self.busy(), "steps": self.live_steps(chat) if self.busy() else []}

    def live_steps(self, chat):
        """What the agent did this turn, from its event stream."""
        log = self.path(chat["id"], ".agent.jsonl")
        try:
            size = log.stat().st_size
        except OSError:
            return []
        if self.steps[0] != (log, size):
            with log.open("rb") as handle:
                handle.seek(self.offset)
                text = handle.read().decode("utf-8", "replace")
            now, roles = time.time(), {}
            items = [item for event in json_lines(text)
                     for item in parse_agent_line(self.board.args.executor, event, now, roles)]
            self.steps = ((log, size), [item["what"] for item in items][-12:])
        return self.steps[1]

    def send(self, text, level, feature=""):
        """Start a turn with the user's message at the conversation's access level."""
        require(text.strip(), "Escribe qué te pasa con el tablero")
        require(level in BOT_LEVELS, "Nivel de permisos desconocido")
        with self.lock:
            require(not self.busy(), "El operador todavía está trabajando")
            chat = self.current()
            if chat.get("request"):
                chat["messages"].append({"who": "note", "text": "Permiso no concedido", "at": time.time()})
                chat["request"] = None
            chat["level"] = level
            chat["messages"].append({"who": "user", "text": text.strip(), "at": time.time(), "level": level,
                                     "feature": feature or None})
            self.start(chat, self.prompt(chat, text.strip(), level, feature), level)

    def answer(self, allow):
        """Allow the access the operator asked for during one turn, or turn it down."""
        with self.lock:
            require(not self.busy(), "El operador todavía está trabajando")
            chat = self.current()
            request = chat.get("request")
            require(request, "El operador no ha pedido ningún permiso")
            chat["request"] = None
            label = "Permitido esta vez" if allow else "Permiso no concedido"
            chat["messages"].append({"who": "note", "text": f'{label}: {request["action"]}', "at": time.time()})
            if not allow:
                return self.save(chat)
            task = (f'The user allowed this change for this turn only: {request["action"]}\n'
                    "Make it now, check that it worked and report.")
            self.start(chat, self.prompt(chat, task, request["level"], "", user=False), request["level"])

    def new(self):
        with self.lock:
            require(not self.busy(), "El operador todavía está trabajando")
            chat = self.current()
            chat.update(id=time.strftime("%Y%m%d-%H%M%S"), session=None, messages=[], request=None, level="board")
            self.save(chat)

    def stop(self):
        require(self.busy(), "El operador no está trabajando")
        self.stopped = True
        process = PROCESSES.get(self.ident)
        if process:
            kill_tree(process)

    def start(self, chat, prompt, level):
        self.save(chat)
        log = self.path(chat["id"], ".agent.jsonl")
        self.offset = log.stat().st_size if log.exists() else 0
        self.steps = (None, [])
        self.worker = threading.Thread(target=self.turn, args=(chat["id"], prompt, level), daemon=True)
        self.worker.start()

    def turn(self, ident, prompt, level):
        board = self.board
        self.ident, self.stopped = threading.get_ident(), False
        board.maintenance = level != "read"
        log = self.path(ident, ".agent.jsonl")
        dirs = [board.root, board.worktrees, Path(git_common(board.root))]
        try:
            chat = read_json(self.path(ident))
            result, session = execute(board.args.executor, prompt, {
                "type": "object", "additionalProperties": False, "required": list(BOT_FIELDS),
                "properties": {field: {"type": "string"} for field in BOT_FIELDS}},
                board.root, board.args.timeout, log, "Feature board · operador", resume=chat.get("session"),
                fields=BOT_FIELDS, access={"level": level, "dirs": dirs})
            string_fields(result, BOT_FIELDS)
            require(all(isinstance(result.get(field), str) for field in BOT_FIELDS), "El operador devolvió un resultado inválido")
            chat = read_json(self.path(ident))
            chat["session"] = session
            chat["messages"].append({"who": "bot", "text": result["reply"].strip(), "at": time.time(), "level": level})
            wanted = result["level"].strip().casefold()
            if wanted in BOT_LEVELS and BOT_LEVELS.index(wanted) > BOT_LEVELS.index(level) and result["action"].strip():
                chat["request"] = {"level": wanted, "action": result["action"].strip()}
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            chat = read_json(self.path(ident))
            chat["messages"].append({"who": "note" if self.stopped else "error", "at": time.time(),
                                     "text": "Detenido por ti" if self.stopped else str(error)})
        finally:
            board.maintenance = False
            with self.lock:
                self.save(chat)
            self.reschedule()

    def reschedule(self):
        """Give back the quota pauses that waited for the maintenance their timers."""
        board = self.board
        for state in board.states():
            paused = state.get("paused") or {}
            if paused.get("until") and not state.get("running") and state["id"] not in board.timers:
                board.schedule_resume(state["id"], paused["until"])

    def prompt(self, chat, text, level, feature, user=True):
        """The turn's prompt: the rules on the first turn, the board as it is now and the user's message."""
        board = self.board
        parts = []
        if not chat.get("session"):
            parts.append(BOT_RULES)
            environment = board.root / "ENVIRONMENT.md"
            parts.append(
                f"Project: {board.root} (principal branch {board.base}); worktrees: {board.worktrees}; executor: "
                f"{board.args.executor}; machine: {platform.platform()}."
                + (f" The project's required tools are in {environment}." if environment.exists() else "")
                + f" The board keeps each item's state in {board.store}/<id>.json and its agent event stream in "
                f"{board.store}/<id>.agent.jsonl. Never edit the state file of an item that is working: pause it "
                "first.")
            if board.url:
                parts.append(
                    f"The board's API is at {board.url}, with the headers X-Board-Token: {board.token} and "
                    "X-Board-Operator: 1: GET /api/state; POST /api/features/<id>/retry, /diagnose, /resume and "
                    '/pause with the JSON body {"feedback": "now"} or {"feedback": "step"}.')
        parts.append(BOT_ACCESS[level] + " " + BOT_ESCALATE)
        items = [f'- {item["id"]}: {item["status"]} at {item["node"]}' + (f' ({item["detail"]})' if item["detail"] else "")
                 for item in board.snapshot()["features"]]
        parts.append("Items on the board now:\n" + ("\n".join(items) or "none"))
        if feature and ID.fullmatch(feature) and board.state_path(feature).exists():
            state = board.load(feature)
            parts.append(
                f'The user is looking at {feature}: worktree {state["path"]}, branch {state["branch"]}, stage '
                f'{state["stage"]}, state file {board.state_path(feature)}, agent log {board.store / f"{feature}.agent.jsonl"}.'
                + (f' Error: {state["error"]}' if state.get("error") else "")
                + (f' Last diagnosis: {state["diagnosis"]}' if state.get("diagnosis") else ""))
        parts.append(("User: " if user else "") + text)
        return "\n\n".join(parts)


def handler(board, token):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else (
                json.dumps(body, ensure_ascii=False) if kind == "application/json" else body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", kind if kind.startswith("image/") else f"{kind}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def authorized(self, url, header=False):
            # Changes need the header: the query token also reaches the prototype page the board runs in a frame.
            supplied = self.headers.get("X-Board-Token", "") if header else (
                parse_qs(url.query).get("t", [""])[0] or self.headers.get("X-Board-Token", ""))
            return secrets.compare_digest(supplied, token)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/api/ping":
                return self.reply(200, {"ok": True})
            if not self.authorized(url):
                return self.reply(403, {"error": "Token no válido"})
            try:
                if url.path == "/":
                    return self.reply(200, PAGE.read_bytes(), "text/html")
                if url.path == "/api/state":
                    return self.reply(200, board.snapshot())
                if url.path == "/api/events":
                    return self.events()
                match = re.fullmatch(r"/api/features/([a-z0-9-]+)/artifacts/([a-z0-9-]+)(?:/(.+))?", url.path)
                if match and ID.fullmatch(match[1]):
                    state = board.load(match[1])
                    if match[3]:
                        image = board.asset(state, match[2], unquote(match[3]))
                        return self.reply(200, image.read_bytes(), IMAGES[image.suffix.lower()])
                    file, _ = board.artifact(state, match[2])
                    require(file is not None, "No existe ese documento")
                    kind = "text/html" if file.suffix == ".html" else "text/plain"
                    return self.reply(200, file.read_bytes(), kind)
                if re.fullmatch(r"/api/features/[a-z0-9-]+/diff", url.path):
                    ident = url.path.split("/")[3]
                    return self.reply(200, board.diff(ident), "text/plain")
                return self.reply(404, {"error": "No encontrado"})
            except (WorkflowError, OSError, ValueError) as error:
                return self.reply(409, {"error": str(error)})

        def do_POST(self):
            url = urlparse(self.path)
            if not self.authorized(url, header=True):
                return self.reply(403, {"error": "Token no válido"})
            match = re.fullmatch(r"/api/features/([a-z0-9-]+)/(start|approve|revise|answer|retry|diagnose|archive|resume|pause|quota|try|untry)", url.path)
            bot = re.fullmatch(r"/api/bot/(send|answer|new|stop)", url.path)
            operator = self.headers.get("X-Board-Operator") == "1"
            if url.path != "/api/close" and not bot and (not match or not ID.fullmatch(match[1])):
                return self.reply(404, {"error": "No encontrado"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if url.path == "/api/close":
                    board.close(str(payload.get("mode", "idle")))
                elif bot and bot[1] == "send":
                    board.bot.send(str(payload.get("text", "")), str(payload.get("level", "board")),
                                   str(payload.get("feature") or ""))
                elif bot and bot[1] == "answer":
                    board.bot.answer(bool(payload.get("allow")))
                elif bot and bot[1] == "new":
                    board.bot.new()
                elif bot:
                    board.bot.stop()
                elif match[2] == "archive":
                    board.archive(match[1])
                elif match[2] == "resume":
                    board.resume(match[1], operator)
                elif match[2] == "pause":
                    board.pause(match[1], str(payload.get("feedback", "")))
                elif match[2] == "try":
                    board.try_app(match[1], str(payload.get("feedback", "")))
                elif match[2] == "untry":
                    board.stop_try(match[1])
                elif match[2] == "quota":
                    board.quota_choice(match[1], str(payload.get("feedback", "")))
                else:
                    board.act(match[1], match[2], str(payload.get("feedback", "")), operator=operator)
                return self.reply(200, board.snapshot())
            except (WorkflowError, OSError, ValueError) as error:
                return self.reply(409, {"error": str(error)})

        def events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last, beat = None, time.monotonic()
            try:
                while True:
                    current = json.dumps(board.snapshot(), ensure_ascii=False)
                    if current != last:
                        self.wfile.write(f"data: {current}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        last, beat = current, time.monotonic()
                    elif time.monotonic() - beat > 15:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        beat = time.monotonic()
                    time.sleep(0.5)
            except (BrokenPipeError, ConnectionResetError):
                return

    return Handler


def alive(info):
    if not info:
        return False
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{info["port"]}/api/ping', timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def board_url(info):
    return f'http://127.0.0.1:{info["port"]}/?t={info["token"]}'


def serve(args):
    board = Board(args)
    info_path = board.store / "board.json"
    require(not alive(read_json(info_path)), "El tablero ya está en marcha")
    board.recover()
    token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(board, token))
    server.daemon_threads = True
    info = {"pid": os.getpid(), "port": server.server_address[1], "token": token,
            "base": board.base, "executor": args.executor, "workflow": str(board.flow.folder), "root": str(board.root)}
    write_json(info_path, info)
    board.url, board.token = f'http://127.0.0.1:{info["port"]}', token
    board.on_close = lambda: threading.Thread(target=server.shutdown).start()
    signal.signal(signal.SIGTERM, lambda *_: board.close("now"))

    def watch_agents():
        while True:
            time.sleep(2)
            for state in board.states():
                try:
                    board.refresh_feed(state)
                except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                    print(f'{state["id"]}: {error}', file=sys.stderr, flush=True)
    threading.Thread(target=watch_agents, daemon=True).start()
    print(f"Board at {board_url(info)}", flush=True)
    try:
        server.serve_forever()
    finally:
        board.stop_trials()
        if read_json(info_path, {}).get("pid") == os.getpid():
            info_path.unlink(missing_ok=True)
        board.pool.shutdown(wait=False, cancel_futures=True)


def open_board(args):
    root = Path(command("git", "rev-parse", "--show-toplevel", cwd=Path.cwd()))
    store = git_store(root)
    info_path = store / "board.json"
    info = read_json(info_path)
    if alive(info):
        settings = {"base": args.base, "executor": args.executor, "workflow": str(args.workflow.resolve())}
        changed = {key: info[key] for key, value in settings.items() if value and info.get(key) != value}
        if changed:
            print(f"Board already running with {changed}; stop it to change settings.", flush=True)
    else:
        log = store / "board.log"
        options = ["--base", args.base or default_base(), "--executor", args.executor or "codex", "--jobs", str(args.jobs), "--agents", str(args.agents),
                   "--timeout", str(args.timeout), "--pause-at", str(args.pause_at), "--port", str(args.port),
                   "--workflow", str(args.workflow.resolve())]
        if args.worktrees:
            options += ["--worktrees", str(args.worktrees.resolve())]
        if args.models:
            options += ["--models", str(args.models.resolve())]
        if args.push:
            options.append("--push")
        platform = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                    if os.name == "nt" else {"start_new_session": True})
        info_path.unlink(missing_ok=True)
        with log.open("ab") as output:
            process = subprocess.Popen([sys.executable, "-u", str(SCRIPT), *options, "serve"], cwd=root,
                                       stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, **platform)
        deadline = time.monotonic() + 10
        while True:
            require(process.poll() is None, f"The board exited during startup. Log: {log}")
            info = read_json(info_path)
            if info and info.get("pid") == process.pid and alive(info):
                break
            require(time.monotonic() < deadline, f"The board did not start. Log: {log}")
            time.sleep(0.1)
    url = board_url(info)
    if args.browser:
        webbrowser.open(url)
    print(json.dumps({"url": url, "pid": info["pid"], "log": str(store / "board.log")}), flush=True)


def stop_board():
    store = git_store(Path.cwd())
    info = read_json(store / "board.json")
    if not alive(info):
        print("The board is not running.", flush=True)
        return
    request = urllib.request.Request(
        f'http://127.0.0.1:{info["port"]}/api/close', data=json.dumps({"mode": "now"}).encode(), method="POST",
        headers={"X-Board-Token": info["token"], "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=10).close()
    except OSError:
        # The board may close before it finishes answering; only force it if it is still up.
        if alive(info):
            try:
                os.kill(info["pid"], signal.SIGTERM)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + 15
    while alive(info) and time.monotonic() < deadline:
        time.sleep(0.2)
    print(f'Stopped board PID {info["pid"]}.', flush=True)


def record_activity(feature, node, text, nodes, cwd=None, step=False):
    """Record where an item's work is. step: the board itself started a step there, which outranks any guess."""
    require(ACTIVITY_ID.fullmatch(feature), "Invalid item ID")
    require(node in nodes, "Report the node of the work in progress: " + ", ".join(nodes))
    path = activity_dir(cwd or Path.cwd()) / f"{feature}.json"
    entry = {"node": node, "text": text[:160], "at": time.time(), **({"step": True} if step else {})}
    log = (read_json(path, {}) or {}).get("log", [])[-199:] + [entry]
    write_json(path, {**entry, "log": log})


def default_base():
    for name in ("develop", "main", "master"):
        result = subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"],
            creationflags=BACKGROUND_FLAGS,
        )
        if result.returncode == 0:
            return name
    return "main"


def main():
    parser = argparse.ArgumentParser(description="Run the feature board for a workflow skill")
    parser.add_argument("--workflow", type=Path, help="Folder of the skill that publishes the board manifest, such as feature-flow (required to open)")
    parser.add_argument("--base", help="Principal branch (default: develop, main or master)")
    parser.add_argument("--worktrees", type=Path)
    parser.add_argument("--executor", choices=("codex", "claude", "opencode"), help="Default: codex")
    parser.add_argument("--push", action="store_true", help="Push the principal branch after integrating")
    parser.add_argument("--jobs", type=int, default=0,
                        help="Most stages running at once across the board; 0, the default, runs every item at once")
    parser.add_argument("--agents", type=int, default=4, help="Parallel branches running at once on the board")
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--models", type=Path,
                        help="JSON file that replaces model profiles of the manifest, with its models shape")
    parser.add_argument("--pause-at", type=int, default=PAUSE_AT,
                        help="Pause agent sessions while the executor's quota is at or above this percent")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--browser", action="store_true", help="Also open the board in the system browser")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("open")
    actions.add_parser("serve")
    actions.add_parser("stop")
    activity = actions.add_parser("activity")
    activity.add_argument("feature")
    activity.add_argument("node")
    activity.add_argument("text")
    args = parser.parse_args()
    if args.action == "activity":
        folder = args.workflow or (read_json(git_store(Path.cwd()) / "board.json") or {}).get("workflow")
        require(folder, "Pass --workflow or open the board first")
        return record_activity(args.feature, args.node, args.text, Flow(folder).reportable)
    if args.action == "stop":
        return stop_board()
    if args.base:
        command("git", "check-ref-format", "--branch", args.base, cwd=Path.cwd())
    require(args.jobs >= 0 and min(args.agents, args.timeout) > 0 and args.port >= 0, "Limits must be positive")
    require(args.workflow, "Pass --workflow with the folder of the skill that publishes the board manifest")
    Flow(args.workflow)
    if args.action == "open":
        return open_board(args)
    args.base = args.base or default_base()
    args.executor = args.executor or "codex"
    return serve(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
        sys.exit(str(error))
