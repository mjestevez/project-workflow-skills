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
# The board runs the flow that a workflow skill, such as Project Workflow's feature-flow, publishes in this manifest.
MANIFEST = "assets/workflow.json"
CONTRACT = 4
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
IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
QUIET_AFTER = 300
CHILD_POLL = 8
# Diagnoses in a row for one item before the user has to look at the error.
MAX_DIAGNOSES = 2
ROLE_FIELDS = ("outcome", "summary", "subject", "details")
# The board runs each role in its own agent session. Roles not marked fresh in the manifest resume their
# previous session, up to this many uses, so a revision or repair does not reload the item.
REUSE_LIMIT = 4
BOARD_RULES = (
    "You run noninteractively for the board. The user reviews and approves on the board, which replaces "
    "interactive dialogs and confirmation questions. Work only in this worktree, on its branch: it is where this "
    "work belongs, not a wrong branch, and the main checkout and other worktrees are off limits. Never commit, "
    "switch branches or integrate: the board owns Git and closing. Leave checked changes in the worktree."
)
# Without a subject rule in the manifest, any one-line subject is valid.
SUBJECT_RULE = "a one-line commit subject that summarizes the change"
DIAGNOSTICIAN = {
    "label": "Diagnóstico", "fresh": True, "match": ["diagnos"], "outcomes": {"fixed", "blocked"},
    "result": "outcome: fixed (the cause is solved in this worktree and the stage can run again) or blocked "
              "(the cause is outside your reach). summary: Spanish Markdown with the cause, the evidence and what "
              "you changed. subject: empty. details: when blocked, in Spanish, what the user has to do.",
}
DIAGNOSE_TASK = (
    "The board's last stage of this item failed and the user asked you to investigate and fix it before the board "
    "runs the stage again. Find the root cause from the error, the recent agent steps, the item's documents and the "
    "worktree, and fix it here when it is in the item's code, documents or the worktree's state: leave the worktree "
    "ready for the failed stage to run again, with checked changes and nothing half done. Do not do the stage's work "
    "itself. When the cause is outside this worktree (the executor CLI, its authentication, the network, the "
    "board itself or the main checkout), change nothing and return blocked with what the user has to do.")
DIAGNOSE_CONFLICT = (
    " The error is a conflict updating the item's branch with the principal branch: the board has started that merge again "
    "and left it in progress. Resolve every conflicted file keeping both sides' intent, check the result and stage "
    "the files with git add; this is the only Git command you may run that changes the repository. The board "
    "commits the merge.")


class WorkflowError(Exception):
    pass


class Blocked(WorkflowError):
    pass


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


