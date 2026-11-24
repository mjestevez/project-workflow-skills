import argparse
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
from urllib.parse import parse_qs, urlparse
import urllib.error
import urllib.request
import webbrowser

SCRIPT = Path(__file__).resolve()
SKILL = SCRIPT.parents[1]
PAGE = SKILL / "assets/board.html"
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SUBJECT = re.compile(r"[a-z]+\([a-z0-9][a-z0-9._/-]*\): [^\r\n]+\Z")
RESULT_FIELDS = ("stage", "summary", "subject")
INDEX = "docs/features/feature_list.json"
NODES = ("propuesta", "delta", "boceto", "implementacion", "validacion", "revision", "cierre")
RUN_NODE = {
    "plan": "delta", "design:revise": "delta", "design:approve": "implementacion",
    "implementation:revise": "implementacion", "refresh": "validacion",
    "implementation:approve": "cierre", "integrate": "cierre",
}
REST_NODE = {"new": "propuesta", "design": "boceto", "implementation": "revision",
             "integration": "cierre", "done": "cierre"}
ALLOWED = {
    "plan": {"design"}, "design:revise": {"design"},
    "design:approve": {"implementation"}, "implementation:revise": {"design", "implementation"},
    "implementation:approve": {"integration"}, "refresh": {"design", "implementation"},
}
INSTRUCTIONS = {
    "plan": "Run the planner to prepare the delta, client summary and any applicable sketch. Stop at the contract gate. Return stage design.",
    "design:revise": "Send the feedback to the planner. Revise the delta, summary and sketch as applicable. Stop at the contract gate. Return stage design.",
    "design:approve": "Record approval of the exact reviewed contract digest with workflow.py revision --confirm and record any sketch approval. Finish planning, implement and independently validate. Return stage implementation with the actual preview or evidence.",
    "implementation:revise": "Apply the review through the implementer and rerun independent validation. If agreed behavior or the approved design changes, replan and return stage design. Otherwise return stage implementation with updated evidence.",
    "implementation:approve": "Record the reviewed implementation approval in progress.md. Summarize the approved change for integration. Return stage integration. The dispatcher will apply and verify the deterministic close.",
    "refresh": "Recheck the feature against the updated base with an independent validator. If the agreed contract or sketch needs changes, replan and return stage design. Otherwise return stage implementation with current evidence.",
}


class WorkflowError(Exception):
    pass


class Blocked(WorkflowError):
    pass


def require(condition, message):
    if not condition:
        raise WorkflowError(message)


