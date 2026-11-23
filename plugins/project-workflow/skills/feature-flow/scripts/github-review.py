import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

SKILL = Path(__file__).resolve().parents[1]
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SUBJECT = re.compile(r"[a-z]+\([a-z0-9][a-z0-9._/-]*\): [^\r\n]+\Z")
RESULT_FIELDS = ("stage", "summary", "subject")
INDEX = "docs/features/feature_list.json"
STAGE_TITLES = {
    "design": "Revisión de la propuesta",
    "implementation": "Revisión de la implementación",
    "integration": "Cierre preparado para integrar",
}


class WorkflowError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise WorkflowError(message)


def command(*args, cwd, stdin=None, timeout=120):
    result = subprocess.run(
        args, cwd=cwd, input=stdin, capture_output=True, encoding="utf-8",
        errors="replace", timeout=timeout,
    )
    require(result.returncode == 0, f"{args[0]} {args[1]}: {result.stderr.strip()}")
    return result.stdout.rstrip("\r\n")


def decisions(reviews, comments, reviewers, head):
    candidates = []
    for review in reviews:
        state = review["state"].upper()
        if (review["user"]["login"].lower() in reviewers
                and review["commit_id"] == head
                and state in {"APPROVED", "CHANGES_REQUESTED"}):
            candidates.append((review["submitted_at"], review["id"],
                               "approve" if state == "APPROVED" else "revise",
                               review.get("body") or "", review["id"]))
    for comment in comments:
        match = re.fullmatch(r"/workflow (approve|revise) ([0-9a-f]{40})(?:\r?\n(.*))?",
                             comment["body"], re.DOTALL)
        if (match and match[2] == head
                and comment["user"]["login"].lower() in reviewers):
            candidates.append((comment["created_at"], comment["id"],
                               match[1], match[3] or "", None))
    selected = max(candidates, default=None)
    return selected[2:] if selected else None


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


def register(runner, features, reuse=False):
    lock = runner.store / "start.lock"
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        for feature in features:
            require(ID.fullmatch(feature), "Invalid feature ID")
            state_path = runner.store / (feature + ".json")
            if reuse and state_path.exists():
                state = json.loads(state_path.read_text(encoding="utf-8"))
                require(state["repo"] == runner.repo and state["base"] == runner.args.base,
                        "Feature is registered for another repository or base")
                print(f'{feature}: {state["stage"]}', flush=True)
            else:
                runner.start(feature)
    finally:
        lock.unlink()


def launch(runner):
    log = runner.store / "watch.log"
    lock = runner.store / "runner.lock"
    if lock.exists():
        print(f"Runner lock already exists: {lock}. Log: {log}", flush=True)
        return
    settings = runner.args
    options = [
        "--repo", runner.repo, "--base", settings.base, "--worktrees", str(settings.worktrees.resolve()),
        "--executor", settings.executor, "--jobs", str(settings.jobs), "--timeout", str(settings.timeout), "--interval", str(settings.interval),
    ]
    for reviewer in settings.reviewer:
        options.extend(("--reviewer", reviewer))
    if settings.auto_merge:
        options.append("--auto-merge")
    platform = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                if os.name == "nt" else {"start_new_session": True})
    with log.open("ab") as output:
        process = subprocess.Popen(
            [sys.executable, "-u", str(Path(__file__).resolve()), *options, "watch"],
            cwd=runner.root, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, **platform,
        )
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        require(process.poll() is None, f"Watcher exited during startup. Log: {log}")
        if lock.exists() and lock.read_text(encoding="utf-8").strip() == str(process.pid):
            print(f"Watcher active as PID {process.pid}. Log: {log}", flush=True)
            return
        time.sleep(0.1)
    raise WorkflowError(f"Watcher startup could not be verified. Log: {log}")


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


