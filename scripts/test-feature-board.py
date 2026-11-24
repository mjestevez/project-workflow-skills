import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

SCRIPT = (Path(__file__).resolve().parents[1]
          / "plugins/project-workflow/skills/feature-flow/scripts/feature-board.py")
spec = importlib.util.spec_from_file_location("feature_board", SCRIPT)
board_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_module)

SPEC_DELTA = (
    "# Example\n\n## Delta\n\n### New spec: `docs/specs/example.md`\n\n"
    "- Prefix: `EX`\n- Purpose: Example spec.\n\n#### Added\n\n"
    "##### EX-001 — Example behavior\n\nThe system runs.\n\n"
    "- **Scenario: Run**\n  - Given a user\n  - When they start\n"
    "  - Then the system runs\n"
)


def entry(ident, status="draft", depends_on=()):
    return dict(id=ident, title=ident.title(), areas=[], depends_on=list(depends_on), status=status,
                path=f"docs/features/{ident}", created="2026-01-01", closed=None)


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        temporary = Path(self.temporary.name)
        self.root = root = temporary / "project"
        root.mkdir()
        self.git("init", "--initial-branch=main")
        self.git("config", "user.name", "Integration Test")
        self.git("config", "user.email", "test@example.invalid")
        for ident in ("example", "other", "later"):
            folder = root / "docs/features" / ident
            folder.mkdir(parents=True)
            (folder / "feature.md").write_text("# Draft\n", encoding="utf-8")
            (folder / "progress.md").write_text("# Progress\n", encoding="utf-8")
        self.write_index([entry("example"), entry("other"), entry("later", depends_on=["example"])])
        self.git("add", ".")
        self.git("commit", "-m", "docs(features): add drafts")
        opts = SimpleNamespace(base="main", worktrees=temporary / "worktrees", executor="codex",
                               push=False, jobs=1, timeout=60)
        with patch.object(board_module.Path, "cwd", return_value=root):
            self.board = board_module.Board(opts)
        self.addCleanup(self.board.pool.shutdown)
        self.calls = []
        self.board.agent = self.agent

    def git(self, *args, cwd=None):
        return board_module.command("git", *args, cwd=cwd or self.root)

    def write_index(self, entries, root=None):
        (Path(root or self.root) / board_module.INDEX).write_text(json.dumps(entries), encoding="utf-8")

    def agent(self, state, action, feedback):
        self.calls.append((action, feedback))
        path = Path(state["path"])
        folder = path / "docs/features/example"
        stage = "design"
        if getattr(self, "block_next", False):
            self.block_next = False
            raise board_module.Blocked("¿Google o Apple primero?")
        if action == "plan":
            (folder / "feature.md").write_text(SPEC_DELTA, encoding="utf-8")
            (folder / "sketch.html").write_text("<p>Boceto</p>", encoding="utf-8")
        elif action == "design:revise":
            (folder / "progress.md").write_text(feedback + "\n", encoding="utf-8")
        elif action == "design:approve":
            digest = json.loads(self.board.workflow(path, "revision", "example"))["revision"]
            self.board.workflow(path, "revision", "example", "--confirm", digest)
            (path / "app.txt").write_text("initial", encoding="utf-8")
            (folder / "screenshots").mkdir(exist_ok=True)
            (folder / "screenshots/01-inicio.png").write_bytes(b"\x89PNG\r\n")
            (folder / "validation.md").write_text(getattr(self, "verdict", "- Verdict: accept\n"), encoding="utf-8")
            entries = json.loads((path / board_module.INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = "implemented"
            self.write_index(entries, path)
            stage = "implementation"
        elif action == "implementation:revise":
            (path / "app.txt").write_text("revised", encoding="utf-8")
            stage = "implementation"
        elif action == "refresh":
            stage = "implementation"
        elif action == "implementation:approve":
            (folder / "progress.md").write_text("Approved implementation\n", encoding="utf-8")
            stage = "integration"
        return dict(stage=stage, summary=f"## Resumen\n\n{action}", subject="feat(app): add feature")

    def act(self, action, feedback="", feature="example"):
        self.board.act(feature, action, feedback)
        self.board.jobs[feature].result()
        return self.board.load(feature)

    def view(self, feature="example"):
        return next(item for item in self.board.snapshot()["features"] if item["id"] == feature)

    def test_feature_goes_through_the_board_and_integrates_linearly(self):
        self.assertEqual(self.view()["status"], "ready")
        self.assertEqual(self.view("later")["status"], "waiting")
        self.assertEqual(self.view("later")["depends_on"], [{"id": "example", "title": "Example", "done": False}])
        self.assertEqual(self.view()["blocks"], ["later"])
        state = self.act("start")
        self.assertEqual(state["stage"], "design")
        self.assertEqual(state["branch"], "feature/example")
        self.assertEqual(self.view()["node"], "boceto")
        self.assertEqual(self.view()["status"], "approval")
        self.assertEqual((self.view()["sketch"], self.view()["screenshots"]), (True, []))
        with self.assertRaises(board_module.WorkflowError):
            self.board.act("example", "revise", "")
        proposal = self.act("revise", "Ajusta el boceto")["head"]
        self.assertNotEqual(proposal, state["head"])
        state = self.act("approve")
        self.assertEqual((state["stage"], self.view()["node"]), ("implementation", "revision"))
        self.assertEqual((self.view()["sketch"], self.view()["screenshots"]), (False, ["01-inicio.png"]))
        self.assertIn("app.txt", self.board.diff("example"))
        self.assertFalse(self.view()["returned"])
        state = self.act("revise", "Cambia el texto")
        start = state["history"][-2]
        self.assertEqual((start["node"], start["kind"], start["reason"]),
                         ("implementacion", "back", "Cambios pedidos: Cambia el texto"))
        self.assertTrue(self.board.returned({"history": state["history"][:-1]})["returned"])
        self.assertEqual((Path(state["path"]) / "app.txt").read_text(), "revised")
        self.assertFalse(self.view()["returned"])
        nodes = [(item["node"], item["kind"]) for item in self.view()["trail"]]
        self.assertEqual(nodes, [("delta", "forward"), ("boceto", "forward"), ("delta", "back"), ("boceto", "forward"),
                                 ("plan", "forward"), ("validacion", "forward"), ("revision", "forward"),
                                 ("implementacion", "back"),
                                 ("revision", "forward")])

        (self.root / "base.txt").write_text("base moved", encoding="utf-8")
        self.git("add", "base.txt")
        self.git("commit", "-m", "chore(base): move base")
        state = self.act("approve")
        self.assertEqual(self.calls[-1][0], "refresh")
        self.assertIn("avanzó", self.view()["trail"][-2]["reason"])
        self.assertEqual(state["stage"], "implementation")
        self.assertTrue((Path(state["path"]) / "base.txt").is_file())

        state = self.act("approve")
        self.assertEqual(state["stage"], "done", state.get("error"))
        self.assertEqual(self.view()["status"], "done")
        self.assertEqual(self.git("rev-parse", "main"), state["head"])
        self.assertEqual(self.git("rev-list", "--merges", "main"), "")
        self.assertEqual(self.git("log", "--format=%s", "main").splitlines(),
                         ["feat(app): add feature", "chore(base): move base", "docs(features): add drafts"])
        self.assertEqual((self.root / "app.txt").read_text(), "revised")
        self.assertTrue((self.root / "docs/specs/example.md").is_file())
        archived = self.root / "docs/features/archive/example"
        self.assertTrue((archived / "validation.md").is_file())
        self.assertFalse((archived / "sketch.html").exists() or (archived / "screenshots").exists())
        self.assertNotIn("sketch", self.git("log", "--name-only", "--format=", "main"))
        self.assertNotIn("screenshots", self.git("log", "--name-only", "--format=", "main"))
        self.assertFalse(Path(self.board.worktrees / "example").exists())
        self.assertEqual(self.git("branch", "--list", "feature/example"), "")
        self.assertIn("app.txt", self.board.diff("example"))
        self.assertEqual(self.view("later")["status"], "ready")
        self.assertTrue(self.view("later")["depends_on"][0]["done"])
        self.board.archive("example")
        self.assertFalse(any(item["id"] == "example" for item in self.board.snapshot()["features"]))

    def test_validation_verdict_tolerates_markup_and_rejects_the_rest(self):
        accepted = ["- Verdict: accept\n", "- Verdict: **accept**\n", "- Verdict: accept   \n",
                    "- **Verdict:** Accept\n", "* Verdict: `accept`\n", "- Veredicto: aceptado\n",
                    "```md\n- Verdict: revise\n```\n- Verdict: accept\n"]
        for text in accepted:
            board_module.require_accept(text)
        rejected = {"# Validation\n": "no tiene la línea",
                    "- Verdict: revise\n": "línea 1: «- Verdict: revise»",
                    "- Verdict: block\n": "«- Verdict: block»",
                    "- Verdict: accept\n- Verdict: revise\n": "2 veredictos (líneas 1, 2)",
                    "```md\n- Verdict: accept\n```\n": "no tiene la línea"}
        for text, message in rejected.items():
            with self.assertRaises(board_module.WorkflowError) as error:
                board_module.require_accept(text)
            self.assertIn(message, str(error.exception))

    def test_missing_accept_stops_review_until_fixed(self):
        self.verdict = "- Verdict: revise\n"
        state = self.act("start")
        state = self.act("approve")
        self.assertIn("«- Verdict: revise»", state["error"])
        self.verdict = "- Verdict: **accept**\n"
        self.assertEqual(self.act("retry")["stage"], "implementation")

    def test_blocked_question_and_error_retry(self):
        self.block_next = True
        state = self.act("start")
        self.assertEqual(state["blocked"], "¿Google o Apple primero?")
        self.assertEqual(self.view()["status"], "blocked")
        state = self.act("answer", "Google")
        self.assertIn("Respuesta: Google", self.calls[-1][1])
        self.assertEqual(state["stage"], "design")
        (Path(state["path"]) / "stray.txt").write_text("x", encoding="utf-8")
        state = self.act("approve")
        self.assertIn("cambios", state["error"])
        self.assertEqual(self.view()["status"], "error")
        state = self.act("retry")
        self.assertEqual(state["stage"], "implementation")

    def test_activity_moves_working_feature(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=0)
        self.board.save(state)
        self.assertEqual(self.view()["node"], "plan")
        with patch.object(board_module.Path, "cwd", return_value=Path(state["path"])):
            board_module.record_activity("example", "delta", "Cerrando el plan técnico")
            self.assertEqual(self.view()["node"], "plan")
            with self.assertRaises(board_module.WorkflowError):
                board_module.record_activity("example", "revision", "Listo para revisar")
            board_module.record_activity("example", "cierre", "Cerrando antes de tiempo")
            self.assertEqual(self.view()["node"], "validacion")
            board_module.record_activity("example", "validacion", "Validando la exportación")
        self.assertEqual((self.view()["node"], self.view()["detail"]),
                         ("validacion", "Validando la exportación"))
        self.board.recover()
        self.assertEqual(self.view()["status"], "error")

    def test_worktree_status_moves_feature_and_reports_silence(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1000)
        self.board.save(state)
        path = Path(state["path"])
        old = time.time() - 900
        for item in [path / board_module.INDEX, *(path / "docs/features/example").glob("*")]:
            os.utime(item, (old, old))
        self.assertEqual(self.view()["node"], "plan")
        self.assertGreaterEqual(self.view()["quiet"], 10)
        for status, node in (("in_progress", "implementacion"), ("implemented", "validacion")):
            entries = json.loads((path / board_module.INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = status
            self.write_index(entries, path)
            self.assertEqual((self.view()["node"], self.view()["quiet"]), (node, 0))

    def test_repair_loops_are_shown(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1, start_node="plan")
        self.board.record(state, "start", "plan", "", "design:approve")
        self.board.save(state)
        path = Path(state["path"])

        def status(value):
            entries = json.loads((path / board_module.INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = value
            self.write_index(entries, path)
            return self.view()

        self.assertEqual(status("in_progress")["node"], "implementacion")
        self.assertEqual(status("implemented")["node"], "validacion")
        view = status("in_progress")
        self.assertEqual((view["node"], view["repairs"]), ("implementacion", 1))
        self.assertEqual(status("implemented")["node"], "validacion")
        with patch.object(board_module.Path, "cwd", return_value=path):
            board_module.record_activity("example", "reparacion", "Corrigiendo el contador")
        view = self.view()
        self.assertEqual((view["node"], view["repairs"]), ("implementacion", 2))
        repairs = [item for item in view["trail"] if item["event"] == "repair"]
        self.assertEqual([item["reason"] for item in repairs],
                         ["Reparación 1: el validador pidió cambios",
                          "Reparación 2: el validador pidió cambios · Corrigiendo el contador"])

    def test_code_edits_and_resumes_follow_the_worktree(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 5, start_node="plan")
        self.board.save(state)
        self.assertEqual((self.view()["node"], self.view()["editing"]), ("plan", None))
        (Path(state["path"]) / "app.txt").write_text("code", encoding="utf-8")
        self.board.pulses.clear()
        view = self.view()
        self.assertEqual(view["node"], "implementacion")
        self.assertEqual((view["editing"]["file"], view["editing"]["changed"]), ("app.txt", 1))
        state.pop("running")
        self.board.save(state)
        self.assertEqual(self.board.resume_node(state, "design:approve", "plan"), "implementacion")
        self.assertEqual(self.board.resume_node(state, "plan", "delta"), "delta")

    def test_close_waits_for_agents_or_stops_them(self):
        closed, release = threading.Event(), threading.Event()
        self.board.on_close = closed.set

        def slow_agent(state, action, feedback):
            release.wait(10)
            return self.agent(state, action, feedback)

        self.board.agent = slow_agent
        self.board.act("example", "start")
        self.board.close("idle")
        self.assertEqual(self.board.snapshot()["closing"], "idle")
        with self.assertRaises(board_module.WorkflowError):
            self.board.act("other", "start")
        self.assertFalse(closed.wait(0.5))
        self.board.close("cancel")
        self.assertIsNone(self.board.snapshot()["closing"])
        self.board.close("idle")
        release.set()
        self.assertTrue(closed.wait(5))
        self.assertEqual(self.board.load("example")["stage"], "design")

        closed.clear()
        self.board.closing = None

        def stuck_agent(state, action, feedback):
            board_module.stream([sys.executable, "-c", "import time; time.sleep(30)"], Path(state["path"]), 60,
                                self.board.store / "other.agent.jsonl")

        self.board.agent = stuck_agent
        self.board.act("other", "start")
        for _ in range(50):
            if self.board.threads.get("other") in board_module.PROCESSES:
                break
            time.sleep(0.1)
        started = time.time()
        self.board.close("now")
        self.assertTrue(closed.wait(5))
        self.assertLess(time.time() - started, 5)
        state = self.board.load("other")
        self.assertIn("Detenida al cerrar el tablero", state["error"])
        self.assertEqual(self.board.rest_node(state), "delta")

    def test_http_requires_token(self):
        token = "secret"
        server = board_module.ThreadingHTTPServer(("127.0.0.1", 0), board_module.handler(self.board, token))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"
        with urllib.request.urlopen(base + "/api/ping") as response:
            self.assertEqual(response.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(base + "/api/state")
        self.assertEqual(denied.exception.code, 403)
        with urllib.request.urlopen(base + f"/api/state?t={token}") as response:
            self.assertEqual(json.load(response)["base"], "main")
        with urllib.request.urlopen(base + f"/?t={token}") as response:
            self.assertIn(b"Feature", response.read())
        request = urllib.request.Request(base + "/api/features/example/archive", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(request)
        self.assertEqual(denied.exception.code, 403)

    @unittest.skipUnless(os.name == "nt", "Windows process creation flags")
    def test_state_refresh_runs_git_without_a_console(self):
        import _winapi

        calls = []
        create_process = _winapi.CreateProcess

        def guarded_create_process(*args):
            calls.append(args[1])
            self.assertTrue(args[5] & subprocess.CREATE_NO_WINDOW, args[1])
            return create_process(*args)

        with board_module.ThreadingHTTPServer(
            ("127.0.0.1", 0), board_module.handler(self.board, "test")
        ) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            base = f"http://127.0.0.1:{server.server_address[1]}"
            try:
                with patch.object(_winapi, "CreateProcess", guarded_create_process):
                    for _ in range(3):
                        with urllib.request.urlopen(base + "/api/state?t=test", timeout=5) as response:
                            self.assertEqual(json.load(response)["features"][0]["id"], "example")
                    with urllib.request.urlopen(base + "/api/ping", timeout=5) as response:
                        self.assertEqual(json.load(response), {"ok": True})
                self.assertGreaterEqual(sum("git show" in call for call in calls), 3)
            finally:
                server.shutdown()
                worker.join()

    def test_index_merges_independent_entries_and_blocks_same_entry(self):
        base = [entry("first"), entry("second")]
        local = [entry("first", "implemented"), entry("second")]
        remote = [entry("first"), entry("second", "done")]
        self.assertEqual(board_module.merge_index(base, local, remote), [local[0], remote[1]])
        with self.assertRaises(board_module.WorkflowError):
            board_module.merge_index(base, local, [entry("first", "done"), entry("second")])

    def test_executors_return_the_result_object(self):
        result = {"stage": "design", "summary": "Resumen {x}", "subject": "feat(x): add y"}
        text = f'Done.\n```json\n{json.dumps(result)}\n```\n'
        self.assertEqual(board_module.parse_result(text), result)
        with self.assertRaises(board_module.WorkflowError):
            board_module.parse_result('{"stage": "design"}')
        outputs = {
            "claude": json.dumps({"type": "assistant", "message": {"content": []}}) + "\n"
                      + json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": result}),
            "opencode": json.dumps({"type": "text", "part": {"text": text}}),
        }
        for executor, output in outputs.items():
            with patch.object(board_module, "stream", return_value=output) as stream:
                self.assertEqual(board_module.execute(executor, "prompt", {}, Path("."), 60, Path("log")), result)
                self.assertEqual(stream.call_args.args[0][0], executor)

    def test_agent_streams_become_readable_steps(self):
        roles = {}
        opencode = board_module.parse_agent_line("opencode", {
            "type": "tool_use", "timestamp": 1000_000, "part": {"tool": "subagent", "state": {
                "input": {"description": "Independent feature validation", "prompt": "You are the feature-validator"},
                "output": "The subagent is working in the background (sessionID: ses_df3432fd4ffeU82DYo2T6gDDDU)."}}},
            0, roles)
        self.assertEqual((opencode[0]["who"], opencode[0]["node"], opencode[0]["child"]["id"]),
                         ("Orquestador", "validacion", "ses_df3432fd4ffeU82DYo2T6gDDDU"))
        self.assertEqual(opencode[0]["what"], "Lanza al validador: Independent feature validation")
        shell = board_module.parse_agent_line("opencode", {"type": "tool_use", "timestamp": 1000, "part": {
            "tool": "shell", "state": {"input": {"command": "cd /tmp/x && xcodebuild test"}}}}, 0, roles)
        self.assertEqual(shell[0]["what"], "Ejecuta xcodebuild test")
        launch = board_module.parse_agent_line("claude", {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "Task",
             "input": {"subagent_type": "general-purpose", "description": "Implementer phase 1"}}]}}, 5, roles)
        self.assertEqual(launch[0]["node"], "implementacion")
        inner = board_module.parse_agent_line("claude", {"type": "assistant", "parent_tool_use_id": "t1", "message": {
            "content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/x/App/Partida.swift"}}]}}, 6, roles)
        self.assertEqual((inner[0]["who"], inner[0]["what"]), ("Implementador", "Edita Partida.swift"))
        codex = board_module.parse_agent_line("codex", {"type": "item.started", "item": {
            "type": "command_execution", "command": "./init.sh"}}, 7, roles)
        self.assertEqual(codex[0]["what"], "Ejecuta ./init.sh")
        export = {"messages": [{"time": {"created": 2_000_000}, "content": [
            {"type": "tool", "name": "read", "state": {"input": {"path": "/w/AnalisisView.swift"}}}]}]}
        self.assertEqual(board_module.child_steps(export, "Validador", 1000)[0]["what"], "Lee AnalisisView.swift")
        self.assertEqual(board_module.child_steps(export, "Validador", 3000), [])

    def test_agent_feed_drives_the_board(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1, start_node="plan")
        self.board.save(state)
        self.board.args.executor = "opencode"
        log = self.board.store / "example.agent.jsonl"

        def launch(description, at):
            return json.dumps({"type": "tool_use", "timestamp": at * 1000, "part": {"tool": "subagent", "state": {
                "input": {"description": description}, "output": "sessionID: ses_child0000000000"}}})

        now = time.time()
        log.write_text("\n".join([launch("Implementer phase 1", now), launch("Independent validation", now + 1),
                                   launch("Implementer repair", now + 2)]) + "\n", encoding="utf-8")
        export = {"messages": [{"time": {"created": (now + 3) * 1000}, "content": [
            {"type": "tool", "name": "edit", "state": {"input": {"path": "/w/Exportador.swift"}}}]}]}
        with patch.object(board_module, "command", return_value=json.dumps(export)):
            self.board.refresh_feed(state)
        view = self.view()
        self.assertEqual((view["node"], view["repairs"]), ("implementacion", 1))
        self.assertEqual((view["agent"]["who"], view["agent"]["what"]), ("Implementador", "Edita Exportador.swift"))
        self.assertEqual([item["what"] for item in view["feed"]][:2],
                         ["Lanza al implementador: Implementer phase 1", "Lanza al validador: Independent validation"])


class SessionsTest(unittest.TestCase):
    def test_planner_and_implementer_sessions_are_kept_for_three_stages(self):
        def launch(description, child):
            return json.dumps({"type": "tool_use", "timestamp": 1000, "part": {"tool": "subagent", "state": {
                "input": {"description": description}, "output": f"sessionID: {child}"}}})

        with tempfile.TemporaryDirectory() as temporary:
            log = Path(temporary) / "agent.jsonl"
            state = {}
            log.write_text("\n".join([launch("Planner: delta", "ses_planner000000001"),
                                      launch("Implementer phase 1", "ses_implement0000001"),
                                      launch("Independent validation", "ses_validator0000001")]), encoding="utf-8")
            board_module.remember_sessions(state, log)
            self.assertEqual(state["sessions"], {"planner": {"id": "ses_planner000000001", "stages": 1},
                                                 "implementer": {"id": "ses_implement0000001", "stages": 1}})
            log.write_text(launch("Implementer repair", "ses_implement0000001"), encoding="utf-8")
            board_module.remember_sessions(state, log)
            board_module.remember_sessions(state, log)
            self.assertEqual(state["sessions"]["implementer"]["stages"], 3)
            self.assertEqual(state["sessions"]["planner"]["stages"], 1)
            log.write_text(launch("Implementer repair", "ses_implement0000002"), encoding="utf-8")
            board_module.remember_sessions(state, log)
            self.assertEqual(state["sessions"]["implementer"], {"id": "ses_implement0000002", "stages": 1})


class ContextTest(unittest.TestCase):
    def test_context_keeps_what_each_role_needs(self):
        workflow = SCRIPT.with_name("workflow.py")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "docs/features/demo"
            folder.mkdir(parents=True)
            (root / "docs/specs").mkdir()
            (root / "docs/specs/demo.md").write_text(
                "# Demo\n\n## Business Rules\n\n- Rule one.\n\n## Requirements\n\n"
                "### DEM-001 — Kept\n\nKept body.\n\n### DEM-002 — Changed\n\nOld body.\n\n## History\n\n- Old.\n")
            (folder / "feature.md").write_text(
                "# Demo\n\n## Motivation\n\nWhy.\n\n## Client Summary\n\nPlain.\n\n## Delta\n\n"
                "### `docs/specs/demo.md`\n\n#### Modified\n\n##### DEM-002 — Changed\n\nNew body.\n\n"
                "## Acceptance Criteria\n\n- Works.\n")
            (folder / "plan.md").write_text(
                "# Plan\n\n## Repository Research\n\nFiles.\n\n## Technical Approach\n\nHow.\n\n"
                "## Verification Plan\n\n| DEM-002 | test | pass |\n\n## Validator Checklist\n\n- [ ] Check.\n")
            (folder / "progress.md").write_text(
                "# Progress\n\n<!--\n## YYYY-MM-DD — template\n-->\n\n## 2026-01-01 — First\n\n- Done: a lot.\n"
                "- Decisions or deviations: kept the API.\n\n## 2026-01-02 — Last\n\n- Done: latest work.\n")

            def run(role):
                return subprocess.run([sys.executable, str(workflow), "--root", str(root), "context", "demo",
                                       "--role", role], capture_output=True, text=True, check=True).stdout

            implementer, validator = run("implementer"), run("validator")
            for text in (implementer, validator):
                self.assertNotIn("Why.", text)
                self.assertNotIn("Files.", text)
                self.assertNotIn("template", text)
                self.assertNotIn("a lot.", text)
                self.assertIn("kept the API.", text)
                self.assertIn("latest work.", text)
                self.assertIn("Rule one.", text)
                self.assertIn("### DEM-001 — Kept", text)
                self.assertNotIn("Kept body.", text)
                self.assertIn("Old body.", text)
                self.assertNotIn("- Old.", text)
            self.assertIn("How.", implementer)
            self.assertNotIn("Plain.", implementer)
            self.assertNotIn("Check.", implementer)
            self.assertNotIn("How.", validator)
            self.assertIn("Plain.", validator)
            self.assertIn("Check.", validator)


if __name__ == "__main__":
    unittest.main()
