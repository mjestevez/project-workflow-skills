import argparse
from datetime import date
import hashlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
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
# The board runs the flow that Project Workflow's feature-flow skill publishes in this manifest.
MANIFEST = "assets/workflow.json"
CONTRACT = 1
NODE_KINDS = {"rest", "work", "gate"}
BACKGROUND_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SUBJECT = re.compile(r"[a-z]+\([a-z0-9][a-z0-9._/-]*\): [^\r\n]+\Z")
RESULT_FIELDS = ("stage", "summary", "subject")
INDEX = "docs/features/feature_list.json"
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
NODES = ("propuesta", "delta", "boceto", "plan", "implementacion", "validacion", "revision", "cierre")
RUN_NODE = {
    "plan": "delta", "design:revise": "delta", "design:approve": "plan",
    "implementation:revise": "implementacion", "refresh": "validacion",
    "implementation:approve": "cierre", "integrate": "cierre",
}
# Nodes an agent may report, and the furthest node each stage can reach. Gates belong to the user.
WORK_NODES = ("delta", "plan", "implementacion", "validacion", "cierre")
REPAIR_ACTIONS = {"design:approve", "implementation:revise", "refresh"}
RUN_END = {
    "plan": "delta", "design:revise": "delta", "design:approve": "validacion",
    "implementation:revise": "validacion", "refresh": "validacion",
    "implementation:approve": "cierre", "integrate": "cierre",
}
STATUS_NODE = {"specified": "implementacion", "in_progress": "implementacion",
               "implemented": "validacion", "done": "cierre"}
QUIET_AFTER = 300
CHILD_POLL = 8
REST_NODE = {"new": "propuesta", "design": "boceto", "implementation": "revision",
             "integration": "cierre", "done": "cierre"}
ALLOWED = {
    "plan": {"design"}, "design:revise": {"design"},
    "design:approve": {"design", "implementation"}, "implementation:revise": {"design", "implementation"},
    "implementation:approve": {"integration"}, "refresh": {"design", "implementation"},
}
# The board runs each role in its own agent session. Planner and implementer sessions are resumed
# across stages, so a revision or repair does not reload the feature; the validator is always fresh.
ROLE_SKILLS = {"planner": "feature-delta", "implementer": "feature-implementer", "validator": "feature-validator"}
ROLE_WHO = {"planner": "Planner", "implementer": "Implementador", "validator": "Validador",
            "diagnostician": "Diagnóstico"}
ROLE_OUTCOMES = {"planner": {"design", "planned", "amended", "blocked"}, "implementer": {"implemented", "replan", "blocked"},
                 "validator": {"accept", "revise", "block"}, "diagnostician": {"fixed", "blocked"}}
# Roles that always start a fresh session: they judge or investigate without the previous context.
FRESH_ROLES = {"validator", "diagnostician"}
# Diagnoses in a row for one feature before the user has to look at the error.
MAX_DIAGNOSES = 2
ROLE_FIELDS = ("outcome", "summary", "subject", "details")
REUSE_LIMIT = 4
MAX_REPAIRS = 3
MAX_AMENDMENTS = 3
# The final review joins the sections the validator, planner and implementer return, in this order.
REVIEW_SECTIONS = ("Qué cambia para el usuario", "Criterios de aceptación", "Qué se ha hecho a nivel técnico",
                   "Decisiones del plan", "Decisiones de implementación", "Validación", "Cómo probarlo")
BOARD_RULES = (
    "You run noninteractively for the feature board. The user reviews and approves on the board, which replaces "
    "interactive dialogs and confirmation questions: if a user decision is needed, return outcome blocked with the "
    "question in Spanish in details. Work only in this worktree, on its feature branch: it is where the feature "
    "belongs, not a wrong branch, and the main checkout and other worktrees are off limits. Never commit, switch "
    "branches or integrate, and do not edit docs/specs/: the board owns Git and closing. Leave checked changes in "
    "the worktree."
)
SUBJECT_RULE = ("a one-line English Conventional Commit subject with a required functional scope, "
                "`type(scope): summary` with lowercase type and scope, for example "
                "`feat(history): show saved games per profile`; the scope names the affected functionality, not the "
                "feature ID")
ROLE_RESULTS = {
    "planner": "outcome: design (stopped at the contract gate), planned (plan.md complete and status specified), "
               "amended (delta adjusted without changing the agreed behavior and recorded with revision --amend) or "
               "blocked. summary: when design, Spanish Markdown for the user's review: client summary, acceptance "
               "criteria, decisions and open points; when planned or amended, a `### Decisiones del plan` section "
               "listing the decisions taken, each with its reason. subject: " + SUBJECT_RULE + ". details: the question when blocked, otherwise empty.",
    "implementer": "outcome: implemented (status implemented, evidence in progress.md), replan (the delta must change: "
                   "you never edit feature.md; details has the proposed change, its reason and the options, and "
                   "application code is left as it is for it) or blocked. summary: Spanish "
                   "Markdown covering the whole feature so far, not only this round, in these sections: "
                   "`### Qué se ha hecho a nivel técnico` (components, files and approach), `### Decisiones de "
                   "implementación` (decisions and deviations from the plan, each with its reason) and `### Cómo "
                   "probarlo` (command, route and steps). subject: " + SUBJECT_RULE + ". details: the reason when replanning or the question when blocked.",
    "validator": "outcome: accept, revise or block. summary: on accept, Spanish Markdown for the user's final "
                 "review in these sections: `### Qué cambia para el usuario` (what was actually built, in plain words, "
                 "and any difference from the confirmed client summary), `### Criterios de aceptación` (each "
                 "criterion with its result) and `### Validación` (verdict, checks rerun and evidence). "
                 "subject: empty. details: on accept, the validation record for validation.md following the rubric "
                 "template with exactly one `- Verdict: accept` line; on revise, the repair brief; on block, the "
                 "blocker.",
    "diagnostician": "outcome: fixed (the cause is solved in this worktree and the stage can run again) or blocked "
                     "(the cause is outside your reach). summary: Spanish Markdown with the cause, the evidence and "
                     "what you changed. subject: empty. details: when blocked, in Spanish, what the user has to do.",
}
DIAGNOSE_TASK = (
    "The board's last stage of this feature failed and the user asked you to investigate and fix it before the board "
    "runs the stage again. Find the root cause from the error, the recent agent steps, the feature documents and the "
    "worktree, and fix it here when it is in the feature's code, documents or the worktree's state: leave the worktree "
    "ready for the failed stage to run again, with checked changes and nothing half done. Do not do the stage's work "
    "itself. When the cause is outside this worktree (the executor CLI, its authentication, the network, the "
    "board itself or the main checkout), change nothing and return blocked with what the user has to do.")
