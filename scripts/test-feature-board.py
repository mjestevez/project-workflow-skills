import importlib.util
import json
import os
import re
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
          / "plugins/feature-board/skills/feature-board/scripts/feature-board.py")
FLOW = Path(__file__).resolve().parents[1] / "plugins/project-workflow/skills/feature-flow"
spec = importlib.util.spec_from_file_location("feature_board", SCRIPT)
board_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(board_module)
MATCHERS = board_module.Flow(FLOW).matchers
INDEX = "docs/features/feature_list.json"

SPEC_DELTA = (
    "# Example\n\n## Delta\n\n### New spec: `docs/specs/example.md`\n\n"
    "- Prefix: `EX`\n- Purpose: Example spec.\n\n#### Added\n\n"
    "##### EX-001 — Example behavior\n\nThe system runs.\n\n"
    "- **Scenario: Run**\n  - Given a user\n  - When they start\n"
    "  - Then the system runs\n"
)


def entry(ident, status="draft", depends_on=(), visual=False):
    return dict(id=ident, title=ident.title(), areas=[], depends_on=list(depends_on), status=status, visual=visual,
                path=f"docs/features/{ident}", created="2026-01-01", closed=None)


class BoardCase(unittest.TestCase):
    """A repository with three drafts and the feature-flow manifest on the board."""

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
        opts = SimpleNamespace(base="main", worktrees=temporary / "worktrees", executor="codex", workflow=FLOW,
                               push=False, jobs=1, timeout=60, auto_diagnose=False)
        with patch.object(board_module.Path, "cwd", return_value=root):
            self.board = board_module.Board(opts)
        self.addCleanup(self.board.pool.shutdown)
        # Keep the tests away from the real Codex rollouts.
        self.board.codex_home = temporary / "codex"
        self.calls = []
        self.board.agent = self.agent

    def git(self, *args, cwd=None):
        return board_module.command("git", *args, cwd=cwd or self.root)

    def write_index(self, entries, root=None):
        (Path(root or self.root) / INDEX).write_text(json.dumps(entries), encoding="utf-8")

    def agent(self, state, action, feedback):
        self.calls.append((action, feedback))
        path = Path(state["path"])
        folder = path / "docs/features/example"
        stage = "design"
        if getattr(self, "block_next", False):
            self.block_next = False
            raise board_module.Blocked("¿Google o Apple primero?", ["Google", "Apple"])
        if action == "plan":
            (folder / "feature.md").write_text(SPEC_DELTA, encoding="utf-8")
        elif action == "design:revise":
            (folder / "progress.md").write_text(feedback + "\n", encoding="utf-8")
        elif action == "design:approve":
            digest = json.loads(self.board.workflow(path, "revision", "example"))["revision"]
            self.board.workflow(path, "revision", "example", "--confirm", digest)
            (path / "app.txt").write_text("initial", encoding="utf-8")
            (folder / "screenshots").mkdir(exist_ok=True)
            (folder / "screenshots/01-inicio.png").write_bytes(b"\x89PNG\r\n")
            (folder / "validation.md").write_text(getattr(self, "verdict", "- Verdict: accept\n"), encoding="utf-8")
            entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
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