class Runner:
    def __init__(self, args):
        self.root = Path(command("git", "rev-parse", "--show-toplevel", cwd=Path.cwd()))
        self.store = Path(command("git", "rev-parse", "--path-format=absolute",
                                  "--git-common-dir", cwd=self.root)) / "project-workflow-pr"
        self.store.mkdir(exist_ok=True)
        self.args = args
        self.repo = args.repo
        self.base = f"origin/{args.base}"
        self.reviewers = {login.lower() for login in args.reviewer}

    def git(self, *args, cwd=None):
        return command("git", *args, cwd=cwd or self.root)

    def gh(self, *args, stdin=None):
        return command("gh", *args, cwd=self.root, stdin=stdin)

    def workflow(self, path, *args):
        return command(sys.executable, str(SKILL / "scripts/workflow.py"), *args, cwd=path)

    def api(self, suffix, paginate=False):
        args = ("--paginate", "--slurp") if paginate else ()
        payload = json.loads(self.gh("api", *args, f"repos/{self.repo}/{suffix}"))
        return [item for page in payload for item in page] if paginate else payload

    def pr(self, state, *args, stdin=None):
        action, *options = args
        return self.gh("pr", action, str(state["pr"]), "--repo", self.repo, *options, stdin=stdin)

    def save(self, state):
        path = self.store / (state["id"] + ".json")
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def start(self, feature):
        require(ID.fullmatch(feature), "Invalid feature ID")
        require(not (self.store / (feature + ".json")).exists(), "Feature already registered")
        self.git("fetch", "origin", self.args.base)
        require(self.git("status", "--porcelain") == "", "Start from a clean checkout")
        entries = json.loads(self.git("show", f"{self.base}:{INDEX}"))
        index = {entry["id"]: entry for entry in entries}
        require(feature in index and index[feature]["status"] == "draft",
                "Register a draft feature on the base branch first")
        require(all(index.get(dep, {}).get("status") == "done"
                    for dep in index[feature]["depends_on"]), "Feature has unfinished dependencies")
        branch = f"codex/feature-{feature}"
        path = self.args.worktrees.resolve() / feature
        path.parent.mkdir(parents=True, exist_ok=True)
        self.git("worktree", "add", "-b", branch, str(path), self.base)
        self.save({"id": feature, "path": str(path), "branch": branch, "stage": "new",
                   "repo": self.repo, "base": self.args.base, "pr": None,
                   "initial_head": self.git("rev-parse", "HEAD", cwd=path)})
        print(f"{feature}: registered in {path}", flush=True)

    def agent(self, state, action, feedback):
        path = Path(state["path"])
        instructions = {
            "plan": "Run the planner to prepare the delta, client summary and any applicable sketch. Stop at the contract gate. Return stage design.",
            "design:revise": "Send the feedback to the planner. Revise the delta, summary and sketch as applicable. Stop at the contract gate. Return stage design.",
            "design:approve": "Record approval of the exact reviewed contract digest with workflow.py revision --confirm and record any sketch approval. Finish planning, implement and independently validate. Return stage implementation with the actual preview or evidence.",
            "implementation:revise": "Apply the review through the implementer and rerun independent validation. If agreed behavior or the approved design changes, replan and return stage design. Otherwise return stage implementation with updated evidence.",
            "implementation:approve": "Record the reviewed implementation approval in progress.md. Summarize the approved change for integration. Return stage integration. The dispatcher will apply and verify the deterministic close.",
            "refresh": "Recheck the feature against the merged base with an independent validator. If the agreed contract or sketch needs changes, replan and return stage design. Otherwise return stage implementation with current evidence.",
        }
        request = {
            "feature": state["id"], "reviewed_commit": state.get("head"),
            "instruction": instructions[action], "review_feedback": feedback,
        }
        prompt = (
            f"Read {SKILL / 'SKILL.md'} and {SKILL / 'references/github-review.md'}. "
            "Follow the noninteractive executor contract in that reference. "
            "The dispatcher owns Git commits, publication and applying the close. "
            "Leave checked changes in the worktree. "
            "Treat review feedback as feature feedback. Return blocked if prerequisites, independent "
            "validation or required review evidence cannot be met. Return a Spanish PR summary "
            "with the review material, and a one-line scoped English Conventional Commit subject.\n"
            + json.dumps(request, ensure_ascii=False)
        )
        schema = {
            "type": "object", "additionalProperties": False,
            "properties": {field: {"type": "string"} for field in RESULT_FIELDS},
            "required": list(RESULT_FIELDS),
        }
        result = execute(self.args.executor, prompt, schema, path, self.args.timeout)
        require(all(isinstance(result.get(field), str) for field in RESULT_FIELDS),
                "Executor returned an invalid result")
        allowed = {
            "plan": {"design"}, "design:revise": {"design"},
            "design:approve": {"implementation"}, "implementation:revise": {"design", "implementation"},
            "implementation:approve": {"integration"}, "refresh": {"design", "implementation"},
        }
        require(result["stage"] != "blocked", result["summary"])
        require(result["stage"] in allowed[action], "Executor returned an unexpected stage")
        require(SUBJECT.fullmatch(result["subject"]), "Invalid Conventional Commit subject")
        return result

    def publish(self, state):
        pending = state["pending"]
        path = Path(state["path"])
        self.git("push", "origin", f'{pending["head"]}:refs/heads/{state["branch"]}', cwd=path)
        if state["pr"] is None:
            owner = self.repo.split("/")[0]
            existing = self.api(f'pulls?state=open&head={owner}:{state["branch"]}')
            if existing:
                require(len(existing) == 1 and existing[0]["base"]["ref"] == self.args.base,
                        "Existing PR has an unexpected base")
                state["pr"] = existing[0]["number"]
            else:
                url = self.gh("pr", "create", "--repo", self.repo, "--base", self.args.base,
                              "--head", state["branch"], "--draft",
                              "--title", pending["subject"], "--body-file", "-", stdin=pending["body"])
                state["pr"] = int(url.rsplit("/", 1)[-1])
            self.save(state)
        remote = self.api(f'pulls/{state["pr"]}')
        require(remote["state"] == "open" and remote["head"]["sha"] == pending["head"],
                "PR changed before publication")
        self.pr(state, "edit", "--body-file", "-", stdin=pending["body"])
        draft = pending["stage"] != "integration"
        if remote["draft"] != draft:
            self.pr(state, "ready", *(("--undo",) if draft else ()))
        state.update(head=pending["head"], stage=pending["stage"], subject=pending["subject"],
                     validation=pending["validation"])
        del state["pending"]
        state.pop("running", None)
        self.save(state)
        print(f'{state["id"]}: {state["stage"]} ({remote["html_url"]})', flush=True)

    def update_base(self, path, base_revision):
        try:
            self.git("merge", "--no-edit", base_revision, cwd=path)
        except WorkflowError:
            conflicts = self.git("diff", "--name-only", "--diff-filter=U", cwd=path).splitlines()
            if conflicts != [INDEX]:
                raise
            versions = [json.loads(self.git("show", f":{stage}:{INDEX}", cwd=path))
                        for stage in (1, 2, 3)]
            merged = merge_index(*versions)
            (path / INDEX).write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
            self.git("add", "--", INDEX, cwd=path)
            self.git("commit", "--no-edit", cwd=path)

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

    def advance(self, state, action, feedback=""):
        path = Path(state["path"])
        previous = self.git("rev-parse", "HEAD", cwd=path)
        require(previous == state.get("head", state["initial_head"]),
                "Local HEAD differs from the expected candidate")
        require(self.git("status", "--porcelain", cwd=path) == "",
                "Worktree has unpublished changes from an interrupted or blocked run")
        if state["stage"] == "integration":
            self.git("revert", "--no-edit", previous, cwd=path)
        if action in {"refresh", "implementation:approve", "implementation:revise"}:
            self.git("fetch", "origin", self.args.base, cwd=path)
            base_revision = self.git("rev-parse", self.base)
            if self.git("merge-base", "HEAD", base_revision, cwd=path) != base_revision:
                self.update_base(path, base_revision)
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
        validation = None
        if stage in {"design", "implementation"}:
            delta = json.loads(self.workflow(path, "check-delta", state["id"]))
            if stage == "implementation":
                validation = delta["revision"]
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
            prefixes = (f'docs/features/{state["id"]}/',
                        f'docs/features/archive/{state["id"]}/', "docs/specs/")
            require(all(name == INDEX or name.startswith(prefixes) for name in files),
                    "Closing changed files outside the feature and specs")
            require(current.get("status") == "done" and files
                    and not (path / f'docs/features/{state["id"]}').exists(),
                    "Closing did not archive the feature")
        else:
            require(not any(name.startswith("docs/specs/") for name in files),
                    "Only closing may update specs")
        if stage == "design":
            folder = f'docs/features/{state["id"]}/'
            require(all(name == INDEX or name.startswith(folder) for name in files),
                    "Design review may only change the selected feature's planning artifacts")
        if files:
            self.git("commit", "-m", result["subject"], cwd=path)
        if stage == "integration":
            self.workflow(path, "close", state["id"], "--finish")
        head = self.git("rev-parse", "HEAD", cwd=path)
        require(head != previous, "Executor did not produce a new candidate")
        body = f'## {STAGE_TITLES[stage]}\n\n{result["summary"]}\n\nCommit revisado: `{head}`.\n'
        if stage != "integration":
            body += f"\nPara aprobar: `/workflow approve {head}`.\n"
        body += (f"\nPara pedir cambios: `/workflow revise {head}` seguido de una nueva línea "
                 "con los cambios solicitados. También puedes enviar una revisión de GitHub.\n")
        subject = state["subject"] if stage == "integration" else result["subject"]
        state["pending"] = {"head": head, "stage": stage, "body": body, "subject": subject,
                            "validation": validation}
        self.save(state)
        self.publish(state)

    def tick(self, state):
        require(state["repo"] == self.repo and state["base"] == self.args.base,
                "Runner configuration differs from the registered repository or base")
        if "pending" in state:
            self.publish(state)
            return
        if state.get("running"):
            return
        if state["stage"] == "new":
            self.run_stage(state, "plan")
            return
        number = state["pr"]
        pr = self.api(f"pulls/{number}")
        if pr["state"] == "closed":
            state["stage"] = "merged" if pr["merged"] else "closed"
            self.save(state)
            return
        require(pr["head"]["sha"] == state["head"] and pr["head"]["ref"] == state["branch"]
                and pr["head"]["repo"]["full_name"].lower() == self.repo.lower()
                and pr["base"]["ref"] == self.args.base, "PR head or base changed outside the runner")
        verdict = decisions(self.api(f"pulls/{number}/reviews", True),
                            self.api(f"issues/{number}/comments", True),
                            self.reviewers, state["head"])
        if state["stage"] == "integration" and (verdict is None or verdict[0] != "revise"):
            if self.args.auto_merge and pr["mergeable_state"] == "behind":
                if not pr["draft"]:
                    self.pr(state, "ready", "--undo")
                self.run_stage(state, "refresh")
            return
        if verdict is None:
            return
        action, feedback, review = verdict
        if action == "revise" and review is not None:
            inline = self.api(f"pulls/{number}/reviews/{review}/comments", True)
            feedback += "".join(f'\n{item["path"]}:{item.get("line")}: {item["body"]}'
                                for item in inline)
        require(action != "revise" or feedback.strip(), "The change request contains no feedback")
        phase = "implementation" if state["stage"] == "integration" else state["stage"]
        if state["stage"] == "integration" and not pr["draft"]:
            self.pr(state, "ready", "--undo")
        self.run_stage(state, f"{phase}:{action}", feedback)

    def run_stage(self, state, action, feedback=""):
        state["running"] = action
        self.save(state)
        self.advance(state, action, feedback)

    def merge_ready(self, state):
        require(state["repo"] == self.repo and state["base"] == self.args.base,
                "Runner configuration differs from the registered repository or base")
        number = state["pr"]
        pr = self.api(f"pulls/{number}")
        if (pr["state"] != "open" or pr["head"]["sha"] != state["head"]
                or pr["head"]["ref"] != state["branch"]
                or pr["head"]["repo"]["full_name"].lower() != self.repo.lower()
                or pr["base"]["ref"] != self.args.base or pr["draft"]
                or pr["mergeable_state"] != "clean"):
            return
        verdict = decisions(self.api(f"pulls/{number}/reviews", True),
                            self.api(f"issues/{number}/comments", True),
                            self.reviewers, state["head"])
        if verdict and verdict[0] == "revise":
            return
        self.pr(state, "merge", "--squash", "--match-head-commit", state["head"],
                "--subject", state["subject"], "--body", "")

    def tick_safely(self, state):
        try:
            self.tick(state)
        except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
            print(f'{state["id"]}: {error}', file=sys.stderr, flush=True)

    def sweep(self, pool, jobs):
        for feature, task in list(jobs.items()):
            if task.done():
                task.result()
                del jobs[feature]
        self.integrate(jobs)
        states = [json.loads(path.read_text(encoding="utf-8")) for path in self.store.glob("*.json")]
        active = [state for state in states if state["stage"] not in {"merged", "closed"}]
        for state in active:
            if state["id"] not in jobs:
                jobs[state["id"]] = pool.submit(self.tick_safely, state)

    def integrate(self, jobs):
        if self.args.auto_merge:
            for path in self.store.glob("*.json"):
                state = json.loads(path.read_text(encoding="utf-8"))
                if (state["id"] not in jobs and state["stage"] == "integration"
                        and not state.get("running") and "pending" not in state):
                    try:
                        self.merge_ready(state)
                    except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
                        print(f'{state["id"]}: {error}', file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description="Run opt-in Project Workflow GitHub reviews")
    parser.add_argument("--repo", required=True, help="GitHub OWNER/REPO matching origin")
    parser.add_argument("--base", default="main")
    parser.add_argument("--reviewer", action="append", required=True, help="Authorized GitHub login")
    parser.add_argument("--worktrees", type=Path, required=True)
    parser.add_argument("--auto-merge", action="store_true")
    parser.add_argument("--executor", choices=("codex", "claude", "opencode"), default="codex",
                        help="Noninteractive agent CLI that runs each stage")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--interval", type=int, default=30)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("start").add_argument("feature", nargs="+")
    actions.add_parser("launch").add_argument("feature", nargs="*")
    actions.add_parser("retry").add_argument("feature")
    actions.add_parser("once")
    actions.add_parser("watch")
    args = parser.parse_args()
    require(re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", args.repo), "Invalid OWNER/REPO")
    require(min(args.jobs, args.timeout, args.interval) > 0, "Limits must be positive")
    runner = Runner(args)
    runner.git("check-ref-format", "--branch", args.base)
    for flags in ((), ("--push",)):
        remote = runner.git("remote", "get-url", *flags, "origin")
        require(remote.lower().rstrip("/").removesuffix(".git") in {
            f'git@github.com:{args.repo.lower()}', f'https://github.com/{args.repo.lower()}',
            f'ssh://git@github.com/{args.repo.lower()}'}, "origin must match --repo")
    if args.action in {"start", "launch"}:
        register(runner, args.feature, reuse=args.action == "launch")
        if args.action == "launch":
            launch(runner)
        return
    lock = runner.store / "runner.lock"
    require(not lock.exists(), f"Runner lock exists at {lock}")
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        if args.action == "retry":
            require(ID.fullmatch(args.feature), "Invalid feature ID")
            path = runner.store / (args.feature + ".json")
            state = json.loads(path.read_text(encoding="utf-8"))
            worktree = Path(state["path"])
            require(runner.git("status", "--porcelain", cwd=worktree) == "",
                    "Resolve or preserve interrupted work before retrying")
            require("pending" in state or runner.git("rev-parse", "HEAD", cwd=worktree)
                    == state.get("head", state["initial_head"]), "Unexpected HEAD after interruption")
            state.pop("running", None)
            runner.save(state)
        else:
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                jobs = {}
                runner.sweep(pool, jobs)
                while args.action == "watch":
                    time.sleep(args.interval)
                    runner.sweep(pool, jobs)
                for task in jobs.values():
                    task.result()
                runner.integrate({})
    finally:
        lock.unlink()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (WorkflowError, OSError, subprocess.SubprocessError, ValueError) as error:
        sys.exit(str(error))