DIAGNOSE_CONFLICT = (
    " The error is a conflict updating the feature with the principal branch: the board has started that merge again "
    "and left it in progress. Resolve every conflicted file keeping both sides' intent, check the result and stage "
    "the files with git add; this is the only Git command you may run that changes the repository. The board "
    "commits the merge.")
PLAN_TASK = ("Prepare the delta and the client summary and, for visible UI changes, the sketch in "
             "docs/features/<id>/sketch.html (self-contained, no external requests) or sketch.md; the board shows it. "
             "Stop at the contract gate and record the pending review in progress.md.")
FINISH_TASK = ("The user approved the contract and the sketch on the board; the approval of the contract revision is "
               "already recorded. Record the approved sketch and its decisions in plan.md, complete the technical "
               "plan and set the status to specified.")
IMPLEMENT_TASK = ("Implement the feature following plan.md and set the status to implemented. For visible changes, "
                  "save screenshots of the real implementation in docs/features/<id>/screenshots/ (PNG, JPEG or WebP) "
                  "and record the preview route and steps in progress.md.")
VALIDATE_TASK = "Validate the feature against its contract and return your verdict."


def later(first, second):
    return first if NODES.index(first) >= NODES.index(second) else second


def clamp(action, start, node):
    if node not in WORK_NODES:
        return start
    end = RUN_END.get(action, "cierre")
    node = later(node, start)
    return node if NODES.index(node) <= NODES.index(end) else later(end, start)


def walk(action, start, events):
    """Replay a stage's reported activity and observed statuses into the nodes it went through."""
    node, steps, repairs, validated = start, [], 0, False
    for event in events:
        if "status" in event:
            validated = validated or event["status"] == "implemented"
            repair = event["status"] == "in_progress" and validated
            target, text = STATUS_NODE.get(event["status"]), ""
        else:
            repair = event.get("node") == "reparacion"
            target, text = event.get("node"), event.get("text", "")
        if repair and action in REPAIR_ACTIONS and node == "validacion":
            repairs += 1
            validated = False
            node = "implementacion"
            steps.append({"at": event["at"], "event": "repair", "node": node, "kind": "back", "repair": repairs,
                          "reason": f"Reparación {repairs}: el validador pidió cambios" + (f" · {text}" if text else "")})
            continue
        moved = clamp(action, node, target)
        if moved != node:
            node = moved
            steps.append({"at": event["at"], "event": "progress", "node": node, "kind": "forward", "reason": text})
    return node, steps, repairs


def entry_kind(previous, node):
    return "back" if previous and NODES.index(node) < NODES.index(previous) else "forward"


class WorkflowError(Exception):
    pass


class Blocked(WorkflowError):
    pass


class Conflict(WorkflowError):
    """Updating the feature branch with the principal branch conflicts beyond the feature index."""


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