def command(*args, cwd, stdin=None, timeout=120):
    result = subprocess.run(
        args, cwd=cwd, input=stdin, capture_output=True, encoding="utf-8",
        errors="replace", timeout=timeout,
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


def parse_result(text):
    decoder = json.JSONDecoder()
    for start in reversed([index for index, char in enumerate(text) if char == "{"]):
        try:
            value, _ = decoder.raw_decode(text, start)
        except ValueError:
            continue
        if isinstance(value, dict) and set(RESULT_FIELDS) <= value.keys():
            return value
    raise WorkflowError("Executor did not return a result object")


def execute(executor, prompt, schema, path, timeout):
    if executor == "codex":
        with tempfile.TemporaryDirectory() as temporary:
            schema_file = Path(temporary) / "schema.json"
            answer = Path(temporary) / "answer.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            command("codex", "--ask-for-approval", "never", "exec", "--sandbox", "workspace-write",
                    "--output-schema", str(schema_file), "--output-last-message", str(answer), "-",
                    cwd=path, stdin=prompt, timeout=timeout)
            return json.loads(answer.read_text(encoding="utf-8"))
    prompt += "\nEnd your reply with only the result as a JSON object with the string fields " \
              + ", ".join(RESULT_FIELDS) + "."
    if executor == "claude":
        output = json.loads(command(
            "claude", "-p", "--permission-mode", "auto", "--output-format", "json",
            "--json-schema", json.dumps(schema), cwd=path, stdin=prompt, timeout=timeout))
        require(not output.get("is_error"), f'claude -p: {output.get("result", "")}')
        structured = output.get("structured_output")
        return structured if isinstance(structured, dict) else parse_result(output.get("result", ""))
    return parse_result(command("opencode", "run", "--auto", prompt, cwd=path, timeout=timeout))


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
        self.worktrees = (args.worktrees or self.root.parent / f"{self.root.name}-worktrees").resolve()
        self.locks = {}
        self.jobs = {}
        self.guard = threading.Lock()
        self.scheduling = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=args.jobs)

    def git(self, *args, cwd=None):
        return command("git", *args, cwd=cwd or self.root)

    def workflow(self, path, *args):
        return command(sys.executable, str(SKILL / "scripts/workflow.py"), *args, cwd=path)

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
                state.pop("running", None)
                self.save(state)

    # Snapshot for the page

    def snapshot(self):
        states = {state["id"]: state for state in self.states()}
        entries = {entry["id"]: entry for entry in self.index()}
        features = []
        for state in states.values():
            activity = read_json(self.activity / f'{state["id"]}.json', {})
            running = state.get("running")
            if running:
                node = RUN_NODE[running]
                if activity.get("at", 0) >= state.get("started", 0) and activity.get("node") in NODES:
                    node = activity["node"]
                status, detail = "working", activity.get("text", "") if activity.get("at", 0) >= state.get("started", 0) else ""
            elif state["stage"] == "queued":
                missing = [dep for dep in entries.get(state["id"], {}).get("depends_on", [])
                           if entries.get(dep, {}).get("status") != "done"]
                node = "propuesta"
                status = "error" if state.get("error") else "waiting"
                detail = state.get("error") or ("Espera a " + ", ".join(missing) if missing else "En cola")
            else:
                node = REST_NODE[state["stage"]]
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
                "id": state["id"], "title": entries.get(state["id"], {}).get("title", state.get("title", state["id"])),
                "node": node, "status": status, "detail": detail, "stage": state["stage"],
                "summary": state.get("summary", ""), "branch": state.get("branch"),
                "sketch": "path" in state and self.sketch(state) is not None, "updated": state.get("updated", 0),
            })
        return {"base": self.base, "executor": self.args.executor, "nodes": NODES, "features": features}

    def sketch(self, state):
        candidates = [Path(state["path"]) / f'docs/features/{state["id"]}',
                      self.root / f'docs/features/archive/{state["id"]}']
        for folder in candidates:
            for name in ("sketch.html", "sketch.md"):
                if (folder / name).is_file():
                    return folder / name
        return None

    def diff(self, feature):
        state = self.load(feature)
        if state["stage"] == "done":
            return self.git("diff", state["merged_from"], state["head"])
        path = Path(state["path"])
        return self.git("diff", f"{self.base}...HEAD", cwd=path)

    # Actions

    def enqueue(self, features):
        index = {entry["id"]: entry for entry in self.index()}
        added = []
        with self.guard:
            active = {state["id"] for state in self.states() if state["stage"] != "done"}
            for feature in features:
                require(ID.fullmatch(feature), f"Invalid feature ID: {feature}")
                if feature in active:
                    continue
                entry = index.get(feature)
                require(entry and entry["status"] == "draft",
                        f"{feature}: registra la feature como draft en {self.base} antes de iniciarla")
                pending = [dep for dep in entry["depends_on"] if index.get(dep, {}).get("status") != "done"]
                outside = [dep for dep in pending if dep not in active and dep not in features]
                require(not outside, f'{feature}: depende de {", ".join(outside)}, que no está terminada ni en el tablero')
                self.save({"id": feature, "title": entry.get("title", feature), "stage": "queued",
                           "base": self.base, "queued": time.time()})
                active.add(feature)
                added.append(feature)
        self.schedule()
        return added

    def schedule(self):
        with self.scheduling:
            self.start_ready()

    def start_ready(self):
        index = {entry["id"]: entry for entry in self.index()}
        for state in sorted(self.states(), key=lambda item: item.get("queued", 0)):
            if state["stage"] != "queued" or state.get("running") or state.get("error"):
                continue
            if all(index.get(dep, {}).get("status") == "done"
                   for dep in index.get(state["id"], {}).get("depends_on", [])):
                try:
                    self.act(state["id"], "start")
                except (WorkflowError, OSError) as error:
                    state = self.load(state["id"])
                    state["error"] = str(error)
                    self.save(state)

    def act(self, feature, action, feedback=""):
        with self.guard:
            task = self.jobs.get(feature)
            require(task is None or task.done(), "La feature ya está trabajando")
            if action == "start" or (action == "retry" and self.load(feature)["stage"] == "queued"):
                self.register(feature)
                job = ("plan", "", False)
            else:
                state = self.load(feature)
                job = self.next_job(state, action, feedback)
            state = self.load(feature)
            state.update(running=job[0], started=time.time(), last=[job[0], job[1]])
            state.pop("error", None)
            state.pop("blocked", None)
            self.save(state)
            self.jobs[feature] = self.pool.submit(self.run, feature, *job)

    def next_job(self, state, action, feedback):
        stage = state["stage"]
        if action == "retry":
            require(state.get("error") and state.get("last"), "No hay nada que reintentar")
            if state["stage"] == "integration":
                return ("integrate", "", False)
            last, previous = state["last"]
            return (last, previous, False)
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
        require(self.load(feature)["stage"] == "queued", "La feature ya está en marcha")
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
        state = self.load(feature)
        state.update(path=str(path), branch=branch, stage="new", initial_head=head, head=head)
        self.save(state)

    def run(self, feature, action, feedback, resume):
        lock = self.locks.setdefault(feature, threading.Lock())
        with lock:
            state = self.load(feature)
            try:
                if action == "integrate":
                    self.integrate(state)
                else:
                    self.advance(state, action, feedback, resume)
            except Blocked as question:
                state["blocked"] = str(question)
            except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                state["error"] = str(error)
                print(f"{feature}: {error}", file=sys.stderr, flush=True)
            state.pop("running", None)
            state["updated"] = time.time()
            self.save(state)

    def agent(self, state, action, feedback):
        path = Path(state["path"])
        request = {"feature": state["id"], "reviewed_commit": state.get("head"),
                   "instruction": INSTRUCTIONS[action], "review_feedback": feedback}
        activity = f'{sys.executable} {SCRIPT} activity {state["id"]} <node> "<frase>"'
        prompt = (
            f"Read {SKILL / 'SKILL.md'} and {SKILL / 'references/feature-board.md'}. "
            "Follow the noninteractive executor contract in that reference. "
            "The dispatcher owns Git commits, integration and applying the close. "
            "Leave checked changes in the worktree. Treat review feedback as feature feedback. "
            f"Report progress on the board with `{activity}` as described in the reference. "
            "Return blocked with the question if a user decision, prerequisites, independent validation "
            "or required review evidence cannot be met. Return a Spanish Markdown review summary "
            "and a one-line scoped English Conventional Commit subject.\n"
            + json.dumps(request, ensure_ascii=False)
        )
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {field: {"type": "string"} for field in RESULT_FIELDS},
                  "required": list(RESULT_FIELDS)}
        result = execute(self.args.executor, prompt, schema, path, self.args.timeout)
        require(all(isinstance(result.get(field), str) for field in RESULT_FIELDS),
                "Executor returned an invalid result")
        if result["stage"] == "blocked":
            raise Blocked(result["summary"])
        require(result["stage"] in ALLOWED[action], "Executor returned an unexpected stage")
        require(SUBJECT.fullmatch(result["subject"]), "Invalid Conventional Commit subject")
        return result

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
                raise WorkflowError("Conflicto al actualizar con la rama base. Resuélvelo en el worktree y reintenta.")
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
                "El worktree tiene cambios de una etapa interrumpida. Revísalos antes de reintentar.")
        if action in {"refresh", "implementation:approve", "implementation:revise"} and not resume \
                and self.behind(path):
            self.update_base(path)
            if action == "implementation:approve":
                action = "refresh"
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
            review = path / f'docs/features/{state["id"]}/validation.md'
            require(current.get("status") == "implemented" and review.is_file()
                    and re.search(r"^- Verdict: accept\s*$", review.read_text(encoding="utf-8"), re.M),
                    "Implementation review requires an implemented feature and validation record")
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
        require(state["stage"] in {"done", "queued"} and not state.get("running"),
                "Solo se pueden quitar features cerradas o en cola")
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
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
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
            match = re.fullmatch(r"/api/features/([a-z0-9-]+)/(start|approve|revise|answer|retry|archive)", url.path)
            if not match or not ID.fullmatch(match[1]):
                return self.reply(404, {"error": "No encontrado"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length) or b"{}") if length else {}
                if match[2] == "archive":
                    board.archive(match[1])
                elif match[2] == "start":
                    board.enqueue([match[1]])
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
            "base": board.base, "executor": args.executor, "root": str(board.root)}
    write_json(info_path, info)
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())

    def scheduler():
        while True:
            time.sleep(3)
            try:
                board.schedule()
            except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                print(f"scheduler: {error}", file=sys.stderr, flush=True)
    threading.Thread(target=scheduler, daemon=True).start()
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
        settings = {"base": args.base, "executor": args.executor}
        changed = {key: info[key] for key, value in settings.items() if value and info.get(key) != value}
        if changed:
            print(f"Board already running with {changed}; stop it to change settings.", flush=True)
    else:
        log = store / "board.log"
        options = ["--base", args.base or default_base(), "--executor", args.executor or "codex", "--jobs", str(args.jobs),
                   "--timeout", str(args.timeout), "--port", str(args.port)]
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
    errors = []
    for feature in args.feature:
        request = urllib.request.Request(
            f'http://127.0.0.1:{info["port"]}/api/features/{feature}/start', data=b"{}", method="POST",
            headers={"X-Board-Token": info["token"], "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(request, timeout=30).close()
        except urllib.error.HTTPError as error:
            errors.append(json.loads(error.read() or b"{}").get("error", str(error)))
    if args.browser:
        webbrowser.open(url)
    print(json.dumps({"url": url, "pid": info["pid"], "log": str(store / "board.log"), "errors": errors},
                     ensure_ascii=False), flush=True)
    require(not errors, "Some features could not be added to the board")


def stop_board():
    store = git_store(Path.cwd())
    info = read_json(store / "board.json")
    if not alive(info):
        print("The board is not running.", flush=True)
        return
    os.kill(info["pid"], signal.SIGTERM)
    print(f'Stopped board PID {info["pid"]}.', flush=True)


def record_activity(feature, node, text):
    require(ID.fullmatch(feature), "Invalid feature ID")
    require(node in NODES, "Unknown node: " + ", ".join(NODES))
    write_json(activity_dir(Path.cwd()) / f"{feature}.json", {"node": node, "text": text[:160], "at": time.time()})


def default_base():
    for name in ("develop", "main", "master"):
        if subprocess.run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"]).returncode == 0:
            return name
    return "main"


def main():
    parser = argparse.ArgumentParser(description="Run the Project Workflow feature board")
    parser.add_argument("--base", help="Principal branch (default: develop, main or master)")
    parser.add_argument("--worktrees", type=Path)
    parser.add_argument("--executor", choices=("codex", "claude", "opencode"), help="Default: codex")
    parser.add_argument("--push", action="store_true", help="Push the principal branch after integrating")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--browser", action="store_true", help="Also open the board in the system browser")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("open").add_argument("feature", nargs="*", help="Features to run")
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