class BoardTest(BoardCase):
    def test_final_review_tries_the_app_by_hand_and_stops_it_on_a_decision(self):
        self.act("start")
        state = self.act("approve")
        path = Path(state["path"])
        server = f'{sys.executable} -c "import time; time.sleep(60)"'
        (path / "ENVIRONMENT.md").write_text(
            f"# Environment\n\n## Try\n\n- `web` — run: `{server}`\n- `roto` — run: `{sys.executable} -c \"exit(3)\"`\n",
            encoding="utf-8")
        self.board.targets.clear()
        self.assertEqual(self.view()["try"], {"targets": [{"name": "web", "open": None}, {"name": "roto", "open": None}],
                                              "running": None, "error": ""})
        with self.assertRaises(board_module.WorkflowError):
            self.board.try_app("example", "otra")
        self.board.try_app("example", "web")
        self.assertEqual(self.view()["try"]["running"], "web")
        process = self.board.trials["example"]["process"]
        self.board.stop_try("example")
        process.wait(10)
        self.assertIsNone(self.view()["try"]["running"])
        self.board.try_app("example", "roto")
        self.board.trials["example"]["process"].wait(10)
        self.assertIn("«roto» terminó con código 3", self.view()["try"]["error"])
        self.board.try_app("example", "web")
        process = self.board.trials["example"]["process"]
        self.act("revise", "Cambia el texto")
        process.wait(10)
        self.assertNotIn("example", self.board.trials)

    def test_feature_goes_through_the_board_and_integrates_linearly(self):
        self.assertEqual(self.view()["status"], "ready")
        self.assertEqual(self.view("later")["status"], "waiting")
        self.assertEqual(self.view("later")["depends_on"], [{"id": "example", "title": "Example", "done": False}])
        self.assertEqual(self.view()["blocks"], ["later"])
        state = self.act("start")
        self.assertEqual(state["stage"], "design")
        self.assertEqual(state["branch"], "feature/example")
        self.assertEqual(self.view()["node"], "aprobacion")
        self.assertEqual(self.view()["status"], "approval")
        self.assertEqual(self.view()["artifacts"], [])
        with self.assertRaises(board_module.WorkflowError):
            self.board.act("example", "revise", "")
        proposal = self.act("revise", "Ajusta el boceto")["head"]
        self.assertNotEqual(proposal, state["head"])
        state = self.act("approve")
        self.assertEqual((state["stage"], self.view()["node"]), ("implementation", "revision"))
        # The captures are the visual validator's only: the board shows no tab of them.
        self.assertEqual(self.view()["artifacts"], [])
        self.assertIsNone(self.view()["try"])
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
        self.assertEqual(nodes, [("delta", "forward"), ("aprobacion", "forward"), ("delta", "back"),
                                 ("aprobacion", "forward"), ("implementacion", "forward"), ("validacion", "forward"), ("revision", "forward"),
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
        self.assertFalse((archived / "prototype").exists() or (archived / "screenshots").exists())
        self.assertNotIn("prototype/", self.git("log", "--name-only", "--format=", "main"))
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
        self.assertEqual((self.view()["status"], self.view()["options"]), ("blocked", ["Google", "Apple"]))
        state = self.act("answer", "Google")
        self.assertIn("Respuesta: Google", self.calls[-1][1])
        self.assertEqual(self.view()["options"], [])
        self.assertEqual(state["stage"], "design")
        (Path(state["path"]) / "stray.txt").write_text("x", encoding="utf-8")
        state = self.act("approve")
        self.assertIn("cambios", state["error"])
        self.assertEqual(self.view()["status"], "error")
        state = self.act("retry")
        self.assertEqual(state["stage"], "implementation")

    def settle(self, feature="example"):
        """Wait until the item stops working, including stages the board chains on its own."""
        deadline = time.time() + 30
        while time.time() < deadline:
            time.sleep(0.2)
            task = self.board.jobs.get(feature)
            if task and task.done() and not self.board.load(feature).get("running"):
                time.sleep(0.3)
                if self.board.jobs.get(feature) is task:
                    return self.board.load(feature)
        self.fail("The item kept working")

    def fail_approval_with(self, outcome, details=""):
        """Approve the design with a stray file, so the stage fails, and let the board diagnose it on its own."""
        self.board.auto_diagnose = True
        diagnoses = []

        def diagnostician(state, role, task, *args, **kwargs):
            diagnoses.append((role, task))
            if outcome == "fixed":
                (Path(state["path"]) / "stray.txt").unlink()
            return dict(outcome=outcome, summary="Sobraba stray.txt", subject="", details=details)

        self.board.role = diagnostician
        state = self.act("start")
        (Path(state["path"]) / "stray.txt").write_text("x", encoding="utf-8")
        self.act("approve")
        return self.settle(), diagnoses

    def conflict_at_close(self, outcome, details=""):
        """Reach the final review, move the base so it conflicts with the item, and approve with an integrator stub."""
        self.board.auto_diagnose = True
        roles = []

        def integrator(state, role, task, *args, **kwargs):
            roles.append((role, task))
            if role == "integrator" and outcome == "resolved":
                path = Path(state["path"])
                (path / "app.txt").write_text("both", encoding="utf-8")
                self.git("add", "app.txt", cwd=path)
            return dict(outcome=outcome, summary="Combiné los dos lados", subject="", details=details)

        self.board.role = integrator
        self.act("start")
        self.act("approve")
        (self.root / "app.txt").write_text("base side", encoding="utf-8")
        self.git("add", "app.txt")
        self.git("commit", "-m", "feat(base): add app")
        self.act("approve")
        return self.settle(), roles

    def test_a_conflict_with_the_base_is_resolved_by_the_integrator(self):
        state, roles = self.conflict_at_close("resolved")
        self.assertEqual([role for role, _ in roles], ["integrator"])
        self.assertIn("- app.txt", roles[0][1])
        self.assertIn("not a failure to investigate", roles[0][1])
        self.assertNotIn("error", state)
        self.assertEqual(state["stage"], "implementation")
        self.assertEqual((Path(state["path"]) / "app.txt").read_text(), "both")
        self.assertEqual(self.board.flow.label("integrator"), "Integración")
        self.assertEqual(self.board.flow.role("integrator")["avatar"], "archivist")
        state = self.act("approve")
        self.assertEqual(state["stage"], "done", state.get("error"))
        self.assertEqual((self.root / "app.txt").read_text(), "both")

    def test_a_conflict_the_integrator_cannot_settle_waits_for_the_user(self):
        state, roles = self.conflict_at_close("blocked", "Las dos features cambian el texto de app.txt: ¿cuál vale?")
        self.assertEqual([role for role, _ in roles], ["integrator"])
        self.assertIn("¿cuál vale?", state["error"])
        self.assertTrue(state["needs_user"])
        # The merge is aborted, so the worktree is left as it was before closing.
        self.assertEqual(self.git("status", "--porcelain", cwd=Path(state["path"])), "")

    def test_a_failed_stage_is_diagnosed_fixed_and_resumed_on_its_own(self):
        state, diagnoses = self.fail_approval_with("fixed")
        self.assertEqual([role for role, _ in diagnoses], ["diagnostician"])
        self.assertIn("cambios", diagnoses[0][1])
        self.assertEqual(state["stage"], "implementation")
        self.assertNotIn("error", state)
        self.assertNotIn("diagnoses", state)
        self.assertEqual(state["diagnosis"], "Sobraba stray.txt")
        self.assertIn("Diagnóstico automático del error", [entry.get("reason") for entry in state["history"]])

    def test_an_error_outside_the_worktree_waits_for_the_user(self):
        state, diagnoses = self.fail_approval_with("blocked", "Inicia sesión en el CLI")
        self.assertEqual(len(diagnoses), 1)
        self.assertIn("Inicia sesión en el CLI", state["error"])
        self.assertTrue(state["needs_user"])
        self.assertEqual(self.view()["status"], "error")

    def test_suggested_answers_are_short_lines_without_markers(self):
        self.assertEqual(board_module.answer_options("1. Sí, con Google\n- No\n\n* Más tarde\n• Otra\nQuinta"),
                         ["Sí, con Google", "No", "Más tarde", "Otra"])
        self.assertEqual(board_module.answer_options(""), [])

    def test_activity_moves_working_feature(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=0)
        self.board.save(state)
        self.assertEqual(self.view()["node"], "implementacion")
        with patch.object(board_module.Path, "cwd", return_value=Path(state["path"])):
            board_module.record_activity("example", "delta", "Cerrando el plan técnico", self.board.flow.reportable)
            self.assertEqual(self.view()["node"], "implementacion")
            with self.assertRaises(board_module.WorkflowError):
                board_module.record_activity("example", "revision", "Listo para revisar", self.board.flow.reportable)
            board_module.record_activity("example", "cierre", "Cerrando antes de tiempo", self.board.flow.reportable)
            self.assertEqual(self.view()["node"], "implementacion")
            board_module.record_activity("example", "validacion", "Validando la exportación", self.board.flow.reportable)
        self.assertEqual((self.view()["node"], self.view()["detail"]),
                         ("validacion", "Validando la exportación"))
        self.board.recover()
        self.assertEqual(self.view()["status"], "error")

    def test_the_running_step_decides_the_node_not_the_agents_guesses(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1, start_node="implementacion")
        self.board.save(state)
        path = Path(state["path"])
        nodes = self.board.flow.reportable

        def step(node, text="", board=True):
            time.sleep(0.01)
            with patch.object(board_module.Path, "cwd", return_value=path):
                board_module.record_activity("example", node, text, nodes, step=board)
            return self.view()

        self.assertEqual(step("implementacion", "Implementa la feature")["node"], "implementacion")
        # The implementer writes implemented before its session ends: the card stays with it.
        entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
        entries[0]["status"] = "implemented"
        self.write_index(entries, path)
        self.assertEqual(self.view()["node"], "implementacion")
        self.assertEqual(step("validacion", "Valida")["node"], "validacion")
        # The validator reading visual-review.md does not move it to the visual review.
        self.assertEqual(step("visual", "Lee visual-review.md", board=False)["node"], "validacion")
        view = step("reparacion", "Repara: ronda 1")
        self.assertEqual((view["node"], view["repairs"]), ("reparacion", 1))
        self.assertEqual(step("validacion", "Revalida")["node"], "validacion")
        # Replanning shows the planner on the delta, behind the implementation.
        self.assertEqual(step("delta", "Revisa el cambio del delta")["node"], "delta")

    def test_worktree_status_moves_feature_and_reports_silence(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1000)
        self.board.save(state)
        path = Path(state["path"])
        old = time.time() - 900
        for item in [path / INDEX, *(path / "docs/features/example").glob("*")]:
            os.utime(item, (old, old))
        self.assertEqual(self.view()["node"], "implementacion")
        self.assertGreaterEqual(self.view()["quiet"], 10)
        for status, node in (("in_progress", "implementacion"), ("implemented", "validacion")):
            entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = status
            self.write_index(entries, path)
            self.assertEqual((self.view()["node"], self.view()["quiet"]), (node, 0))

    def test_repair_loops_are_shown(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1, start_node="implementacion")
        self.board.record(state, "start", "implementacion", "", "design:approve")
        self.board.save(state)
        path = Path(state["path"])

        def status(value):
            entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = value
            self.write_index(entries, path)
            return self.view()

        self.assertEqual(status("in_progress")["node"], "implementacion")
        self.assertEqual(status("implemented")["node"], "validacion")
        view = status("in_progress")
        self.assertEqual((view["node"], view["repairs"]), ("reparacion", 1))
        self.assertEqual(status("implemented")["node"], "validacion")
        with patch.object(board_module.Path, "cwd", return_value=path):
            board_module.record_activity("example", "reparacion", "Corrigiendo el contador", self.board.flow.reportable)
        view = self.view()
        self.assertEqual((view["node"], view["repairs"]), ("reparacion", 2))
        repairs = [item for item in view["trail"] if item["event"] == "repair"]
        self.assertEqual([item["reason"] for item in repairs],
                         ["Reparación 1: los validadores pidieron cambios",
                          "Reparación 2: los validadores pidieron cambios · Corrigiendo el contador"])

    def test_code_edits_and_resumes_follow_the_worktree(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 5, start_node="implementacion")
        self.board.save(state)
        self.assertEqual((self.view()["node"], self.view()["editing"]), ("implementacion", None))
        (Path(state["path"]) / "app.txt").write_text("code", encoding="utf-8")
        self.board.pulses.clear()
        view = self.view()
        self.assertEqual(view["node"], "implementacion")
        self.assertEqual((view["editing"]["file"], view["editing"]["changed"]), ("app.txt", 1))
        state.pop("running")
        self.board.save(state)
        self.assertEqual(self.board.resume_node(state, "design:approve", "implementacion"), "implementacion")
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
        # The query token reaches the prototype page in a frame, so it never authorizes a change.
        request = urllib.request.Request(base + f"/api/features/example/archive?t={token}", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(request)
        self.assertEqual(denied.exception.code, 403)
        with urllib.request.urlopen(base + f"/api/state?t={token}") as response:
            self.assertEqual(json.load(response)["base"], "main")
        with urllib.request.urlopen(base + f"/?t={token}") as response:
            self.assertIn(b'<h1 id="title">', response.read())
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

    def test_result_fields_become_strings(self):
        fields = ("outcome", "details", "options", "subject")
        result = {"outcome": "replan", "details": [{"id": "api"}], "options": ["Sí", "No"], "subject": None}
        self.assertEqual(board_module.string_fields(result, fields),
                         {"outcome": "replan", "details": '[{"id": "api"}]', "options": "Sí\nNo", "subject": ""})
        self.assertNotIn("subject", board_module.string_fields({"outcome": "done"}, fields))

    def test_executors_return_the_result_object(self):
        result = {"stage": "design", "summary": "Resumen {x}", "subject": "feat(x): add y"}
        text = f'Done.\n```json\n{json.dumps(result)}\n```\n'
        self.assertEqual(board_module.parse_result(text), result)
        with self.assertRaises(board_module.WorkflowError):
            board_module.parse_result('{"stage": "design"}')
        outputs = {
            "claude": json.dumps({"type": "assistant", "message": {"content": []}}) + "\n"
                      + json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": result,
                                    "session_id": "claude-1"}),
            "opencode": json.dumps({"type": "text", "sessionID": "ses_1", "part": {"text": text}}),
        }
        sessions = {"claude": "claude-1", "opencode": "ses_1"}
        for executor, output in outputs.items():
            with patch.object(board_module, "stream", return_value=output) as stream:
                self.assertEqual(board_module.execute(executor, "prompt", {}, Path("."), 60, Path("log")),
                                 (result, sessions[executor]))
                self.assertEqual(stream.call_args.args[0][0], executor)
                board_module.execute(executor, "prompt", {}, Path("."), 60, Path("log"), resume="old")
                args = stream.call_args.args[0]
                self.assertEqual(args[args.index("old") - 1], "--resume" if executor == "claude" else "--session")

        def codex(args, cwd, timeout, log, stdin=None, env=None, recover=None):
            Path(args[args.index("--output-last-message") + 1]).write_text(json.dumps(result), encoding="utf-8")
            return json.dumps({"type": "thread.started", "thread_id": "thread-1"})

        with patch.object(board_module, "stream", side_effect=codex) as stream:
            log = self.root / "executor.jsonl"
            self.assertEqual(board_module.execute("codex", "prompt", {}, self.root, 60, log),
                             (result, "thread-1"))
            board_module.execute("codex", "prompt", {}, self.root, 60, log, resume="thread-1")
            self.assertEqual(stream.call_args.args[0][3:5], ["exec", "resume"])
            self.assertEqual(stream.call_args.args[0][-2:], ["thread-1", "-"])

    def test_each_executor_reports_the_tokens_it_spent(self):
        codex = [{"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 600, "output_tokens": 50}}]
        claude = [{"type": "result", "usage": {"input_tokens": 10, "cache_read_input_tokens": 900,
                                               "cache_creation_input_tokens": 90, "output_tokens": 40}}]
        opencode = [{"type": "step_finish", "part": {"tokens": {"input": 100, "output": 20, "reasoning": 5,
                                                                 "cache": {"read": 300, "write": 0}}}}] * 2
        self.assertEqual(board_module.stream_tokens(codex), {"input": 1000, "cached": 600, "output": 50})
        self.assertEqual(board_module.stream_tokens(claude), {"input": 1000, "cached": 990, "output": 40})
        self.assertEqual(board_module.stream_tokens(opencode), {"input": 800, "cached": 600, "output": 50})

    def test_a_card_adds_up_its_agent_time_and_tokens(self):
        self.board.register("example")
        self.assertIsNone(self.view()["spent"])
        script = ("import json; print(json.dumps({'type': 'turn.completed', 'usage': "
                  "{'input_tokens': 500, 'cached_input_tokens': 100, 'output_tokens': 20}}))")
        board_module.stream([sys.executable, "-c", script], self.board.root, 30, self.board.store / "example.agent.jsonl")
        with (self.board.store / "example--ui.agent.metrics.jsonl").open("a", encoding="utf-8") as metrics:
            metrics.write(json.dumps({"started": 100, "process_exited": 160, "usage": [
                {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5}]}) + "\n")
        spent = self.view()["spent"]
        self.assertEqual((spent["input"], spent["cached"], spent["output"]), (510, 100, 25))
        self.assertGreaterEqual(spent["seconds"], 60)
        self.assertIsNone(spent["since"])
        board_module.LIVE[str(self.board.store / "example.agent.jsonl")] = 1234.0
        self.addCleanup(board_module.LIVE.clear)
        self.assertEqual(self.view()["spent"]["since"], 1234.0)

    def test_a_failed_executor_reports_the_reason_from_its_stream(self):
        log = self.board.store / "failed.agent.jsonl"
        script = ("import json; print(json.dumps({'type': 'result', 'is_error': True, "
                  "'result': 'Failed to authenticate: OAuth session expired'})); raise SystemExit(1)")
        with self.assertRaisesRegex(board_module.WorkflowError, "Failed to authenticate: OAuth session expired"):
            board_module.stream([sys.executable, "-c", script], self.board.root, 30, log)
        with self.assertRaisesRegex(board_module.WorkflowError, "terminó con el código 3"):
            board_module.stream([sys.executable, "-c", "raise SystemExit(3)"], self.board.root, 30, log)
        self.assertEqual(board_module.stream_error([{"type": "turn.failed", "error": {"message": "stream error"}}]),
                         "stream error")
        self.assertEqual(board_module.stream_error([{"type": "error", "message": "Reconnecting"}]), "Reconnecting")
        self.assertEqual(board_module.stream_error([{"type": "session.error",
                                                     "error": {"name": "APIError", "data": {"message": "bad key"}}}]),
                         "bad key")

    def test_stream_keeps_only_a_valid_result_after_timeout(self):
        log = self.root / "executor.jsonl"
        answer = self.root / "answer.json"
        script = ("import json, pathlib, sys, time; "
                  "pathlib.Path(sys.argv[1]).write_text(json.dumps({'outcome': 'implemented'})); "
                  "time.sleep(30)")
        args = [sys.executable, "-c", script, str(answer)]
        board_module.stream(args, self.root, 1, log, stdin="prompt", recover=lambda: answer.is_file())
        with self.assertRaisesRegex(board_module.ExecutorError, "sin un resultado válido"):
            board_module.stream(args, self.root, 1, log, recover=lambda: False)
        records = list(board_module.json_lines(log.with_suffix(".metrics.jsonl").read_text()))
        self.assertEqual([(item["timed_out"], item["recovered"]) for item in records],
                         [(True, True), (True, False)])

    def test_implementation_approval_needs_no_agent(self):
        self.act("start")
        self.act("approve")
        self.board.agent = board_module.Board.agent.__get__(self.board)
        with patch.object(board_module, "execute") as execute:
            state = self.act("approve")
        execute.assert_not_called()
        self.assertEqual(state["stage"], "done", state.get("error"))
        progress = (self.root / "docs/features/archive/example/progress.md").read_text(encoding="utf-8")
        self.assertIn("Implementation approved on the board", progress)

    def test_board_runs_each_role_in_its_own_session(self):
        self.board.agent = board_module.Board.agent.__get__(self.board)
        calls, script = [], []

        def status(path, value):
            entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = value
            self.write_index(entries, path)

        def planner_design(path):
            (path / "docs/features/example/feature.md").write_text(SPEC_DELTA, encoding="utf-8")

        def implement(text):
            def write(path):
                (path / "app.txt").write_text(text, encoding="utf-8")
                status(path, "implemented")
            return write

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            role = title.rsplit(" · ", 1)[1]
            expected, outcome, write, details = script.pop(0)
            self.assertEqual(role, expected)
            calls.append((role, resume, prompt))
            if write:
                write(Path(path))
            summaries = {"planner": "### Decisiones del plan\n\n- Reusar el exportador",
                         "implementer": "### Cómo probarlo\n\n- ./init.sh\n\n### Qué se ha hecho a nivel técnico"
                                        "\n\n- Nuevo campo",
                         "validator": "### Validación\n\n- accept\n\n### Qué cambia para el usuario\n\n- Exporta"}
            result = {"outcome": outcome, "summary": summaries[role] if outcome in {"design", "implemented", "accept"}
                      else f"## {role}", "subject": "feat(app): add feature",
                      "details": details}
            if outcome == "drafted":
                result["options"] = []  # Some models return options as a JSON list.
            if outcome == "revise":
                result["details"] = [details]  # And details too, despite the schema.
            if outcome == "implemented":
                result["details"] = []
            return result, resume or f"{role}-{len(calls)}"

        script += [("planner", "drafted", planner_design, ""), ("planner", "design", lambda path: status(path, "specified"), "")]
        with patch.object(board_module, "execute", side_effect=fake):
            state = self.act("start")
            self.assertEqual(state["stage"], "design", state.get("error"))
            self.assertIn("### Decisiones del plan\n\n- Reusar el exportador", state["summary"])
            path = Path(state["path"])
            self.assertEqual(json.loads((path / INDEX).read_text())[0]["status"], "specified")
            self.assertFalse((self.board.worktrees / "example--plan").exists())
            script += [("implementer", "implemented", implement("first"), ""),
                       ("validator", "revise", None, "Fix the label"),
                       ("implementer", "implemented", implement("repaired"), ""),
                       ("validator", "accept", None, "# Validation\n\n- Verdict: accept")]
            state = self.act("approve")
            self.assertEqual(state["stage"], "implementation", state.get("error"))
            self.assertEqual(re.findall(r"^### (.+)$", state["summary"], re.M),
                             ["Qué cambia para el usuario", "Qué se ha hecho a nivel técnico", "Validación",
                              "Cómo probarlo"])
            self.assertEqual((path / "app.txt").read_text(), "repaired")
            # The panel keeps where validation failed and the brief the repair got.
            log = self.view()["repair_log"]
            self.assertEqual([(item["round"], item["who"], item["outcome"], item["brief"]) for item in log],
                             [(1, "Validador", "revise", "Fix the label")])
            self.assertIn("- Verdict: accept", (path / "docs/features/example/validation.md").read_text())
            self.assertTrue(json.loads(self.board.workflow(path, "revision", "example"))["confirmed"])
            def amend(path):
                feature = path / "docs/features/example/feature.md"
                feature.write_text(feature.read_text(encoding="utf-8") + "\n- Clarified wording.\n", encoding="utf-8")
                self.board.workflow(path, "revision", "example", "--amend", "Clarify the wording")

            script += [("implementer", "replan", None, "The label wording is ambiguous"),
                       ("planner", "amended", amend, ""),
                       ("implementer", "implemented", implement("clarified"), ""),
                       ("validator", "accept", None, "# Validation\n\n- Verdict: accept")]
            state = self.act("revise", "Revisa el texto")
            self.assertEqual(state["stage"], "implementation", state.get("error"))
            progress = (path / "docs/features/example/progress.md").read_text(encoding="utf-8")
            self.assertIn("Delta amended without changing the agreed behavior", progress)
            # An amendment during a repair finishes the repair and revalidates only what changed.
            self.assertIn("Finish the repair you were doing", calls[-2][2])
            self.assertIn("Revalidate the feature after a repair", calls[-1][2])
            # A planner session idle past the prompt cache is not resumed: a new one reads the item again.
            stale = self.board.load("example")
            # The plan's session keeps its strong model when the planner resumes it to replan.
            self.assertEqual((stale["sessions"]["planner"]["id"], stale["sessions"]["planner"]["uses"],
                              stale["sessions"]["planner"]["profile"]), ("planner-2", 2, "strong"))
            stale["sessions"]["planner"]["at"] -= board_module.REUSE_IDLE
            self.board.save(stale)
            script += [("implementer", "replan", None, "The export needs a new field"),
                       ("planner", "design", lambda path: (path / "docs/features/example/progress.md").write_text(
                           "# Progress\n\nReplanned\n", encoding="utf-8"), "")]
            state = self.act("revise", "Añade el campo")
            self.assertEqual(state["stage"], "design", state.get("error"))
        roles = [(role, resume) for role, resume, _ in calls]
        # The plan starts a new planner session; later planner steps resume that one.
        self.assertEqual(roles, [("planner", None), ("planner", None), ("implementer", None), ("validator", None),
                                 ("implementer", None), ("validator", None),
                                 ("implementer", None), ("planner", "planner-2"),
                                 ("implementer", None), ("validator", None),
                                 ("implementer", None), ("planner", None)])
        self.assertIn("feature-delta/SKILL.md", calls[0][2])
        self.assertIn("Write only the delta part", calls[0][2])
        self.assertIn("Write only the plan part", calls[1][2])
        self.assertIn("their status never blocks this one", calls[2][2])
        self.assertIn("Fix the label", calls[4][2])
        self.assertIn("Revisa el texto", calls[6][2])
        self.assertIn("Añade el campo", calls[10][2])
        self.assertIn("The label wording is ambiguous", calls[7][2])
        self.assertIn("did not implement it", calls[3][2])
        # The validation after the repair checks the findings and what the repair changed, not everything again.
        self.assertIn("Validate the feature against its contract", calls[3][2])
        self.assertIn("Revalidate the feature after a repair", calls[5][2])
        self.assertIn("Findings of the last validation: Fix the label.", calls[5][2])
        self.assertIn("Files the repair changed: app.txt.", calls[5][2])
        sessions = {role: {key: value for key, value in session.items() if key != "at"}
                    for role, session in state["sessions"].items()}
        self.assertEqual(sessions["planner"], {"id": "planner-12", "uses": 1, "profile": "standard"})
        self.assertEqual(sessions["implementer"], {"id": "implementer-11", "uses": 1, "profile": "standard"})
        self.assertNotIn("validator", state["sessions"])

    def run_phases(self, outcomes):
        """Start and approve the example feature with the implementer returning outcomes, then a validator accept."""
        self.board.agent = board_module.Board.agent.__get__(self.board)
        calls, script = [], [("planner", "drafted"), ("planner", "design")] \
            + [("implementer", outcome) for outcome in outcomes] \
            + [("validator", "accept")]

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            role = title.rsplit(" · ", 1)[1]
            expected, outcome = script.pop(0)
            self.assertEqual(role, expected)
            calls.append((role, resume, prompt))
            path = Path(path)
            if role == "planner":
                (path / "docs/features/example/feature.md").write_text(SPEC_DELTA, encoding="utf-8")
            if role == "implementer":
                (path / "app.txt").write_text(f"phase {len(calls)}", encoding="utf-8")
                entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
                entries[0]["status"] = "implemented" if outcome == "implemented" else "in_progress"
                self.write_index(entries, path)
            summary = {"planner": "### Decisiones del plan\n\n- Por fases",
                       "implementer": "### Cómo probarlo\n\n- ./init.sh\n\n### Qué se ha hecho a nivel técnico\n\n- Campo",
                       "validator": "### Validación\n\n- accept\n\n### Qué cambia para el usuario\n\n- Exporta"}[role]
            details = "# Validation\n\n- Verdict: accept" if role == "validator" else ""
            return {"outcome": outcome, "summary": summary, "subject": "feat(app): add feature",
                    "details": details}, f"{role}-{len(calls)}"

        with patch.object(board_module, "execute", side_effect=fake):
            self.assertEqual(self.act("start")["stage"], "design")
            state = self.act("approve")
        return state, calls

    def test_the_implementer_runs_each_plan_phase_in_a_new_session(self):
        state, calls = self.run_phases(["phase", "phase", "implemented"])
        self.assertEqual(state["stage"], "implementation", state.get("error"))
        implementers = [(resume, prompt) for role, resume, prompt in calls if role == "implementer"]
        self.assertEqual([resume for resume, _ in implementers], [None, None, None])
        self.assertIn("Implement only the next pending phase of plan.md", implementers[0][1])
        self.assertIn("Implement the feature following plan.md", implementers[0][1])
        for _, prompt in implementers[1:]:
            self.assertIn("Continue the implementation from the last progress.md entry.", prompt)
        self.assertEqual(calls[-1][0], "validator")

    def test_too_many_plan_phases_block_the_feature(self):
        state, calls = self.run_phases(["phase"] * 7)
        self.assertEqual(state["blocked"], "La implementación pasó de 6 fases")
        self.assertEqual(len([call for call in calls if call[0] == "implementer"]), 7)

    def test_codex_and_claude_report_their_quota(self):
        day = Path(self.board.codex_home) / "sessions" / time.strftime("%Y/%m/%d")
        day.mkdir(parents=True)
        limits = {"primary": {"used_percent": 96.0, "window_minutes": 300, "resets_at": 1795760349},
                  "secondary": {"used_percent": 40.0, "window_minutes": 10080, "resets_at": 1796200667}}
        (day / "rollout-a.jsonl").write_text("\n".join(json.dumps(line) for line in [
            {"timestamp": "2026-11-27T10:00:00Z", "payload": {"type": "token_count", "rate_limits": {
                "primary": {"used_percent": 50.0, "window_minutes": 300, "resets_at": 1}}}},
            {"timestamp": "2026-11-27T10:05:00Z", "payload": {"type": "token_count", "rate_limits": limits}},
            {"timestamp": "2026-11-27T10:06:00Z", "payload": {"type": "agent_message"}}]) + "\n", encoding="utf-8")
        self.assertEqual(board_module.codex_limits(self.board.codex_home), [
            {"name": "5h", "percent": 96.0, "resets": 1795760349},
            {"name": "semana", "percent": 40.0, "resets": 1796200667}])
        stream = "\n".join(json.dumps(event) for event in [
            {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}},
            {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed_warning", "resetsAt": 1795760349000,
                                                             "rateLimitType": "five_hour"}}])
        self.assertEqual(board_module.claude_limits(stream, 95), [{"name": "5h", "percent": 95, "resets": 1795760349}])
        warning = json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "utilization": 0.97}})
        self.assertEqual(board_module.claude_limits(warning, 95)[0]["percent"], 97)
        self.assertIsNone(board_module.claude_limits('{"type": "result"}', 95))

    def quota(self, percent, resets):
        self.board.quota = {"windows": [{"name": "5h", "percent": percent, "resets": resets}], "at": time.time()}

    def test_the_gate_holds_a_session_until_the_quota_resets(self):
        self.board.register("example")
        state = self.board.load("example")
        self.quota(96, time.time() + 600)
        seen = []

        def sleep(seconds):
            seen.append(self.board.load("example")["paused"])
            self.quota(96, time.time() - 1)

        with patch.object(board_module.time, "sleep", side_effect=sleep):
            self.board.wait_quota(state)
        self.assertEqual(seen[0]["reason"], "Cuota 5h al 96 %")
        self.assertNotIn("paused", self.board.load("example"))
        self.quota(94, time.time() + 600)
        self.board.wait_quota(state)
        self.quota(99, time.time() + 600)
        self.board.resume_now.add("example")
        self.board.wait_quota(state)
        self.assertNotIn("paused", self.board.load("example"))

    def test_a_stage_that_runs_out_of_quota_pauses_and_resumes(self):
        def exhausted(state, action, feedback):
            raise board_module.WorkflowError("codex exec: You've hit your usage limit. Try again at 17:32.")

        self.board.agent = exhausted
        self.quota(100, time.time() + 3600)
        state = self.act("start")
        self.addCleanup(lambda: [timer.cancel() for timer in self.board.timers.values()])
        self.assertNotIn("error", state)
        self.assertEqual(state["paused"]["reason"], "Cuota 5h al 100 %")
        self.assertIn("example", self.board.timers)
        self.assertEqual((self.view()["status"], self.view()["detail"]), ("paused", "Cuota 5h al 100 %"))
        self.board.agent = self.agent
        self.board.resume("example")
        self.board.jobs["example"].result()
        state = self.board.load("example")
        self.assertEqual(state["stage"], "design", state.get("error"))
        self.assertNotIn("paused", state)
        self.assertNotIn("example", self.board.timers)
        self.assertFalse(self.board.resume_now)

    def test_the_user_pauses_a_stage_now_and_resumes_it(self):
        def stuck_agent(state, action, feedback):
            board_module.stream([sys.executable, "-c", "import time; time.sleep(30)"], Path(state["path"]), 60,
                                self.board.store / "example.agent.jsonl")

        self.board.agent = stuck_agent
        self.board.act("example", "start")
        for _ in range(50):
            if self.board.threads.get("example") in board_module.PROCESSES:
                break
            time.sleep(0.1)
        started = time.time()
        self.board.pause("example", "now")
        self.board.jobs["example"].result()
        self.assertLess(time.time() - started, 5)
        state = self.board.load("example")
        self.assertNotIn("error", state)
        self.assertEqual(state["paused"], board_module.MANUAL_PAUSE)
        self.assertNotIn("example", self.board.timers)
        self.assertFalse(self.board.pausing)
        view = self.view()
        self.assertEqual((view["status"], view["paused_by_user"], view["paused_until"]), ("paused", True, None))
        self.board.recover()
        self.assertNotIn("example", self.board.timers)
        self.board.agent = self.agent
        self.board.resume("example")
        self.board.jobs["example"].result()
        state = self.board.load("example")
        self.assertEqual(state["stage"], "design", state.get("error"))
        self.assertNotIn("paused", state)
        self.assertFalse(self.board.resume_now)

    def test_a_pause_after_the_session_lets_it_finish_and_stops_before_the_next(self):
        started, release, sessions = threading.Event(), threading.Event(), []

        def two_sessions(state, action, feedback):
            log = self.board.store / "example.agent.jsonl"
            self.board.agent_session(state, log, lambda: (started.set(), sessions.append(release.wait(10))))
            self.board.agent_session(state, log, lambda: sessions.append("second"))
            return self.agent(state, action, feedback)

        self.board.agent = two_sessions
        self.board.act("example", "start")
        self.assertTrue(started.wait(5))
        self.board.pause("example", "step")
        self.assertEqual(self.view()["pausing"], "step")
        self.board.resume("example")
        self.assertFalse(self.board.pausing)
        self.board.pause("example", "step")
        release.set()
        self.board.jobs["example"].result()
        self.assertEqual(sessions, [True])
        state = self.board.load("example")
        self.assertEqual(state["paused"], board_module.MANUAL_PAUSE)
        self.assertNotIn("error", state)
        with self.assertRaises(board_module.WorkflowError):
            self.board.pause("example", "step")

    def test_the_user_keeps_a_quota_pause_until_resuming_it(self):
        def exhausted(state, action, feedback):
            raise board_module.WorkflowError("codex exec: You've hit your usage limit. Try again at 17:32.")

        self.board.agent = exhausted
        self.quota(100, time.time() + 3600)
        self.act("start")
        self.addCleanup(lambda: [timer.cancel() for timer in self.board.timers.values()])
        self.assertIn("example", self.board.timers)
        self.board.pause("example", "now")
        self.assertNotIn("example", self.board.timers)
        self.assertEqual(self.board.load("example")["paused"], board_module.MANUAL_PAUSE)
        with self.assertRaises(board_module.WorkflowError):
            self.board.pause("other", "now")

    def test_operator_access_levels_map_to_each_executor(self):
        dirs = [self.board.root]
        args, env = board_module.bot_access("codex", "read", dirs)
        self.assertEqual((args, env), (["-c", 'sandbox_mode="read-only"'], None))
        args, _ = board_module.bot_access("codex", "board", dirs)
        self.assertIn('sandbox_mode="workspace-write"', args)
        self.assertIn(f"sandbox_workspace_write.writable_roots={json.dumps([str(self.board.root.resolve())])}", args)
        args, _ = board_module.bot_access("claude", "read", dirs)
        self.assertEqual(args[:2], ["--permission-mode", "dontAsk"])
        self.assertIn("Bash(git status:*)", args)
        args, _ = board_module.bot_access("claude", "board", dirs)
        self.assertEqual(args[:2], ["--permission-mode", "acceptEdits"])
        self.assertIn("Bash(sudo:*)", args[args.index("--disallowedTools"):])
        self.assertEqual(board_module.bot_access("claude", "full", dirs)[0], ["--permission-mode", "bypassPermissions"])
        _, env = board_module.bot_access("opencode", "board", dirs)
        permission = json.loads(env["OPENCODE_CONFIG_CONTENT"])["permission"]
        self.assertEqual((permission["bash"]["brew*"], permission["external_directory"]["*"]), ("deny", "deny"))
        self.assertEqual(board_module.bot_access("opencode", "full", dirs)[0], [])

    def test_a_role_can_be_denied_reading_files(self):
        # The validator of a visual feature must not read images: OpenCode gets read rules after any broader one.
        manifest = json.loads((FLOW / "assets/workflow.json").read_text(encoding="utf-8"))
        self.assertIn("*.png", manifest["roles"]["validator"]["deny_read"])
        with patch.dict(os.environ, {"OPENCODE_CONFIG_CONTENT": json.dumps({"permission": {"read": "allow"}})}):
            env = board_module.opencode_environment(self.board.root, ("*.png",))
        permission = json.loads(env["OPENCODE_CONFIG_CONTENT"])["permission"]
        self.assertEqual(list(permission["read"].items()), [("*", "allow"), ("*.png", "deny")])
        self.assertIn("deny", permission["external_directory"].values())
        self.assertIsNone(board_module.opencode_environment(None))

    def test_the_operator_chats_asks_for_access_and_holds_the_board(self):
        bot, calls, release = self.board.bot, [], threading.Event()

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None,
                 model=None, access=None, deny_read=(), max_read_lines=0):
            calls.append({"prompt": prompt, "resume": resume, "level": access["level"]})
            if len(calls) == 1:
                release.wait(10)
                return {"reply": "Falta Docker.", "level": "full", "action": "brew install docker"}, "s1"
            return {"reply": "Instalado.", "level": "", "action": ""}, "s1"

        self.board.register("example")
        with patch.object(board_module, "execute", side_effect=fake):
            bot.send("Docker no arranca", "board", "example")
            self.assertTrue(self.board.maintenance)
            self.assertTrue(self.board.snapshot()["bot"]["busy"])
            with self.assertRaises(board_module.WorkflowError):
                self.board.act("other", "start")
            with self.assertRaises(board_module.WorkflowError):
                bot.send("otra", "board")
            release.set()
            bot.worker.join(5)
            self.assertFalse(self.board.maintenance)
            view = bot.view()
            self.assertEqual(view["request"], {"level": "full", "action": "brew install docker"})
            self.assertEqual([m["who"] for m in view["messages"]], ["user", "bot"])
            self.assertIn("operator of a feature board", calls[0]["prompt"])
            self.assertIn("User: Docker no arranca", calls[0]["prompt"])
            self.assertIn("The user is looking at example", calls[0]["prompt"])
            bot.answer(True)
            bot.worker.join(5)
            self.assertEqual((calls[1]["level"], calls[1]["resume"]), ("full", "s1"))
            self.assertNotIn("operator of a feature board", calls[1]["prompt"])
            self.assertIn("brew install docker", calls[1]["prompt"])
            view = bot.view()
            self.assertIsNone(view["request"])
            self.assertEqual(view["level"], "board")
            self.assertEqual(view["messages"][-1]["text"], "Instalado.")
            with self.assertRaises(board_module.WorkflowError):
                bot.answer(True)
            bot.send("solo mira", "read")
            bot.worker.join(5)
            self.assertEqual(calls[2]["level"], "read")
            old = view["id"]
            time.sleep(1.1)
            bot.new()
            self.assertEqual((bot.view()["messages"], bot.view()["level"]), ([], "board"))
            self.assertTrue((bot.folder / f"{old}.json").exists())

    def test_maintenance_holds_quota_resumes_but_not_the_operator(self):
        self.board.maintenance = True
        self.addCleanup(lambda: [timer.cancel() for timer in self.board.timers.values()])
        self.board.auto_resume("example")
        self.assertIn("example", self.board.timers)
        self.board.act("example", "start", operator=True)
        self.board.jobs["example"].result()
        self.assertEqual(self.board.load("example")["stage"], "design")

    def test_the_user_decides_about_a_running_session_past_the_threshold(self):
        log = self.board.store / "example.agent.jsonl"
        self.quota(96, time.time() + 600)
        self.board.check_quota("example", log, 0)
        self.assertEqual(self.board.notices, {"example": "Cuota 5h al 96 %"})
        self.board.quota_choice("example", "continue")
        self.board.check_quota("example", log, 0)
        self.assertEqual(self.board.notices, {})
        self.board.acknowledged.clear()
        self.board.check_quota("example", log, 0)
        self.board.quota_choice("example", "stop")
        self.assertIn("example", self.board.stopping)
        pause = self.board.quota_pause("example", "codex exec: terminated")
        self.assertEqual(pause["reason"], "Detenida por cuota: Cuota 5h al 96 %")
        self.board.stopping.clear()
        self.assertIsNone(self.board.quota_pause("example", "codex exec: syntax error"))
        with self.assertRaises(board_module.WorkflowError):
            self.board.quota_choice("example", "stop")

    def test_each_step_runs_with_its_model_profile(self):
        self.board.register("example")
        state = self.board.load("example")
        models = []

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            role = title.rsplit(" · ", 1)[1]
            models.append((role, resume, model))
            outcome = {"planner": "design", "prototyper": "done"}.get(role, "accept")
            return {"outcome": outcome, "summary": "", "subject": "", "details": ""}, "session-1"

        with patch.object(board_module, "execute", side_effect=fake):
            self.board.role(state, "planner", "Plan it.", "plan", "Prepara", profile="strong")
            self.assertEqual(self.board.model_view["example"], "gpt-6.2-sol · medium")
            self.board.role(state, "planner", "Replan it.", "delta", "Revisa")
            self.board.role(state, "validator", "Recheck it.", "validacion", "Revalida", profile="light")
            self.board.role(state, "validator", "Validate it.", "validacion", "Valida")
            self.board.role(state, "visual", "Look at it.", "visual", "Revisa")
            override = Path(self.temporary.name) / "models.json"
            override.write_text(json.dumps({"profiles": {"light": {"codex": {"model": "gpt-reserve"}}}}), encoding="utf-8")
            self.board.flow.override_models(override)
            self.board.role(state, "validator", "Recheck it.", "validacion", "Revalida", profile="light")
            self.board.args.executor = "claude"
            self.board.role(state, "prototyper", "Draw it.", "prototipo", "Prepara")
        self.assertEqual(models, [
            ("planner", None, {"model": "gpt-6.2-sol", "effort": "medium"}),
            ("planner", "session-1", {"model": "gpt-6.2-sol", "effort": "medium"}),
            ("validator", None, {"model": "gpt-6-luna", "effort": "medium"}),
            ("validator", None, {"model": "gpt-6.1-terra", "effort": "medium"}),
            ("visual", None, {"model": "gpt-6.1-terra", "effort": "medium"}),
            ("validator", None, {"model": "gpt-reserve", "effort": "medium"}),
            ("prototyper", None, {"model": "sonnet", "effort": "high"})])

    def test_executors_receive_the_model_and_effort(self):
        seen = []

        def stream(args, cwd, timeout, log, stdin=None, env=None, recover=None):
            seen.append(args)
            if args[0] == "codex":
                Path(args[args.index("--output-last-message") + 1]).write_text('{"subject": "x"}', encoding="utf-8")
                return '{"type": "thread.started", "thread_id": "t1"}\n'
            return json.dumps({"type": "result", "structured_output": {"subject": "x"}, "session_id": "c1"}) + "\n"

        log = Path(self.temporary.name) / "log.jsonl"
        choice = {"model": "gpt-6.1-terra", "effort": "low"}
        with patch.object(board_module, "stream", side_effect=stream):
            board_module.execute("codex", "Hi", {}, self.root, 60, log, fields=("subject",), model=choice)
            board_module.execute("codex", "Hi", {}, self.root, 60, log, resume="t1", fields=("subject",), model=choice)
            board_module.execute("claude", "Hi", {}, self.root, 60, log, fields=("subject",),
                                 model={"model": "haiku", "effort": "medium"})
            board_module.execute("codex", "Hi", {}, self.root, 60, log, fields=("subject",))
        for args in seen[:2]:
            self.assertIn('model="gpt-6.1-terra"', args)
            self.assertIn('model_reasoning_effort="low"', args)
        self.assertEqual(seen[1][seen[1].index("exec") + 1], "resume")
        claude = seen[2]
        self.assertEqual(claude[claude.index("--model") + 1:claude.index("--model") + 4], ["haiku", "--effort", "medium"])
        self.assertFalse(any("model=" in part for part in seen[3]))

    def test_branches_of_a_block_the_flow_no_longer_runs_are_dropped(self):
        self.board.register("example")
        state = self.board.load("example")
        path = Path(state["path"])
        self.git("worktree", "add", "-b", "feature/example--code", str(path.parent / "example--code"), "main")
        stale = {"block": {"step": "validate", "keys": ["code", "look"]}, "branches": {
            "code": {"path": str(path.parent / "example--code"), "branch": "feature/example--code", "status": "done",
                     "step": "validate", "started": 0},
            "look": {"path": str(path.parent / "example--look"), "branch": "feature/example--look", "status": "done",
                     "step": "review-visual", "started": 0}}}
        state.update(parallel=stale, running="design:approve", started=time.time())
        self.board.save(state)
        # The sequential flow has no such block, so the card never splits into those lanes.
        self.assertEqual(self.view()["branches"], [])
        state.pop("running")
        self.board.save(state)
        self.board.recover()
        self.assertNotIn("parallel", self.board.load("example"))
        self.assertFalse((path.parent / "example--code").exists())
        self.assertEqual(self.git("branch", "--list", "feature/example--code"), "")

    def test_features_run_at_once_unless_jobs_caps_them(self):
        self.assertEqual(self.board.pool._max_workers, 1)
        release = threading.Event()

        def agent(state, action, feedback):
            release.wait(10)
            raise board_module.Blocked("¿Seguimos?", [])

        self.board.agent = agent
        self.board.act("example", "start")
        self.board.act("other", "start")
        try:
            self.assertEqual(self.view("other")["status"], "queued")
            self.assertIn("--jobs", self.view("other")["detail"])
        finally:
            release.set()
            self.board.jobs["example"].result()
            self.board.jobs["other"].result()
        opts = SimpleNamespace(**{**vars(self.board.args), "jobs": 0})
        with patch.object(board_module.Path, "cwd", return_value=self.root):
            unlimited = board_module.Board(opts)
        self.addCleanup(unlimited.pool.shutdown)
        self.assertEqual(unlimited.pool._max_workers, board_module.UNLIMITED_JOBS)

    def test_a_fresh_role_still_corrects_its_rejected_subject(self):
        self.board.register("example")
        state = self.board.load("example")
        calls = []

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            calls.append((resume, prompt))
            if fields == ("subject",):
                return {"subject": "feat(app): add the label"}, resume
            return {"outcome": "implemented", "summary": "", "subject": "Add the label", "details": ""}, "codex-1"

        with patch.object(board_module, "execute", side_effect=fake):
            self.board.role(state, "implementer", "Implement it.", "implementacion", "Implementa")
            self.board.role(state, "implementer", "Implement it again.", "implementacion", "Implementa")
            self.assertEqual(state["rejected_subject"], {"role": "implementer", "subject": "Add the label"})
            self.assertEqual(self.board.fix_subject(state), "feat(app): add the label")
        self.assertEqual([resume for resume, _ in calls], [None, None, "codex-1"])
        self.assertIn("rejected the commit subject 'Add the label'", calls[-1][1])

    def test_a_new_role_in_the_manifest_runs_without_changing_the_board(self):
        flow = Path(self.temporary.name) / "skills/feature-flow"
        (flow / "scripts").mkdir(parents=True)
        (flow / "assets").mkdir()
        (flow / "scripts/workflow.py").write_bytes((FLOW / "scripts/workflow.py").read_bytes())
        manifest = json.loads((FLOW / "assets/workflow.json").read_text(encoding="utf-8"))
        position = [node["id"] for node in manifest["nodes"]].index("revision")
        manifest["nodes"].insert(position, {"id": "seguridad", "label": "Seguridad", "kind": "work", "icon": "<path/>"})
        manifest["roles"]["auditor"] = {"skill": "security-audit", "label": "Auditor", "fresh": True,
                                        "result": "outcome: clean or findings."}
        manifest["steps"]["validate"]["on"]["accept"]["else"] = {"save": "validated", "next": "audit"}
        manifest["steps"]["audit"] = {
            "role": "auditor", "node": "seguridad", "text": "Audita la seguridad", "task": "Audit feature {id}.",
            "on": {"clean": {"end": "implementation", "summary": ["validated", "result"]},
                   "findings": {"next": "repair", "count": "repairs", "max": 3, "limit": "Demasiados hallazgos"}}}
        (flow / "assets/workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.board.flow = board_module.Flow(flow)
        self.assertIn("seguridad", [node["id"] for node in self.board.snapshot()["nodes"]])
        self.assertEqual(self.board.flow.run_end("design:approve"), "seguridad")

        self.board.register("example")
        state = self.board.load("example")
        path = Path(state["path"])
        entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
        entries[0]["status"] = "implemented"
        self.write_index(entries, path)
        (path / "docs/features/example/feature.md").write_text(SPEC_DELTA, encoding="utf-8")
        roles = []

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            role = title.rsplit(" · ", 1)[1]
            roles.append((role, prompt))
            outcome = {"validator": "accept", "auditor": "clean"}[role]
            details = "# Validation\n\n- Verdict: accept" if role == "validator" else ""
            return {"outcome": outcome, "summary": f"### Validación\n\n- {role}", "subject": "feat(app): add feature",
                    "details": details}, None

        with patch.object(board_module, "execute", side_effect=fake):
            result = self.board.stage(state, "design:approve", "")
        self.assertEqual(sorted(role for role, _ in roles), ["auditor", "validator"])
        audit = next(prompt for role, prompt in roles if role == "auditor")
        self.assertIn("security-audit/SKILL.md", audit)
        self.assertIn("Audit feature example.", audit)
        self.assertEqual((result["stage"], result["summary"]),
                         ("implementation", "### Validación\n\n- validator\n\n- auditor"))
        self.assertIn("- Verdict: accept", (path / "docs/features/example/validation.md").read_text(encoding="utf-8"))

    def test_the_board_rejects_a_manifest_it_cannot_run(self):
        flow = Path(self.temporary.name) / "skills/feature-flow"
        (flow / "scripts").mkdir(parents=True)
        (flow / "assets").mkdir()
        (flow / "scripts/workflow.py").write_text("", encoding="utf-8")
        manifest = json.loads((FLOW / "assets/workflow.json").read_text(encoding="utf-8"))
        for change, message in ((lambda data: data.update(contract=1), "contract 1"),
                                (lambda data: data["steps"]["draft"].update(role="reviewer"), "unknown role"),
                                (lambda data: data["steps"]["plan"]["on"]["design"].update(end="nowhere"), "gate stage"),
                                (lambda data: data["steps"]["validate"]["on"]["accept"].pop("else"), "when needs an else"),
                                (lambda data: data["steps"]["validate"]["on"]["revise"].update(mark=7), "mark needs a name"),
                                (lambda data: data["nodes"][2]["branch"].update(after="prototipo"), "branch prototipo needs after"),
                                (lambda data: data["steps"]["repair"].update(avatar="pirate"), "step repair has an unknown avatar"),
                                (lambda data: data["steps"]["repair"].update(profile="cheap"), "step repair names an unknown model profile"),
                                (lambda data: data["models"]["profiles"]["light"]["codex"].update(effort="huge"), "model profiles need"),
                                (lambda data: data["roles"]["planner"].update(avatar="pirate"), "unknown avatar")):
            data = json.loads(json.dumps(manifest))
            change(data)
            (flow / "assets/workflow.json").write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(board_module.WorkflowError, message):
                board_module.Flow(flow)

    def test_optional_nodes_branch_off_the_main_lane(self):
        nodes = {node["id"]: node for node in self.board.snapshot()["nodes"]}
        self.assertEqual([ident for ident, node in nodes.items() if "branch" not in node],
                         ["propuesta", "delta", "plan", "aprobacion", "implementacion", "validacion", "revision", "cierre"])
        self.assertEqual(nodes["prototipo"]["branch"], {"after": "delta", "from": ["delta"], "to": ["plan"]})
        self.assertEqual(nodes["reparacion"]["branch"]["from"], ["validacion", "visual"])
        self.assertEqual(self.board.flow.node_of("repair"), "reparacion")
        self.assertEqual(self.board.flow.steps["repair"]["avatar"], "mechanic")
        self.board.register("example")
        state = self.board.load("example")
        result = {"outcome": "implemented", "summary": "", "subject": "", "details": ""}
        with patch.object(board_module, "execute", return_value=(result, None)):
            self.board.role(state, "implementer", "Repair it.", "reparacion", "Repara", avatar="mechanic")
            self.assertEqual(self.board.avatars["example"], "mechanic")
            self.board.role(state, "implementer", "Implement it.", "implementacion", "Implementa")
        self.assertEqual(self.board.avatars["example"], "developer")

    def test_agent_streams_become_readable_steps(self):
        roles = {}
        opencode = board_module.parse_agent_line("opencode", {
            "type": "tool_use", "timestamp": 1000_000, "part": {"tool": "subagent", "state": {
                "input": {"description": "Independent feature validation", "prompt": "You are the feature-validator"},
                "output": "The subagent is working in the background (sessionID: ses_df3432fd4ffeU82DYo2T6gDDDU)."}}},
            0, roles, MATCHERS)
        self.assertEqual((opencode[0]["who"], opencode[0]["node"], opencode[0]["child"]["id"]),
                         ("Orquestador", "validacion", "ses_df3432fd4ffeU82DYo2T6gDDDU"))
        self.assertEqual(opencode[0]["what"], "Lanza al validador: Independent feature validation")
        shell = board_module.parse_agent_line("opencode", {"type": "tool_use", "timestamp": 1000, "part": {
            "tool": "shell", "state": {"input": {"command": "cd /tmp/x && xcodebuild test"}}}}, 0, roles, MATCHERS)
        self.assertEqual(shell[0]["what"], "Ejecuta xcodebuild test")
        launch = board_module.parse_agent_line("claude", {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "Task",
             "input": {"subagent_type": "general-purpose", "description": "Implementer phase 1"}}]}}, 5, roles, MATCHERS)
        self.assertEqual(launch[0]["node"], "implementacion")
        inner = board_module.parse_agent_line("claude", {"type": "assistant", "parent_tool_use_id": "t1", "message": {
            "content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/x/App/Partida.swift"}}]}}, 6, roles, MATCHERS)
        self.assertEqual((inner[0]["who"], inner[0]["what"]), ("Implementador", "Edita Partida.swift"))
        codex = board_module.parse_agent_line("codex", {"type": "item.started", "item": {
            "type": "command_execution", "command": "./init.sh"}}, 7, roles, MATCHERS)
        self.assertEqual(codex[0]["what"], "Ejecuta ./init.sh")
        export = {"messages": [{"time": {"created": 2_000_000}, "content": [
            {"type": "tool", "name": "read", "state": {"input": {"path": "/w/AnalisisView.swift"}}}]}]}
        self.assertEqual(board_module.child_steps(export, "Validador", 1000)[0]["what"], "Lee AnalisisView.swift")
        self.assertEqual(board_module.child_steps(export, "Validador", 3000), [])

    def test_agent_feed_drives_the_board(self):
        self.board.register("example")
        state = self.board.load("example")
        state.update(running="design:approve", started=time.time() - 1, start_node="implementacion")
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
        self.assertEqual((view["node"], view["repairs"]), ("reparacion", 1))
        self.assertEqual((view["agent"]["who"], view["agent"]["what"]), ("Implementador", "Edita Exportador.swift"))
        self.assertEqual([item["what"] for item in view["feed"]][:2],
                         ["Lanza al implementador: Implementer phase 1", "Lanza al validador: Independent validation"])