def command(*args, cwd, stdin=None, timeout=120):
    result = subprocess.run(
        args, cwd=cwd, input=stdin, capture_output=True, encoding="utf-8",
        errors="replace", timeout=timeout, creationflags=BACKGROUND_FLAGS,
    )
    require(result.returncode == 0, f"{args[0]} {args[1]}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout.rstrip("\r\n")


def merge_index(base, local, incoming):
    maps = [{entry["id"]: entry for entry in version} for version in (base, local, incoming)]
    merged = []
    for ident in dict.fromkeys(ident for version in maps for ident in version):
        ancestor, ours, theirs = (version.get(ident) for version in maps)
        require(ours == ancestor or theirs == ancestor or ours == theirs,
                f"Concurrent changes to feature index entry {ident}")
        entry = theirs if ours == ancestor else ours
        if entry is not None:
            merged.append(entry)
    return merged


def parse_result(text, fields=RESULT_FIELDS):
    decoder = json.JSONDecoder()
    for start in reversed([index for index, char in enumerate(text) if char == "{"]):
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and set(fields) <= value.keys():
            return value
    raise WorkflowError("Executor did not return a result object")


# Executor processes by the thread that runs them, so the board can stop them when it closes.
PROCESSES = {}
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


def stream(args, cwd, timeout, log, stdin=None, env=None):
    """Run an executor and stream its output into log so the board can follow the agent live."""
    log.parent.mkdir(parents=True, exist_ok=True)
    start = len(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else 0
    # Some executors (OpenCode) take their directory from PWD, which Popen's cwd leaves pointing at the board.
    env = {**(env if env is not None else os.environ), "PWD": str(Path(cwd).resolve())}
    with log.open("a", encoding="utf-8") as output, tempfile.TemporaryFile("w+", encoding="utf-8") as errors:
        process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                   stdout=output, stderr=errors, encoding="utf-8", errors="replace", env=env, **GROUP)
        PROCESSES[threading.get_ident()] = process
        try:
            process.communicate(stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            process.wait()
            raise WorkflowError(f"{args[0]}: la etapa superó {timeout} s")
        finally:
            PROCESSES.pop(threading.get_ident(), None)
        errors.seek(0)
        require(process.returncode == 0, f"{args[0]} {args[1]}: {errors.read().strip()[-2000:]}")
    return log.read_text(encoding="utf-8", errors="replace")[start:]


def json_lines(text):
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            yield value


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


def edit_rule(folder):
    """Claude Code permission rule matching every file under an absolute folder."""
    posix = Path(folder).as_posix()
    if re.match(r"^[A-Za-z]:", posix):
        posix = f"/{posix[0].lower()}{posix[2:]}"
    return f"Edit(/{posix.rstrip('/')}/**)"


def opencode_environment(protect):
    """Deny the main checkout to OpenCode: it counts as an external directory of the worktree session."""
    if not protect:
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
    external = permission.get("external_directory")
    external = external if isinstance(external, dict) else {"*": external} if external else {}
    external[os.path.join(str(Path(protect).resolve()), "*")] = "deny"
    config["permission"] = {**permission, "external_directory": external}
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
    return env


def execute(executor, prompt, schema, path, timeout, log, title="Feature board", resume=None, fields=RESULT_FIELDS,
            protect=None):
    """Run one agent session, new or resumed, and return its result object and session ID.

    protect: the main checkout, kept out of reach of the session. The Codex sandbox only lets it write in its
    worktree and the temporary directory; Claude and OpenCode get permission rules that deny the main checkout."""
    if executor == "codex":
        with tempfile.TemporaryDirectory() as temporary:
            schema_file = Path(temporary) / "schema.json"
            answer = Path(temporary) / "answer.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            output_args = ["--json", "--output-schema", str(schema_file), "--output-last-message", str(answer)]
            args = (["resume", *output_args, "-c", 'sandbox_mode="workspace-write"', resume, "-"] if resume
                    else [*output_args, "--sandbox", "workspace-write", "-"])
            output = stream(["codex", "--ask-for-approval", "never", "exec", *args],
                            path, timeout, log, stdin=prompt, env=codex_environment())
            session = next((event["thread_id"] for event in json_lines(output)
                            if event.get("type") == "thread.started" and event.get("thread_id")), resume)
            return json.loads(answer.read_text(encoding="utf-8")), session
    prompt += "\nEnd your reply with only the result as a JSON object with the string fields " \
              + ", ".join(fields) + "."
    if executor == "claude":
        session = resume or str(uuid.uuid4())
        # A deny rule on the main checkout would also block a worktree nested inside it.
        nested = protect and Path(path).resolve().is_relative_to(Path(protect).resolve())
        guard = (["--settings", json.dumps({"permissions": {"deny": [edit_rule(protect)]}})]
                 if protect and not nested else [])
        output = stream(["claude", "-p", "--permission-mode", "auto", *guard, "--output-format", "stream-json",
                         "--verbose",
                         "--json-schema", json.dumps(schema), "--resume" if resume else "--session-id", session],
                        path, timeout, log, stdin=prompt)
        result = [event for event in json_lines(output) if event.get("type") == "result"]
        require(result, "claude -p: no result")
        require(not result[-1].get("is_error"), f'claude -p: {result[-1].get("result", "")}')
        structured = result[-1].get("structured_output")
        value = structured if isinstance(structured, dict) else parse_result(result[-1].get("result", ""), fields)
        return value, result[-1].get("session_id") or session
    # A standalone server, because the shared background service ignores this process's configuration.
    output = stream(["opencode", "run", "--standalone", "--auto", "--format", "json", "--title", title,
                     *(["--session", resume] if resume else []), prompt], path, timeout, log,
                    env=opencode_environment(protect))
    events = list(json_lines(output))
    texts = [event["part"].get("text", "") for event in events
             if event.get("type") == "text" and isinstance(event.get("part"), dict)]
    session = next((event["sessionID"] for event in events if event.get("sessionID")), resume)
    return parse_result("\n".join(texts) or output, fields), session


def review_summary(*parts):
    """Join role summaries into one review: known sections in REVIEW_SECTIONS order, the rest after them."""
    found, extra = {}, []
    for part in parts:
        pieces = re.split(r"(?m)^#{2,3}[ \t]+", (part or "").strip())
        if pieces[0].strip():
            extra.append(pieces[0].strip())
        for piece in pieces[1:]:
            title, _, body = piece.partition("\n")
            title, body = title.strip(), body.strip()
            key = next((name for name in REVIEW_SECTIONS if name.casefold() == title.casefold()), None)
            if key:
                found.setdefault(key, []).append(body)
            elif body:
                extra.append(f"### {title}\n\n{body}")
    known = [f"### {name}\n\n" + "\n\n".join(found[name]) for name in REVIEW_SECTIONS if name in found]
    return "\n\n".join(known + extra)


def clean_subject(value):
    """The subject without surrounding quotes or backticks, or empty when it is not a valid one."""
    value = (value or "").strip().strip("`'\"").strip()
    return value if SUBJECT.fullmatch(value) else ""


def load_workflow(folder):
    """Read the flow manifest published by the feature-flow skill in folder and check the board can run it."""
    folder = Path(folder).resolve()
    require((folder / "scripts/workflow.py").is_file(), f"{folder} is not the feature-flow skill: missing scripts/workflow.py")
    path = folder / MANIFEST
    require(path.is_file(), f"Missing {path}: update the Project Workflow plugin")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    require(manifest.get("contract") == CONTRACT,
            f'{path} uses contract {manifest.get("contract")} and this board supports {CONTRACT}: update both plugins')
    nodes = manifest.get("nodes")
    require(isinstance(nodes, list) and all(isinstance(node, dict) and isinstance(node.get("id"), str)
                                            and isinstance(node.get("label"), str) and isinstance(node.get("icon"), str)
                                            and node.get("kind") in NODE_KINDS for node in nodes),
            f"{path}: each node needs id, label, icon and a kind in {sorted(NODE_KINDS)}")
    require(tuple(node["id"] for node in nodes) == NODES
            and tuple(node["id"] for node in nodes if node["kind"] == "work") == WORK_NODES,
            f"{path}: the nodes do not match the flow this board runs ({', '.join(NODES)})")
    return folder, manifest


def role_prompt(state, role, task, resumed, skills):
    if resumed:
        head = f'Continue as the {role} of feature {state["id"]}.'
    else:
        head = (f'Read {skills / ROLE_SKILLS[role] / "SKILL.md"} and act' if role in ROLE_SKILLS else "Act") \
            + f' as the {role} of feature {state["id"]} in this worktree.'
    head += f' The worktree is {state["path"]}, on branch {state["branch"]}.'
    return (f"{head} {BOARD_RULES}\n\nTask: {task.replace('<id>', state['id'])}\n\n"
            f"Return these string fields. {ROLE_RESULTS[role]}")


# Agent activity: the executors' event streams, normalized into short Spanish steps.

ROLES = (("diagnos", "Diagnóstico", None), ("valid", "Validador", "validacion"), ("implement", "Implementador", "implementacion"),
         ("planner", "Planner", "delta"), ("feature-delta", "Planner", "delta"), ("plan", "Planner", "delta"))
CHILD = re.compile(r"(ses_[A-Za-z0-9]{12,})")


def role_of(text):
    lowered = text.lower()
    for key, who, node in ROLES:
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


def parse_agent_line(executor, event, now, roles):
    """Translate one line of an executor's event stream into board steps."""
    steps = []
    if executor == "opencode":
        part = event.get("part") if isinstance(event.get("part"), dict) else {}
        at = event.get("timestamp", now * 1000) / 1000
        if event.get("type") == "tool_use":
            state = part.get("state") or {}
            data = state.get("input") or {}
            if part.get("tool") in {"subagent", "task"}:
                who, node = role_of(f'{data.get("description", "")} {data.get("prompt", "")[:400]}')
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
                        role = role_of(f'{data.get("subagent_type", "")} {data.get("description", "")} {data.get("prompt", "")[:400]}')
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
        self.flow, self.manifest = load_workflow(args.workflow)
        self.worktrees = (args.worktrees or self.root.parent / f"{self.root.name}-worktrees").resolve()
        self.locks = {}
        self.jobs = {}
        self.guard = threading.Lock()
        self.status_seen = {}
        self.pulses = {}
        self.feeds = {}
        self.roles = {}
        self.threads = {}
        self.closing = None
        self.on_close = None
        self.pool = ThreadPoolExecutor(max_workers=args.jobs)

    def git(self, *args, cwd=None):
        return command("git", *args, cwd=cwd or self.root)

    def workflow(self, path, *args):
        return command(sys.executable, str(self.flow / "scripts/workflow.py"), *args, cwd=path)

    def state_path(self, feature):
        return self.store / f"{feature}.json"

    def load(self, feature):
        state = read_json(self.state_path(feature))
        require(state is not None, f"Feature {feature} is not on the board")
        return state

    def save(self, state):
        write_json(self.state_path(state["id"]), state)

    def states(self):
        return [state for path in sorted(self.store.glob("*.json")) if path.name != "board.json"
                for state in [read_json(path)] if state]

    def index(self):
        try:
            return json.loads(self.git("show", f"{self.base}:{INDEX}"))
        except (WorkflowError, ValueError):
            return []

    def recover(self):
        for state in self.states():
            if state.get("running"):
                state["error"] = "El tablero se detuvo mientras esta etapa estaba en marcha."
                state["halt_node"] = self.live_node(state)[0]
                state.pop("running", None)
                self.save(state)

    # Snapshot for the page

    def snapshot(self):
        states = {state["id"]: state for state in self.states()}
        entries = self.index()
        done = {entry["id"] for entry in entries if entry.get("status") == "done"}
        features = []
        for entry in entries:
            if entry["id"] in states or entry.get("status") != "draft":
                continue
            missing = [dep for dep in entry.get("depends_on", []) if dep not in done]
            features.append({"id": entry["id"], "title": entry.get("title", entry["id"]),
                             "node": "propuesta", "status": "waiting" if missing else "ready",
                             "detail": "Depende de " + ", ".join(missing) if missing else ""})
        titles = {entry["id"]: entry.get("title", entry["id"]) for entry in entries}
        for state in states.values():
            running = state.get("running")
            quiet, editing = 0, None
            if running:
                node, detail = self.live_node(state)
                status = "working"
                quiet = int(time.time() - self.last_news(state))
                touched = [item for item in self.pulse(state) if item[1] >= state.get("started", 0)]
                if touched:
                    latest = max(touched, key=lambda item: item[1])
                    editing = {"file": Path(latest[0]).name, "at": latest[1], "changed": len(self.pulse(state))}
            else:
                node = self.rest_node(state)
                if state.get("error"):
                    status, detail = "error", state["error"]
                elif state.get("blocked"):
                    status, detail = "blocked", state["blocked"]
                elif state["stage"] == "done":
                    status, detail = "done", ""
                elif state["stage"] in {"design", "implementation"}:
                    status, detail = "approval", ""
                else:
                    status, detail = "idle", ""
            features.append({
                "id": state["id"], "title": titles.get(state["id"], state.get("title", state["id"])),
                "node": node, "status": status, "detail": detail, "stage": state["stage"],
                "summary": state.get("summary", ""), "branch": state["branch"],
                "diagnosis": state.get("diagnosis", ""), "diagnoses_left": MAX_DIAGNOSES - state.get("diagnoses", 0),
                "sketch": self.sketch(state) is not None, "screenshots": [shot.name for shot in self.screenshots(state)],
                "updated": state.get("updated", 0),
                "trail": self.trail(state), **self.returned(state),
                "quiet": quiet // 60 if quiet >= QUIET_AFTER else 0, "repairs": self.repairs(state), "editing": editing,
                **self.agent_view(state),
            })
        by_id = {entry["id"]: entry for entry in entries}
        for feature in features:
            feature["depends_on"] = [
                {"id": dep, "title": by_id.get(dep, {}).get("title", dep), "done": dep in done}
                for dep in by_id.get(feature["id"], {}).get("depends_on", [])]
            feature["blocks"] = [entry["id"] for entry in entries
                                 if feature["id"] in entry.get("depends_on", []) and entry.get("status") != "done"]
        return {"base": self.base, "executor": self.args.executor, "nodes": self.manifest["nodes"], "features": features,
                "closing": self.closing}

    def activity_of(self, feature):
        return read_json(self.activity / f"{feature}.json", {})

    def live_node(self, state):
        live = self.live(state)
        return live["node"], live["text"]

    def live(self, state):
        # Within a stage the board only moves forward, except for implementer-validator repairs.
        started = state.get("started", 0)
        self.observe_status(state)
        node, _, repairs = walk(state["running"], state.get("start_node") or RUN_NODE[state["running"]],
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
        events = [dict(item) for item in statuses + activity if start <= item["at"] < end]
        if state.get("running") and end == float("inf"):
            events += [{"at": item["at"], "node": item["node"], "text": item["what"]}
                       for item in self.feed(state)["steps"] if item["node"] and item["at"] >= start]
            # Code edits during the running stage mean implementation has started.
            code = [mtime for path, mtime in self.pulse(state) if not path.startswith("docs/") and mtime >= start]
            if code:
                events.append({"at": min(code), "node": "implementacion", "text": ""})
        return sorted(events, key=lambda item: item["at"])

    def feed(self, state):
        feed = self.feeds.get(state["id"])
        if not feed or feed["started"] != state.get("started", 0):
            feed = self.feeds[state["id"]] = {"started": state.get("started", 0), "offset": 0, "steps": [],
                                              "children": {}, "roles": {}, "polled": 0, "validated": False}
        return feed

    def refresh_feed(self, state):
        """Read what the agent has done since the last check: its event stream and its subagents."""
        if not state.get("running"):
            return
        feed = self.feed(state)
        log = self.store / f'{state["id"]}.agent.jsonl'
        try:
            if log.stat().st_mtime >= feed["started"]:
                with log.open("rb") as handle:
                    handle.seek(feed["offset"])
                    chunk = handle.read()
                end = chunk.rfind(b"\n") + 1
                feed["offset"] += end
                now = time.time()
                for event in json_lines(chunk[:end].decode("utf-8", "replace")):
                    for item in parse_agent_line(self.args.executor, event, now, feed["roles"]):
                        # Each role runs in its own session: its top-level steps belong to that role.
                        if item["who"] in {"Orquestador", "Agente"} and state["id"] in self.roles:
                            item["who"] = self.roles[state["id"]]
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
        # A new implementer after a validator in the same stage is a repair round.
        if item["node"] == "implementacion" and feed["validated"]:
            item["node"], feed["validated"] = "reparacion", False
        elif item["node"] == "validacion":
            feed["validated"] = True
        if item.get("child"):
            feed["children"].setdefault(item["child"]["id"], {"who": item["child"]["who"], "seen": item["at"]})
        feed["steps"].append(item)
        del feed["steps"][:-300]

    def agent_view(self, state):
        feed = self.feeds.get(state["id"])
        steps = [{"at": item["at"], "who": item["who"], "what": item["what"]} for item in (feed or {}).get("steps", [])]
        return {"agent": steps[-1] if steps and state.get("running") else None, "feed": steps[-40:]}

    def pulse(self, state):
        """Changed files in the feature worktree with their modification times, cached briefly."""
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

    def worktree_status(self, state):
        index = Path(state.get("path", "")) / INDEX
        try:
            entries = json.loads(index.read_text(encoding="utf-8"))
            entry = next((item for item in entries if item.get("id") == state["id"]), {})
            return entry.get("status"), index.stat().st_mtime
        except (OSError, ValueError):
            return None

    def resume_node(self, state, action, node):
        # A resumed stage starts where the worktree already is, not where the stage began.
        status = self.worktree_status(state)
        if status and status[0] in STATUS_NODE:
            node = clamp(action, node, STATUS_NODE[status[0]])
        if any(not path.startswith("docs/") for path, _ in self.pulse(state)):
            node = clamp(action, node, "implementacion")
        return node

    def last_news(self, state):
        # Latest sign of life of a running stage: reported activity or edits in the worktree.
        started = state.get("started", 0)
        times = [started, self.activity_of(state["id"]).get("at", 0), *(mtime for _, mtime in self.pulse(state)),
                 *(item["at"] for item in self.feed(state)["steps"][-1:])]
        root = Path(state.get("path", ""))
        for path in [root / INDEX, *(root / f'docs/features/{state["id"]}').glob("*")]:
            try:
                times.append(path.stat().st_mtime)
            except OSError:
                pass
        return max(times)

    def rest_node(self, state):
        if (state.get("error") or state.get("blocked")) and state.get("halt_node"):
            return state["halt_node"]
        return REST_NODE[state["stage"]]

    def shown_node(self, state):
        return self.live_node(state)[0] if state.get("running") else self.rest_node(state)

    def record(self, state, event, node, reason="", action=None):
        history = state.setdefault("history", [])
        previous = history[-1]["node"] if history else None
        if event == "start" and history:
            previous = self.rest_node(state)
        history.append({"at": time.time(), "event": event, "node": node, "action": action,
                        "kind": entry_kind(previous, node), "reason": reason[:200]})
        del history[:-80]

    def trail(self, state):
        history = state.get("history", [])
        events = []
        for position, item in enumerate(history):
            events.append(dict(item))
            if item["event"] == "start":
                end = history[position + 1]["at"] if position + 1 < len(history) else float("inf")
                events += walk(item.get("action"), item["node"], self.job_events(state, item["at"], end))[1]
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
        return walk(start.get("action"), start["node"], self.job_events(state, start["at"], end))[2]

    def returned(self, state):
        history = state.get("history", [])
        if history and history[-1]["kind"] == "back":
            return {"returned": True, "reason": history[-1]["reason"]}
        return {"returned": False, "reason": ""}

    def sketch(self, state):
        # The sketch only serves the design gate; the final review shows the real result.
        if state["stage"] not in {"new", "design"} or not state.get("path"):
            return None
        folder = Path(state["path"]) / f'docs/features/{state["id"]}'
        return next((folder / name for name in ("sketch.html", "sketch.md") if (folder / name).is_file()), None)

    def screenshots(self, state):
        if state["stage"] != "implementation" or not state.get("path"):
            return []
        folder = Path(state["path"]) / f'docs/features/{state["id"]}/screenshots'
        if not folder.is_dir():
            return []
        return sorted(shot for shot in folder.iterdir()
                      if shot.is_file() and not shot.is_symlink() and shot.suffix.lower() in IMAGES)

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
            for feature, ident in list(self.threads.items()):
                if ident in PROCESSES:
                    kill_tree(PROCESSES[ident])
        threading.Thread(target=self.finish_closing, daemon=True).start()

    def finish_closing(self):
        while self.closing and self.busy():
            time.sleep(0.3)
        if self.closing and self.on_close:
            self.on_close()

    def act(self, feature, action, feedback=""):
        require(not self.closing, "El tablero se está cerrando")
        with self.guard:
            task = self.jobs.get(feature)
            require(task is None or task.done(), "La feature ya está trabajando")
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
            reason = {"approve": "", "start": "", "retry": "Reintento", "diagnose": "Diagnóstico del error", "revise": "Cambios pedidos: " + feedback,
                      "answer": "Respuesta: " + feedback}.get(action, "")
            node = RUN_NODE[job[0]]
            if action in {"answer", "retry", "diagnose"}:
                node = self.resume_node(state, job[0], state.get("halt_node") or node)
            self.record(state, "start", node, reason, job[0])
            state.update(running=job[0], started=time.time(), last=[job[0], job[1]], start_node=node)
            for key in ("error", "blocked", "halt_node", "conflict"):
                state.pop(key, None)
            if action not in {"retry", "diagnose"}:
                state.pop("diagnosis", None)
            self.save(state)
            self.jobs[feature] = self.pool.submit(self.run, feature, *job)

    def next_job(self, state, action, feedback):
        stage = state["stage"]
        if action == "retry":
            require(state.get("error") and state.get("last"), "No hay nada que reintentar")
            if state["stage"] == "integration":
                return ("integrate", "", False)
            last, previous = state["last"]
            return (last, previous, True)
        if action == "answer":
            require(state.get("blocked") and state.get("last") and feedback.strip(), "Escribe una respuesta")
            last, previous = state["last"]
            return (last, f'{previous}\nPregunta: {state["blocked"]}\nRespuesta: {feedback}'.strip(), True)
        require(stage in {"design", "implementation"} and not state.get("error") and not state.get("blocked"),
                "La feature no está esperando una revisión")
        require(action in {"approve", "revise"}, "Acción desconocida")
        require(action == "approve" or feedback.strip(), "Describe los cambios que pides")
        return (f"{stage}:{action}", feedback, False)

    def register(self, feature):
        require(ID.fullmatch(feature), "Invalid feature ID")
        require(not self.state_path(feature).exists(), "La feature ya está en el tablero")
        index = {entry["id"]: entry for entry in self.index()}
        require(feature in index and index[feature]["status"] == "draft",
                f"Registra la feature como draft en {self.base} antes de iniciarla")
        require(all(index.get(dep, {}).get("status") == "done" for dep in index[feature]["depends_on"]),
                "La feature tiene dependencias sin terminar")
        branch = f"feature/{feature}"
        path = self.worktrees / feature
        path.parent.mkdir(parents=True, exist_ok=True)
        self.git("worktree", "add", "-b", branch, str(path), self.base)
        head = self.git("rev-parse", "HEAD", cwd=path)
        self.save({"id": feature, "title": index[feature].get("title", feature), "path": str(path),
                   "branch": branch, "stage": "new", "base": self.base, "initial_head": head, "head": head})

    def run(self, feature, action, feedback, resume, diagnosis=None):
        lock = self.locks.setdefault(feature, threading.Lock())
        self.threads[feature] = threading.get_ident()
        with lock:
            state = self.load(feature)
            try:
                if diagnosis:
                    self.diagnose(state, diagnosis)
                if action == "integrate":
                    self.integrate(state)
                else:
                    self.advance(state, action, feedback, resume)
                node = REST_NODE[state["stage"]]
                replanned = state["stage"] == "design" and action not in {"plan", "design:revise"}
                previous = self.live_node(state)[0]
                state.setdefault("history", []).append({
                    "at": time.time(), "event": "finish", "node": node, "kind": entry_kind(previous, node),
                    "reason": "Vuelve a planificar: cambia el comportamiento acordado" if replanned else ""})
                state.pop("diagnoses", None)
            except Blocked as question:
                state["blocked"] = str(question)
                state["halt_node"] = self.live_node(state)[0]
            except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                state["error"] = str(error)
                state["conflict"] = isinstance(error, Conflict)
                if self.closing == "now":
                    state["error"] = ("Detenida al cerrar el tablero. Su trabajo sigue en el worktree: "
                                      "Reintentar lo continúa.")
                state["halt_node"] = self.live_node(state)[0]
                print(f"{feature}: {error}", file=sys.stderr, flush=True)
            self.observe_status(state)
            state["status_log"] = (state.get("status_log", []) + self.status_seen.pop(feature, []))[-100:]
            state.pop("running", None)
            state["updated"] = time.time()
            self.save(state)

    def agent(self, state, action, feedback):
        log = self.store / f'{state["id"]}.agent.jsonl'
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("", encoding="utf-8")
        result = self.stage(state, action, feedback)
        require(result["stage"] in ALLOWED[action], "Executor returned an unexpected stage")
        if not SUBJECT.fullmatch(result["subject"]):
            result["subject"] = self.fix_subject(state)
        state.pop("rejected_subject", None)
        return result

    def fix_subject(self, state):
        """Ask the role that wrote the stage's commit subject, once, to correct it."""
        rejected = state.get("rejected_subject") or {}
        sessions = state.get("sessions", {})
        role = rejected.get("role") or ("implementer" if "implementer" in sessions else "planner")
        bad = rejected.get("subject", "")
        message = f"Asunto de commit no válido: «{bad}»" if bad else "El agente no devolvió asunto de commit"
        require(role in sessions, message)
        prompt = (f"The board rejected the commit subject {bad!r}" if bad else "You returned no commit subject") + \
            f". Return only the corrected subject: {SUBJECT_RULE}. Do not change any file."
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"subject": {"type": "string"}}, "required": ["subject"]}
        try:
            result, _ = execute(self.args.executor, prompt, schema, Path(state["path"]), self.args.timeout,
                                self.store / f'{state["id"]}.agent.jsonl', f'Feature board · {state["id"]} · {role}',
                                resume=sessions[role]["id"], fields=("subject",), protect=self.root)
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            raise WorkflowError(f"{message}. No se pudo pedir la corrección: {error}") from error
        subject = clean_subject(result.get("subject") if isinstance(result, dict) else "")
        require(subject, f'{message}; la corrección tampoco es válida: «{(result or {}).get("subject", "")}»')
        return subject

    def stage(self, state, action, feedback):
        """Run the roles of one stage: planner, implementer and a fresh validator, with the repair loop."""
        ident, path = state["id"], Path(state["path"])
        note = f" User feedback from the board: {feedback}" if feedback else ""
        if action == "implementation:approve":
            with (path / f"docs/features/{ident}/progress.md").open("a", encoding="utf-8") as output:
                output.write(f"\n- Implementation approved on the board ({date.today()}): `{state['head']}`\n")
            return {"stage": "integration", "summary": state.get("summary", ""), "subject": state.get("subject", "")}
        if action == "plan":
            return self.proposal(state, self.role(state, "planner", PLAN_TASK + note))
        if action == "design:revise":
            return self.proposal(state, self.role(state, "planner", (
                "The user asked for changes to the proposal. Revise the delta, client summary and sketch as "
                "applicable and stop again at the contract gate." + note)))
        status = self.feature_status(path, ident)
        subject = state.get("subject", "")
        if action == "design:approve":
            revision = json.loads(self.workflow(path, "revision", ident))["revision"]
            self.workflow(path, "revision", ident, "--confirm", revision)
            if status == "draft":
                planned = self.role(state, "planner", FINISH_TASK + note, "plan", "Completa el plan técnico")
                if planned["outcome"] != "planned":
                    return self.proposal(state, planned)
                state["plan_summary"] = planned["summary"]
                subject = planned["subject"] or subject
            task = None if status == "implemented" else IMPLEMENT_TASK
            return self.build(state, task, subject)
        if action == "implementation:revise":
            return self.build(state, (
                "The user reviewed the implementation and asked for changes. Apply the in-scope adjustments, update "
                "the evidence and screenshots and set the status to implemented again. If they change the agreed "
                "behavior or the approved design, return replan instead." + note), subject)
        return self.build(state, None, subject, (
            "The principal branch moved and was merged into this worktree. Recheck the feature against the "
            "updated base with current evidence."))

    def feature_status(self, path, ident):
        entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
        return next((entry.get("status") for entry in entries if entry.get("id") == ident), None)

    def proposal(self, state, result):
        if result["outcome"] == "blocked":
            raise Blocked(result["details"] or result["summary"])
        require(result["outcome"] == "design", f'El planner terminó en «{result["outcome"]}» sin volver a la propuesta')
        return {"stage": "design", "summary": result["summary"], "subject": result["subject"]}

    def build(self, state, task, subject, check=VALIDATE_TASK):
        repairs = amendments = 0
        while True:
            if task:
                done = self.role(state, "implementer", task, "reparacion" if repairs else "implementacion",
                                 f"Repara: ronda {repairs}" if repairs else "Implementa la feature")
                if done["outcome"] == "blocked":
                    raise Blocked(done["details"] or done["summary"])
                if done["outcome"] == "replan":
                    amendments += 1
                    require(amendments <= MAX_AMENDMENTS, f"El delta cambió más de {MAX_AMENDMENTS} veces en una etapa")
                    change = self.role(state, "planner", (
                        f'The implementer needs the delta to change: {done["details"]} Check the current diff and '
                        "follow the skill's delta changes during implementation: amend it yourself when it keeps the "
                        "agreed behavior, or revise the delta, client summary and sketch and stop again at the "
                        "contract gate when it changes that behavior or needs a user decision."),
                        "delta", "Revisa el cambio del delta")
                    if change["outcome"] != "amended":
                        return self.proposal(state, change)
                    require(json.loads(self.workflow(Path(state["path"]), "revision", state["id"]))["confirmed"],
                            "El planner modificó el delta sin registrar la enmienda con revision --amend")
                    state["plan_summary"] = review_summary(state.get("plan_summary", ""), change["summary"])
                    task = ("The planner amended the delta without changing the agreed behavior: "
                            f'{change["summary"]} Continue the implementation and set the status to implemented.')
                    continue
                subject = done["subject"] or subject
                state["build_summary"] = done["summary"]
            verdict = self.role(state, "validator", check, "validacion", "Valida de forma independiente")
            if verdict["outcome"] == "accept":
                record = Path(state["path"]) / f'docs/features/{state["id"]}/validation.md'
                record.write_text(verdict["details"].strip() + "\n", encoding="utf-8")
                summary = review_summary(verdict["summary"], state.get("plan_summary", ""),
                                         state.get("build_summary", ""))
                return {"stage": "implementation", "summary": summary, "subject": subject}
            if verdict["outcome"] == "block":
                raise Blocked(verdict["details"] or verdict["summary"])
            repairs += 1
            if repairs > MAX_REPAIRS:
                raise Blocked(f"El validador sigue pidiendo cambios tras {MAX_REPAIRS} reparaciones: "
                              + (verdict["details"] or verdict["summary"]))
            task = ("The independent validator returned revise. Apply this repair brief and set the status to "
                    f'implemented again: {verdict["details"]}')
            check = VALIDATE_TASK

    def role(self, state, role, task, node="delta", text="Prepara el delta y el boceto"):
        """Run one role in its own session, resuming the planner's or implementer's previous one."""
        path = Path(state["path"])
        sessions = state.setdefault("sessions", {})
        previous = sessions.get(role) if role not in FRESH_ROLES else None
        resume = previous["id"] if previous and previous.get("uses", 0) < REUSE_LIMIT else None
        if role == "validator":
            task += (" Judge it independently: you did not implement it. The task baseline is commit "
                     f'{state.get("initial_head")}.')
        self.roles[state["id"]] = ROLE_WHO[role]
        record_activity(state["id"], node, text, cwd=path)
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {field: {"type": "string"} for field in ROLE_FIELDS}, "required": list(ROLE_FIELDS)}
        result, session = execute(self.args.executor, role_prompt(state, role, task, bool(resume), self.flow.parent), schema, path,
                                  self.args.timeout, self.store / f'{state["id"]}.agent.jsonl',
                                  f'Feature board · {state["id"]} · {role}', resume=resume, fields=ROLE_FIELDS,
                                  protect=self.root)
        require(all(isinstance(result.get(field), str) for field in ROLE_FIELDS),
                f"El {ROLE_WHO[role].lower()} devolvió un resultado inválido")
        result["outcome"] = result["outcome"].strip().casefold()
        raw = result["subject"].strip()
        result["subject"] = clean_subject(raw)
        if raw and not result["subject"]:
            # A later valid subject or one correction request replaces it; it never replaces a valid one.
            state["rejected_subject"] = {"role": role, "subject": raw}
        require(result["outcome"] in ROLE_OUTCOMES[role],
                f'El {ROLE_WHO[role].lower()} devolvió «{result["outcome"]}»')
        if role not in FRESH_ROLES and session:
            uses = previous.get("uses", 0) + 1 if resume and previous.get("id") == session else 1
            sessions[role] = {"id": session, "uses": uses}
            self.save(state)
        return result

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
            result = self.role(state, "diagnostician", task, state.get("start_node") or "delta",
                               "Investiga el error")
        except WorkflowError as error:
            if conflict:
                self.git("merge", "--abort", cwd=path)
            raise failure(str(error)) from error
        state["diagnosis"] = result["summary"].strip()
        if result["outcome"] != "fixed":
            if conflict:
                self.git("merge", "--abort", cwd=path)
            raise failure("Diagnóstico: " + (result["details"].strip() or state["diagnosis"]))
        if conflict:
            require(not self.git("diff", "--name-only", "--diff-filter=U", cwd=path),
                    "El diagnóstico dejó conflictos sin resolver")
            self.git("commit", "--no-edit", cwd=path)
        head = self.git("rev-parse", "HEAD", cwd=path)
        require(conflict or head == state["head"], "El diagnóstico hizo commits en la rama de la feature")
        state["head"] = head
        self.save(state)

    def update_base(self, path):
        try:
            self.git("rebase", self.base, cwd=path)
            return
        except WorkflowError:
            self.git("rebase", "--abort", cwd=path)
        try:
            self.git("merge", "--no-edit", self.base, cwd=path)
        except WorkflowError:
            conflicts = self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
            if conflicts != [INDEX]:
                self.git("merge", "--abort", cwd=path)
                raise Conflict("Conflicto al actualizar con la rama base. Resuélvelo en el worktree y reintenta, "
                               "o pide el diagnóstico.")
            versions = [json.loads(self.git("show", f":{stage}:{INDEX}", cwd=path)) for stage in (1, 2, 3)]
            (path / INDEX).write_text(json.dumps(merge_index(*versions), ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
            self.git("add", "--", INDEX, cwd=path)
            self.git("commit", "--no-edit", cwd=path)

    def behind(self, path):
        base = self.git("rev-parse", self.base)
        return self.git("merge-base", "HEAD", base, cwd=path) != base

    def apply_close(self, state, path):
        ident = state["id"]
        folder = f"docs/features/{ident}"
        changes = self.git("status", "--porcelain", "--untracked-files=all", cwd=path).splitlines()
        require(changes in ([f" M {folder}/progress.md"], [f"M  {folder}/progress.md"]),
                "Record the approval in the review log before closing")
        revision = json.loads(self.workflow(path, "check-delta", ident))["revision"]
        require(revision == state["validation"], "Contract or specs changed since validation")
        validation = (path / folder / "validation.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary) / "close.json"
            data.write_text(json.dumps({"validation": validation}), encoding="utf-8")
            options = ("--approved-revision", revision, "--input", str(data))
            self.workflow(path, "close", ident, "--check", *options)
            self.workflow(path, "close", ident, "--apply", *options)

    def advance(self, state, action, feedback, resume=False):
        path = Path(state["path"])
        previous = self.git("rev-parse", "HEAD", cwd=path)
        require(previous == state["head"], "El HEAD del worktree no coincide con el último candidato")
        require(resume or self.git("status", "--porcelain", cwd=path) == "",
                "El worktree tiene cambios sin registrar. Revísalos: Reintentar continuará con ellos.")
        if action in {"refresh", "implementation:approve", "implementation:revise"} and not resume \
                and self.behind(path):
            self.update_base(path)
            if action == "implementation:approve":
                action = "refresh"
                state.update(running=action, started=time.time(), start_node=RUN_NODE[action])
                self.record(state, "start", RUN_NODE[action],
                            f"{self.base} avanzó: se revalida antes de cerrar", action)
                self.save(state)
        agent_head = self.git("rev-parse", "HEAD", cwd=path)
        result = self.agent(state, action, feedback)
        require(self.git("branch", "--show-current", cwd=path) == state["branch"]
                and self.git("rev-parse", "HEAD", cwd=path) == agent_head,
                "Executor changed the branch or committed directly")
        stage = result["stage"]
        if stage == "integration":
            self.apply_close(state, path)
        entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
        current = next((entry for entry in entries if entry["id"] == state["id"]), {})
        previous_entries = json.loads(self.git("show", f"{agent_head}:{INDEX}", cwd=path))
        require([entry for entry in entries if entry["id"] != state["id"]]
                == [entry for entry in previous_entries if entry["id"] != state["id"]],
                "Executor changed unrelated feature entries")
        validation = state.get("validation")
        if stage in {"design", "implementation"}:
            delta = json.loads(self.workflow(path, "check-delta", state["id"]))
            validation = delta["revision"] if stage == "implementation" else None
        if stage == "implementation":
            require(current.get("status") == "implemented",
                    f'La feature está en «{current.get("status")}»; la revisión de implementación requiere '
                    f'«implemented» en {INDEX}')
            review = f'docs/features/{state["id"]}/validation.md'
            require((path / review).is_file(), f"Falta {review} (registro del validador)")
            require_accept((path / review).read_text(encoding="utf-8"))
            require(json.loads(self.workflow(path, "revision", state["id"]))["confirmed"],
                    "The implementation contract has no current approval")
        self.git("add", "--all", cwd=path)
        files = self.git("diff", "--cached", "--no-renames", "--name-only", cwd=path).splitlines()
        if stage == "integration":
            prefixes = (f'docs/features/{state["id"]}/', f'docs/features/archive/{state["id"]}/', "docs/specs/")
            require(all(name == INDEX or name.startswith(prefixes) for name in files),
                    "Closing changed files outside the feature and specs")
            require(current.get("status") == "done" and files
                    and not (path / f'docs/features/{state["id"]}').exists(),
                    "Closing did not archive the feature")
        else:
            require(not any(name.startswith("docs/specs/") for name in files), "Only closing may update specs")
        if stage == "design":
            folder = f'docs/features/{state["id"]}/'
            require(all(name == INDEX or name.startswith(folder) for name in files),
                    "Design review may only change the selected feature's planning artifacts")
        subject = state.get("subject", result["subject"]) if stage == "integration" else result["subject"]
        if files:
            self.git("commit", "-m", subject, cwd=path)
        if stage == "integration":
            self.workflow(path, "close", state["id"], "--finish")
        head = self.git("rev-parse", "HEAD", cwd=path)
        require(head != previous, "Executor did not produce a new candidate")
        state.update(head=head, stage=stage, subject=subject, validation=validation,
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
            self.update_base(path)
        merged_from = self.git("rev-parse", self.base)
        # One commit per feature: squash the stage commits onto the updated base.
        self.git("reset", "--soft", merged_from, cwd=path)
        self.git("commit", "-m", state["subject"], cwd=path)
        state["head"] = self.git("rev-parse", "HEAD", cwd=path)
        self.save(state)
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
        self.git("branch", "-d", state["branch"])
        state.update(stage="done", merged_from=merged_from, path=str(self.root))
        state.pop("last", None)
        self.save(state)

    def worktree_branches(self):
        worktree = None
        for line in self.git("worktree", "list", "--porcelain").splitlines():
            if line.startswith("worktree "):
                worktree = line[len("worktree "):]
            elif line.startswith("branch ") and worktree:
                yield worktree, line

    def archive(self, feature):
        state = self.load(feature)
        require(state["stage"] == "done", "Solo se pueden quitar features cerradas")
        self.state_path(feature).unlink()
        (self.activity / f"{feature}.json").unlink(missing_ok=True)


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

        def authorized(self, url):
            supplied = parse_qs(url.query).get("t", [""])[0] or self.headers.get("X-Board-Token", "")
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
                shot = re.fullmatch(r"/api/features/([a-z0-9-]+)/screenshots/([^/]+)", url.path)
                if shot and ID.fullmatch(shot[1]):
                    image = next((item for item in board.screenshots(board.load(shot[1])) if item.name == unquote(shot[2])), None)
                    require(image is not None, "No existe esa captura")
                    return self.reply(200, image.read_bytes(), IMAGES[image.suffix.lower()])
                match = re.fullmatch(r"/api/features/([a-z0-9-]+)/(diff|sketch)", url.path)
                if match and ID.fullmatch(match[1]):
                    if match[2] == "diff":
                        return self.reply(200, board.diff(match[1]), "text/plain")
                    sketch = board.sketch(board.load(match[1]))
                    require(sketch is not None, "La feature no tiene boceto")
                    kind = "text/html" if sketch.suffix == ".html" else "text/plain"
                    return self.reply(200, sketch.read_bytes(), kind)
                return self.reply(404, {"error": "No encontrado"})
            except (WorkflowError, OSError, ValueError) as error:
                return self.reply(409, {"error": str(error)})

        def do_POST(self):
            url = urlparse(self.path)
            if not self.authorized(url):
                return self.reply(403, {"error": "Token no válido"})
            match = re.fullmatch(r"/api/features/([a-z0-9-]+)/(start|approve|revise|answer|retry|diagnose|archive)", url.path)
            if url.path != "/api/close" and (not match or not ID.fullmatch(match[1])):
                return self.reply(404, {"error": "No encontrado"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if url.path == "/api/close":
                    board.close(str(payload.get("mode", "idle")))
                elif match[2] == "archive":
                    board.archive(match[1])
                else:
                    board.act(match[1], match[2], str(payload.get("feedback", "")))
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
            "base": board.base, "executor": args.executor, "workflow": str(board.flow), "root": str(board.root)}
    write_json(info_path, info)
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
        options = ["--base", args.base or default_base(), "--executor", args.executor or "codex", "--jobs", str(args.jobs),
                   "--timeout", str(args.timeout), "--port", str(args.port), "--workflow", str(args.workflow.resolve())]
        if args.worktrees:
            options += ["--worktrees", str(args.worktrees.resolve())]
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


def record_activity(feature, node, text, cwd=None):
    require(ID.fullmatch(feature), "Invalid feature ID")
    require(node in WORK_NODES + ("reparacion",),
            "Report the node of the work in progress: " + ", ".join(WORK_NODES + ("reparacion",)))
    path = activity_dir(cwd or Path.cwd()) / f"{feature}.json"
    entry = {"node": node, "text": text[:160], "at": time.time()}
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
    parser = argparse.ArgumentParser(description="Run the Project Workflow feature board")
    parser.add_argument("--workflow", type=Path, help="Folder of the installed feature-flow skill (required to open)")
    parser.add_argument("--base", help="Principal branch (default: develop, main or master)")
    parser.add_argument("--worktrees", type=Path)
    parser.add_argument("--executor", choices=("codex", "claude", "opencode"), help="Default: codex")
    parser.add_argument("--push", action="store_true", help="Push the principal branch after integrating")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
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
        return record_activity(args.feature, args.node, args.text)
    if args.action == "stop":
        return stop_board()
    if args.base:
        command("git", "check-ref-format", "--branch", args.base, cwd=Path.cwd())
    require(min(args.jobs, args.timeout) > 0 and args.port >= 0, "Limits must be positive")
    require(args.workflow, "Pass --workflow with the folder of the installed feature-flow skill")
    load_workflow(args.workflow)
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