def command(*args, cwd, stdin=None, timeout=120):
    result = subprocess.run(
        args, cwd=cwd, input=stdin, capture_output=True, encoding="utf-8",
        errors="replace", timeout=timeout, creationflags=BACKGROUND_FLAGS,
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
        self.review, self.repair, self.artifacts = data.get("review", []), data.get("repair"), data.get("artifacts", {})
        self.ui, self.items, self.cli, self.git = data.get("ui", {}), data.get("items"), data.get("cli"), data.get("git")
        self.close, self.rules = data.get("close"), data.get("rules", "")
        self.protected, self.edits = data.get("protected", []), data.get("edits", {})
        self.check_manifest(path)
        self.order = tuple(node["id"] for node in self.nodes)
        self.work = tuple(node["id"] for node in self.nodes if node["kind"] == "work")
        self.gates = {stage: node for node in self.nodes if node["kind"] == "gate" for stage in node["stages"]}
        self.rest = {stage: node["id"] for node in self.nodes for stage in node.get("stages", [])}
        self.status_node = {status: node["id"] for node in self.nodes for status in node.get("statuses", [])}
        self.edits_node = self.edits.get("node")
        self.fields = self.items["fields"]
        self.subject = self.git.get("subject") or {}
        self.reportable = self.work + ((self.repair["node"],) if self.repair else ())
        for role in self.roles.values():
            role["outcomes"] = set()
        for step in self.steps.values():
            self.roles[step["role"]]["outcomes"] |= set(step["on"])
        self.matchers = [(key, DIAGNOSTICIAN["label"], None) for key in DIAGNOSTICIAN["match"]] + [
            (key, role["label"], role.get("node")) for role in self.roles.values() for key in role.get("match", [])]
        self.extra_fields = {name: [move["parallel"]["each"]["from"] for move in step["on"].values()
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
        stages = [stage for node in self.nodes for stage in node.get("stages", [])]
        gates = [stage for node in self.nodes if node["kind"] == "gate" for stage in node["stages"]]
        need(len(set(stages)) == len(stages) and set(stages) == set(BOARD_STAGES) | set(gates),
             f"every stage ({', '.join(BOARD_STAGES)} and each gate's) must rest on exactly one node")
        need(not self.repair or (self.repair.get("from") in ids and self.repair.get("to") in ids
                                 and isinstance(self.repair.get("node"), str) and self.repair["node"] not in ids),
             "repair needs a node of its own and the from and to nodes")
        need(isinstance(self.roles, dict) and self.roles and all(
            isinstance(role, dict) and isinstance(role.get("skill"), str) and isinstance(role.get("label"), str)
            and isinstance(role.get("result"), str) for role in self.roles.values()),
             "each role needs skill, label and result")
        need("diagnostician" not in self.roles, "diagnostician is the board's own role")
        reportable = {node["id"] for node in self.nodes if node["kind"] == "work"} | (
            {self.repair["node"]} if self.repair else set())
        need(isinstance(self.steps, dict) and self.steps, "steps must be a non-empty object")
        for name, step in self.steps.items():
            need(step.get("role") in self.roles, f"step {name} names an unknown role")
            need(step.get("node") in reportable, f"step {name} must run on a work node")
            need(all(isinstance(step.get(key), str) for key in ("task", "text")), f"step {name} needs task and text")
            need(isinstance(step.get("on"), dict) and step["on"], f"step {name} needs its outcomes in on")
            for outcome, move in step["on"].items():
                where = f"step {name}, outcome {outcome}"
                need(sum(key in move for key in ("next", "end", "block", "parallel", "join")) == 1,
                     f"{where}: use one of next, end, block, parallel or join")
                if "parallel" in move:
                    split = move["parallel"]
                    need(isinstance(split, dict) and (("branches" in split) != ("each" in split))
                         and (("then" in split) != ("end" in split)),
                         f"{where}: parallel needs branches or each, and then or end")
                    need("then" not in split or split["then"] in self.steps, f"{where}: unknown then step")
                    need("end" not in split or split["end"] in gates, f"{where}: end must be a gate stage")
                    starts = list(split.get("branches", {}).values()) + [split.get("each", {}).get("step")]
                    need(all(name in self.steps for name in starts if name is not None), f"{where}: unknown branch step")
                    need(all(ID.fullmatch(key) for key in split.get("branches", {})), f"{where}: branch names are ids")
                    need("each" not in split or isinstance(split["each"].get("from"), str),
                         f"{where}: each needs the result field that lists the parts")
                need("next" not in move or move["next"] in self.steps, f"{where}: unknown next step")
                need("end" not in move or move["end"] in gates, f"{where}: end must be a gate stage")
                need("count" not in move or (isinstance(move.get("max"), int) and isinstance(move.get("limit"), str)),
                     f"{where}: a count needs max and limit")
                need("require" not in move or move["require"].get("type") in CHECKS, f"{where}: unknown require")
        need(isinstance(self.actions, dict) and "plan" in self.actions, "actions must include plan, the start")
        for stage in gates:
            need({f"{stage}:approve", f"{stage}:revise"} <= set(self.actions), f"gate {stage} needs approve and revise actions")
        for name, action in self.actions.items():
            if not action.get("close"):
                need(action.get("start") and all(item.get("step") in self.steps for item in action["start"]),
                     f"action {name} needs start steps")
            need("revalidate" not in action or action["revalidate"] in self.actions, f"action {name}: unknown revalidate")
        main = {step for action in self.actions for step in self.reachable(action)}
        branch = {step for split in self.splits(main) for step in self.follow(self.branch_starts(split))}
        need(not main & branch, f"steps cannot run both in and out of a parallel branch: {', '.join(sorted(main & branch))}")
        for name in main:
            need(not any("join" in move for move in self.steps[name]["on"].values()),
                 f"step {name}: join only ends a parallel branch")
        for name in branch:
            need(all(set(move) & {"next", "join", "block"} for move in self.steps[name]["on"].values()),
                 f"step {name}: a parallel branch only uses next, join or block")
        need(isinstance(self.items, dict) and isinstance(self.items.get("index"), str)
             and isinstance(self.items.get("folder"), str) and self.items.get("ready") and self.items.get("done")
             and {"id", "title", "status", "depends_on"} <= set(self.items.get("fields", {})),
             "items needs index, folder, ready and done statuses and the id, title, status and depends_on fields")
        need(isinstance(self.cli, dict) and isinstance(self.cli.get("script"), str)
             and (self.folder / self.cli["script"]).is_file() and isinstance(self.cli.get("commands"), dict),
             "cli needs an existing script and its commands")
        commands = set(self.cli["commands"])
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
        runs += [move["require"]["run"] for step in self.steps.values() for move in step["on"].values()
                 if move.get("require", {}).get("type") == "command"]
        runs += self.close.get("run", []) + self.close.get("finish", [])
        runs += [self.close["verify"]["run"]] if "verify" in self.close else []
        need(set(runs) <= commands, f"unknown cli commands: {', '.join(sorted(set(runs) - commands))}")

    def follow(self, starts):
        """Steps reachable from starts through next and, after a parallel block, its then."""
        pending, seen = list(starts), []
        while pending:
            name = pending.pop()
            if name in seen:
                continue
            seen.append(name)
            for move in self.steps[name]["on"].values():
                pending += [move["next"]] if "next" in move else []
                pending += [move["parallel"]["then"]] if "then" in move.get("parallel", {}) else []
        return seen

    def reachable(self, action):
        return self.follow(item["step"] for item in self.actions.get(action, {}).get("start", []))

    @staticmethod
    def branch_starts(split):
        return list(split.get("branches", {}).values()) + ([split["each"]["step"]] if "each" in split else [])

    def splits(self, steps):
        return [move["parallel"] for name in steps for move in self.steps[name]["on"].values() if "parallel" in move]

    def node_of(self, step):
        node = self.steps[step]["node"]
        return self.repair["to"] if self.repair and node == self.repair["node"] else node

    def closes(self, action):
        return action == "integrate" or self.actions.get(action, {}).get("close", False)

    def run_node(self, action):
        """The node where an action starts."""
        if self.closes(action):
            return self.rest["integration"]
        return self.node_of(self.actions[action]["start"][0]["step"])

    def run_end(self, action):
        """The furthest node an action can reach; gates belong to the user."""
        if self.closes(action) or action not in self.actions:
            return self.rest["integration"]
        return max((self.node_of(step) for step in self.reachable(action)), key=self.order.index)

    def allowed(self, action):
        if self.closes(action):
            return {"integration"}
        steps = self.reachable(action)
        return ({move["end"] for step in steps for move in self.steps[step]["on"].values() if "end" in move}
                | {split["end"] for split in self.splits(steps) if "end" in split})

    def opening(self, action, status):
        """The first step of an action for the item's status, and the task that replaces its own, if any."""
        for item in self.actions[action]["start"]:
            if status in item.get("status", [status]) and status not in item.get("not_status", []):
                return item["step"], item.get("task")
        raise WorkflowError(f"La acción {action} no tiene un paso para el estado «{status}»")

    def values(self, ident, **extra):
        """The placeholders every template of the manifest can use for one item."""
        return {"id": ident, "folder": fill(self.items["folder"], id=ident), "index": self.items["index"], **extra}

    def command(self, name, values):
        return [fill(part, **values) for part in self.cli["commands"][name]]

    def label(self, role):
        return DIAGNOSTICIAN["label"] if role == "diagnostician" else self.roles[role]["label"]

    def role(self, role):
        return DIAGNOSTICIAN if role == "diagnostician" else self.roles[role]

    def later(self, first, second):
        return first if self.order.index(first) >= self.order.index(second) else second

    def clamp(self, action, start, node):
        if node not in self.work:
            return start
        end = self.run_end(action)
        node = self.later(node, start)
        return node if self.order.index(node) <= self.order.index(end) else self.later(end, start)

    def walk(self, action, start, events):
        """Replay a stage's reported activity and observed statuses into the nodes it went through."""
        node, steps, repairs, validated = start, [], 0, False
        repair = self.repair or {}
        for event in events:
            if "status" in event:
                target, text = self.status_node.get(event["status"]), ""
                validated = validated or (target is not None and target == repair.get("from"))
                again = validated and target is not None and target == repair.get("to")
            else:
                target, text = event.get("node"), event.get("text", "")
                again = bool(repair) and target == repair["node"]
            if again and action in self.repair_actions and node == repair["from"]:
                repairs += 1
                validated = False
                node = repair["to"]
                steps.append({"at": event["at"], "event": "repair", "node": node, "kind": "back", "repair": repairs,
                              "reason": fill(repair["reason"], count=repairs) + (f" · {text}" if text else "")})
                continue
            moved = self.clamp(action, node, target)
            if moved != node:
                node = moved
                steps.append({"at": event["at"], "event": "progress", "node": node, "kind": "forward", "reason": text})
        return node, steps, repairs

    def entry_kind(self, previous, node):
        return "back" if previous and self.order.index(node) < self.order.index(previous) else "forward"


def role_prompt(state, role, task, resumed, flow, path=None, ref=None):
    spec = flow.role(role)
    if resumed:
        head = f'Continue as the {role} of {state["id"]}.'
    else:
        head = (f'Read {flow.folder.parent / spec["skill"] / "SKILL.md"} and act' if "skill" in spec else "Act") \
            + f' as the {role} of {state["id"]} in this worktree.'
    head += f' The worktree is {path or state["path"]}, on branch {ref or state["branch"]}.'
    rules = " ".join(filter(None, [BOARD_RULES, flow.rules, f'Do not edit {", ".join(flow.protected)}: only closing '
                                                             "changes it." if flow.protected else ""]))
    return (f"{head} {rules}\n\nTask: {task.replace('<id>', state['id'])}\n\n"
            f"Return these string fields. {fill(spec['result'], subject_rule=flow.subject.get('rule', SUBJECT_RULE))}")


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
        self.flow = Flow(args.workflow)
        self.worktrees = (args.worktrees or self.root.parent / f"{self.root.name}-worktrees").resolve()
        self.locks = {}
        self.jobs = {}
        self.guard = threading.Lock()
        self.status_seen = {}
        self.pulses = {}
        self.feeds = {}
        self.roles = {}
        self.threads = {}
        self.branch_threads = {}
        self.saving = threading.RLock()
        self.slots = threading.BoundedSemaphore(getattr(args, "agents", 4))
        self.closing = None
        self.on_close = None
        self.pool = ThreadPoolExecutor(max_workers=args.jobs)

    def git(self, *args, cwd=None):
        return command("git", *args, cwd=cwd or self.root)

    def workflow(self, path, *args):
        return command(sys.executable, str(self.flow.folder / self.flow.cli["script"]), *args, cwd=path)

    def cli(self, path, name, values):
        """Run one command the manifest declares and return its JSON output, or its text when it is not JSON."""
        output = self.workflow(path, *self.flow.command(name, values))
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
            if state.get("running"):
                state["error"] = "El tablero se detuvo mientras esta etapa estaba en marcha."
                state["halt_node"] = self.live_node(state)[0]
                state.pop("running", None)
                for info in state.get("parallel", {}).get("branches", {}).values():
                    if info["status"] == "running":
                        info.update(status="failed", error=state["error"])
                self.save(state)

    # Snapshot for the page

    def snapshot(self):
        states = {state["id"]: state for state in self.states()}
        entries = [self.item(entry) for entry in self.index()]
        done = {entry["id"] for entry in entries if entry["status"] in self.flow.items["done"]}
        features = []
        for entry in entries:
            if entry["id"] in states or entry["status"] not in self.flow.items["ready"]:
                continue
            missing = [dep for dep in entry["depends_on"] if dep not in done]
            features.append({"id": entry["id"], "title": entry["title"],
                             "node": self.flow.rest["new"], "status": "waiting" if missing else "ready",
                             "detail": "Depende de " + ", ".join(missing) if missing else ""})
        titles = {entry["id"]: entry["title"] for entry in entries}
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
                elif state["stage"] in self.flow.gates:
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
                "branches": self.branch_view(state), **self.agent_view(state),
            })
        by_id = {entry["id"]: entry for entry in entries}
        for feature in features:
            feature["depends_on"] = [
                {"id": dep, "title": by_id.get(dep, {}).get("title", dep), "done": dep in done}
                for dep in by_id.get(feature["id"], {}).get("depends_on", [])]
            feature["blocks"] = [entry["id"] for entry in entries
                                 if feature["id"] in entry["depends_on"] and entry["status"] not in self.flow.items["done"]]
        return {"base": self.base, "executor": self.args.executor, "nodes": self.flow.nodes, "ui": self.flow.ui,
                "features": features, "closing": self.closing}

    def item(self, entry):
        """An index entry with the board's field names."""
        fields = self.flow.fields
        ident = entry.get(fields["id"])
        return {"id": ident, "title": entry.get(fields["title"]) or ident, "status": entry.get(fields["status"]),
                "depends_on": entry.get(fields["depends_on"]) or []}

    def item_status(self, path, ident):
        entries = self.entries((path / self.flow.items["index"]).read_text(encoding="utf-8"))
        return next((item["status"] for item in map(self.item, entries) if item["id"] == ident), None)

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
        elif repair and item["node"] == repair["from"]:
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
        if not state.get("running"):
            return []
        view = []
        for key, info in state.get("parallel", {}).get("branches", {}).items():
            activity = self.activity_of(f'{state["id"]}--{key}')
            node = activity.get("node") if activity.get("at", 0) >= info.get("started", 0) else None
            node = self.flow.repair["to"] if self.flow.repair and node == self.flow.repair["node"] else node
            steps = (self.feeds.get(f'{state["id"]}--{key}') or {}).get("steps", [])
            view.append({"key": key, "node": node or self.flow.node_of(info["step"]), "status": info["status"],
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

    def sketch(self, state):
        # The manifest says in which stages the sketch serves; the final review shows the real result.
        spec = self.flow.artifacts.get("sketch", {})
        if state["stage"] not in spec.get("stages", []) or not state.get("path"):
            return None
        root = Path(state["path"])
        return next((root / name for name in (fill(item, **self.flow.values(state["id"])) for item in spec["files"])
                     if (root / name).is_file()), None)

    def screenshots(self, state):
        spec = self.flow.artifacts.get("screenshots", {})
        if state["stage"] not in spec.get("stages", []) or not state.get("path"):
            return []
        folder = Path(state["path"]) / fill(spec["folder"], **self.flow.values(state["id"]))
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
            idents = list(self.threads.values()) + [ident for group in list(self.branch_threads.values())
                                                    for ident in list(group)]
            for ident in idents:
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
            require(task is None or task.done(), f"{feature} ya está trabajando")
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
            node = self.flow.run_node(job[0])
            if action in {"answer", "retry", "diagnose"}:
                node = self.resume_node(state, job[0], state.get("halt_node") or node)
            self.record(state, "start", node, reason, job[0])
            state.update(running=job[0], started=time.time(), last=[job[0], job[1]], start_node=node)
            for key in ("error", "blocked", "halt_node", "conflict", "finish_reason"):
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
        require(stage in self.flow.gates and not state.get("error") and not state.get("blocked"),
                f'{state["id"]} no está esperando una revisión')
        require(action in {"approve", "revise"}, "Acción desconocida")
        require(action == "approve" or feedback.strip(), "Describe los cambios que pides")
        return (f"{stage}:{action}", feedback, False)

    def register(self, feature):
        require(ID.fullmatch(feature), "Invalid item ID")
        require(not self.state_path(feature).exists(), f"{feature} ya está en el tablero")
        index = {entry["id"]: entry for entry in map(self.item, self.index())}
        items = self.flow.items
        require(feature in index and index[feature]["status"] in items["ready"],
                f'Para iniciar {feature}, regístralo como {" o ".join(items["ready"])} en {self.base}')
        require(all(index.get(dep, {}).get("status") in items["done"] for dep in index[feature]["depends_on"]),
                f"{feature} tiene dependencias sin terminar")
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
            result, _ = execute(self.args.executor, prompt, schema, Path(state["path"]), self.args.timeout,
                                self.store / f'{state["id"]}.agent.jsonl', f'Feature board · {state["id"]} · {role}',
                                resume=sessions[role]["id"], fields=("subject",), protect=self.root)
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            raise WorkflowError(f"{message}. No se pudo pedir la corrección: {error}") from error
        subject = clean_subject(result.get("subject") if isinstance(result, dict) else "", self.flow.subject.get("pattern"))
        require(subject, f'{message}; la corrección tampoco es válida: «{(result or {}).get("subject", "")}»')
        return subject

    def stage(self, state, action, feedback):
        """Run one action: the steps the manifest declares, following the transition of each role's outcome."""
        ident, path = state["id"], Path(state["path"])
        spec = self.flow.actions[action]
        values = self.flow.values(ident, details="", summary="")
        if spec.get("close"):
            record = self.flow.close["record"]
            with (path / fill(record["file"], **values)).open("a", encoding="utf-8") as output:
                output.write("\n" + fill(record["line"], date=date.today(), head=state["head"], **values) + "\n")
            return {"stage": "integration", "summary": state.get("summary", ""), "subject": state.get("subject", "")}
        for item in spec.get("before", []):
            output = self.cli(path, item["run"], values)
            values.update({name: output[field] for name, field in item.get("save", {}).items()})
        name, task = self.flow.opening(action, self.item_status(path, ident))
        note = f" User feedback from the board: {feedback}" if feedback else ""
        run = {"counts": {}, "subject": state.get("subject", "")}
        while True:
            move, result = self.chain(state, path, name, task, values, note, run, state)
            note = ""
            if "parallel" not in move:
                return self.finish(state, move, result, run)
            split = move["parallel"]
            result = self.fan_out(state, path, name, split, result, feedback)
            if result["subject"] and not run.get("chosen"):
                run["subject"] = result["subject"]
            values.update(details=result["details"], summary=result["summary"])
            if "end" in split:
                return self.finish(state, split, result, run)
            name, task = split["then"], None

    def chain(self, state, path, name, task, values, note, run, store, branch=None):
        """Run steps from name until a transition ends the chain (end, parallel or join) and return it."""
        counts = run["counts"]
        while True:
            step = self.flow.steps[name]
            values.update(counts)
            prompt = fill(step["task"] if task is None else task, **values) + note
            note = ""
            result = self.role(state, step["role"], prompt, step["node"], fill(step["text"], **values),
                               branch=branch, cwd=path, extra=self.flow.extra_fields.get(name, []))
            move = step["on"].get(result["outcome"])
            require(move, f'El {self.flow.label(step["role"]).lower()} terminó en «{result["outcome"]}», '
                          f"que el paso {name} no admite")
            values.update(details=result["details"], summary=result["summary"])
            if move.get("block"):
                raise Blocked(result["details"] or result["summary"])
            if "count" in move:
                counts[move["count"]] = counts.get(move["count"], 0) + 1
                if counts[move["count"]] > move["max"]:
                    message = fill(move["limit"], max=move["max"], details=result["details"] or result["summary"])
                    raise (Blocked if move.get("blocks") else WorkflowError)(message)
            if "require" in move:
                self.check(state, path, move["require"])
            if move.get("subject") and result["subject"]:
                run["subject"], run["chosen"] = result["subject"], True
                if branch is None:
                    state["subject_role"] = step["role"]
            with self.saving:
                if "save" in move:
                    store[f'{move["save"]}_summary'] = result["summary"]
                if "append" in move:
                    key = f'{move["append"]}_summary'
                    store[key] = review_summary(self.flow.review, store.get(key, ""), result["summary"])
            if "write" in move:
                (path / fill(move["write"], **values)).write_text(result["details"].strip() + "\n", encoding="utf-8")
            if {"end", "parallel", "join"} & set(move):
                return move, result
            name, task = move["next"], None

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

    def fan_out(self, state, path, name, split, result, feedback):
        """Run the branches of a parallel block, each in its own worktree, and join their changes."""
        ident = state["id"]
        if "branches" in split:
            parts = [{"id": key, "step": step, "task": "", "paths": self.flow.steps[step].get("scope", [])}
                     for key, step in split["branches"].items()]
            require(len(parts) <= MAX_BRANCHES, f"Como mucho {MAX_BRANCHES} ramas en paralelo")
        else:
            parts = self.parts(result, split["each"])
        block = {"step": name, "keys": [part["id"] for part in parts]}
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
            for key_ in ("error", "question"):
                info.pop(key_, None)
            branches[key] = info
        with self.saving:
            state["parallel"] = known
            self.record(state, "fork", self.flow.node_of(name), "En paralelo: " + ", ".join(block["keys"]))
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
            raise Blocked("\n".join(f"{key}: {question}" for key, question in blocked.items()))
        self.join(state, path, split, known, block["keys"])
        done = [branches[key] for key in block["keys"]]
        joined = {"summary": review_summary(self.flow.review, *(info.get("summary", "") for info in done)),
                  "details": "\n\n".join(f'{key}: {branches[key].get("details", "")}' for key in block["keys"]),
                  "subject": next((info["subject"] for info in done if info.get("subject")), "")}
        with self.saving:
            if "save" in split:
                state[f'{split["save"]}_summary'] = joined["summary"]
            state.pop("parallel", None)
            self.record(state, "join", self.flow.node_of(name), "Unidas: " + ", ".join(block["keys"]))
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
                _, result = self.chain(state, path, info["step"], None, values, note, run, info, branch=key)
                require(self.git("branch", "--show-current", cwd=path) == info["branch"]
                        and self.git("rev-parse", "HEAD", cwd=path) == head,
                        "El agente cambió de rama o hizo commit en su rama")
                self.seal(state, key, info)
                info.update(status="done", summary=result["summary"], details=result["details"], subject=run["subject"])
        except Blocked as question:
            info.update(status="blocked", question=str(question))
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
            self.git("checkout", info["base"], "--", index, cwd=path)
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

    def role(self, state, role, task, node, text, branch=None, cwd=None, extra=()):
        """Run one role in its own session, resuming its previous one unless the role is fresh.

        In a parallel branch the role works in the branch's worktree with a session and a log of its own."""
        path = Path(cwd or state["path"])
        spec = self.flow.role(role)
        name = f'{state["id"]}--{branch}' if branch else state["id"]
        session_key = f"{role}--{branch}" if branch else role
        fields = ROLE_FIELDS + tuple(extra)
        with self.saving:
            sessions = state.setdefault("sessions", {})
        previous = sessions.get(session_key) if not spec.get("fresh") else None
        resume = previous["id"] if previous and previous.get("uses", 0) < REUSE_LIMIT else None
        if spec.get("task_suffix"):
            task += " " + fill(spec["task_suffix"], baseline=state.get("initial_head"))
        self.roles[name] = spec["label"]
        record_activity(name, node, text, self.flow.reportable, cwd=path)
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {field: {"type": "string"} for field in fields}, "required": list(fields)}
        result, session = execute(self.args.executor, role_prompt(state, role, task, bool(resume), self.flow, path,
                                              state["parallel"]["branches"][branch]["branch"] if branch else None),
                                  schema, path, self.args.timeout, self.store / f"{name}.agent.jsonl",
                                  f"Feature board · {name} · {role}", resume=resume, fields=fields, protect=self.root)
        require(all(isinstance(result.get(field), str) for field in fields),
                f'El {spec["label"].lower()} devolvió un resultado inválido')
        result["outcome"] = result["outcome"].strip().casefold()
        raw = result["subject"].strip()
        result["subject"] = clean_subject(raw, self.flow.subject.get("pattern"))
        if raw and not result["subject"] and not branch:
            # A later valid subject or one correction request replaces it; it never replaces a valid one.
            state["rejected_subject"] = {"role": role, "subject": raw}
        require(result["outcome"] in spec["outcomes"], f'El {spec["label"].lower()} devolvió «{result["outcome"]}»')
        if not spec.get("fresh") and session:
            uses = previous.get("uses", 0) + 1 if resume and previous.get("id") == session else 1
            with self.saving:
                sessions[session_key] = {"id": session, "uses": uses}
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
            result = self.role(state, "diagnostician", task, state.get("start_node") or self.flow.work[0],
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
        require(conflict or head == state["head"], "El diagnóstico hizo commits en la rama")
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
            index = self.flow.items["index"]
            conflicts = self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
            if conflicts != [index]:
                self.git("merge", "--abort", cwd=path)
                raise Conflict("Conflicto al actualizar con la rama base. Resuélvelo en el worktree y reintenta, "
                               "o pide el diagnóstico.")
            versions = [self.entries(self.git("show", f":{stage}:{index}", cwd=path)) for stage in (1, 2, 3)]
            merged = merge_index(*versions, key=self.flow.fields["id"])
            (path / index).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self.git("add", "--", index, cwd=path)
            self.git("commit", "--no-edit", cwd=path)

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
            self.update_base(path)
            if spec.get("revalidate"):
                action = spec["revalidate"]
                start = self.flow.run_node(action)
                state.update(running=action, started=time.time(), start_node=start)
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
            self.update_base(path)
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
        if git.get("integrate", True):
            # Without integration the closed branch stays for the user to publish or merge.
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
        require(state["stage"] == "done", "Solo se puede quitar del tablero lo que ya está cerrado")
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
                    require(sketch is not None, "No hay boceto")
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
            "base": board.base, "executor": args.executor, "workflow": str(board.flow.folder), "root": str(board.root)}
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
        options = ["--base", args.base or default_base(), "--executor", args.executor or "codex", "--jobs", str(args.jobs), "--agents", str(args.agents),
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


def record_activity(feature, node, text, nodes, cwd=None):
    require(ACTIVITY_ID.fullmatch(feature), "Invalid item ID")
    require(node in nodes, "Report the node of the work in progress: " + ", ".join(nodes))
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
    parser = argparse.ArgumentParser(description="Run the feature board for a workflow skill")
    parser.add_argument("--workflow", type=Path, help="Folder of the skill that publishes the board manifest, such as feature-flow (required to open)")
    parser.add_argument("--base", help="Principal branch (default: develop, main or master)")
    parser.add_argument("--worktrees", type=Path)
    parser.add_argument("--executor", choices=("codex", "claude", "opencode"), help="Default: codex")
    parser.add_argument("--push", action="store_true", help="Push the principal branch after integrating")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--agents", type=int, default=4, help="Parallel branches running at once on the board")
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
        folder = args.workflow or (read_json(git_store(Path.cwd()) / "board.json") or {}).get("workflow")
        require(folder, "Pass --workflow or open the board first")
        return record_activity(args.feature, args.node, args.text, Flow(folder).reportable)
    if args.action == "stop":
        return stop_board()
    if args.base:
        command("git", "check-ref-format", "--branch", args.base, cwd=Path.cwd())
    require(min(args.jobs, args.agents, args.timeout) > 0 and args.port >= 0, "Limits must be positive")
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