class VisualFlowTest(BoardCase):
    """A visual feature: the prototype beside the plan, and two validators whose verdicts route the repairs."""

    def run_visual(self, look, prototype=True, init=None, builds=(), interrupt_visual=False, tamper=False):
        self.denied = {}
        self.write_index([entry("example", visual=True), entry("other"), entry("later", depends_on=["example"])])
        if init is not None:
            (self.root / "init.sh").write_text(init, encoding="utf-8")
            self.git("add", "init.sh")
        self.git("commit", "-qam", "docs(features): mark example as visual")
        builds = list(builds)
        self.board.agent = board_module.Board.agent.__get__(self.board)
        calls, rounds = [], {"implementer": 0, "planner": 0}

        def status(path, value):
            entries = json.loads((path / INDEX).read_text(encoding="utf-8"))
            entries[0]["status"] = value
            entries[0]["areas"] = ["example"]
            self.write_index(entries, path)

        def fake(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            role, path = title.rsplit(" · ", 1)[1], Path(path)
            calls.append((role, prompt))
            self.denied[role] = deny_read
            folder = path / "docs/features/example"
            outcome, summary, details = {"planner": "design", "prototyper": "done", "implementer": "implemented",
                                         "validator": "accept"}.get(role, ""), f"### {role}\n\n- ok", ""
            if role == "planner":
                rounds["planner"] += 1
                (folder / "progress.md").write_text(f"# Progress\n\nPlanner round {rounds['planner']}\n", encoding="utf-8")
                if rounds["planner"] % 2:
                    # The delta first; the plan comes in its own session after the prototype.
                    (folder / "feature.md").write_text(SPEC_DELTA, encoding="utf-8")
                    outcome, summary = "drafted", "### Criterios de aceptación\n\n- La lista se ve"
                else:
                    status(path, "specified")
                    summary = "### Decisiones del plan\n\n- Reusar la lista"
            elif role == "prototyper" and prototype:
                (folder / "prototype").mkdir(exist_ok=True)
                (folder / "prototype/assets").mkdir(exist_ok=True)
                (folder / "prototype/prototype.html").write_text(
                    '<section data-screen="lista"><img data-id="lista.portada" src="assets/portada.png"></section>',
                    encoding="utf-8")
                (folder / "prototype/assets/portada.png").write_bytes(b"\x89PNG\r\n")
                summary = "### Prototipo\n\n- Lista en móvil"
            elif role == "implementer":
                rounds["implementer"] += 1
                (path / "app.txt").write_text(f"round {rounds['implementer']}", encoding="utf-8")
                if tamper:
                    # Ticking an acceptance criterion changes the approved contract.
                    with (folder / "feature.md").open("a", encoding="utf-8") as contract:
                        contract.write("\n- [x] Done\n")
                status(path, "implemented")
                outcome = builds.pop(0) if builds else outcome
            elif role == "validator":
                details = "# Validation\n\n- Verdict: accept"
            elif role == "visual":
                nonlocal interrupt_visual
                (folder / "screenshots").mkdir(exist_ok=True)
                (folder / "screenshots/01-lista-movil.png").write_bytes(b"\x89PNG\r\n")
                if interrupt_visual:
                    interrupt_visual = False
                    raise board_module.ExecutorError("Interrupción simulada")
                outcome = look.pop(0)
                summary = f"### Revisión visual\n\n- Veredicto: {outcome}"
                details = f"# Visual review\n\n- Verdict: {outcome}\n\n- Texto cortado en la lista"
            return {"outcome": outcome, "summary": summary, "subject": "feat(list): show the list",
                    "details": details}, None

        patcher = patch.object(board_module, "execute", side_effect=fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_retry_resumes_visual_with_existing_functional_evidence(self):
        calls = self.run_visual(["accept"], interrupt_visual=True)
        self.act("start")
        state = self.act("approve")
        self.assertEqual(state["checkpoint"]["step"], "review-visual")
        self.assertEqual(state["halt_node"], "visual")
        self.assertEqual(state["error"], "Interrupción simulada")
        state.update(running="design:approve")
        self.board.save(state)
        with patch.object(board_module.Path, "cwd", return_value=self.root):
            self.board = board_module.Board(self.board.args)
        self.addCleanup(self.board.pool.shutdown)
        self.board.codex_home = Path(self.temporary.name) / "codex"
        self.board.recover()
        self.assertEqual(self.board.load("example")["halt_node"], "visual")
        self.assertEqual(self.act("retry")["stage"], "implementation")
        self.assertEqual([role for role, _ in calls[-4:]], ["implementer", "validator", "visual", "visual"])

    def test_retry_revalidates_after_code_changes_during_visual_pause(self):
        calls = self.run_visual(["accept"], interrupt_visual=True)
        self.act("start")
        state = self.act("approve")
        (Path(state["path"]) / "app.txt").write_text("changed", encoding="utf-8")
        self.assertEqual(self.act("retry")["stage"], "implementation")
        self.assertEqual([role for role, _ in calls[-4:]], ["validator", "visual", "validator", "visual"])

    def test_a_visual_feature_is_prototyped_and_polished_until_it_is_accepted(self):
        calls = self.run_visual(["polish", "accept"])
        state = self.act("start")
        self.assertEqual((state.get("error"), state["stage"]), (None, "design"))
        self.assertEqual([role for role, _ in calls], ["planner", "prototyper", "planner"])
        self.assertIn("Write only the delta part", calls[0][1])
        self.assertIn("and the delta in feature.md", calls[1][1])
        self.assertIn("Write only the plan part", calls[2][1])
        self.assertIn("### Criterios de aceptación", state["summary"])
        self.assertIn("feature-prototyper/SKILL.md", next(p for r, p in calls if r == "prototyper"))
        path = Path(state["path"])
        entry_now = json.loads((path / INDEX).read_text(encoding="utf-8"))[0]
        self.assertEqual((entry_now["status"], entry_now["areas"]), ("specified", ["example"]))
        self.assertEqual(self.view()["artifacts"], [{"id": "prototype", "label": "Prototipo", "file": True,
                                                     "images": []}])
        # The prototype's page gets its relative assets from the board, and nothing outside its folder.
        self.assertEqual(self.board.asset(state, "prototype", "assets/portada.png").read_bytes(), b"\x89PNG\r\n")
        for name in ("../feature.md", "assets/../../feature.md", "prototype.html", "/etc/hosts"):
            with self.assertRaises(board_module.WorkflowError):
                self.board.asset(state, "prototype", name)
        self.assertIn("Decisiones del plan", state["summary"])
        self.assertIn("### Prototipo", state["summary"])
        calls.clear()
        state = self.act("approve")
        self.assertEqual((state.get("error"), state.get("blocked"), state["stage"]), (None, None, "implementation"))
        roles = [role for role, _ in calls]
        self.assertEqual({role: roles.count(role) for role in set(roles)},
                         {"implementer": 2, "validator": 1, "visual": 2})
        repair = [prompt for role, prompt in calls if role == "implementer"][1]
        self.assertIn("# Visual review", repair)
        log = self.view()["repair_log"]
        self.assertEqual([(item["round"], item["outcome"]) for item in log], [(1, "polish")])
        self.assertIn("Texto cortado en la lista", log[0]["brief"])
        self.assertIn("Veredicto: polish", log[0]["summary"])
        # A presentation-only polish goes straight back to the visual validator, after the standard gate.
        self.assertEqual(roles, ["implementer", "validator", "visual", "implementer", "visual"])
        # Only the visual validator reads images, its captures for contrast; every other role is kept from them.
        for role in ("validator", "implementer"):
            self.assertIn("*.png", self.denied[role], role)
        self.assertFalse([pattern for pattern in self.denied["visual"] if pattern.startswith("*.")])
        # The index and the prototype reach them through the workflow CLI's context instead.
        self.assertEqual(self.denied["implementer"][-2:], ("*/feature_list.json", "*/prototype/prototype.html"))
        self.assertIn("*/feature_list.json", self.denied["validator"])
        prompts = [prompt for _, prompt in calls]
        self.assertIn("do not run ./init.sh again", prompts[1])
        self.assertIn("Dump the implemented screens", prompts[2])
        self.assertIn("return implemented when you changed only presentation", prompts[3].lower())
        self.assertIn("Review the screens again after a repair", prompts[4])
        self.assertIn("- Texto cortado en la lista", prompts[4])
        self.assertIn("Files the repair changed: app.txt.", prompts[4])
        self.assertIn("Texto cortado en la lista", repair)
        self.assertIn("- Verdict: accept", (path / "docs/features/example/visual-review.md").read_text())
        self.assertIn("### Revisión visual\n\n- Veredicto: accept", state["summary"])
        self.assertEqual([item["id"] for item in self.view()["artifacts"]], ["prototype"])
        state = self.act("approve")
        self.assertEqual(state["stage"], "done", state.get("error"))
        archived = self.root / "docs/features/archive/example"
        self.assertTrue((archived / "visual-review.md").is_file())
        self.assertFalse((archived / "prototype").exists() or (archived / "screenshots").exists())

    def test_a_visual_repair_that_changes_logic_is_revalidated(self):
        calls = self.run_visual(["polish", "accept"], builds=["implemented", "logic"])
        self.act("start")
        calls.clear()
        state = self.act("approve")
        self.assertEqual((state.get("error"), state["stage"]), (None, "implementation"))
        self.assertEqual([role for role, _ in calls],
                         ["implementer", "validator", "visual", "implementer", "validator", "visual"])
        self.assertIn("Findings of the last validation: none.", calls[4][1])
        self.assertIn("Files the repair changed: app.txt.", calls[4][1])

    def test_a_failing_gate_sends_the_build_to_repair_before_validation(self):
        calls = self.run_visual(["accept"], init='grep -q "round 2" app.txt || { echo "test failed"; exit 1; }\n')
        self.act("start")
        calls.clear()
        state = self.act("approve")
        self.assertEqual((state.get("error"), state["stage"]), (None, "implementation"))
        self.assertEqual([role for role, _ in calls], ["implementer", "implementer", "validator", "visual"])
        self.assertIn("The standard gate", calls[1][1])
        self.assertIn("test failed", calls[1][1])
        self.assertIn("Validate the feature against its contract", calls[2][1])
        self.assertEqual([item["outcome"] for item in self.view()["repair_log"]], ["gate"])

    def test_review_adjustments_are_revalidated_not_validated_again(self):
        calls = self.run_visual(["accept", "accept"])
        self.act("start")
        self.act("approve")
        calls.clear()
        state = self.act("revise", "Agranda el título")
        self.assertEqual((state.get("error"), state["stage"]), (None, "implementation"))
        self.assertEqual([role for role, _ in calls], ["implementer", "validator", "visual"])
        self.assertTrue(all("Agranda el título" in prompt for _, prompt in calls))
        self.assertIn("asked for adjustments", calls[1][1])
        self.assertIn("Files changed: app.txt.", calls[1][1])
        self.assertIn("Files the repair changed: app.txt.", calls[2][1])

    def test_design_changes_reach_every_design_step(self):
        calls = self.run_visual([])
        self.act("start")
        calls.clear()
        state = self.act("revise", "Usa tarjetas en lugar de filas")
        self.assertEqual((state.get("error"), state["stage"]), (None, "design"))
        self.assertEqual([role for role, _ in calls], ["planner", "prototyper", "planner"])
        self.assertTrue(all("Usa tarjetas en lugar de filas" in prompt for _, prompt in calls))

    def test_a_visual_feature_reaches_the_review_after_three_polish_rounds(self):
        self.run_visual(["polish"] * 4)
        self.act("start")
        state = self.act("approve")
        self.assertEqual((state.get("error"), state["stage"]), (None, "implementation"))
        self.assertEqual(state["history"][-1]["reason"], "La revisión visual sigue con hallazgos bloqueantes tras 3 arreglos")
        self.assertIn("Veredicto: polish", state["summary"])

    def test_an_implementer_that_edits_the_approved_contract_is_stopped_at_once(self):
        calls = self.run_visual(["accept"], tamper=True)
        self.act("start")
        state = self.act("approve")
        self.assertIn("feature.md changed after the user approved it", state["error"])
        self.assertNotIn("validator", [role for role, _ in calls])

    def test_a_visual_feature_needs_its_prototype_at_the_gate(self):
        self.run_visual([], prototype=False)
        state = self.act("start")
        self.assertIn("needs its prototype", state["error"])

    def test_a_feature_without_the_visual_decision_waits(self):
        entries = [entry("example"), entry("other"), entry("later", depends_on=["example"])]
        del entries[0]["visual"]
        self.write_index(entries)
        self.git("commit", "-qam", "docs(features): forget the visual decision")
        self.assertEqual((self.view()["status"], self.view()["lacking"]),
                         ("waiting", "Falta decidir si tiene cambios visibles (visual): complétalo con feature-propose."))


class AmendTest(unittest.TestCase):
    def test_only_an_approved_contract_can_be_amended(self):
        workflow = FLOW / "scripts/workflow.py"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "docs/features/demo"
            folder.mkdir(parents=True)
            (folder / "feature.md").write_text("# Demo\n", encoding="utf-8")
            (folder / "progress.md").write_text("# Progress\n", encoding="utf-8")

            def revision(*args):
                return subprocess.run([sys.executable, str(workflow), "--root", str(root), "revision", "demo", *args],
                                      capture_output=True, text=True)

            self.assertIn("approved can be amended", revision("--amend", "Wording").stderr)
            digest = json.loads(revision().stdout)["revision"]
            self.assertTrue(json.loads(revision("--confirm", digest).stdout)["confirmed"])
            (folder / "feature.md").write_text("# Demo\n\nClearer.\n", encoding="utf-8")
            self.assertFalse(json.loads(revision().stdout)["confirmed"])
            self.assertTrue(json.loads(revision("--amend", "Clarify   the wording").stdout)["confirmed"])
            self.assertTrue(json.loads(revision().stdout)["confirmed"])
            self.assertIn("— Clarify the wording", (folder / "progress.md").read_text(encoding="utf-8"))


class ContextTest(unittest.TestCase):
    def test_context_keeps_what_each_role_needs(self):
        workflow = FLOW / "scripts/workflow.py"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            folder = root / "docs/features/demo"
            folder.mkdir(parents=True)
            (root / "docs/specs").mkdir()
            (root / "docs/specs/demo.md").write_text(
                "# Demo\n\n## Business Rules\n\n- Rule one.\n\n## Requirements\n\n"
                "### DEM-001 — Kept\n\nKept body.\n\n### DEM-002 — Changed\n\nOld body.\n\n## History\n\n- Old.\n",
                encoding="utf-8")
            (folder / "feature.md").write_text(
                "# Demo\n\n## Motivation\n\nWhy.\n\n## Client Summary\n\nPlain.\n\n## Delta\n\n"
                "### `docs/specs/demo.md`\n\n#### Modified\n\n##### DEM-002 — Changed\n\nNew body.\n\n"
                "## Acceptance Criteria\n\n- Works.\n", encoding="utf-8")
            (folder / "plan.md").write_text(
                "# Plan\n\n## Repository Research\n\nFiles.\n\n## Technical Approach\n\nHow.\n\n"
                "## Verification Plan\n\n| DEM-002 | test | pass |\n\n## Validator Checklist\n\n- [ ] Check.\n",
                encoding="utf-8")
            (folder / "progress.md").write_text(
                "# Progress\n\n<!--\n## YYYY-MM-DD — template\n-->\n\n## 2026-01-01 — First\n\n- Done: a lot.\n"
                "- Decisions or deviations: kept the API.\n\n## 2026-01-02 — Last\n\n- Done: latest work.\n",
                encoding="utf-8")

            def run(role):
                return subprocess.run([sys.executable, str(workflow), "--root", str(root), "context", "demo",
                                       "--role", role], capture_output=True, encoding="utf-8", check=True).stdout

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


DOC_CLI = """import json, sys
from pathlib import Path
command, ident = sys.argv[1], sys.argv[2]
index = Path("reviews/index.json")
entries = json.loads(index.read_text(encoding="utf-8"))
entry = next(item for item in entries if item["slug"] == ident)
if command == "check":
    print(json.dumps({"words": len(Path(f"reviews/{ident}/draft.md").read_text(encoding="utf-8").split())}))
elif command == "publish":
    Path("published").mkdir(exist_ok=True)
    Path(f"published/{ident}.md").write_text(Path(f"reviews/{ident}/draft.md").read_text(encoding="utf-8"),
                                             encoding="utf-8")
    entry["state"] = "published"
    index.write_text(json.dumps(entries), encoding="utf-8")
    print(json.dumps({"published": ident}))
"""

DOC_MANIFEST = {
    "contract": 6,
    "ui": {"title": "Doc review", "ready": "Listo para redactar."},
    "items": {"index": "reviews/index.json", "folder": "reviews/{id}",
              "fields": {"id": "slug", "title": "name", "status": "state", "depends_on": "after"},
              "ready": ["todo"], "done": ["published"]},
    "cli": {"script": "scripts/docs.py", "commands": {"check": ["check", "{id}"], "publish": ["publish", "{id}"]}},
    "git": {"branch": "doc/{id}", "squash": True, "integrate": True},
    "protected": ["published/"],
    "close": {"record": {"file": "{folder}/log.md", "line": "- Aprobado ({date})"}, "run": ["publish"],
              "paths": ["{folder}/", "{index}", "published/"], "status": "published"},
    "nodes": [
        {"id": "cola", "label": "Cola", "kind": "rest", "icon": "<path/>", "stages": ["new"]},
        {"id": "redaccion", "label": "Redacción", "kind": "work", "icon": "<path/>", "statuses": ["drafting"]},
        {"id": "lectura", "label": "Lectura", "kind": "gate", "icon": "<path/>", "stages": ["reading"],
         "approve": "Publicar"},
        {"id": "publicado", "label": "Publicado", "kind": "rest", "icon": "<path/>",
         "stages": ["integration", "done"]}],
    "roles": {"writer": {"skill": "doc-writer", "label": "Redactor", "result": "outcome: written or blocked."}},
    "actions": {
        "plan": {"start": [{"step": "write"}]},
        "reading:revise": {"start": [{"step": "write", "task": "Rewrite {id} with the reader's notes."}]},
        "reading:approve": {"close": True}},
    "steps": {"write": {"role": "writer", "node": "redaccion", "text": "Redacta", "task": "Write {folder}/draft.md.",
                        "on": {"written": {"subject": True, "end": "reading"}, "blocked": {"block": True}}}},
    "checks": {"reading": [{"type": "command", "run": "check", "record": {"words": "words"}},
                           {"type": "status", "status": "written"},
                           {"type": "only-paths", "paths": ["{folder}/", "{index}"]}]},
}


class OtherFlowTest(unittest.TestCase):
    """A flow unrelated to features runs on the board with only its own manifest, CLI and skills."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        temporary = Path(self.temporary.name)
        flow = temporary / "skills/doc-flow"
        (flow / "scripts").mkdir(parents=True)
        (flow / "assets").mkdir()
        (flow / "scripts/docs.py").write_text(DOC_CLI, encoding="utf-8")
        (flow / "assets/workflow.json").write_text(json.dumps(DOC_MANIFEST), encoding="utf-8")
        self.root = root = temporary / "project"
        (root / "reviews/intro").mkdir(parents=True)
        (root / "reviews/intro/log.md").write_text("# Log\n", encoding="utf-8")
        (root / "reviews/index.json").write_text(json.dumps([{"slug": "intro", "name": "Intro", "state": "todo",
                                                              "after": []}]), encoding="utf-8")
        for args in (("init", "--initial-branch=main"), ("config", "user.name", "Test"),
                     ("config", "user.email", "test@example.invalid"), ("add", "."),
                     ("commit", "-m", "Add the review queue")):
            board_module.command("git", *args, cwd=root)
        opts = SimpleNamespace(base="main", worktrees=temporary / "worktrees", executor="claude", workflow=flow,
                               push=False, jobs=1, timeout=60, auto_diagnose=False)
        with patch.object(board_module.Path, "cwd", return_value=root):
            self.board = board_module.Board(opts)
        self.addCleanup(self.board.pool.shutdown)

    def act(self, action, feedback=""):
        self.board.act("intro", action, feedback)
        self.board.jobs["intro"].result()
        return self.board.load("intro")

    def test_a_document_review_goes_through_the_board(self):
        snapshot = self.board.snapshot()
        self.assertEqual([node["id"] for node in snapshot["nodes"]], ["cola", "redaccion", "lectura", "publicado"])
        self.assertEqual(snapshot["ui"]["title"], "Doc review")
        self.assertEqual([(item["id"], item["title"], item["node"], item["status"]) for item in snapshot["features"]],
                         [("intro", "Intro", "cola", "ready")])
        prompts = []

        def write(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            prompts.append(prompt)
            path = Path(path)
            text = "Hello there, reader\n" if len(prompts) == 1 else "Hello, reader\n"
            (path / "reviews/intro/draft.md").write_text(text, encoding="utf-8")
            entries = json.loads((path / "reviews/index.json").read_text(encoding="utf-8"))
            entries[0]["state"] = "written"
            (path / "reviews/index.json").write_text(json.dumps(entries), encoding="utf-8")
            return {"outcome": "written", "summary": "Borrador listo", "subject": "Write the intro",
                    "details": ""}, "writer-1"

        with patch.object(board_module, "execute", side_effect=write):
            state = self.act("start")
            self.assertEqual((state.get("error"), state["stage"], state["branch"]), (None, "reading", "doc/intro"))
            self.assertEqual(state["records"], {"words": 3})
            self.assertEqual(self.board.snapshot()["features"][0]["node"], "lectura")
            state = self.act("revise", "Más corto")
            self.assertEqual((state.get("error"), state["records"]), (None, {"words": 2}))
        self.assertIn("doc-writer/SKILL.md", prompts[0])
        self.assertIn("Write reviews/intro/draft.md.", prompts[0])
        self.assertIn("Do not edit published/", prompts[0])
        self.assertIn("Rewrite intro with the reader's notes. User feedback from the board: Más corto", prompts[1])
        state = self.act("approve")
        self.assertEqual(state["stage"], "done", state.get("error"))
        log = board_module.command("git", "log", "--format=%s", "main", cwd=self.root).splitlines()
        self.assertEqual(log, ["Write the intro", "Add the review queue"])
        self.assertEqual((self.root / "published/intro.md").read_text(encoding="utf-8"), "Hello, reader\n")
        self.assertIn("- Aprobado", (self.root / "reviews/intro/log.md").read_text(encoding="utf-8"))
        self.assertEqual(board_module.command("git", "branch", "--list", "doc/intro", cwd=self.root), "")

    def close_from_another_branch(self, integrate):
        def write(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            path = Path(path)
            (path / "reviews/intro/draft.md").write_text("Hello\n", encoding="utf-8")
            entries = json.loads((path / "reviews/index.json").read_text(encoding="utf-8"))
            entries[0]["state"] = "written"
            (path / "reviews/index.json").write_text(json.dumps(entries), encoding="utf-8")
            return {"outcome": "written", "summary": "", "subject": "Write the intro", "details": ""}, None

        self.board.flow.git["integrate"] = integrate
        with patch.object(board_module, "execute", side_effect=write):
            state = self.act("start")
        # The main checkout sits on another branch, and a parallel part was left behind.
        board_module.command("git", "switch", "-c", "wip", cwd=self.root)
        part = self.board.worktrees / "intro--a"
        board_module.command("git", "worktree", "add", "-b", "doc/intro--a", str(part), state["head"], cwd=self.root)
        state = self.act("approve")
        self.assertEqual(state["stage"], "done", state.get("error"))
        self.assertFalse(Path(self.board.worktrees / "intro").exists())
        return lambda pattern: board_module.command("git", "branch", "--list", pattern, cwd=self.root)

    def test_an_integrated_close_deletes_the_item_and_part_branches(self):
        branches = self.close_from_another_branch(integrate=True)
        self.assertEqual(board_module.command("git", "log", "-1", "--format=%s", "main", cwd=self.root),
                         "Write the intro")
        self.assertEqual((branches("doc/intro"), branches("doc/intro--*")), ("", ""))
        self.assertFalse((self.board.worktrees / "intro--a").exists())

    def test_a_close_without_integration_keeps_the_branch(self):
        branches = self.close_from_another_branch(integrate=False)
        self.assertEqual(board_module.command("git", "log", "-1", "--format=%s", "main", cwd=self.root),
                         "Add the review queue")
        self.assertIn("doc/intro", branches("doc/intro"))
        self.assertEqual(branches("doc/intro--*"), "")

    def test_only_the_close_may_change_protected_paths(self):
        def write(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            path = Path(path)
            (path / "published").mkdir()
            (path / "published/intro.md").write_text("Too soon\n", encoding="utf-8")
            return {"outcome": "written", "summary": "", "subject": "Write the intro", "details": ""}, None

        with patch.object(board_module, "execute", side_effect=write):
            state = self.act("start")
        self.assertIn("Only closing may change published/", state["error"])


def parallel_manifest(dynamic):
    manifest = json.loads(json.dumps(DOC_MANIFEST))
    manifest["nodes"][1:2] = [
        {"id": "plan", "label": "Plan", "kind": "work", "icon": "<path/>"},
        {"id": "parte-a", "label": "Parte A", "kind": "work", "icon": "<path/>", "lane": "partes"},
        {"id": "parte-b", "label": "Parte B", "kind": "work", "icon": "<path/>", "lane": "partes"}]
    manifest["roles"] = {"lead": {"skill": "doc-lead", "label": "Jefe", "result": "outcome: split."},
                         "worker": {"skill": "doc-writer", "label": "Redactor", "result": "outcome: done or blocked."}}
    join = {"end": "reading", "union": ["{folder}/log.md"], "status": "written", "save": "build"}
    if dynamic:
        split = {"each": {"step": "write-part", "from": "parts"}, **join}
        workers = {"write-part": {"role": "worker", "node": "parte-a", "text": "Escribe {part}",
                                  "task": "Write {folder}/{part}.md.", "on": {"done": {"join": True, "subject": True},
                                                                              "blocked": {"block": True}}}}
    else:
        split = {"branches": {"a": "write-a", "b": "write-b"}, **join}
        workers = {f"write-{key}": {"role": "worker", "node": f"parte-{key}", "text": f"Escribe {key}",
                                    "task": "Write {folder}/{part}.md.", "scope": [f"{{folder}}/{key}.md", "{folder}/log.md"],
                                    "on": {"done": {"join": True, "subject": True}, "blocked": {"block": True}}}
                   for key in ("a", "b")}
    manifest["steps"] = {"lead": {"role": "lead", "node": "plan", "text": "Divide", "task": "Split {id}.",
                                  "on": {"split": {"parallel": split}}}, **workers}
    manifest["actions"]["plan"] = {"start": [{"step": "lead"}]}
    manifest["actions"]["reading:revise"] = {"start": [{"step": "lead"}]}
    manifest["checks"] = {"reading": [{"type": "status", "status": "written"},
                                      {"type": "only-paths", "paths": ["{folder}/", "{index}"]}]}
    return manifest


class ParallelTest(OtherFlowTest):
    """Branches of one item run at the same time in their own worktrees and join into the item."""

    def use(self, manifest):
        flow = Path(self.temporary.name) / "skills/doc-flow"
        (flow / "assets/workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.board.flow = board_module.Flow(flow)

    def fake(self, calls, behave):
        def run(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            name, role = title.split(" · ")[1:]
            calls.append((name, role, prompt, Path(path)))
            if role == "lead":
                # The lead's own work reaches the branches through the checkpoint they start from.
                (Path(path) / "reviews/intro/draft.md").write_text("Outline\n", encoding="utf-8")
                parts = json.dumps([{"id": "a", "task": "Write A", "paths": ["reviews/intro/a.md", "reviews/intro/log.md"]},
                                    {"id": "b", "task": "Write B", "paths": ["reviews/intro/b.md", "reviews/intro/log.md"]}])
                return {"outcome": "split", "summary": "", "subject": "", "details": "", "parts": parts}, "lead-1"
            key = name.split("--")[1]
            outcome = behave(key, Path(path))
            return {"outcome": outcome, "summary": f"### Hecho\n\n- {key}", "subject": f"Write the {key} part",
                    "details": "¿Formal o informal?" if outcome == "blocked" else ""}, f"worker-{key}"
        return run

    def write(self, key, path, file=None):
        (path / f"reviews/intro/{file or key}.md").write_text(f"Part {key}\n", encoding="utf-8")
        with (path / "reviews/intro/log.md").open("a", encoding="utf-8") as log:
            log.write(f"- {key} written\n")
        return "done"

    def test_fixed_branches_run_apart_and_join(self):
        self.use(parallel_manifest(dynamic=False))
        self.assertEqual(self.board.flow.allowed("plan"), {"reading"})
        calls = []
        with patch.object(board_module, "execute", side_effect=self.fake(calls, self.write)):
            state = self.act("start")
        self.assertEqual((state.get("error"), state["stage"]), (None, "reading"))
        workers = sorted((name, path.name) for name, role, _, path in calls if role == "worker")
        self.assertEqual(workers, [("intro--a", "intro--a"), ("intro--b", "intro--b")])
        prompt = next(prompt for name, _, prompt, _ in calls if name == "intro--a")
        self.assertIn("Part a of this item.", prompt)
        self.assertIn("on branch feature/intro--a".replace("feature/intro", "doc/intro"), prompt)
        path = Path(state["path"])
        self.assertEqual((self.board.worktrees / "intro--a").exists(), False)
        self.assertEqual(((path / "reviews/intro/a.md").read_text(), (path / "reviews/intro/b.md").read_text()),
                         ("Part a\n", "Part b\n"))
        log = (path / "reviews/intro/log.md").read_text(encoding="utf-8")
        self.assertIn("- a written", log)
        self.assertIn("- b written", log)
        self.assertEqual(json.loads((path / "reviews/index.json").read_text())[0]["state"], "written")
        self.assertEqual(state["subject"], "Write the a part")
        self.assertIn("- a", state["build_summary"])
        self.assertNotIn("parallel", state)
        self.assertFalse((self.board.worktrees / "intro--a").exists())
        self.assertEqual(board_module.command("git", "branch", "--list", "doc/intro--*", cwd=self.root), "")
        self.assertEqual([item["event"] for item in state["history"] if item["event"] in {"fork", "join"}],
                         ["fork", "join"])
        state = self.act("approve")
        self.assertEqual(state["stage"], "done", {key: state.get(key) for key in ("error", "blocked", "running")})
        self.assertEqual((self.root / "reviews/intro/b.md").read_text(), "Part b\n")
        self.assertEqual((self.root / "published/intro.md").read_text(), "Outline\n")

    def test_dynamic_parts_follow_the_lead_and_retry_only_what_failed(self):
        self.use(parallel_manifest(dynamic=True))
        calls, rounds = [], {"b": 0}

        def behave(key, path):
            if key == "b":
                rounds["b"] += 1
                if rounds["b"] == 1:
                    return self.write(key, path, file="a")
            return self.write(key, path)

        with patch.object(board_module, "execute", side_effect=self.fake(calls, behave)):
            state = self.act("start")
            self.assertIn("b: La rama b cambió ficheros fuera de su parte: reviews/intro/a.md", state["error"])
            self.assertEqual(state["parallel"]["branches"]["a"]["status"], "done")
            self.assertTrue((self.board.worktrees / "intro--a").is_dir())
            board_module.command("git", "reset", "--hard", cwd=self.board.worktrees / "intro--b")
            board_module.command("git", "clean", "-fd", cwd=self.board.worktrees / "intro--b")
            state = self.act("retry")
        self.assertEqual((state.get("error"), state["stage"]), (None, "reading"))
        workers = [name for name, role, _, _ in calls if role == "worker"]
        self.assertEqual(sorted(workers), ["intro--a", "intro--b", "intro--b"])
        self.assertIn("Write reviews/intro/a.md.", next(p for n, _, p, _ in calls if n == "intro--a"))
        self.assertIn("Part b of this item: Write B", next(p for n, _, p, _ in calls if n == "intro--b"))

    def test_a_question_in_one_branch_waits_for_the_others(self):
        self.use(parallel_manifest(dynamic=False))
        calls, asked = [], []

        def behave(key, path):
            if key == "b" and not asked:
                asked.append(key)
                return "blocked"
            return self.write(key, path)

        with patch.object(board_module, "execute", side_effect=self.fake(calls, behave)):
            state = self.act("start")
            self.assertEqual(state["blocked"], "b: ¿Formal o informal?")
            state = self.act("answer", "Informal")
        self.assertEqual((state.get("error"), state["stage"]), (None, "reading"))
        self.assertEqual([name for name, role, _, _ in calls if role == "worker"].count("intro--a"), 1)
        self.assertIn("Respuesta: Informal", [p for n, _, p, _ in calls if n == "intro--b"][-1])

    def test_branches_that_touch_the_same_lines_stop_with_a_conflict(self):
        manifest = parallel_manifest(dynamic=False)
        for key in ("a", "b"):
            manifest["steps"][f"write-{key}"].pop("scope")
        self.use(manifest)
        calls = []
        with patch.object(board_module, "execute", side_effect=self.fake(calls, lambda key, path: self.write(key, path, "same"))):
            state = self.act("start")
        self.assertIn("La rama b choca con las anteriores en ", state["error"])
        self.assertIn("reviews/intro/same.md", state["error"])
        path = Path(state["path"])
        self.assertFalse((path / "reviews/intro/same.md").exists())
        # The item's worktree is back where the branches started: only the lead's own work.
        self.assertEqual(board_module.command("git", "status", "--porcelain", cwd=path), "A  reviews/intro/draft.md")
        self.assertTrue((self.board.worktrees / "intro--b").is_dir())

    def test_a_branch_cannot_join_another_chain(self):
        manifest = parallel_manifest(dynamic=False)
        manifest["steps"]["write-a"]["on"]["done"] = {"end": "reading"}
        flow = Path(self.temporary.name) / "skills/doc-flow"
        (flow / "assets/workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(board_module.WorkflowError, "a parallel branch only uses next, join or block"):
            board_module.Flow(flow)


def verdict_manifest():
    """A draft written beside an optional illustration, then checked by two reviewers whose verdicts route it."""
    manifest = json.loads(json.dumps(DOC_MANIFEST))
    manifest["items"]["require"] = {"fields": ["visual"], "message": "Falta decidir {fields}"}
    manifest["nodes"][1:2] = [
        {"id": "redaccion", "label": "Redacción", "kind": "work", "icon": "<path/>", "lane": "draft"},
        {"id": "ilustracion", "label": "Ilustración", "kind": "work", "icon": "<path/>", "lane": "draft"},
        {"id": "palabras", "label": "Palabras", "kind": "work", "icon": "<path/>", "lane": "checks"},
        {"id": "aspecto", "label": "Aspecto", "kind": "work", "icon": "<path/>", "lane": "checks"}]
    manifest["roles"] = {name: {"skill": f"doc-{name}", "label": name.title(), "result": "outcome."}
                         for name in ("writer", "artist", "words", "look")}
    verdicts = {"accept": {"join": "accept"}, "revise": {"join": "revise"}, "polish": {"join": "polish"}}
    manifest["steps"] = {
        "write": {"role": "writer", "node": "redaccion", "text": "Redacta", "task": "Write {folder}/draft.md.",
                  "on": {"done": {"join": True, "subject": True}}},
        "illustrate": {"role": "artist", "node": "ilustracion", "text": "Ilustra", "task": "Draw {folder}/art.md.",
                       "on": {"done": {"join": True}}},
        "check-words": {"role": "words", "node": "palabras", "text": "Cuenta", "task": "Check the words.", "on": verdicts},
        "check-look": {"role": "look", "node": "aspecto", "text": "Mira", "task": "Check the look.", "on": verdicts},
        "fix": {"role": "writer", "node": "redaccion", "text": "Arregla", "task": "Fix: {details}",
                "on": {"done": {"parallel": "checks"}}}}
    manifest["parallel"] = {
        "draft": {"branches": {"text": "write", "art": {"step": "illustrate", "when": {"field": "visual", "is": True}}},
                  "on": {"done": {"parallel": "checks"}}},
        "checks": {"branches": {"words": "check-words",
                                "look": {"step": "check-look", "when": {"field": "visual", "is": True}}},
                   "on": {"revise": {"next": "fix", "count": "repairs", "max": 2, "limit": "Demasiados arreglos"},
                          "polish": {"next": "fix", "count": "polish", "max": 1,
                                     "over": {"end": "reading", "reason": "Nota baja"}},
                          "accept": {"end": "reading"}}}}
    manifest["actions"]["plan"] = {"start": [{"parallel": "draft"}]}
    manifest["actions"]["reading:revise"] = {"start": [{"parallel": "draft"}]}
    manifest["checks"] = {"reading": [{"type": "only-paths", "paths": ["{folder}/", "{index}"]}]}
    return manifest


class VerdictTest(OtherFlowTest):
    """Blocks start actions, branches depend on the item and the branches' verdicts choose what follows."""

    use = ParallelTest.use

    def entry(self, **fields):
        (self.root / "reviews/index.json").write_text(json.dumps([{"slug": "intro", "name": "Intro", "state": "todo",
                                                                   "after": [], **fields}]), encoding="utf-8")
        board_module.command("git", "commit", "-qam", "Describe the intro", cwd=self.root)

    def fake(self, calls, verdicts):
        def run(executor, prompt, schema, path, timeout, log, title="", resume=None, fields=(), protect=None, model=None, deny_read=(), max_read_lines=0):
            name, role = title.split(" · ")[1:]
            calls.append((role, prompt))
            path = Path(path)
            if role in {"writer", "artist"}:
                file = path / f'reviews/intro/{"draft" if role == "writer" else "art"}.md'
                file.write_text(f"{role} {len(calls)}\n", encoding="utf-8")
                return {"outcome": "done", "summary": f"- {role}", "subject": "Write the intro", "details": ""}, None
            outcome = verdicts[role].pop(0)
            return {"outcome": outcome, "summary": f"- {role}: {outcome}", "subject": "",
                    "details": f"{outcome} please" if outcome != "accept" else ""}, None
        return run

    def test_verdicts_route_the_item_and_over_ends_the_loop(self):
        self.entry(visual=True)
        self.use(verdict_manifest())
        flow = self.board.flow
        self.assertEqual((flow.run_node("plan"), flow.run_end("plan"), flow.allowed("plan")),
                         ("redaccion", "palabras", {"reading"}))
        calls = []
        verdicts = {"words": ["revise", "accept", "accept"], "look": ["accept", "polish", "polish"]}
        with patch.object(board_module, "execute", side_effect=self.fake(calls, verdicts)):
            state = self.act("start")
        self.assertEqual((state.get("error"), state.get("blocked"), state["stage"]), (None, None, "reading"))
        roles = [role for role, _ in calls]
        self.assertEqual({role: roles.count(role) for role in set(roles)}, {"writer": 3, "artist": 1, "words": 3, "look": 3})
        fixes = [prompt for role, prompt in calls if role == "writer" and "Fix:" in prompt]
        self.assertIn("words: revise please", fixes[0])
        self.assertIn("look: polish please", fixes[1])
        self.assertEqual(state["history"][-1]["reason"], "Nota baja")
        path = Path(state["path"])
        self.assertTrue((path / "reviews/intro/art.md").is_file())
        self.assertEqual([item["event"] for item in state["history"] if item["event"] in {"fork", "join"}],
                         ["fork", "join"] * 4)

    def test_a_branch_that_does_not_apply_is_left_out(self):
        self.entry(visual=False)
        self.use(verdict_manifest())
        calls = []
        with patch.object(board_module, "execute", side_effect=self.fake(calls, {"words": ["accept"], "look": []})):
            state = self.act("start")
        self.assertEqual((state.get("error"), state["stage"]), (None, "reading"))
        self.assertEqual([role for role, _ in calls], ["writer", "words"])
        self.assertFalse((Path(state["path"]) / "reviews/intro/art.md").exists())

    def test_a_count_without_over_still_stops(self):
        self.entry(visual=False)
        self.use(verdict_manifest())
        with patch.object(board_module, "execute", side_effect=self.fake([], {"words": ["revise"] * 3, "look": []})):
            state = self.act("start")
        self.assertEqual(state["error"], "Demasiados arreglos")

    def test_an_item_lacking_a_required_field_waits(self):
        self.use(verdict_manifest())
        feature = self.board.snapshot()["features"][0]
        self.assertEqual((feature["status"], feature["detail"]), ("waiting", "Falta decidir visual"))
        with self.assertRaisesRegex(board_module.WorkflowError, "Falta decidir visual"):
            self.board.act("intro", "start")

    def test_the_manifest_names_blocks_and_routes_every_verdict(self):
        flow = Path(self.temporary.name) / "skills/doc-flow"
        for change, message in (
                (lambda data: data["actions"]["plan"]["start"][0].update(parallel="nope"), "unknown parallel block nope"),
                (lambda data: data["parallel"]["checks"]["on"].pop("polish"), "on has no transition for polish"),
                (lambda data: data["parallel"]["checks"]["on"]["polish"].pop("over"), "a limit message or an over"),
                (lambda data: data["parallel"]["draft"]["branches"]["art"].update(when={"field": "visual"}),
                 "when needs the index field")):
            manifest = verdict_manifest()
            change(manifest)
            (flow / "assets/workflow.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(board_module.WorkflowError, message):
                board_module.Flow(flow)


GUARD = SCRIPT.parent / "read_guard.py"


class ReadGuardTest(unittest.TestCase):
    """The read guard every executor calls before a tool runs: exit 2 and a reason block the call."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "big.swift").write_text("".join(f"line {n}\n" for n in range(1, 401)), encoding="utf-8")
        (self.root / "small.swift").write_text("one\ntwo\n", encoding="utf-8")
        (self.root / "shot.png").write_bytes(b"png")
        self.config = {"max_lines": 250, "deny_read": ["*.png"], "state": str(self.root / "state")}

    def guard(self, tool, tool_input, session="s1"):
        payload = {"tool_name": tool, "tool_input": tool_input, "session_id": session, "cwd": str(self.root)}
        result = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(payload), capture_output=True,
                                encoding="utf-8", env={**os.environ, "FEATURE_BOARD_GUARD": json.dumps(self.config)})
        return result.returncode, result.stderr.strip()

    def test_reads_of_a_big_file_need_a_range(self):
        code, reason = self.guard("Read", {"file_path": "big.swift"})
        self.assertEqual(code, 2)
        self.assertIn("big.swift has 400 lines", reason)
        self.assertEqual(self.guard("Read", {"file_path": "big.swift", "offset": 100, "limit": 50})[0], 0)
        self.assertEqual(self.guard("read", {"path": str(self.root / "big.swift"), "limit": 300})[0], 2)
        self.assertEqual(self.guard("read", {"path": "small.swift"})[0], 0)
        self.assertEqual(self.guard("Read", {"file_path": "missing.swift"})[0], 0)
        self.config["log"] = str(self.root / "guard.jsonl")
        self.guard("Read", {"file_path": "big.swift"})
        entry = json.loads((self.root / "guard.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((entry["tool"], entry["blocked"]), ("Read", True))

    def test_lines_already_read_are_not_read_again_until_the_file_changes(self):
        self.assertEqual(self.guard("Read", {"file_path": "big.swift", "offset": 1, "limit": 100})[0], 0)
        code, reason = self.guard("Read", {"file_path": "big.swift", "offset": 10, "limit": 20})
        self.assertEqual(code, 2)
        self.assertIn("Lines 1-100 of big.swift were already read", reason)
        self.assertEqual(self.guard("Read", {"file_path": "big.swift", "offset": 101, "limit": 50})[0], 0)
        # Another session has its own memory, and a changed file can be read again.
        self.assertEqual(self.guard("Read", {"file_path": "big.swift", "offset": 10, "limit": 20}, session="s2")[0], 0)
        path = self.root / "big.swift"
        os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 10_000_000))
        self.assertEqual(self.guard("Read", {"file_path": "big.swift", "offset": 10, "limit": 20})[0], 0)

    def test_shell_commands_that_print_files_follow_the_same_rules(self):
        self.assertEqual(self.guard("Bash", {"command": "cat big.swift"})[0], 2)
        self.assertEqual(self.guard("Bash", {"command": f"cd {self.root} && nl -ba big.swift"})[0], 2)
        self.assertEqual(self.guard("Bash", {"command": "nl -ba big.swift | sed -n '10,40p'"})[0], 0)
        self.assertEqual(self.guard("Bash", {"command": "sed -n '1,300p' big.swift"})[0], 2)
        self.assertEqual(self.guard("Bash", {"command": "sed -n '300,320p' big.swift"})[0], 0)
        self.assertEqual(self.guard("shell", {"command": "head -n 400 big.swift", "workdir": str(self.root)})[0], 2)
        self.assertEqual(self.guard("Bash", {"command": ["bash", "-lc", "tail -n 20 big.swift"]})[0], 0)
        self.assertEqual(self.guard("Bash", {"command": "tail -n 20 big.swift"})[0], 2)
        # Output of other commands, writes and searches are not reads of a file.
        for command in ("xcodebuild test | tail -n 400", "cat > notes.md <<'EOF'\nhello\nEOF", "rg -n line big.swift",
                        "cat small.swift", "grep -c x big.swift && echo 'unbalanced"):
            self.assertEqual(self.guard("Bash", {"command": command})[0], 0, command)

    def test_a_role_may_be_kept_from_reading_images(self):
        code, reason = self.guard("Read", {"file_path": "shot.png"})
        self.assertEqual(code, 2)
        self.assertIn("may not read shot.png", reason)
        self.assertEqual(self.guard("view_image", {"path": "shot.png"})[0], 2)
        # The workflow's index and the prototype come through the CLI's context for the roles that deny them.
        (self.root / "docs/features/demo/prototype").mkdir(parents=True)
        (self.root / "docs/features/feature_list.json").write_text("[]\n", encoding="utf-8")
        (self.root / "docs/features/demo/prototype/prototype.html").write_text("<p>x</p>\n", encoding="utf-8")
        self.config["deny_read"] += ["*/feature_list.json", "*/prototype/prototype.html"]
        code, reason = self.guard("Read", {"file_path": "docs/features/feature_list.json"})
        self.assertEqual(code, 2)
        self.assertIn("may not read feature_list.json (`*/feature_list.json`)", reason)
        self.assertEqual(self.guard("Bash", {"command": "cat docs/features/demo/prototype/prototype.html"})[0], 2)
        self.assertEqual(self.guard("Bash", {"command": "rg -n data-id docs/features/demo/prototype/prototype.html"})[0], 0)
        self.config = {"max_lines": 250}
        self.assertEqual(self.guard("Read", {"file_path": "shot.png"})[0], 0)
        # Lines mean nothing in an image: a role that may read images reads them whole.
        (self.root / "big.png").write_bytes(b"\x89PNG\r\n\x1a\n\0" + b"\n" * 600)
        self.assertEqual(self.guard("Read", {"file_path": "big.png"})[0], 0)

    def test_each_executor_runs_the_guard_before_its_tools(self):
        result = {"stage": "done", "summary": "", "subject": ""}
        seen = {}

        def fake_stream(args, cwd, timeout, log, stdin=None, env=None, recover=None):
            seen[args[0]] = (args, env)
            if args[0] == "codex":
                Path(args[args.index("--output-last-message") + 1]).write_text(json.dumps(result), encoding="utf-8")
                return ""
            if args[0] == "claude":
                return json.dumps({"type": "result", "structured_output": result, "session_id": "s"})
            return json.dumps({"type": "text", "sessionID": "s", "part": {"text": json.dumps(result)}})

        log = self.root / "store/example.agent.jsonl"
        with patch.object(board_module, "stream", fake_stream):
            for executor in ("claude", "codex", "opencode"):
                board_module.execute(executor, "Go.", {}, self.root, 60, log, protect=self.root / "main",
                                     deny_read=("*.png",), max_read_lines=250)
        for executor, (args, env) in seen.items():
            config = json.loads(env["FEATURE_BOARD_GUARD"])
            self.assertEqual((config["max_lines"], config["deny_read"]), (250, ["*.png"]), executor)
            self.assertEqual(config["state"], str(self.root / "store/guard"))
            self.assertEqual(json.loads(env["FEATURE_BOARD_GUARD_COMMAND"]), [sys.executable, str(GUARD)])
        args = seen["claude"][0]
        settings = json.loads(args[args.index("--settings") + 1])
        self.assertIn(str(GUARD), settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        self.assertIn("Read(**/*.png)", settings["permissions"]["deny"])
        args = seen["codex"][0]
        self.assertIn("--dangerously-bypass-hook-trust", args)
        hooks = next(arg for arg in args if arg.startswith("hooks.PreToolUse="))
        self.assertIn(str(GUARD), hooks)
        self.assertIn("tools.view_image=false", args)
        config = json.loads(seen["opencode"][1]["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(config["plugins"], [str(board_module.OPENCODE_GUARD)])
        self.assertTrue((board_module.OPENCODE_GUARD / "index.js").is_file())
        # Without a guard setting nothing is added.
        seen.clear()
        with patch.object(board_module, "stream", fake_stream):
            board_module.execute("claude", "Go.", {}, self.root, 60, log)
        self.assertNotIn("--settings", seen["claude"][0])
        self.assertNotIn("FEATURE_BOARD_GUARD", seen["claude"][1])

    def test_without_settings_or_with_unknown_payloads_it_allows(self):
        self.config = {}
        self.assertEqual(self.guard("Read", {"file_path": "big.swift"})[0], 0)
        result = subprocess.run([sys.executable, str(GUARD)], input="not json", capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
