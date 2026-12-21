import importlib.util
import json
import os
import re
import shlex
import shutil
import signal
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = (Path(__file__).resolve().parents[1]
       / "plugins/project-workflow/skills/feature-flow/scripts/workflow.py")
PROTOTYPE = ('<nav>Inicio</nav><section data-screen="inicio" data-state="vacio"><h1 data-id="inicio.titulo">Hola</h1>'
             '</section><section data-state="lleno" data-screen="inicio"><h1 data-id="inicio.titulo">Hola</h1>'
             '<p data-id="inicio.lista">Uno</p></section>')
DELTA = (
    "# Example\n\n## Client Summary\n\n- Ahora puedes empezar.\n\n## Delta\n\n"
    "### New spec: `docs/specs/example.md`\n\n- Prefix: `EX`\n- Purpose: Example spec.\n\n#### Added\n\n"
    "##### EX-001 — Example behavior\n\nThe system runs.\n\n"
    "- **Scenario: Run**\n  - Given a user\n  - When they start\n  - Then the system runs\n"
)


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "docs/features/example"
        self.folder.mkdir(parents=True)
        (self.root / "docs/specs").mkdir()
        (self.folder / "feature.md").write_text("# Example\n", encoding="utf-8")
        (self.folder / "progress.md").write_text("# Progress\n", encoding="utf-8")
        self.index([dict(id="example", title="Example", areas=[], depends_on=[], status="draft", visual=True,
                         path="docs/features/example", created="2026-01-01", closed=None, note="kept")])
        for args in (("init", "-q"), ("config", "user.name", "Test"), ("config", "user.email", "t@example.invalid"),
                     ("add", "."), ("commit", "-qm", "Start")):
            subprocess.run(["git", *args], cwd=self.root, check=True)

    def index(self, items=None):
        path = self.root / "docs/features/feature_list.json"
        if items is None:
            return json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")

    def run_cli(self, *args, stdin=None, fails=False, env=None):
        result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), *args],
                                capture_output=True, encoding="utf-8", input=stdin, env=env)
        if fails:
            self.assertEqual(result.returncode, 1, result.stdout)
            return json.loads(result.stderr)["error"]
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def problems(self, *args, **options):
        """The problems a command states as facts, with exit 0: the CLI never refuses."""
        result = self.run_cli(*args, **options)
        self.assertTrue(result["problems"], result)
        self.assertFalse(result.get("ok"), result)
        return "\n".join(result["problems"])

    def failed(self, *args, **options):
        """The cause of a verification that did not pass, stated with exit 0."""
        result = self.run_cli(*args, **options)
        self.assertFalse(result["passed"], result)
        return result["cause"]

    def test_session_approval_channels_and_resume(self):
        (self.folder / "feature.md").write_text(DELTA, encoding="utf-8")
        design = ("revision", "example")
        revision = self.run_cli(*design)["revision"]
        confirm = (*design, "--confirm", revision, "--channel")
        self.assertTrue(self.run_cli(*confirm, "conversation")["confirmed"])
        self.assertTrue(self.run_cli(*design)["confirmed"])
        self.run_cli(*confirm, "dialog")
        log = (self.folder / "progress.md").read_text(encoding="utf-8")
        self.assertEqual(log.count("Client summary approved"), 1)
        self.assertIn("approved [conversation]", log)
        policy = ("policy", "example")
        review = self.run_cli(*policy, "--review")
        self.assertNotIn("approved", review)
        approve = (*policy, "--approve", review["token"], "--channel")
        result = self.run_cli(*approve, "dialog")
        self.assertEqual(result["approved"], review["candidate"])
        self.assertEqual(result["final_approval"]["channel"], "dialog")
        self.assertRegex(result["final_approval"]["date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(self.run_cli(*approve, "conversation"), result)
        (self.folder / "feature.md").write_text(DELTA.replace("runs", "starts"), encoding="utf-8")
        self.assertFalse(self.run_cli(*design)["confirmed"])
        self.assertIn("earlier revision", self.problems(*confirm, "conversation"))
        current = self.run_cli(*policy, "--review")
        self.assertNotEqual(current["approved"], current["candidate"])
        self.assertIn("candidate changed", self.problems(*approve, "dialog"))
        legacy = self.run_cli(*policy, "--approve", current["token"])
        self.assertNotIn("final_approval", legacy)

    def test_automatic_design_has_no_human_channel(self):
        design = ("revision", "example")
        confirm = (*design, "--confirm", self.run_cli(*design)["revision"])
        env = dict(os.environ, PROJECT_WORKFLOW_AUTO_CONFIRM="review")
        self.assertIn("manual", self.run_cli(*confirm, "--channel", "dialog", env=env, fails=True))
        self.assertTrue(self.run_cli(*confirm, env=env)["confirmed"])
        self.assertFalse(self.run_cli(*design)["confirmed"])
        self.assertTrue(self.run_cli(*confirm, "--channel", "dialog")["confirmed"])
        self.assertTrue(self.run_cli(*design)["confirmed"])

    def test_specs_brought_by_a_merge_of_the_principal_branch_are_not_an_edit(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        git("checkout", "-qb", "feature")
        (self.root / "app.txt").write_text("feature\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-qm", "Feature")
        git("checkout", "-q", "-")
        (self.root / "app.txt").write_text("base\n", encoding="utf-8")
        (self.root / "docs/specs/other.md").write_text("# Other\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-qm", "Close other")
        git("checkout", "-q", "feature")
        self.assertNotEqual(subprocess.run(["git", "merge", "--no-edit", "-"], cwd=self.root,
                                           capture_output=True).returncode, 0)
        (self.root / "app.txt").write_text("both\n", encoding="utf-8")
        git("add", "app.txt")
        self.run_cli("check-role", "example", "--role", "planner", "--outcome", "block")
        (self.root / "docs/specs/other.md").write_text("# Edited\n", encoding="utf-8")
        self.assertIn("outside the close", self.problems("check-role", "example", "--role", "planner", "--outcome",
                                                         "block"))
        (self.root / "docs/specs/other.md").write_text("# Other\n", encoding="utf-8")
        (self.root / "docs/specs/mine.md").write_text("# Mine\n", encoding="utf-8")
        self.assertIn("outside the close", self.problems("check-role", "example", "--role", "planner", "--outcome",
                                                         "block"))

    def write_scenarios(self, *rows):
        scenarios = [{"id": f"EX-{n}", "entry": "entry", "expected": "ok", "data": "secret-123",
                      "environment": "test", **({"command": "touch scenario.ran"} if "mode" not in row else {}),
                      **row} for n, row in enumerate(rows, 1)]
        (self.folder / "verification-plan.json").write_text(json.dumps({"scenarios": scenarios}), encoding="utf-8")

    def test_diagnose_platform_specific_prerequisites(self):
        loader = importlib.util.spec_from_file_location("workflow", CLI)
        workflow = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(workflow)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        (self.root / "ENVIRONMENT.md").write_text(
            "## Required\n- `flock`\n- `python` — platform: windows\n"
            "## Integration\n- `backend` — platform: linux — health: `test -f up`\n"
            "- `backend` — platform: macos — health: `test -f up`\n", encoding="utf-8")
        (self.root / "up").touch()
        self.write_scenarios({"requires": {"tools": ["flock"], "integration": ["backend"]}})
        for platform, available in [("linux", {"flock"}), ("macos", set()), ("windows", set())]:
            with self.subTest(platform=platform):
                workflow.host_platform = lambda: platform
                workflow.resolved_tool = lambda name: name if name in available else None
                if platform == "windows":
                    self.write_scenarios({"requires": {"tools": ["python"]}})
                result = workflow.diagnose_environment("example")
                self.assertEqual(result["passed"], platform == "linux")
                capabilities = {item["name"]: item for item in result["capabilities"]}
                self.assertEqual(capabilities["backend"]["status"],
                                 "incompatible" if platform == "windows" else "available")
                self.assertEqual(capabilities["flock"]["status"], "available" if available else "missing")
                self.assertEqual(capabilities["python"]["status"], "missing" if platform == "windows"
                                 else "incompatible")

    def test_diagnose_is_passive_and_does_not_reveal_commands_or_secrets(self):
        (self.root / "ENVIRONMENT.md").write_text(
            "## Setup\n- `touch setup.ran`\n## Required\n- `git` — check: `touch version.ran`\n"
            "- `bad secret-123`\n## Services\n- `docker` — check: `test -f docker.ready` — start: `touch docker.ready`\n"
            "## Integration\n- `api` — health: `touch health.ran` — start: `touch start.ran` — logs: `echo secret-123`\n",
            encoding="utf-8")
        self.write_scenarios({"requires": {"tools": ["git"], "services": ["docker"], "integration": ["api"]}},
                             {"requires": {}}, {"mode": "manual"}, {})
        before = set(self.root.rglob("*"))
        result = self.run_cli("gate", "example", "--preflight", "--diagnose")
        self.assertEqual(set(self.root.rglob("*")), before)
        self.assertNotIn("secret-123", json.dumps(result))
        self.assertNotIn("touch ", json.dumps(result))
        self.assertEqual([row["status"] for row in result["scenarios"]],
                         ["start_required", "available", "unknown", "unknown"])
        self.assertEqual([row["impact"] for row in result["scenarios"]], ["blocking", "info", "info", "warning"])
        self.assertEqual(result["problems"], ["EX-1: start_required"])
        self.assertFalse(result["ready"])
        self.assertFalse(result["passed"])
        self.assertIn("requires --preflight", self.run_cli("gate", "--diagnose", fails=True))

    def test_diagnose_selection_legacy_plans_documentation_and_preparation(self):
        (self.root / "ENVIRONMENT.md").write_text(
            "## Services\n- `docker` — check: `test -f docker.ready` — start: `touch docker.ready`\n", encoding="utf-8")
        diagnose = ("gate", "example", "--preflight", "--diagnose")
        result = self.run_cli(*diagnose)
        self.assertIsNone(result["ready"])
        self.assertFalse(result["plan_present"])
        self.assertTrue(result["passed"])
        self.write_scenarios({})
        legacy = self.run_cli(*diagnose)
        self.assertTrue(legacy["passed"])
        self.assertFalse(legacy["ready"])
        self.assertEqual(legacy["warnings"], ["EX-1: unknown"])
        self.write_scenarios({"requires": {}})
        docs = self.run_cli(*diagnose)
        self.assertTrue(docs["ready"])
        self.assertEqual(docs["capabilities"][0]["scenarios"], [])
        self.assertFalse((self.root / "docker.ready").exists())
        self.write_scenarios({"mode": "gate", "tests": ["EX-001"], "requires": {"services": ["docker"]}})
        self.assertFalse(self.run_cli(*diagnose)["passed"])
        prepared = self.run_cli("gate", "example", "--preflight")
        self.assertEqual(prepared["environment"]["services_started"], ["docker"])
        self.assertTrue(prepared["diagnosis"]["ready"])
        self.assertTrue(self.run_cli(*diagnose)["ready"])

    def test_diagnose_checks_versions_and_validates_references(self):
        name = Path(sys.executable).name
        env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
        (self.root / "ENVIRONMENT.md").write_text(f"## Optional\n- `{name}` >= 99\n", encoding="utf-8")
        diagnose = ("gate", "example", "--preflight", "--diagnose")
        self.write_scenarios({"requires": {"tools": [name]}})
        self.assertEqual(self.run_cli(*diagnose, env=env)["scenarios"][0]["status"], "incompatible")
        for invalid in [[], {"tool": ["git"]}, {"tools": "git"}, {"services": ["git", "git"]},
                        {"tools": ["git --version"]}, {"integration": [None]}]:
            self.write_scenarios({"requires": invalid})
            self.assertIn("requires", self.run_cli(*diagnose, fails=True))
        self.plan()
        self.write_scenarios({"requires": {"services": ["undeclared"]}})
        self.assertEqual(self.run_cli(*diagnose)["capabilities"][-1]["reason"], "undeclared")
        self.assertIn("undeclared services identifier", self.problems(
            "check-role", "example", "--role", "planner", "--outcome", "design"))

    def test_gate_preflight_reports_missing_project_tools(self):
        env = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": "missing-project-workflow-test-tool"}
        result = self.run_cli("gate", "example", "--preflight", env=env)
        self.assertFalse(result["passed"])
        self.assertIn("missing-project-workflow-test-tool", result["details"])

    def test_preflight_runs_git_and_python_in_the_gates_bash(self):
        (self.root / "init.sh").write_bytes(b"#!/bin/bash\nexit 0\n")
        env = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": ""}
        if not self.run_cli("gate", "example", "--preflight", env=env)["passed"]:
            self.skipTest("No working Bash")
        # BASH_ENV runs in the gate's Bash only: Git breaks there and not for this process.
        broken = self.root.parent / f"{self.root.name}-env.sh"
        broken.write_text("export GIT_DIR=/nonexistent-project-workflow\n", encoding="utf-8")
        self.addCleanup(broken.unlink)
        result = self.run_cli("gate", "example", "--preflight", env={**env, "BASH_ENV": str(broken)})
        self.assertFalse(result["passed"])
        self.assertEqual([item.split(" ")[0] for item in result["probe"]], ["git"])

    def test_preflight_and_context_read_the_project_environment(self):
        python = Path(sys.executable).name
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Required\n\n"
            f"- `{python}` >= 3.0 — check: `{python} --version`\n- `{python}` >= 99 — too new\n"
            "- `missing-workflow-test-tool`\n\n## Optional\n\n- `missing-optional-test-tool` — E2E in WebKit\n\n"
            "## Services\n\n- `engine` — check: `false`\n- `database` — check: `true`\n"
            "- `queue` — check: `test -f queue.up` — start: `touch queue.up`\n\n"
            "## Known Issues\n\n- `init.sh` needs LF endings.\n", encoding="utf-8")
        env = {**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
               "PROJECT_WORKFLOW_REQUIRED_TOOLS": "ignored-when-environment-exists"}
        result = self.run_cli("gate", "example", "--preflight", env=env)
        host = result["environment"]
        self.assertFalse(result["passed"])
        self.assertEqual(host["missing"], ["missing-workflow-test-tool"])
        self.assertEqual([item["minimum"] for item in host["outdated"]], ["99"])
        self.assertEqual([item["tool"] for item in host["present"]], [python])
        self.assertEqual(host["optional_missing"], ["missing-optional-test-tool"])
        self.assertNotIn("ignored-when-environment-exists", result["details"])
        # A required service that is not running stops the preflight before any agent starts.
        self.assertEqual([item["service"] for item in host["services_down"]], ["engine"])
        self.assertIn("Servicios parados: engine (`false` falla)", result["details"])
        # A stopped service with a start command is started by the preflight, which waits for its check.
        self.assertEqual(host["services_started"], ["queue"])
        self.assertTrue((self.root / "queue.up").is_file())
        retry = self.run_cli("gate", "example", "--preflight", env=env)
        self.assertFalse(retry["environment"].get("services_started"))
        self.assertTrue((self.root / "queue.up").is_file())
        self.plan()
        context = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "context", "example",
                                  "--role", "implementer"], capture_output=True, encoding="utf-8", check=True, env=env).stdout
        self.assertIn("init.sh` needs LF endings", context)
        self.assertIn("- Optional missing: missing-optional-test-tool", context)
        self.assertIn("- Services down: engine", context)

    def test_preflight_rejects_commands_under_required_and_starts_the_integration_backend(self):
        python = Path(sys.executable).name
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Required\n\n"
            f"- `{python}` >= 3.0\n- `cd web && npx playwright test --grep \"X\"`\n"
            "- `powershell -NoProfile -Command x`\n\n## Integration\n\n"
            "- `backend` — start: `touch backend.up` — health: `test -f backend.up` — "
            "stop: `true`\n", encoding="utf-8")
        env = {**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"}
        result = self.run_cli("gate", "example", "--preflight", env=env)
        self.assertFalse(result["passed"])
        self.assertIn("entradas no válidas en Required", result["details"])
        self.assertIn("powershell -NoProfile -Command x", result["details"])
        self.assertEqual(result["environment"]["missing"], [])
        self.assertEqual(result["environment"]["services_started"], ["backend"])
        self.assertTrue((self.root / "backend.up").is_file())

    def test_two_runs_never_use_the_checkout_or_a_shared_device_at_once(self):
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\nsleep 6\nexit 0\n")
        if not self.run_cli("gate", "example", "--preflight")["passed"]:
            self.skipTest("No working Bash")
        device = f"simulator-{os.getpid()}-{time.time_ns()}"
        (self.root / "ENVIRONMENT.md").write_text(f"# Environment\n\n## Shared devices\n\n- `{device}`\n",
                                                  encoding="utf-8")
        first = subprocess.Popen([sys.executable, str(CLI), "--root", str(self.root), "gate", "example"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        self.addCleanup(first.wait)
        time.sleep(1)
        # Another repository on the host waits for the device, not for the checkout.
        other = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, other, True)
        subprocess.run(["git", "init", "-q"], cwd=other, check=True)
        (other / "ENVIRONMENT.md").write_text((self.root / "ENVIRONMENT.md").read_text(encoding="utf-8"),
                                              encoding="utf-8")
        (other / "init.sh").write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
        for args in (("add", "."), ("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "S")):
            subprocess.run(["git", *args], cwd=other, check=True)
        result = subprocess.run([sys.executable, str(CLI), "--root", str(other), "gate", "--timeout", "1"],
                                capture_output=True, encoding="utf-8")
        self.assertIn(f"holds {device}.lock", result.stderr)
        self.assertIn("Another verification still holds run.lock",
                      self.run_cli("gate", "example", "--fresh", "--timeout", "1", fails=True))
        # A run that waits takes the result the other one recorded for the same tree.
        second = self.run_cli("gate", "example")
        self.assertTrue(second["passed"] and second["cached"] and second["lock_wait"] >= 1, second)
        self.assertEqual(first.wait(), 0)

    def test_gate_reuses_evidence_for_the_same_code_tree(self):
        env = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": ""}
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
        if not self.run_cli("gate", "example", "--preflight", env=env)["passed"]:
            self.skipTest("No working Bash")
        first = self.run_cli("gate", "example")
        self.assertTrue(first["passed"], first)
        (self.folder / "progress.md").write_text("# Updated\n")
        (self.folder / "screenshots").mkdir()
        (self.folder / "screenshots/new.png").write_bytes(b"new")
        cached = self.run_cli("gate", "example", "--status")
        self.assertEqual((cached["tree"], cached["cached"]), (first["tree"], True))
        (self.root / "app.txt").write_text("changed")
        changed = self.run_cli("gate", "example", "--status")
        self.assertEqual(changed["outcome"], "not-run")
        self.assertNotEqual(changed["tree"], first["tree"])

    def test_gate_does_not_record_host_failures(self):
        env = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": ""}
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\nmissing-workflow-test-node --version\n")
        if not self.run_cli("gate", "example", "--preflight", env=env)["passed"]:
            self.skipTest("No working Bash")
        failed = self.run_cli("gate", "example")
        self.assertEqual((failed["outcome"], failed["passed"]), ("environment", False))
        # Nothing was recorded: once the host is fixed the same tree runs again instead of reusing the failure.
        self.assertEqual(self.run_cli("gate", "example", "--status")["outcome"], "not-run")
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\nexit 3\n")
        self.assertEqual(self.run_cli("gate", "example", "--fresh")["outcome"], "fail")
        self.assertEqual(self.run_cli("gate", "example", "--status")["outcome"], "not-run")

    @unittest.skipUnless(os.name == "posix", "Requires executable shell fixtures")
    def test_gate_requires_fresh_evidence_when_path_resolves_a_different_tool(self):
        tool = "workflow-environment-probe"
        environments = []
        with tempfile.TemporaryDirectory() as temporary:
            for name in ("original", "replacement"):
                directory = Path(temporary) / name
                directory.mkdir()
                executable = directory / tool
                executable.write_bytes(b"#!/bin/sh\necho 1.0\n")
                executable.chmod(0o755)
                environments.append({**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": tool,
                                     "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}"})
            (self.root / "init.sh").write_bytes(b"#!/bin/bash\nexit 0\n")
            original, replacement = environments
            self.assertTrue(self.run_cli("gate", "example", env=original)["passed"])
            self.assertEqual(self.run_cli("gate", "example", "--status", env=replacement)["outcome"], "not-run")

    def test_static_gate_runs_the_static_checks_only(self):
        env = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": ""}
        if not self.run_cli("gate", "example", "--preflight", env=env)["passed"]:
            self.skipTest("No working Bash")
        self.assertEqual(self.run_cli("gate", "example", "--static")["outcome"], "missing")
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\ntouch full.ran\n")
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Required\n\n## Static checks\n\n- `echo lint-ran`\n- `exit 2` — typecheck\n"
            "- `echo never-ran`\n", encoding="utf-8")
        result = self.run_cli("gate", "example", "--static")
        self.assertEqual((result["outcome"], result["exit"]), ("fail", 2))
        self.assertIn("$ exit 2", result["details"])
        self.assertIn("lint-ran", result["details"])
        self.assertNotIn("never-ran", result["details"])
        self.assertFalse((self.root / "full.ran").exists())
        # The static result is recorded apart from the full gate's.
        self.assertFalse(self.run_cli("gate", "example", "--static", "--status")["cached"])
        self.assertEqual(self.run_cli("gate", "example", "--status")["outcome"], "not-run")

    def test_candidate_delivery_rejects_build_failure_focal_failure_and_stale_evidence(self):
        self.plan()
        entries = self.index()
        entries[0]["visual"] = False
        self.index(entries)
        (self.root / "init.sh").write_bytes(b"#!/bin/bash\nexit 0\n")
        if not self.run_cli("gate", "example", "--preflight")["passed"]:
            self.skipTest("No working Bash")
        cli_python = shlex.quote(Path(sys.executable).as_posix())
        (self.root / "stats.py").write_text(
            "from datetime import datetime, timedelta, timezone\n"
            "def render(instant):\n"
            "    date = instant.astimezone(timezone(timedelta(hours=1))).date()\n"
            "    return f'<main><time>{date}</time><p>7 comidas</p></main>'\n", encoding="utf-8")
        expected = "2026-12-07"
        (self.root / "stats_check.py").write_text(
            "from datetime import datetime\nfrom stats import render\n"
            "body = render(datetime.fromisoformat('2026-12-06T23:15:00+00:00'))\n"
            f"assert '<time>{expected}</time>' in body and '<p>7 comidas</p>' in body, body\n", encoding="utf-8")
        (self.folder / "verification-plan.json").write_text(json.dumps({"scenarios": [
            {"id": "stats-instant", "entry": "stats.render", "data": "2026-12-06T23:15:00Z",
             "expected": f"{expected} and visible meal count", "environment": "Python with UTC+1",
             "command": f"{cli_python} -B stats_check.py"}]}), encoding="utf-8")
        self.run_cli("status", "example", "specified", "--role", "planner")
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        revision = self.run_cli("revision", "example")["revision"]
        self.run_cli("revision", "example", "--confirm", revision)
        check = ("check-role", "example", "--role", "implementer", "--outcome", "implemented")
        verify = ("verify-handoff", "example", "--actor", "implementer")
        self.assertIn("verify-handoff", self.problems(*check))
        environment = self.root / "ENVIRONMENT.md"
        environment.write_text("# Environment\n\n## Static checks\n\n- `echo typecheck failed; exit 2`\n",
                               encoding="utf-8")
        self.assertIn("typecheck failed", self.failed(*verify))
        environment.unlink()
        source = self.root / "stats.py"
        good = source.read_text(encoding="utf-8")
        source.write_text("def render(instant): return '<main></main>'\n", encoding="utf-8")
        self.assertIn("stats-instant exited", self.failed(*verify))
        source.write_text(good, encoding="utf-8")
        self.assertTrue(self.run_cli(*verify)["passed"])
        with tempfile.TemporaryDirectory() as auxiliary:
            env = {**os.environ, "PATH": f"{auxiliary}{os.pathsep}{os.environ['PATH']}"}
            self.assertTrue(self.run_cli(*check, env=env)["ok"])
        source.write_text(good + "\n# A later edit\n", encoding="utf-8")
        self.assertIn("stale implementer verification (tree)", self.problems(*check))
        (self.root / "init.sh").unlink()
        self.assertFalse(self.run_cli("gate", "example")["passed"])

    def test_environment_reports_line_and_ignores_platform_specific_tools(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux executor regression")
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Required\n\n- `powershell.exe` >= 7 — platform: windows\n"
            "- `cd web && npx playwright test`\n", encoding="utf-8")
        host = self.run_cli("gate", "example", "--preflight")["environment"]
        self.assertEqual(host["missing"], [])
        self.assertIn("ENVIRONMENT.md:6", host["invalid"][0])
        self.assertIn("ENVIRONMENT.md:6", self.problems("migrate", "--record"))

    def test_visual_rejects_empty_matrix_duplicate_keys_and_invalid_geometry(self):
        self.plan()
        prototype = self.folder / "prototype"
        prototype.mkdir()
        page = prototype / "prototype.html"
        base = (self.folder / "feature.md").read_text(encoding="utf-8")
        (self.folder / "feature.md").write_text(base + "\n## Visual states\n\n"
            + "".join(f"- `statistics/state{i}`\n" for i in range(27)), encoding="utf-8")
        page.write_text('<section data-screen="statistics"><h1 data-id="title">Report</h1></section>',
                        encoding="utf-8")
        design = ("check-visual", "example", "--stage", "design")
        self.assertIn("explicit data-screen and data-state", "\n".join(self.run_cli(*design)["problems"]))
        page.write_text('<section data-screen="statistics" data-state="state0">'
                        '<h1 data-id="title">Report</h1></section>', encoding="utf-8")
        self.assertIn("state26", "\n".join(self.run_cli(*design)["problems"]))
        frames = "".join(f'<section data-screen="statistics" data-state="state{i}">'
                         '<h1 data-id="title">Report</h1></section>' for i in range(27))
        page.write_text(frames, encoding="utf-8")
        self.assertEqual((len(self.run_cli(*design)["inventory"]), self.run_cli(*design)["problems"]), (27, []))
        shots = self.folder / "screenshots"
        shots.mkdir()
        for i in range(27):
            for size in ("default", "stress"):
                item = {"screen": "statistics", "state": f"state{i}", "size": size,
                        "viewport": {"width": 390, "height": 844}, "elements": []}
                (shots / f"{i}-{size}.json").write_text(json.dumps(item), encoding="utf-8")
        review = ("check-visual", "example", "--stage", "implementation")
        results = self.run_cli(*review)
        measured = self.run_cli("check-visual", "example", "--stage", "precheck")
        self.assertEqual(measured["findings"], results["findings"])
        self.assertIsNone(measured["fingerprint"])
        self.assertNotIn("screenshots", measured)
        self.assertEqual(sum("elements is empty" in finding for finding in results["findings"]), 54)
        self.assertIn("statistics/state0: no stress dump", results["findings"])
        good = dict(item, state="state0", size="default",
                    elements=[{"id": "title", "frame": [10, 10, 100, 30]}])
        (shots / "0-default.json").write_text(json.dumps(good), encoding="utf-8")
        (shots / "duplicate.json").write_text(json.dumps(good), encoding="utf-8")
        good["elements"][0]["frame"][2] = -1
        (shots / "invalid.json").write_text(json.dumps(dict(good, size="stress")), encoding="utf-8")
        results = self.run_cli(*review)
        self.assertTrue(any("duplicate dump" in finding for finding in results["findings"]))
        self.assertTrue(any("invalid element geometry" in finding for finding in results["findings"]))
        for name in ("duplicate.json", "invalid.json"):
            (shots / name).unlink()
        hidden = dict(good, elements=[{"id": "title", "frame": [10, 10, 100, 30]}, {"id": "nav", "frame": [0, 0, 0, 0]}])
        (shots / "0-default.json").write_text(json.dumps(hidden), encoding="utf-8")
        (shots / "0-desktop.json").write_text(json.dumps(dict(hidden, size="desktop")), encoding="utf-8")
        (shots / "0-Wide.json").write_text(json.dumps(dict(good, size="Wide")), encoding="utf-8")
        findings = self.run_cli(*review)["findings"]
        self.assertFalse(any(finding.startswith(("0-default.json", "0-desktop.json")) for finding in findings), findings)
        self.assertTrue(any(finding.startswith("0-Wide.json") and "unexpected frame or size" in finding
                            for finding in findings))
        page.write_text(frames.replace("</section>", '<p data-id="title">Duplicate</p></section>', 1), encoding="utf-8")
        self.assertIn("duplicate data-id", "\n".join(self.run_cli(*design)["problems"]))

    def test_successful_gate_rechecks_tool_replacement_and_service_health_before_reusing(self):
        if os.name == "nt":
            self.skipTest("Exercise executable replacement on the Linux deployment host")
        (self.root / "init.sh").write_bytes(b"#!/bin/bash\nfixture-tool --version\n")
        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        tool = directory / "fixture-tool"
        tool.write_bytes(b"#!/bin/sh\necho 1.0\n")
        tool.chmod(0o755)
        env = {**os.environ, "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}"}
        config = self.root / "ENVIRONMENT.md"
        config.write_text("# Environment\n\n## Required\n\n- `fixture-tool` >= 1.0\n", encoding="utf-8")
        self.assertTrue(self.run_cli("gate", "example", env=env)["passed"])
        self.assertTrue(self.run_cli("gate", "example", env=env)["cached"])
        tool.write_bytes(b"#!/bin/sh\necho 2.0\n")
        self.assertEqual(self.run_cli("gate", "example", "--status", env=env)["outcome"], "not-run")
        health = directory / "up"
        health.touch()
        with config.open("a", encoding="utf-8") as file:
            file.write(f"\n## Services\n\n- `engine` — check: `test -f {health}`\n")
        self.assertTrue(self.run_cli("gate", "example", env=env)["passed"])
        # The services are checked before the recorded result is reused, which names them.
        again = self.run_cli("gate", "example", env=env)
        self.assertEqual((again["cached"], again["services"]), (True, ["engine"]))
        health.unlink()
        self.assertEqual(self.run_cli("gate", "example", env=env)["outcome"], "environment")

    def test_integration_stop_runs_each_stop_command(self):
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Integration\n\n- `backend` — start: `true` — health: `true` — stop: `touch stopped`\n"
            "- `cache` — start: `true` — health: `true`\n", encoding="utf-8")
        # Outside the board the stop still runs: the warning states who owns the backend.
        outside = self.run_cli("integration-stop")
        self.assertIn("WORKFLOW_BOARD_ENV_OWNER", outside["warnings"][0])
        self.assertEqual(outside["stopped"], ["backend"])
        (self.root / "stopped").unlink()
        owner = {**os.environ, "WORKFLOW_BOARD_ENV_OWNER": "1"}
        result = self.run_cli("integration-stop", env=owner)
        self.assertEqual((result["stopped"], result["failed"], result["passed"]), (["backend"], [], True))
        self.assertNotIn("warnings", result)
        self.assertTrue((self.root / "stopped").exists())
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Integration\n\n- `backend` — health: `true` — stop: `false`\n", encoding="utf-8")
        result = self.run_cli("integration-stop", env=owner)
        self.assertFalse(result["passed"])
        self.assertEqual(result["failed"][0]["item"], "backend")

    def fake_backend(self, fields="", root=None):
        """A fake worktree-integration.sh: start waits FAKE_DELAY seconds (synchronously, holding its lock and
        leaving a child in its group), FAKE_FAIL makes it fail, health passes once the state folder has `up`."""
        root = root or self.root
        (root / "fake-integration.sh").write_bytes(
            b"#!/usr/bin/env bash\nstate=\"$WORKFLOW_INTEGRATION_STATE\"\ncase \"$1\" in\n"
            b"  start)\n    echo \"starting $WORKFLOW_INTEGRATION_PROJECT on $WORKFLOW_INTEGRATION_PORT\"\n"
            b"    sleep 600 & echo $! > \"$state/child.pid\"\n"
            b"    [ -n \"$FAKE_FAIL\" ] && { echo 'compose up failed: no space left' ; exit 3; }\n"
            b"    sleep \"${FAKE_DELAY:-0}\"; touch \"$state/up\"; echo ready ;;\n"
            b"  health) [ -f \"$state/up\" ] ;;\n"
            b"  stop) [ \"$WORKFLOW_BOARD_ENV_OWNER\" = 1 ] || exit 9; rm -f \"$state/up\"; echo down -v --remove-orphans ;;\n"
            b"esac\n")
        (root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Integration\n\n- `backend` — start: `bash fake-integration.sh start` — "
            "health: `bash fake-integration.sh health` — stop: `bash fake-integration.sh stop`" + fields + "\n",
            encoding="utf-8")

    def assertDead(self, pid):
        for _ in range(20):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        self.fail(f"process {pid} survived the start deadline")

    def test_ready_service_with_stale_identity_rebuilds_once(self):
        self.fake_backend(" — project: `test-{worktree}` — health_failures: 1 — health_interval: 1 — start_timeout: 5")
        adapter = self.root / "adapter.py"
        adapter.write_text("import sys, pathlib, os\n"
                           "root = pathlib.Path(os.environ['WORKFLOW_INTEGRATION_STATE'])\n"
                           "if sys.argv[1] == 'identity': sys.exit(not (root/'current').exists())\n"
                           "assert sys.argv[2:] == ['bash','fake-integration.sh','start']\n"
                           "(root/'up').touch()\n(root/'current').touch()\n")
        env = dict(os.environ, WORKFLOW_INTEGRATION_ADAPTER=str(adapter), WORKFLOW_INTEGRATION_PREFIX="test-",
                   WORKFLOW_RESOURCE_DIR=str(self.root / "slots"))
        first = self.run_cli("integration-ensure", env=env)["items"][0]
        self.assertEqual(first["state"], "ready")
        self.assertFalse(self.run_cli("integration-ensure", env=env)["items"][0]["started"])
        (Path(first["home"]) / "current").unlink()
        self.assertTrue(self.run_cli("integration-ensure", env=env)["items"][0]["started"])
        self.assertTrue((self.root / "slots/backend-0.lock").exists())

    def test_integration_ensure_waits_for_a_slow_start_within_its_deadline(self):
        # A 75 s start with a 180 s deadline ends ready (the old 60 s synchronous limit killed it).
        self.fake_backend(" — start_timeout: 180 — health_interval: 2")
        result = self.run_cli("integration-ensure", env={**os.environ, "FAKE_DELAY": "75"})
        self.assertEqual(result["state"], "ready", result)
        self.assertGreaterEqual(result["items"][0]["elapsed"], 74)
        self.assertTrue(self.run_cli("integration-ensure")["items"][0]["started"] is False)

    def test_integration_ensure_kills_a_start_past_its_deadline_and_reports_the_cause(self):
        self.fake_backend(" — start_timeout: 2 — health_interval: 1 — health_failures: 1")
        result = self.run_cli("integration-ensure", env={**os.environ, "FAKE_DELAY": "300"})
        self.assertEqual((result["state"], result["cause"], result["exit"]), ("failed", "slow_start", None))
        home = Path(result["items"][0]["home"])
        self.assertDead(int((home / "child.pid").read_text()))
        self.assertIn("starting", result["log_tail"])
        self.assertEqual(json.loads((home / "env.json").read_text())["state"], "absent")
        self.assertIn("project-workflow-board/env", home.as_posix())
        failed = self.run_cli("integration-ensure", env={**os.environ, "FAKE_FAIL": "1"})
        self.assertEqual((failed["cause"], failed["exit"]), ("start_failed", 3))
        self.assertIn("no space left", failed["log_tail"])
        preflight = self.run_cli("gate", "example", "--preflight", env={**os.environ, "FAKE_FAIL": "1"})
        self.assertFalse(preflight["passed"])
        self.assertIn("causa start_failed", preflight["details"])

    def test_integration_health_is_down_only_after_consecutive_failures(self):
        (self.root / "flaky.sh").write_bytes(b"#!/usr/bin/env bash\nf=\"$WORKFLOW_INTEGRATION_STATE/probes\"\n"
                                             b"echo x >> \"$f\"; [ $(wc -l < \"$f\") -ge 2 ]\n")
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Integration\n\n- `backend` — health: `bash flaky.sh` — health_interval: 1\n",
            encoding="utf-8")
        result = self.run_cli("integration-ensure")
        self.assertEqual((result["state"], result["items"][0]["started"]), ("ready", False))

    def test_integration_backends_of_two_worktrees_do_not_collide(self):
        self.fake_backend()
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "backend"], cwd=self.root, check=True)
        other = self.root.parent / (self.root.name + "-other")
        subprocess.run(["git", "worktree", "add", "-q", str(other)], cwd=self.root, check=True)
        self.addCleanup(shutil.rmtree, other, True)
        first = self.run_cli("integration-ensure")["items"][0]
        second = json.loads(subprocess.run([sys.executable, str(CLI), "--root", str(other), "integration-ensure"],
                                           capture_output=True, encoding="utf-8", check=True).stdout)["items"][0]
        self.assertNotEqual(first["port"], second["port"])
        self.assertNotEqual(first["project"], second["project"])
        self.assertNotEqual(first["home"], second["home"])
        self.assertEqual(first["prefix"], second["prefix"])
        leases = Path(first["home"]).parent / "ports"
        self.assertEqual(len(list(leases.glob("*.lease"))), 2)
        self.assertTrue(self.run_cli("integration-stop", env={**os.environ, "WORKFLOW_BOARD_ENV_OWNER": "1"})["passed"])
        self.assertEqual(len(list(leases.glob("*.lease"))), 1)

    def test_an_old_integration_entry_gets_the_v2_defaults(self):
        self.fake_backend()
        sys.path.insert(0, str(CLI.parent))
        try:
            import workflow
        finally:
            sys.path.pop(0)
        item = workflow.environment_tools((self.root / "ENVIRONMENT.md").read_text())["integration"][0]
        self.assertEqual((item["start_timeout"], item["health_interval"], item["health_failures"], item["error"]),
                         (600, 5, 2, None))
        self.fake_backend(" — start_timeout: 0")
        self.assertTrue(workflow.environment_tools((self.root / "ENVIRONMENT.md").read_text())["integration"][0]["error"])
        self.fake_backend(" — project: `shop-live-{worktree}` — logs: `docker compose logs`")
        result = self.run_cli("integration-ensure")["items"][0]
        self.assertEqual(result["prefix"], "shop-live-")
        self.assertTrue(result["project"].startswith("shop-live-"))

    def plan(self):
        (self.folder / "feature.md").write_text(DELTA, encoding="utf-8")
        (self.folder / "plan.md").write_text("# Plan\n\n- Screen dump: `scripts/dump.sh`\n", encoding="utf-8")

    def prototype(self):
        (self.folder / "prototype").mkdir(exist_ok=True)
        (self.folder / "prototype/prototype.html").write_text(PROTOTYPE, encoding="utf-8")

    def test_registrar_visual_contract_and_cross_screen_acceptance(self):
        self.handoff_ready()
        self.index([dict(self.index()[0], visual=True)])
        self.prototype()
        root = self.folder / "prototype"
        page = root / "prototype.html"
        page.write_text(PROTOTYPE.replace('data-state="lleno" data-screen="inicio"', 'data-screen="salud" data-state="lleno"'))
        contract = root / "visual.json"
        def design(mode, refs):
            contract.write_text(json.dumps(dict(mode=mode, references=refs)))
            return self.run_cli("check-visual", "example", "--stage", "design")
        for mode in ("wireframe", "visual"):
            self.assertEqual(design(mode, [])["design"]["mode"], mode)
        self.assertIn("mode", design("unknown", [])["problems"][0])
        self.assertIn("Missing project", design("project", [])["problems"][0])
        ref = dict(source="Pañal", criteria="Selector de categoría y acción principal",
                   image="../other.png", frames=["inicio/vacio", "salud/lleno"])
        self.assertIn("assets", design("project", [ref])["problems"][0])
        ref["image"] = "assets/diaper.png"
        self.assertIn("Missing", design("project", [ref])["problems"][0])
        image = root / ref["image"]
        image.parent.mkdir()
        image.write_bytes(b"\x89PNG\r\n\x1a\nA")
        self.assertIn("Duplicate", design("project", [ref, ref])["problems"][0])
        self.assertEqual(design("project", [ref])["problems"], [])
        revision = self.run_cli("revision", "example")["revision"]
        self.run_cli("revision", "example", "--confirm", revision)
        self.assertTrue(self.run_cli("revision", "example")["confirmed"])
        shots = self.folder / "screenshots"
        shots.mkdir()
        for key in ref["frames"]:
            screen, state = key.split("/")
            for size in ("default", "stress"):
                name = shots / f"{screen}-{size}"
                ids = ["inicio.titulo"] + (["inicio.lista"] if screen == "salud" else [])
                dump = dict(screen=screen, state=state, size=size, viewport=dict(width=390, height=844),
                            elements=[dict(id=k, frame=[16, 60 + i * 60, 358, 48]) for i,k in enumerate(ids)])
                name.with_suffix(".json").write_text(json.dumps(dump))
                name.with_suffix(".png").write_bytes(image.read_bytes())
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "visual")["passed"])
        samples = [dict(id=key, evidence="Mismo selector que Pañal y acción visible") for key in ref["frames"]]
        self.assertIn("two distinct", str(self.submit("visual", "accept", dict(samples=samples[:1]))["problems"]))
        self.assertIn("consistency", str(self.submit("visual", "accept", dict(samples=samples))["problems"]))
        self.assertIn("consistency", str(self.run_cli("check-evidence", "example")["problems"]))
        accepted = dict(samples=samples, consistency="Ambas altas mantienen el selector y el foco en el primer error")
        self.assertEqual(self.submit("visual", "accept", accepted)["problems"], [])
        self.assertNotIn("consistency", str(self.run_cli("check-evidence", "example")["problems"]))
        self.assertIn("salud/lleno", (self.folder / "visual-review.md").read_text())
        image.write_bytes(image.read_bytes() + b"B")
        self.assertFalse(self.run_cli("revision", "example")["confirmed"])

    def test_bebuna_reminder_fidelity(self):
        # Synthetic observations from the two surfaces in the Bebuna incident.
        kinds = "feeding sleep diaper activity medication custom extraction".split()
        rows = {"saved": [("active.one", "accent:feeding group:joined"),
                          ("active.two", "accent:sleep group:joined"),
                          ("review", "accent:warning"), ("create", "width:full icon:plus")],
                "selector": [(kind, f"accent:{kind} align:start") for kind in kinds]}
        self.prototype()
        page = self.folder / "prototype/prototype.html"
        page.write_text("".join(
            f'<section data-screen="lista" data-state="{state}">' +
            "".join(f'<button data-id="{key}" data-fidelity="{traits}"></button>' for key, traits in items)
            + '</section>' for state, items in rows.items()), encoding="utf-8")
        design = self.run_cli("check-visual", "example", "--stage", "design")
        self.assertEqual(design["problems"], [])
        self.assertEqual(design["inventory"]["lista/saved"][-1]["fidelity"], {"width": "full", "icon": "plus"})
        shots = self.folder / "screenshots"
        shots.mkdir()
        for size, width, height in [("default", 390, 48), ("stress", 320, 96), ("night", 390, 48)]:
            # Text enlargement changes heights. Night colors resolve to the same semantic roles.
            for state in rows:
                observations = ({"active.one": {"accent": "feeding", "group": "joined"},
                                 "active.two": {"accent": "sleep", "group": "joined"},
                                 "review": {"accent": "warning"}, "create": {"width": "full", "icon": "plus"}}
                                if state == "saved" else {kind: {"accent": kind, "align": "start"} for kind in kinds})
                dump = dict(screen="lista", state=state, size=size, viewport=dict(width=width, height=844),
                            elements=[dict(id=key, frame=[16, i * height, width - 32, height], fidelity=traits)
                                      for i, (key, traits) in enumerate(observations.items())])
                (shots / f"{state}-{size}.json").write_text(json.dumps(dump), encoding="utf-8")
                (shots / f"{state}-{size}.png").write_bytes(b"png")

        def check(stage):
            return self.run_cli("check-visual", "example", "--stage", stage)

        self.assertFalse(check("implementation")["findings"])
        self.assertTrue(check("precheck")["fingerprint"])
        for state, trait, changes in [
                ("selector", "accent", ["none"] * 7),
                ("selector", "accent", ["sleep", "feeding"]),
                ("saved", "group", ["card", "card"]),
                ("saved", "width", [None, None, None, "content"]),
                ("saved", "icon", [None, None, None, "missing"]),
                ("saved", "accent", [None, None, "ordinary"]),
                ("selector", "align", ["center"])]:
            with self.subTest(state=state, trait=trait, changes=changes):
                path = shots / f"{state}-default.json"
                original = path.read_bytes()
                dump = json.loads(original)
                expected = []
                for item, value in zip(dump["elements"], changes):
                    if value:
                        old = item["fidelity"][trait]
                        item["fidelity"][trait] = value
                        expected.append(f"{path.name}: {item['id']} {trait} expected {old}, observed {value}")
                path.write_text(json.dumps(dump), encoding="utf-8")
                result = check("precheck")
                self.assertIsNone(result["fingerprint"])
                self.assertEqual(result["findings"], expected)
                self.assertEqual(check("implementation")["findings"], expected)
                path.write_bytes(original)

        path = shots / "saved-night.json"
        dump = json.loads(path.read_bytes())
        del dump["elements"][0]["fidelity"]
        path.write_text(json.dumps(dump), encoding="utf-8")
        self.assertIn("observed unmeasured", check("implementation")["findings"][0])
        page.write_text(page.read_text().replace("accent:feeding", "accent:feeding accent:sleep"))
        self.assertIn("duplicate data-fidelity", check("design")["problems"][0])

    def test_board_prototype_available_in_every_stage(self):
        manifest = json.loads((CLI.parent.parent / "assets/workflow.json").read_text(encoding="utf-8"))
        prototype = next(item for item in manifest["artifacts"] if item["id"] == "prototype")
        stages = {stage for node in manifest["nodes"] for stage in node.get("stages", [])}
        self.assertIn("new", prototype["stages"])
        self.assertEqual(set(prototype["stages"]), stages)

    def test_board_close_declares_exactly_the_discarded_review_folders(self):
        import runpy
        manifest = json.loads((CLI.parent.parent / "assets/workflow.json").read_text(encoding="utf-8"))
        folders = manifest["close"]["review_only"]
        self.assertCountEqual(folders, ["screenshots", "prototype"])
        self.assertEqual(set(folders), runpy.run_path(str(CLI))["REVIEW_ONLY"])

    def test_contract_10_visual_read_permissions(self):
        manifest = json.loads((CLI.parent.parent / "assets/workflow.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["contract"], 10)
        roles = manifest["roles"]
        for role in ("implementer", "visual"):
            self.assertEqual(roles[role]["deny_read"], ["*/feature_list.json"])
            self.assertEqual(roles[role]["max_read_lines"], 250)
        self.assertIn("*.png", roles["validator"]["deny_read"])

    def test_board_read_guard_with_visual_roles(self):
        import runpy
        board = CLI.parents[6] / "workflow-board/plugins/feature-board/skills/feature-board/scripts/read_guard.py"
        if not board.is_file():
            self.skipTest("Optional sibling Workflow Board checkout")
        guard = runpy.run_path(str(board))["Guard"]
        manifest = json.loads((CLI.parent.parent / "assets/workflow.json").read_text(encoding="utf-8"))
        self.prototype()
        capture = self.folder / "screenshots/list.png"
        capture.parent.mkdir()
        capture.write_bytes(b"png")
        for role in ("implementer", "visual", "prototyper", "validator"):
            reader = guard(manifest, "sample", self.root, role)
            self.assertIsNotNone(reader.decide("read", {"path": str(self.folder.parent / "feature_list.json")}))
            blocked = reader.decide("view_image", {"path": str(capture)})
            self.assertEqual(bool(blocked), role == "validator")
            if role != "validator":
                self.assertIsNone(reader.decide("read", {"path": str(self.folder / "prototype/prototype.html")}))

    def test_fidelity_upgrade_keeps_legacy_visual_projects(self):
        self.prototype()
        (self.root / ".project-workflow.json").write_text('{"version":"1.1.0"}', encoding="utf-8")
        self.commit("Existing visual project")
        result = self.run_cli("migrate", "--apply")
        self.assertEqual(result["pending"], ["1.1.1", "1.1.2", "1.1.3", "1.2.0", "1.3.0"])
        self.assertEqual(result["applied"], [])
        self.assertNotIn("archive", result)
        self.run_cli("migrate", "--record")
        self.assertEqual(self.run_cli("migrate")["pending"], [])
        self.assertEqual(subprocess.check_output(["git", "diff", "--name-only"], cwd=self.root).splitlines(),
                         [b".project-workflow.json"])

    def test_context_maps_the_code_the_feature_changed_and_outlines_the_prototype(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

        (self.root / "src").mkdir()
        (self.root / "src/shop.py").write_text(
            "class Cart:\n    def add(self, item):\n        return item\n\n    def total(self):\n        return 0\n\n\n"
            "def checkout(cart):\n    return cart\n", encoding="utf-8")
        (self.root / "src/other.py").write_text("def untouched():\n    return 1\n", encoding="utf-8")
        git("add", "."), git("commit", "-qm", "Shop")
        git("branch", "-f", "principal"), git("checkout", "-qb", "feature/example")
        (self.root / "src/shop.py").write_text((self.root / "src/shop.py").read_text(encoding="utf-8"), encoding="utf-8")
        (self.root / "src/other.py").write_text("def untouched():\n    return 2\n", encoding="utf-8")
        self.plan()
        (self.folder / "plan.md").write_text(
            "# Plan\n\n## Implementation Phases\n\n### Phase 1 — Cart\n\n- [ ] `shop.py` along `Cart.add`; `other.py`\n\n"
            "### Phase 2 — Receipts\n\n- [ ] `src/receipt.ts` (new) — `Receipt`\n", encoding="utf-8")
        (self.root / "src/receipt.ts").write_text(
            "export class Receipt {\n  print(): string {\n    return ''\n  }\n}\n", encoding="utf-8")
        self.prototype()
        env = {**os.environ, "PROJECT_WORKFLOW_BASE": "principal"}

        def context(role, *extra):
            return subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "context", "example", "--role",
                                   role, *extra], capture_output=True, encoding="utf-8", check=True, env=env).stdout

        implementer = context("implementer", "--phase", "1")
        code_map = implementer[implementer.index('<file path="code map">'):]
        self.assertIn("- `src/shop.py` (unchanged, anchored in this phase, 10 lines)", code_map)
        self.assertIn("  - 1-6 `class Cart`\n    - 2-3 `def add`\n    - 5-6 `def total`\n  - 9-10 `def checkout`",
                      code_map)
        self.assertIn("- `src/receipt.ts` (new, 5 lines)\n  - 1-5 `class Receipt`\n", code_map)
        self.assertNotIn("print", code_map)
        self.assertIn("- `src/other.py` (changed, anchored in this phase, 2 lines)\n  - 1-2 `def untouched`", code_map)
        self.assertNotIn("docs/features", code_map)
        base = subprocess.run(["git", "rev-parse", "principal"], cwd=self.root, capture_output=True,
                              encoding="utf-8").stdout[:12]
        self.assertIn(f"since commit `{base}`", code_map)
        # The prototype comes as its outline: frames, data-ids and copy, without the page around them.
        self.assertIn("### inicio/vacio\n- `inicio.titulo` «Hola»", implementer)
        self.assertIn("### inicio/lleno\n- `inicio.titulo` «Hola»\n- `inicio.lista` «Uno»", implementer)
        self.assertNotIn("Inicio", implementer)
        self.assertIn("do not read feature.md, plan.md, progress.md, prototype.html or feature_list.json", implementer)
        self.assertIn("1-6 `class Cart`", implementer)
        # A validator gets the map of what changed, members included; the visual validator gets only the outline.
        validator = context("validator")
        self.assertIn("    - 2-4 `print`", validator)
        self.assertNotIn("inicio.titulo", validator)
        visual = context("visual")
        self.assertIn("inicio.lista", visual)
        self.assertNotIn("code map", visual)

    def test_status_records_what_a_role_declares_and_notes_an_unusual_one(self):
        error = self.run_cli("status", "example", "specified", "--role", "planner", fails=True)
        self.assertIn("Delta", error)
        self.plan()
        result = self.run_cli("status", "example", "specified", "--role", "planner")
        self.assertEqual(result, {"id": "example", "from": "draft", "status": "specified", "areas": ["example"]})
        entry = self.index()[0]
        self.assertEqual((entry["status"], entry["areas"], entry["note"]), ("specified", ["example"], "kept"))
        unusual = self.run_cli("status", "example", "implemented", "--role", "planner")
        self.assertEqual(unusual["status"], "implemented")
        self.assertIn("usually declares specified", unusual["warnings"][0])
        self.run_cli("status", "example", "in_progress", "--role", "implementer")
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        # A replan that changes the agreed behavior sends the implementation back to be redone.
        self.assertEqual(self.run_cli("status", "example", "specified", "--role", "planner")["from"], "implemented")

    def test_select_flow_reports_what_the_feature_has_and_leaves_the_next_role_to_the_orchestrator(self):
        def state():
            return self.run_cli("select", "flow", "example")["state"]

        self.assertEqual({key: state()[key] for key in ("delta", "prototype", "plan", "approved")},
                         {"delta": False, "prototype": False, "plan": False, "approved": False})
        (self.folder / "feature.md").write_text(DELTA, encoding="utf-8")
        self.prototype()
        self.plan()
        self.run_cli("status", "example", "specified", "--role", "planner")
        self.assertEqual({key: state()[key] for key in ("status", "delta", "prototype", "plan")},
                         {"status": "specified", "delta": True, "prototype": True, "plan": True})
        revision = self.run_cli("revision", "example")["revision"]
        self.run_cli("revision", "example", "--confirm", revision)
        self.assertTrue(state()["approved"])
        self.assertNotIn("next", self.run_cli("select", "flow"))
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        (self.folder / "validation.md").write_text("# V\n\n- Verdict: accept\n", encoding="utf-8")
        (self.folder / "visual-review.md").write_text("- Verdict: polish\n", encoding="utf-8")
        self.assertEqual(state()["verdicts"], {"validation": "accept", "visual": "polish"})
        self.assertEqual((state()["last_handoff"], state()["repair_counts"], state()["open_findings"]), (None, {}, []))

    def test_check_role_reports_what_a_role_left_undone(self):
        self.plan()
        error = self.problems("check-role", "example", "--role", "planner")
        self.assertIn("status is draft", error)
        self.assertIn("areas are []", error)
        self.run_cli("status", "example", "specified", "--role", "planner")
        self.assertEqual(self.run_cli("check-role", "example", "--role", "planner")["status"], "specified")
        self.assertIn("prototype", self.problems("check-role", "example", "--role", "prototyper"))
        (self.folder / "prototype").mkdir()
        (self.folder / "prototype/prototype.html").write_text("<p>Hi</p>", encoding="utf-8")
        self.assertIn("no frames", self.problems("check-role", "example", "--role", "prototyper"))
        (self.folder / "prototype/prototype.html").write_text('<section data-screen="inicio">Hi</section>',
                                                             encoding="utf-8")
        self.assertIn("explicit data-screen and data-state", self.problems("check-role", "example", "--role", "prototyper"))
        (self.folder / "prototype/prototype.html").unlink()
        self.prototype()
        result = self.run_cli("check-role", "example", "--role", "prototyper")
        self.assertIn("visual.json", str(result["problems"]))
        self.assertEqual((result["frames"], result["ids"]), (["inicio/vacio", "inicio/lleno"], 2))
        self.assertNotIn("warnings", self.run_cli("check-visual", "example", "--stage", "design"))
        # Rendered images, too many screens, a heavy page and inlined data all make the prototype costly to read.
        (self.folder / "prototype/assets").mkdir()
        (self.folder / "prototype/assets/portada.png").write_bytes(b"png")
        self.assertNotIn("warnings", self.run_cli("check-visual", "example", "--stage", "design"))
        (self.folder / "prototype/01-inicio-movil.png").write_bytes(b"png")
        screens = "".join(f'<section data-screen="s{number}" data-state="main" data-id="s{number}.titulo"></section>' for number in range(7))
        (self.folder / "prototype/prototype.html").write_text(
            PROTOTYPE + screens + '<img src="data:image/png;base64,AAAA">' + " " * 60_000, encoding="utf-8")
        warnings = " ".join(self.run_cli("check-visual", "example", "--stage", "design")["warnings"])
        for text in ("delete the rendered images", "8 screens", "KB", "data: URIs"):
            self.assertIn(text, warnings)
        (self.folder / "prototype/01-inicio-movil.png").unlink()
        (self.folder / "prototype/prototype.html").write_text(PROTOTYPE, encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "Plan"], cwd=self.root, check=True)
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        self.assertIn("no new entry", self.problems("check-role", "example", "--role", "implementer"))
        self.run_cli("log", "example", "--title", "Built it", stdin="- Done: EX-001\n")
        self.assertTrue(self.run_cli("check-role", "example", "--role", "implementer")["ok"])
        # An interim phase hands off without a verification: it ran the focal tests of what it touched.
        self.run_cli("status", "example", "in_progress", "--role", "implementer")
        revision = self.run_cli("revision", "example")["revision"]
        self.run_cli("revision", "example", "--confirm", revision)
        self.assertTrue(self.run_cli("check-role", "example", "--role", "implementer", "--outcome", "phase")["ok"])
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        (self.root / "docs/specs/example.md").write_text("# Early\n", encoding="utf-8")
        self.assertIn("outside the close", self.problems("check-role", "example", "--role", "implementer"))
        (self.root / "docs/specs/example.md").unlink()
        self.assertIn("Verdict: accept", self.problems("check-role", "example", "--role", "validator"))
        (self.folder / "validation.md").write_text("- Verdict: accept\n", encoding="utf-8")
        self.run_cli("check-role", "example", "--role", "validator")
        (self.folder / "screenshots").mkdir()
        (self.folder / "visual-review.md").write_text("- Verdict: accept\n", encoding="utf-8")
        self.assertIn("no default dump", self.problems("check-role", "example", "--role", "visual"))

        def dump(name, state, elements, size="default"):
            (self.folder / f"screenshots/{name}.json").write_text(json.dumps(
                {"screen": "inicio", "state": state, "size": size, "viewport": {"width": 390, "height": 844},
                 "elements": [dict(zip(("id", "frame"), item)) for item in elements]}), encoding="utf-8")

        title, items = ("inicio.titulo", [16, 60, 358, 40]), ("inicio.lista", [16, 120, 358, 300])
        dump("01-inicio-vacio", "vacio", [title])
        (self.folder / "screenshots/01-inicio-vacio.png").write_bytes(b"png")
        (self.folder / "visual-review.md").write_text("- Verdict: polish\n", encoding="utf-8")
        result = self.run_cli("check-role", "example", "--role", "visual")
        self.assertEqual((result["verdict"], result["dumps"], result.get("warnings")),
                         ("polish", ["01-inicio-vacio.json"], None))
        # A polish verdict can carry findings, including each omitted size.
        self.assertEqual(result["findings"], ["inicio/vacio: no stress dump", "inicio/lleno: no default dump", "inicio/lleno: no stress dump"])
        dump("02-inicio-lleno", "lleno", [items, title])
        dump("03-inicio-lleno-stress", "lleno", [("inicio.titulo", [16, 60, 358, 90]), ("inicio.lista", [16, 120, 420, 300]),
                                                  ("inicio.icono", [20, 380, 24, 24])], size="stress")
        (self.folder / "screenshots/04-roto.json").write_text("{}", encoding="utf-8")
        findings = self.run_cli("check-visual", "example", "--stage", "implementation")["findings"]
        self.assertEqual(findings[0], "04-roto.json: not a screen dump ('screen'); see visual-review.md")
        self.assertIn("02-inicio-lleno.json: order inicio.lista, inicio.titulo differs from the prototype's", findings)
        self.assertIn("03-inicio-lleno-stress.json: inicio.lista leaves the screen (x 16, width 420 of 390)", findings)
        self.assertIn("03-inicio-lleno-stress.json: inicio.titulo overlaps inicio.lista", findings)
        self.assertFalse([item for item in findings if "inicio.icono overlaps" in item or "overlaps inicio.icono" in item])
        dump("02-inicio-lleno", "lleno", [items])
        self.assertIn("02-inicio-lleno.json: missing inicio.titulo",
                      self.run_cli("check-visual", "example", "--stage", "implementation")["findings"])
        # Copy the prototype fixes word for word with data-copy is compared with the dump's label, per state.
        (self.folder / "prototype/prototype.html").write_text(PROTOTYPE.replace(
            '<h1 data-id="inicio.titulo">Hola</h1></section>',
            '<h1 data-copy data-id="inicio.titulo">Hola  &amp; bienvenida</h1></section>', 1), encoding="utf-8")
        (self.folder / "screenshots/01-inicio-vacio.json").write_text(json.dumps(
            {"screen": "inicio", "state": "vacio", "size": "default", "viewport": {"width": 390, "height": 844},
             "elements": [{"id": "inicio.titulo", "label": "Adiós", "frame": [16, 60, 358, 40]}]}), encoding="utf-8")
        findings = self.run_cli("check-visual", "example", "--stage", "implementation")["findings"]
        self.assertIn("01-inicio-vacio.json: copy of inicio.titulo is «Adiós», the prototype fixes «Hola & bienvenida»",
                      findings)
        self.assertFalse([item for item in findings if "02-inicio-lleno.json: copy" in item])
        (self.folder / "screenshots/01-inicio-vacio.json").write_text(json.dumps(
            {"screen": "inicio", "state": "vacio", "size": "default", "viewport": {"width": 390, "height": 844},
             "elements": [{"id": "inicio.titulo", "label": "Hola & bienvenida", "frame": [16, 60, 358, 40]}]}),
            encoding="utf-8")
        self.assertFalse([item for item in self.run_cli("check-visual", "example", "--stage", "implementation")["findings"]
                          if "copy of" in item])
        (self.folder / "prototype/prototype.html").write_text(PROTOTYPE, encoding="utf-8")
        for number in range(2, 10):
            (self.folder / f"screenshots/{number:02d}-inicio-vacio.png").write_bytes(b"png")
        self.assertIn("9 captures", self.run_cli("check-visual", "example", "--stage", "implementation")["warnings"][0])
        # A record from before the scores were dropped still checks.
        (self.folder / "visual-review.md").write_text("- Score: 9/10\n- Verdict: accept\n", encoding="utf-8")
        self.assertEqual(self.run_cli("check-visual", "example", "--stage", "implementation")["verdict"], "accept")

    def test_harness_routes_ui_work_to_existing_inventory(self):
        design = self.root / "DESIGN.md"
        agents = self.root / "AGENTS.md"
        design.write_text("# UI\n\nSee Storybook.\n", encoding="utf-8")
        args = ("scaffold", "harness", "--summary", "Demo", "--pre-bootstrap")
        self.run_cli(*args, "--language", "es")
        instructions = agents.read_text(encoding="utf-8")
        self.assertIn("`DESIGN.md` — Reutiliza el inventario visual", instructions)
        self.run_cli(*args)
        self.assertEqual(agents.read_text(encoding="utf-8"), instructions)
        self.assertEqual(design.read_text(encoding="utf-8"), "# UI\n\nSee Storybook.\n")

    def test_harness_without_ui_needs_no_inventory(self):
        self.run_cli("scaffold", "harness", "--summary", "CLI", "--pre-bootstrap")
        self.assertNotIn("DESIGN.md", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertFalse((self.root / "DESIGN.md").exists())

    def test_scaffold_writes_the_agreed_scope(self):
        data = {"title": "Pagos", "summary": "Pagar con tarjeta.", "motivation": "MVP.", "impact": "New area.",
                "scope": "- Puedes pagar con tarjeta.\n- Fuera: pagos a plazos."}
        (self.root / "input.json").write_text(json.dumps({k: v for k, v in data.items() if k != "scope"}), encoding="utf-8")
        self.assertIn("scope", self.run_cli("scaffold", "feature", "pagos", "--input", str(self.root / "input.json"), fails=True))
        (self.root / "input.json").write_text(json.dumps({**data, "headings": {"scope": "Alcance acordado"}}), encoding="utf-8")
        self.run_cli("scaffold", "feature", "pagos", "--input", str(self.root / "input.json"))
        text = (self.root / "docs/features/pagos/feature.md").read_text(encoding="utf-8")
        self.assertIn("## Motivation\n\nMVP.\n\n## Alcance acordado\n\n- Puedes pagar con tarjeta.\n- Fuera: pagos a plazos.\n\n"
                      "## Impact On Specs", text)

    def test_context_gives_the_phases_to_the_implementer_only(self):
        self.plan()
        (self.folder / "plan.md").write_text(
            "# Plan\n\n## Technical Approach\n\n- Reuse the exporter\n\n## Implementation Phases\n\n"
            "### Phase 1 — Backend\n\n- [ ] Add the field\n- Done when: the API test passes\n\n"
            "## Verification Plan\n\n- `./init.sh`\n", encoding="utf-8")

        def context(role):
            result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "context", "example",
                                     "--role", role], capture_output=True, encoding="utf-8", check=True)
            return result.stdout

        self.assertIn("### Phase 1 — Backend", context("implementer"))
        validator = context("validator")
        self.assertNotIn("Phase 1", validator)
        self.assertIn("omitted Technical Approach, Implementation Phases", validator)
        self.assertIn("## Verification Plan", validator)

    def test_role_context_keeps_limits_and_filters_only_known_operational_fields(self):
        self.plan()
        (self.folder / "feature.md").write_text(DELTA.replace(
            "## Delta", "## Agreed Scope\n\nOnly own orders.\n\n## Delta"), encoding="utf-8")
        env = self.root / "ENVIRONMENT.md"
        source = ("# Environment\n\n## Setup\n\n- Browser — `install-browser`\n- Never use `production`.\n\n"
                  "## Optional\n\n- `runner-needed`\n- `runner-other`\n- `legacy` — only on isolated accounts\n\n"
                  "## Services\n\n- `api` — check: `false` — start: `boot-api` — stop: `stop-api`\n\n"
                  "## Security\n\nNo external writes.\n\n## Known Issues\n\nCheck the tenant.\n")
        env.write_text(source, encoding="utf-8")
        self.write_scenarios({"requires": {"tools": ["runner-needed"]}})

        def context(role):
            return subprocess.check_output([sys.executable, CLI, "context", "example", "--role", role],
                                           cwd=self.root, encoding="utf-8")

        for role in ("implementer", "validator", "visual", "prototyper"):
            output = context(role)
            for marker in ("Only own orders.", "Never use `production`.", "only on isolated accounts",
                           "No external writes.", "Check the tenant.", "ENVIRONMENT.md"):
                self.assertIn(marker, output)
            for command in ("install-browser", "boot-api", "stop-api"):
                self.assertNotIn(command, output)
            if role in ("implementer", "validator"):
                self.assertIn("Optional missing: runner-needed", output)
                self.assertIn("Services down: api", output)
                self.assertNotIn("runner-other", output)
            elif role == "prototyper":
                self.assertNotIn("## This host", output)
            else:
                self.assertIn("runner-other", output)
        self.write_scenarios({"requires": {}}, {})
        self.assertIn("runner-other", context("validator"))
        self.assertEqual(env.read_text(encoding="utf-8"), source)

    def test_context_gives_each_role_only_its_part(self):
        self.plan()
        (self.folder / "feature.md").write_text(
            DELTA.replace("## Client Summary", "## Motivation\n\nWhy.\n\n## Acceptance Criteria\n\n- Works.\n\n"
                          "## Client Summary"), encoding="utf-8")
        (self.folder / "plan.md").write_text(
            "# Plan\n\n## Technical Approach\n\n- Reuse the exporter\n\n## Visual Design Impact\n\n- Screens: inicio\n"
            "- Inventory: reuse ui/Button danger variant\n\n"
            "## Implementation Phases\n\n- Order: backend first\n\n### Phase 1 — Backend\n\n- [ ] Add the field\n\n"
            "### Phase 2 — Screen\n\n- [ ] Draw the list\n\n## Verification Plan\n\n- `./init.sh`\n", encoding="utf-8")

        def context(*args):
            return subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "context", "example", *args],
                                  capture_output=True, encoding="utf-8", check=True).stdout

        phase = context("--role", "implementer", "--phase", "2")
        self.assertIn("- [ ] Draw the list", phase)
        self.assertIn("### Phase 1 — Backend (see plan.md)", phase)
        self.assertNotIn("Add the field", phase)
        self.assertIn("Order: backend first", phase)
        self.assertIn("only phase 2 in full", phase)
        self.assertIn("do not read feature.md, plan.md", phase)
        self.assertIn("not phase 3", self.run_cli("context", "example", "--role", "implementer", "--phase", "3",
                                                  fails=True))
        self.assertIn("only for the implementer", self.run_cli("context", "example", "--role", "visual", "--phase", "1",
                                                               fails=True))
        visual = context("--role", "visual")
        for delivery in (phase, context("--role", "validator"), visual):
            self.assertIn("Inventory: reuse ui/Button danger variant", delivery)
        self.assertIn("Screens: inicio", visual)
        self.assertIn("- Works.", visual)
        for text in ("Reuse the exporter", "Phase 1", "EX-001", "Why."):
            self.assertNotIn(text, visual)
        prototyper = context("--role", "prototyper")
        self.assertIn("EX-001 — Example behavior", prototyper)
        self.assertNotIn("- Works.", prototyper)

    def test_check_delta_warns_about_oversized_phases(self):
        self.plan()
        self.assertNotIn("warnings", self.run_cli("check-delta", "example"))
        tasks = "".join(f"- [ ] Task {n}\n" for n in range(7))
        phases = "".join(f"### Phase {n} — Part\n\n- [ ] Task\n\n" for n in range(2, 6))
        (self.folder / "plan.md").write_text(
            f"# Plan\n\nScreen dump: `scripts/dump.sh`.\n\n## Implementation Phases\n\n### Phase 1 — Backend and web\n\n{tasks}\n{phases}"
            "## Verification Plan\n\n- `./init.sh`\n", encoding="utf-8")
        warnings = self.run_cli("check-delta", "example")["warnings"]
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn("Phase 1 — Backend and web has 7 tasks", warnings[0])
        self.assertIn("5 phases", warnings[1])

    def test_captures_builds_one_page_of_the_final_captures_in_the_prototype_order(self):
        self.prototype()
        shots = self.folder / "screenshots"
        shots.mkdir()
        for name, state, size in (("01-inicio-lleno", "lleno", "default"), ("02-inicio-lleno-stress", "lleno", "stress"),
                                  ("03-inicio-vacio", "vacio", "default")):
            (shots / f"{name}.json").write_text(json.dumps({"screen": "inicio", "state": state, "size": size}),
                                                encoding="utf-8")
            (shots / f"{name}.png").write_bytes(b"png")
        (shots / "04-suelta.png").write_bytes(b"png")
        result = self.run_cli("captures", "example")
        self.assertEqual(result["captures"], 4)
        self.assertEqual(result["frames"], ["inicio/vacio", "inicio/lleno", "04-suelta"])
        page = (shots / "captures.html").read_text(encoding="utf-8")
        self.assertLess(page.index('src="03-inicio-vacio.png"'), page.index('src="01-inicio-lleno.png"'))
        self.assertLess(page.index('src="01-inicio-lleno.png"'), page.index('src="02-inicio-lleno-stress.png"'))
        self.assertIn('data-go="inicio/lleno"', page)
        for path in shots.glob("*.png"):
            path.unlink()
        self.assertEqual(self.run_cli("captures", "example")["captures"], 0)
        self.assertFalse((shots / "captures.html").exists())
        items = self.index()
        items[0]["visual"] = False
        self.index(items)
        self.assertEqual(self.run_cli("captures", "example"), {"visual": False})

    def archived_example(self):
        folder = self.folder.parent / "archive/example"
        folder.parent.mkdir()
        self.folder.rename(folder)
        entry = self.index()[0]
        entry.update(status="done", closed="2026-03-01", path="docs/features/archive/example")
        self.index([entry])
        (folder / "prototype").mkdir()
        (folder / "prototype/page.html").write_bytes(b"old")
        (folder / "screenshots").mkdir()
        (folder / "screenshots/test.png").write_bytes(b"image")
        (folder / "plan.md").write_bytes(b"[Original](prototype/page.html)\r\n![UI](./screenshots/test.png)\r\n")
        (folder / "feature.md").write_bytes(b"# Original\n\n## Agreed Scope\n\nKeep this.\n")
        (folder / "decisions.jsonl").write_bytes(b'{"seal":"original"}\r\n')
        self.commit("Old archive")
        return folder

    def test_archive_preview_cleanup_and_idempotence(self):
        folder = self.archived_example()
        def snapshot():
            return {p.name: p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        before = snapshot()
        command = ("migrate", "--archive")
        preview = self.run_cli(*command)
        self.assertEqual(preview["removed_bytes"], 8)
        self.assertEqual(snapshot(), before)
        self.assertEqual(self.run_cli(*command, "--apply"), dict(preview, applied=True))
        after = snapshot()
        self.assertEqual(preview["saved_bytes"], sum(map(len, before.values())) - sum(map(len, after.values())))
        self.assertEqual(set(before) - set(after), {"page.html", "test.png"})
        for name in ("decisions.jsonl", "progress.md"):
            self.assertEqual(after[name], before[name])
        self.assertNotIn(b"](", after["plan.md"])
        self.assertIn(b"Original", after["plan.md"])
        feature = after["feature.md"].decode()
        self.assertIn("Sin información registrada", feature)
        self.assertIn("2026-03-01", feature)
        self.assertIn("](#agreed-scope)", feature)
        self.assertIn("](decisions.jsonl)", feature)
        self.assertNotIn("](validation.md)", feature)
        self.assertIn("Keep this.", feature)
        historical = self.run_cli("metrics", "example")
        self.assertEqual(historical["status"], "done")
        self.assertIsNone(historical["coverage"]["suites"])
        self.assertEqual(self.run_cli(*command, "--apply")["changed"], 0)
        self.assertEqual(snapshot(), after)

    def test_existing_archive_header_gets_metrics_once_and_retains_historical_notes(self):
        folder = self.archived_example()
        old = "# Old\n\n<!-- project-workflow:archive-v1 -->\n## Resumen del cierre\n\n### Limitaciones\n\nCustom note\n"
        (folder / "feature.md").write_text(old, encoding="utf-8")
        (folder / "validation.md").write_text("## Notes\n456/458, external delivery untested.\n", encoding="utf-8")
        self.commit("First archive format")
        self.run_cli("migrate", "--archive", "--apply")
        self.assertEqual(self.run_cli("migrate", "--archive")["changed"], 0)
        text = (folder / "feature.md").read_text(encoding="utf-8")
        self.assertEqual(text.count("### Métricas"), 1)
        self.assertTrue(text.endswith("Custom note\n"))
        coverage = self.run_cli("metrics", "example")["coverage"]
        self.assertIn("456/458", coverage["reported_notes"]["Notes"])
        self.assertIsNone(coverage["suites"])
        self.assertIsNone(coverage["limited"])

    def test_archive_cleanup_rejects_untracked_review_files_and_links(self):
        folder = self.archived_example()
        extra = folder / "prototype/local"
        extra.write_bytes(b"local")
        command = ("migrate", "--archive", "--apply")
        self.assertIn("untracked", self.run_cli(*command, fails=True))
        self.assertEqual(extra.read_bytes(), b"local")
        if os.name != "nt":
            extra.unlink()
            extra.symlink_to(self.root / "docs/specs")
            self.assertIn("Symlink", self.run_cli(*command, fails=True))
        self.assertTrue((folder / "screenshots/test.png").exists())

    def test_version_upgrade_confirms_exact_cleanup_once_before_recording(self):
        folder = self.archived_example()
        version = self.root / ".project-workflow.json"
        version.write_text('{"version":"1.0.0"}', encoding="utf-8")
        original = (folder / "feature.md").read_bytes()
        preview = self.run_cli("migrate")["archive"]
        self.assertEqual(preview["removed_files"], 2)
        token = preview["confirmation"]
        self.assertTrue(token)
        self.assertIn("confirmation", self.problems("migrate", "--apply"))
        self.assertIn("incomplete", self.problems("migrate", "--record"))
        self.assertIn("incomplete", self.problems("migrate", "--record", "--from", "1.1.0"))
        self.assertEqual(json.loads(version.read_bytes())["version"], "1.0.0")
        self.assertEqual((folder / "feature.md").read_bytes(), original)
        self.assertTrue((folder / "screenshots/test.png").exists())
        (folder / "prototype/page.html").write_bytes(b"new")
        self.commit("Replace preview artifact with another of the same size")
        self.assertIn("changed", self.problems("migrate", "--apply", "--confirm-archive", token))
        self.assertEqual((folder / "prototype/page.html").read_bytes(), b"new")
        fresh = self.run_cli("migrate")["archive"]["confirmation"]
        applied = self.run_cli("migrate", "--apply", "--confirm-archive", fresh)
        self.assertEqual(applied["applied"], ["archive"])
        self.assertFalse((folder / "prototype").exists())
        self.assertFalse((folder / "screenshots").exists())
        self.assertIn("### Métricas", (folder / "feature.md").read_text(encoding="utf-8"))
        self.assertEqual((folder / "decisions.jsonl").read_bytes(), b'{"seal":"original"}\r\n')
        self.assertEqual(self.run_cli("migrate")["archive"]["changed"], 0)
        self.assertEqual(self.run_cli("migrate", "--apply")["applied"], [])
        self.assertEqual(self.run_cli("migrate", "--record")["recorded"], applied["installed"])
        self.assertEqual(self.run_cli("migrate")["pending"], [])

    def test_archive_upgrade_without_deletions_needs_no_confirmation_and_skips_linked_worktrees(self):
        folder = self.archived_example()
        for name in ("prototype", "screenshots"):
            shutil.rmtree(folder / name)
        (self.root / ".project-workflow.json").write_text('{"version":"1.0.0"}', encoding="utf-8")
        self.commit("Old archive without review files")
        board = self.root.parent / f"{self.root.name}-feature"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(board)], cwd=self.root, check=True)
        self.addCleanup(shutil.rmtree, board, True)
        main = self.root
        try:
            self.root = board
            self.assertNotIn("archive", self.run_cli("migrate", "--apply", "--from", "1.0.0"))
            self.assertEqual((board / folder.relative_to(main) / "feature.md").read_bytes(),
                             (folder / "feature.md").read_bytes())
        finally:
            self.root = main
        self.assertIsNone(self.run_cli("migrate")["archive"]["confirmation"])
        self.assertTrue(self.run_cli("migrate", "--apply")["archive"]["applied"])
        self.assertEqual(self.run_cli("migrate")["archive"]["changed"], 0)

    def test_migrate_lists_pending_versions_applies_and_records(self):
        self.plan()
        self.index([{**self.index()[0], "status": "specified"}])
        check = self.run_cli("migrate")
        self.assertIsNone(check["recorded"])
        self.assertEqual(check["pending"][-1], check["installed"])
        self.assertIn("0.9.5", check["pending"])
        self.assertEqual([(item["id"], item["status"], item["plan"]) for item in check["features"]],
                         [("example", "specified", True)])
        self.assertIn("migration", self.run_cli("select", "flow"))
        since = self.run_cli("migrate", "--from", "0.9.5")["pending"]
        self.assertEqual((since[0], since[-1]), ("0.10.0", check["installed"]))
        self.assertEqual(check["pending"][:2], ["0.2.2", "0.2.7"])
        self.assertIn("Invalid version", self.run_cli("migrate", "--from", "latest", fails=True))
        self.assertIn("environment-skeleton", self.run_cli("migrate", "--apply")["applied"])
        self.assertIn("## Required", (self.root / "ENVIRONMENT.md").read_text(encoding="utf-8"))
        self.run_cli("migrate", "--record")
        self.assertEqual(self.run_cli("migrate")["pending"], [])
        self.assertNotIn("migration", self.run_cli("select", "flow"))
        (self.root / ".project-workflow.json").write_text('{"version": "0.9.5"}\n', encoding="utf-8")
        self.assertNotIn("0.9.5", self.run_cli("migrate")["pending"])

    def test_migrate_applies_mechanical_steps_from_an_old_version(self):
        init = ('#!/usr/bin/env bash\nset -euo pipefail\necho "Startup command: $START_CMD"\n'
                'if [ "${RUN_START_COMMAND:-0}" = "1" ]; then\n  exec $START_CMD\nfi\n')
        (self.root / "init.sh").write_text(init, encoding="utf-8")
        (self.root / "AGENTS.md").write_text(
            "## Flujo de trabajo\n\n- Trabaja en una feature a la vez. Usa `feature-flow` para seguir.\n", encoding="utf-8")
        (self.folder / "validation.md").write_text("# Validation\n\n- **Verdict:** `accept` after the repair\n",
                                                   encoding="utf-8")
        applied = self.run_cli("migrate", "--apply", "--from", "0.2.0")["applied"]
        self.assertEqual(applied, ["init-start-command", "validation-verdict-line",
                                   "agents-one-feature-per-checkout", "environment-skeleton", "environment-tool-fields",
                                   "environment-setup-section", "spec-tests-lines"])
        environment = (self.root / "ENVIRONMENT.md").read_text(encoding="utf-8")
        self.assertEqual(environment.count("## Setup"), 1)
        self.assertLess(environment.index("## Setup"), environment.index("## Services"))
        self.assertEqual((self.root / "init.sh").read_text(encoding="utf-8"),
                         '#!/usr/bin/env bash\nset -euo pipefail\necho "Startup command: $START_CMD"\n')
        self.assertIn("a la vez en cada checkout; el tablero", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual((self.folder / "validation.md").read_text(encoding="utf-8"), "# Validation\n\n- Verdict: accept\n")
        self.run_cli("migrate", "--apply", "--from", "0.2.0")
        self.assertEqual((self.folder / "validation.md").read_text(encoding="utf-8"), "# Validation\n\n- Verdict: accept\n")

    def test_migrate_finds_board_features_in_their_worktree(self):
        board = self.root.parent / f"{self.root.name}-board"
        subprocess.run(["git", "worktree", "add", "-q", "-b", "feature/example", str(board)], cwd=self.root, check=True)
        self.addCleanup(shutil.rmtree, board, True)
        index = board / "docs/features/feature_list.json"
        index.write_text(json.dumps([{**self.index()[0], "status": "in_progress"}]), encoding="utf-8")
        features = self.run_cli("migrate")["features"]
        self.assertEqual([(item["id"], item["status"]) for item in features], [("example", "in_progress")])
        self.assertEqual(Path(features[0]["worktree"]).resolve(), board.resolve())

    def test_log_appends_a_dated_entry(self):
        entry = self.folder / "entry.md"
        entry.write_text("- Done: EX-001\n- Next step: validate\n", encoding="utf-8")
        heading = self.run_cli("log", "example", "--title", "  Built   it ", "--input", str(entry))["entry"]
        self.assertRegex(heading, r"^## \d{4}-\d{2}-\d{2} — Built it$")
        self.assertEqual((self.folder / "progress.md").read_text(encoding="utf-8"),
                         f"# Progress\n\n{heading}\n\n- Done: EX-001\n- Next step: validate\n")
        self.assertIn("### or deeper", self.run_cli("log", "example", "--title", "X", stdin="## Bad\n", fails=True))
        self.assertIn("empty", self.run_cli("log", "example", "--title", "X", stdin="  \n", fails=True))
        self.assertNotIn("warnings", self.run_cli("log", "example", "--title", "Short", stdin="- Done: a\n"))
        self.assertIn("1601 characters", self.run_cli("log", "example", "--title", "Long",
                                                      stdin="- Done: " + "a" * 1593)["warnings"][0])

    def test_a_modified_requirement_changes_only_the_scenarios_it_names(self):
        spec = ("# Example\n\n- Prefix: `EX`\n- Status: active\n\n## Requirements\n\n"
                "### EX-001 — Example behavior\n\nThe system runs.\n\n"
                "- **Scenario: Run**\n  - Given a user\n  - When they start\n  - Then the system runs\n"
                "- **Scenario: Stop**\n  - Given a run\n  - When they stop\n  - Then it stops\n"
                "- **Scenario: Pause**\n  - Given a run\n  - When they pause\n  - Then it waits\n"
                "- Tests: `RunTests`\n\n## History\n\n| Date | Source | Change |\n|---|---|---|\n")
        (self.root / "docs/specs/example.md").write_text(spec, encoding="utf-8")

        def delta(body):
            (self.folder / "feature.md").write_text(
                "# Example\n\n## Client Summary\n\n- Cambia.\n\n## Delta\n\n### `docs/specs/example.md`\n\n"
                f"#### Modified\n\n##### EX-001 — Example behavior, faster\n\n> Change: it stops at once.\n\n{body}",
                encoding="utf-8")

        delta("- **Scenario: Stop**\n  - Given a run\n  - When they stop\n  - Then it stops at once\n"
              "- **Scenario: Restart**\n  - Given a stopped run\n  - When they start\n  - Then it runs again\n"
              "- Removed scenario: Pause\n")
        self.assertIn("as changed, removed or unchanged: Run", self.run_cli("check-delta", "example", fails=True))
        delta("- **Scenario: Stop**\n  - Given a run\n  - When they stop\n  - Then it stops at once\n"
              "- **Scenario: Restart**\n  - Given a stopped run\n  - When they start\n  - Then it runs again\n"
              "- Removed scenario: Pause\n- Unchanged scenarios: Run\n")
        self.run_cli("check-delta", "example")
        import importlib.util
        loader = importlib.util.spec_from_file_location("workflow_module", CLI)
        workflow = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(workflow)
        changes = workflow.parse_delta((self.folder / "feature.md").read_text(encoding="utf-8"))["docs/specs/example.md"][2]
        merged = workflow.render_spec("docs/specs/example.md", spec, None, None, changes, "example", [], "2026-12-01")
        requirement = merged.split("## Requirements")[1].split("## History")[0].strip()
        self.assertEqual(requirement, "### EX-001 — Example behavior, faster\n\nThe system runs.\n\n"
                         "- **Scenario: Run**\n  - Given a user\n  - When they start\n  - Then the system runs\n"
                         "- **Scenario: Stop**\n  - Given a run\n  - When they stop\n  - Then it stops at once\n"
                         "- **Scenario: Restart**\n  - Given a stopped run\n  - When they start\n  - Then it runs again")
        self.assertIn("| 2026-12-01 | example | ~EX-001 |", merged)
        # A new statement replaces the old one; a removal must name a scenario the requirement has.
        delta("The system runs and reports.\n\n- Removed scenario: Jump\n- Unchanged scenarios: Run; Stop; Pause\n")
        self.assertIn("does not have: Jump", self.run_cli("check-delta", "example", fails=True))
        delta("- **Scenario: Stop**\n  - Given a run\n  - When they stop\n  - Then it stops\n- Removed scenario: Stop\n"
              "- Unchanged scenarios: Run; Pause\n")
        self.assertIn("name its scenario once", self.run_cli("check-delta", "example", fails=True))
        delta("The system runs and reports.\n\n- Unchanged scenarios: Run; Stop; Pause\n")
        self.run_cli("check-delta", "example")
        changes = workflow.parse_delta((self.folder / "feature.md").read_text(encoding="utf-8"))["docs/specs/example.md"][2]
        self.assertTrue(workflow.render_spec("docs/specs/example.md", spec, None, None, changes, "example", [],
                                             "2026-12-01").count("The system runs and reports.\n\n- **Scenario: Run**"))

    def test_check_tests_finds_tests_without_a_requirement_id_and_requirements_without_tests(self):
        (self.root / "docs/specs/example.md").write_text(
            "# Example\n\n- Prefix: `EX`\n- Status: active\n\n## Requirements\n\n### EX-001 — Run\n\nIt runs.\n\n"
            "### EX-002 — Stop\n\nIt stops.\n\n## History\n\n| Date | Source | Change |\n|---|---|---|\n",
            encoding="utf-8")
        for name, text in {
                "web/e2e/run.spec.ts": "test('EX-001 runs', async () => {})\ntest.describe('group', () => {\n"
                                       "  test.skip('loads the page', async () => {})\n})\nit(\"TECH boots\", () => {})\n",
                "backend/src/test/RunTests.kt": "class RunTests {\n    @Test\n    fun `EX-009 runs twice`() {}\n"
                                                "    @Test fun plain() {}\n    @Test\n    @DisplayName(\"EX-001 runs\")\n"
                                                "    fun runs() {}\n    fun helper() {}\n}\n",
                "App/AppTests/RunTests.swift": "@Test(\"EX-001 starts in ISO-8601\") func starts() {}\n"
                                               "final class Old: XCTestCase {\n    func testEX_001Runs() {}\n    func testTECH_Dumps() {}\n}\n",
                "tools/test_run.py": "def test_ex_002():\n    pass\n"}.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text, encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "Tests"], cwd=self.root, check=True)
        result = self.run_cli("check-tests", "--list")
        self.assertEqual((result["tests"], result["named"], result["untested"]), (10, 7, ["EX-002"]))
        self.assertEqual(result["unknown"], ["backend/src/test/RunTests.kt:2 cites EX-009"])
        self.assertEqual(result["unnamed_by_file"], {"web/e2e/run.spec.ts": 1, "backend/src/test/RunTests.kt": 1,
                                                     "tools/test_run.py": 1})
        self.assertIn({"file": "backend/src/test/RunTests.kt", "line": 5, "name": "EX-001 runs runs", "ids": ["EX-001"]},
                      result["list"])
        # A feature answers only for the tests it added and the requirements its delta adds or modifies.
        subprocess.run(["git", "checkout", "-qb", "feature"], cwd=self.root, check=True)
        (self.folder / "feature.md").write_text(DELTA.replace("New spec: `docs/specs/example.md`", "`docs/specs/example.md`")
                                                .replace("- Prefix: `EX`\n- Purpose: Example spec.\n\n", "")
                                                .replace("EX-001", "EX-003"), encoding="utf-8")
        self.run_cli("check-delta", "example")
        result = self.run_cli("check-tests", "example")
        self.assertEqual((result["problems"], result["passed"]), (["EX-003 has no test that names it"], False))
        with (self.root / "web/e2e/run.spec.ts").open("a", encoding="utf-8") as tests:
            tests.write("test('EX-003 runs again', async () => {})\ntest('stops', async () => {})\n")
        problems = self.run_cli("check-tests", "example")["problems"]
        self.assertEqual(problems, ["web/e2e/run.spec.ts:7 stops names no requirement ID and is not TECH"])
        (self.root / "web/e2e/run.spec.ts").write_text(
            (self.root / "web/e2e/run.spec.ts").read_text(encoding="utf-8").replace("'stops'", "'EX-002 stops'"),
            encoding="utf-8")
        self.assertTrue(self.run_cli("check-tests", "example")["passed"])

    def test_the_migration_drops_the_tests_lines_of_the_specs(self):
        spec = ("# Example\n\n- Prefijo: `EX`\n\n## Requisitos\n\n### EX-001 — Run\n\nIt runs.\n\n"
                "- Evidencia: `app.kt:1`\n- Pruebas: `RunTests.kt:3`,\n  `run.spec.ts:1`\n\n### EX-002 — Stop\n\n"
                "It stops.\n\n- Tests: none\n\n## Defectos conocidos\n\n- Pruebas: lentas.\n")
        (self.root / "docs/specs/example.md").write_text(spec, encoding="utf-8")
        (self.root / "docs/specs/README.md").write_text("- Tests: kept\n", encoding="utf-8")
        loader = importlib.util.spec_from_file_location("workflow_module", CLI)
        workflow = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(workflow)
        os.chdir(self.root)
        self.addCleanup(os.chdir, Path(__file__).parent)
        workflow.AUTOMATIC["spec-tests-lines"]()
        self.assertEqual((self.root / "docs/specs/example.md").read_text(encoding="utf-8"),
                         "# Example\n\n- Prefijo: `EX`\n\n## Requisitos\n\n### EX-001 — Run\n\nIt runs.\n\n"
                         "- Evidencia: `app.kt:1`\n\n### EX-002 — Stop\n\nIt stops.\n\n## Defectos conocidos\n\n"
                         "- Pruebas: lentas.\n")
        self.assertEqual((self.root / "docs/specs/README.md").read_text(encoding="utf-8"), "- Tests: kept\n")

    def test_no_verification_runs_the_screen_dump(self):
        self.handoff_ready()
        self.prototype()
        entries = self.index()
        entries[0]["visual"] = True
        self.index(entries)
        # A plan from before 0.30.0 may still name the dump: nothing runs it, the visual validator does.
        plan = json.loads((self.folder / "verification-plan.json").read_text(encoding="utf-8"))
        plan["dump"] = "echo run >> dump-runs.txt; exit 3"
        (self.folder / "verification-plan.json").write_text(json.dumps(plan), encoding="utf-8")
        for actor in ("implementer", "validator"):
            self.assertNotIn("screen dump", self.run_cli("verify-handoff", "example", "--actor", actor)["results"])
        self.assertIn("No screen dumps", self.failed("verify-handoff", "example", "--actor", "visual"))
        self.assertFalse((self.root / "dump-runs.txt").exists())

    def test_the_validator_judges_the_implementers_gate_without_running_it_again(self):
        self.handoff_ready()
        runs = self.root / "docs/features/gate-runs.txt"
        (self.root / "init.sh").write_bytes(f"#!/bin/bash\necho run >> {shlex.quote(runs.as_posix())}\n".encode())
        implementer = self.run_cli("verify-handoff", "example", "--actor", "implementer")
        validator = self.run_cli("verify-handoff", "example", "--actor", "validator")
        self.assertEqual(runs.read_text(encoding="utf-8").count("run"), 1)
        self.assertEqual(validator["gates"]["standard"]["seal"], implementer["gates"]["standard"]["seal"])
        self.assertEqual((implementer["gates"]["standard"]["cached"], validator["gates"]["standard"]["cached"]),
                         (False, True))
        self.assertFalse(self.run_cli("verify-handoff", "example", "--actor", "validator",
                                      "--fresh")["gates"]["standard"]["cached"])
        self.assertEqual(runs.read_text(encoding="utf-8").count("run"), 2)

    def test_evidence_reports_what_changed_since_each_record_without_judging_it(self):
        self.handoff_ready()
        (self.root / "ENVIRONMENT.md").write_text("# Environment\n\n## Presentation\n\n- `*.css`\n", encoding="utf-8")
        (self.root / "app.css").write_text("a {}\n", encoding="utf-8")
        self.run_cli("verify-handoff", "example", "--actor", "implementer")
        same = self.run_cli("evidence", "example")
        self.assertEqual((same["records"]["implementer"]["differs"], same["records"]["validator"]),  ([], None))
        self.assertNotIn("changed", same["records"]["implementer"])
        (self.root / "app.css").write_text("a { color: red }\n", encoding="utf-8")
        (self.root / "tests").mkdir()
        (self.root / "tests/test_app.py").write_text("def test_TECH_x():\n    pass\n", encoding="utf-8")
        (self.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        record = self.run_cli("evidence", "example", "--actor", "implementer")["records"]["implementer"]
        self.assertEqual(record["differs"], ["tree"])
        self.assertEqual(record["changed"], {"presentation": ["app.css"], "code": ["app.py"],
                                             "tests": ["tests/test_app.py"]})
        # The checks state what is stale with exit 0 and leave the call to the caller; --report changes nothing.
        check = ("check-role", "example", "--role", "implementer", "--outcome", "implemented")
        self.assertIn("stale implementer verification (tree)", self.problems(*check))
        self.assertEqual(self.run_cli(*check, "--report"), self.run_cli(*check))

    def test_the_orchestrator_carries_a_verification_over_a_presentation_change(self):
        self.handoff_ready()
        (self.root / "ENVIRONMENT.md").write_text("# Environment\n\n## Presentation\n\n- `*.css`\n", encoding="utf-8")
        (self.root / "app.css").write_text("a {}\n", encoding="utf-8")
        self.run_cli("verify-handoff", "example", "--actor", "implementer")
        (self.root / "app.css").write_text("a { color: red }\n", encoding="utf-8")
        check = ("check-role", "example", "--role", "implementer", "--outcome", "implemented")
        stale = lambda: [item for item in self.run_cli(*check)["problems"] if "stale" in item]
        self.assertTrue(stale())
        reused = self.run_cli("reuse", "example", "--actor", "implementer", "--reason", "only the stylesheet changed")
        self.assertEqual((reused["reused"], reused["changed"]), (True, {"presentation": ["app.css"]}))
        self.assertEqual(stale(), [])
        decision = json.loads((self.folder / "decisions.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((decision["kind"], decision["choice"]), ("reuse", "only the stylesheet changed"))
        # Another change of code is not covered by that decision.
        (self.root / "app.css").write_text("a { color: blue }\n", encoding="utf-8")
        self.assertTrue(stale())
        # Carrying it over a changed agreement is the orchestrator's call too: the reuse names it and warns.
        plan = json.loads((self.folder / "verification-plan.json").read_text(encoding="utf-8"))
        plan["scenarios"][0]["expected"] = "exit 0, quickly"
        (self.folder / "verification-plan.json").write_text(json.dumps(plan), encoding="utf-8")
        self.assertTrue(stale())
        carried = self.run_cli("reuse", "example", "--actor", "implementer", "--reason", "only the wording changed")
        self.assertEqual(sorted(carried["differs"]), ["plan", "tree"])
        self.assertIn("plan", carried["warnings"][0])
        self.assertEqual(stale(), [])

    def test_a_visual_recheck_keeps_the_frames_it_did_not_refresh(self):
        self.handoff_ready()
        self.prototype()
        entries = self.index()
        entries[0]["visual"] = True
        self.index(entries)
        script = self.root / "docs/features/dump.py"
        script.write_text(
            "import json, sys, pathlib\n"
            "out = pathlib.Path('docs/features/example/screenshots'); out.mkdir(exist_ok=True)\n"
            "runs = out / 'runs.txt'\n"
            "n = len(runs.read_text().splitlines()) if runs.exists() else 0\n"
            "runs.write_text('run\\n' * (n + 1))\n"
            "only = sys.argv[1] if len(sys.argv) > 1 else None\n"
            "frames = {'vacio': [['inicio.titulo', [16, 60, 358, 40]]],\n"
            "          'lleno': [['inicio.titulo', [16, 60, 358, 40]], ['inicio.lista', [16, 120, 358, 300]]]}\n"
            "number = 0\n"
            "for state, elements in frames.items():\n"
            "    for size in ('default', 'stress'):\n"
            "        number += 1\n"
            "        if only and state != only:\n"
            "            continue\n"
            "        name = f'0{number}-inicio-{state}' + ('' if size == 'default' else '-stress')\n"
            "        (out / (name + '.json')).write_text(json.dumps({'screen': 'inicio', 'state': state, 'size': size,\n"
            "            'viewport': {'width': 390, 'height': 844}, 'run': n,\n"
            "            'elements': [{'id': i, 'frame': f} for i, f in elements]}))\n"
            "        (out / (name + '.png')).write_bytes(b'png%d' % n)\n", encoding="utf-8")
        # The visual validator runs its dump; the verification records what it left, once, without running it.
        subprocess.run([sys.executable, str(script)], cwd=self.root, check=True)
        first = self.run_cli("verify-handoff", "example", "--actor", "visual")
        self.assertEqual({item["tree"] for item in first["dumps"].values()}, {first["tree"]})
        self.assertEqual(first["findings"], [])
        (self.root / "app.css").write_text("a { color: red }\n", encoding="utf-8")
        subprocess.run([sys.executable, str(script), "lleno"], cwd=self.root, check=True)
        second = self.run_cli("verify-handoff", "example", "--actor", "visual")
        runs = (self.folder / "screenshots/runs.txt").read_text(encoding="utf-8").count("run")
        self.assertEqual(runs, 2)
        self.assertEqual({name: item["tree"] == second["tree"] for name, item in second["dumps"].items()},
                         {"01-inicio-vacio.json": False, "02-inicio-vacio-stress.json": False,
                          "03-inicio-lleno.json": True, "04-inicio-lleno-stress.json": True})
        status = self.run_cli("evidence", "example", "--actor", "visual")["records"]["visual"]
        self.assertEqual((status["differs"], status["dumps"]["changed"]), ([], []))
        self.assertEqual(status["dumps"]["other_tree"], ["01-inicio-vacio.json", "02-inicio-vacio-stress.json"])
        # A capture that changes after the record makes it stale, the PNG as much as the JSON.
        (self.folder / "screenshots/01-inicio-vacio.png").write_bytes(b"edited")
        self.assertEqual(self.run_cli("evidence", "example", "--actor", "visual")["records"]["visual"]["dumps"]
                         ["changed"], ["01-inicio-vacio.json"])

    def test_a_gate_scenario_passes_with_the_gate_without_running_again(self):
        self.handoff_ready()
        tests = self.root / "tests/test_run.py"
        tests.parent.mkdir()
        tests.write_text("def test_EX_001_runs():\n    assert False\n\nclass RunSuite:\n    def test_again(self):\n        pass\n",
                         encoding="utf-8")
        path = self.folder / "verification-plan.json"
        plan = json.loads(path.read_text(encoding="utf-8"))
        row = {"id": "EX-001-gate", "entry": "run", "data": "none", "expected": "runs", "environment": "any",
               "mode": "gate", "tests": ["test_EX_001_runs"]}
        verify = ("verify-handoff", "example", "--actor", "validator")
        # A scenario naming tests nobody declares cannot pass; a malformed plan is input the CLI cannot read.
        path.write_text(json.dumps(dict(plan, scenarios=plan["scenarios"] + [dict(row, tests=["EX-404"])])),
                        encoding="utf-8")
        self.assertIn("no test file declares: ['EX-404']", self.failed(*verify))
        self.assertIn("no test file declares: ['EX-404']",
                      self.problems("check-role", "example", "--role", "planner", "--outcome", "design"))
        for broken, message in ((dict(row, command="true"), "has no command"), (dict(row, mode="other"), "mode is")):
            path.write_text(json.dumps(dict(plan, scenarios=plan["scenarios"] + [broken])), encoding="utf-8")
            self.assertIn(message, self.run_cli(*verify, fails=True))
        path.write_text(json.dumps(dict(plan, scenarios=plan["scenarios"] + [row])), encoding="utf-8")
        self.assertIn("no passing gate evidence", self.failed(*verify))
        case = {"test": "test_EX_001_runs", "environment": "any", "status": "passed"}
        for rows in ([dict(case, status="skipped")], [dict(case, environment="other")],
                     [case, dict(case, status="failed")], [case]):
            report = "\n".join(json.dumps(item) for item in rows)
            (self.root / "init.sh").write_text(
                f"""#!/bin/bash
cat > "$PROJECT_WORKFLOW_GATE_REPORT" <<'CASES'
{report}
CASES
""", encoding="utf-8")
            if rows != [case]:
                self.assertIn("no passing gate evidence", self.failed(*verify))
        result = self.run_cli(*verify)
        self.assertEqual(result["results"], {"EX-001-run": 0, "EX-001-gate": 0})
        self.assertTrue(self.run_cli(*verify)["gates"]["standard"]["cached"])

    def test_registrar_schedule_and_shared_plan(self):
        names = ["crecimiento", "actividad", "medicacion", "salud", "comida"]
        items = [dict(self.index()[0], id=i, initiative="registrar", path=f"docs/features/{i}",
                      writes=[i + ".ts"]) for i in names]
        for item in items[:2]:
            item["writes"].append("web/e2e/screen-dump.ts")
        items[-1].update(depends_on=names[:-1], initiative_plan=dict(
            goal="Registrar", shared=["Selector común"], checks={"REG-ALL": "Cinco opciones"}))
        self.index(items)
        report = self.run_cli("check-index")
        self.assertEqual(report["overlaps"], {"web/e2e/screen-dump.ts": names[:2]})
        self.assertEqual(report["batches"], [[names[0], *names[2:4]], [names[1]], [names[-1]]])
        self.assertEqual(report["initiatives"]["registrar"]["final"], "comida")
        selected = self.run_cli("select", "flow", "comida")
        self.assertEqual(selected["waiting_on"], names[:-1])
        self.assertEqual(selected["coordination"], report["initiatives"]["registrar"])
        for field, value in (("writes", ["../unsafe"]), ("initiative_plan", {}), ("depends_on", [])):
            self.index([*items[:-1], dict(items[-1], **{field: value})])
            self.run_cli("check-index", fails=True)

    def test_joint_validation_needs_current_automated_evidence(self):
        self.handoff_ready()
        final = dict(self.index()[0], initiative="registrar", writes=["main.ts"], depends_on=["salud"],
                     initiative_plan=dict(goal="Registrar", shared=["Selector"], checks={"EX-001-run": "exit 0"}))
        member = dict(final, id="salud", path="docs/features/salud", status="draft", depends_on=[])
        del member["initiative_plan"]
        self.index([member, final])
        verify = ("verify-handoff", "example", "--actor", "validator")
        self.assertFalse(self.run_cli(*verify)["passed"])
        member.update(status="done", path="docs/features/archive/salud")
        self.index([member, final])
        scenario_file = self.folder / "verification-plan.json"
        scenario = json.loads(scenario_file.read_bytes())["scenarios"][0]
        for extra in ({"mode": "manual"}, {"command": "exit 1"}):
            scenario_file.write_text(json.dumps({"scenarios": [{**scenario, **extra}]}))
            self.assertFalse(self.run_cli(*verify)["passed"])
        selector = self.root / "main.ts"
        selector.write_text("salud comida")
        scenario["command"] = 'test "$(cat main.ts)" = "salud comida"'
        scenario_file.write_text(json.dumps({"scenarios": [scenario]}))
        self.accept_for_close()
        self.assertTrue(self.run_cli("check-evidence", "example")["ok"])
        selector.write_text("comida")
        self.assertFalse(self.run_cli("reuse", "example", "--actor", "validator", "--reason", "new tree")["reused"])
        self.assertFalse(self.run_cli(*verify)["passed"])
        selector.write_text("salud comida")
        self.assertTrue(self.run_cli(*verify)["passed"])
        revision = self.run_cli("revision", "example")["revision"]
        final["initiative_plan"]["checks"]["EX-001-run"] = "changed"
        self.index([member, final])
        self.assertNotEqual(self.run_cli("revision", "example")["revision"], revision)
        self.assertFalse(self.run_cli("reuse", "example", "--actor", "validator", "--reason", "changed plan")["reused"])
        self.assertFalse(self.run_cli("check-evidence", "example")["ok"])
        self.assertFalse(self.run_cli(*verify)["passed"])
        final["initiative_plan"]["checks"]["EX-001-run"] = "exit 0"
        self.index([member, final])
        self.accept_for_close()
        self.run_cli("close", "example", "--apply")
        self.assertEqual(self.run_cli("check-index")["batches"], [])
        self.assertEqual(self.index()[-1]["status"], "done")

    def handoff_ready(self):
        """A non-visual implemented feature with one passing scenario; returns the verify-handoff call."""
        self.plan()
        entries = self.index()
        entries[0]["visual"] = False
        self.index(entries)
        (self.root / "init.sh").write_bytes(b"#!/bin/bash\nexit 0\n")
        if not self.run_cli("gate", "example", "--preflight")["passed"]:
            self.skipTest("No working Bash")
        (self.folder / "verification-plan.json").write_text(json.dumps({"scenarios": [
            {"id": "EX-001-run", "entry": "run", "data": "none", "expected": "exit 0", "environment": "any",
             "command": f"{shlex.quote(Path(sys.executable).as_posix())} -c 'pass'"}]}), encoding="utf-8")
        self.run_cli("status", "example", "specified", "--role", "planner")
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        revision = self.run_cli("revision", "example")["revision"]
        self.run_cli("revision", "example", "--confirm", revision)

    def submit(self, role, outcome, data, code=0):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        path = Path(outside.name) / "handoff-input.json"
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "handoff", "submit", "example",
                                 "--role", role, "--outcome", outcome, "--input", str(path)],
                                capture_output=True, encoding="utf-8")
        path.unlink()
        self.assertEqual(result.returncode, code, result.stderr)
        return json.loads(result.stdout)

    def ledger(self):
        return json.loads((self.folder / "handoff-ledger.json").read_text(encoding="utf-8"))

    def test_board_port_overrides_only_leading_scenario_assignments(self):
        self.handoff_ready()
        path = self.folder / "verification-plan.json"
        plan = json.loads(path.read_text())
        plan["scenarios"][0]["command"] = (
            """CI=1 PLAYWRIGHT_PORT=5323 TZ=Europe/Madrid bash -c 'test "$PLAYWRIGHT_PORT" = "$EXPECTED"' """
            """&& test "PLAYWRIGHT_PORT=5323" = "PLAYWRIGHT_PORT=5323" """)
        path.write_text(json.dumps(plan))
        for port in ("", "54123"):
            env = dict(os.environ, WORKFLOW_TEST_PORT=port, EXPECTED=port or "5323")
            self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator", env=env)["passed"])
        self.assertEqual(json.loads(path.read_text()), plan)

    def test_busy_port_and_repeated_successes(self):
        self.handoff_ready()
        cmd = ("verify-handoff", "example", "--actor", "validator")
        path = self.folder / "verification-plan.json"
        plan = json.loads(path.read_text())
        for command, kind in [("echo 'Port 5323 is already in use'; exit 1", "environment"),
                              ("echo 'wrong total'; exit 1", "check")]:
            plan["scenarios"][0]["command"] = command
            path.write_text(json.dumps(plan))
            self.assertEqual(self.run_cli(*cmd)["failure_kind"], kind)
        for command, flags in [("true", []), ("true", ["--fresh"]), ("echo ok", [])]:
            plan["scenarios"][0]["command"] = command
            path.write_text(json.dumps(plan))
            self.assertTrue(self.run_cli(*cmd, *flags)["passed"])
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "implementer")["passed"])
        metrics = self.run_cli("metrics", "example")["attempts"]
        self.assertEqual(metrics["failures_by_kind"], {"environment": 1, "check": 1})
        repeated = metrics["repeated_passes"]
        self.assertEqual((repeated["count"], repeated["forced"], repeated["measured"]), (1, 1, 4))
        self.assertGreater(repeated["seconds"], 0)

    def test_archived_port_conflicts_are_recognized_without_changing_evidence(self):
        path = self.folder / "verification-attempts.jsonl"
        events = [dict(attempt=str(i), event="finished", outcome="failed", failure_kind="check", cause=message)
                  for i, message in enumerate(["Error: http://127.0.0.1:5323 is already used, make sure that nothing",
                                               "Expected 5323, got 5324"])]
        original = "".join(json.dumps(item) + "\n" for item in events)
        path.write_text(original)
        metrics = self.run_cli("metrics", "example")["attempts"]
        self.assertEqual(metrics["failures_by_kind"], {"environment": 1, "check": 1})
        self.assertIsNone(metrics["repeated_passes"])
        self.assertEqual(path.read_text(), original)

    def test_metrics_distinguish_missing_prerequisites_from_repairs(self):
        self.handoff_ready()
        cmd = ("verify-handoff", "example", "--actor", "validator")
        broken = {**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": "missing-project-workflow-test-tool"}
        self.assertFalse(self.run_cli(*cmd, env=broken)["passed"])
        self.assertTrue(self.run_cli(*cmd)["passed"])
        metrics = self.run_cli("metrics", "example")
        self.assertEqual(metrics["attempts"]["environment_retries"], 1)
        self.assertIsNone(metrics["implementation"])

    def test_timing_separates_human_waits_retries_and_observed_usage(self):
        def measure(*args, **kwargs):
            return self.run_cli("measure", "example", *args, **kwargs)
        self.assertIsNone(self.run_cli("metrics", "example")["timing"])
        measure("--phase", "implementation", "--role", "implementer")
        measure("--phase", "implementation", "--kind", "service", "--bytes-read", "220", "--repeated-bytes", "30")
        measure("--phase", "validation", "--kind", "repeat", "--role", "validator")
        measure("--phase", "validation", "--kind", "approval", "--input-tokens", "90")
        measure("--phase", "validation", "--kind", "permission")
        measure("--phase", "close")
        measure("--phase", "close", "--ready", "no", "--kind", "repeat")
        measure("--stop", "--ready", "yes")
        measure("--phase", "close")
        self.assertIn("Negative usage", measure("--stop", "--bytes-read", "-1", fails=True))
        measure("--discard")
        data = self.run_cli("metrics", "example")["timing"]
        self.assertEqual(data["planned_approvals"], 1)
        self.assertEqual(data["pauses"], {"permission": 1, "service": 1})
        self.assertEqual(data["incomplete"], 1)
        self.assertIs(data["first_close_ready"], False)
        self.assertGreater(data["phase_seconds"]["validation"]["human"], 0)
        self.assertGreater(data["phase_seconds"]["validation"]["repeat"], 0)
        self.assertEqual(data["usage_by_role"]["validator"]["input_tokens"], 90)
        self.assertIsNone(data["usage_by_role"]["implementer"]["input_tokens"])
        self.assertEqual(data["usage_by_role"]["implementer"]["repeated_bytes"], 30)

    def test_metrics_distinguish_retries_deliveries_and_recurring_findings(self):
        import hashlib
        self.assertIsNone(self.run_cli("metrics", "example")["attempts"])
        rows = []
        for candidate in ("first", "first", "second"):
            for role, outcome in (("implementer", "implemented"), ("validator", "revise"), ("visual", "polish")):
                row = dict(candidate=candidate, role=role, outcome=outcome, findings=[{"id": "same"}])
                row["seal"] = hashlib.sha256((json.dumps(row, ensure_ascii=False, indent=2) + "\n").encode()).hexdigest()
                rows.append(row)
        (self.folder / "handoff-ledger.json").write_text(json.dumps({"handoffs": rows}), encoding="utf-8")
        events = [dict(attempt=str(i), actor="validator", event="finished", outcome=value, tree=tree,
                       started=i*10, ended=i*10+2, failure_kind="environment" if i == 0 else None)
                  for i, (tree, value) in enumerate([("a", "failed"), ("a", "passed"), ("b", "passed")])]
        (self.folder / "verification-attempts.jsonl").write_text(
            "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
        data = self.run_cli("metrics", "example")
        self.assertEqual(data["implementation"], {"deliveries": 2, "repairs": {"functional": 1, "visual": 1},
                         "recurring": {"functional:same": 2, "visual:same": 2}})
        self.assertEqual(data["attempts"]["verification_seconds"], {"validator": 6})
        self.assertEqual(data["attempts"]["environment_retries"], 1)
        self.assertEqual(data["attempts"]["same_candidate_retries"], 1)

    def test_supplemental_coverage_is_sealed_even_without_gate_failures(self):
        self.handoff_ready()
        self.run_cli("verify-handoff", "example", "--actor", "validator")
        unit = dict(suite="unit", environment="local", source="reused", evidence="test log",
                    passed=456, total=458, failures=["guards", "buttons"],
                    baseline=dict(revision="abc123", evidence="base log", failures=["guards", "buttons"]))
        external = dict(suite="external delivery", environment="device", source="skipped", evidence="no provider")
        data = {"criteria": [{"id": "EX-001-run", "result": "ok"}], "coverage": [unit, external]}
        delivery = self.submit("validator", "accept", data)
        row = self.ledger()["handoffs"][-1]
        self.assertEqual(row["coverage"][0]["previous"], unit["failures"])
        self.assertEqual(row["coverage"][1]["status"], "skipped")
        self.assertEqual(self.run_cli("metrics", "example")["coverage"]["suites"], row["coverage"])
        self.assertEqual(self.run_cli("check-evidence", "example")["coverage"]["suites"], row["coverage"])
        self.assertTrue(self.run_cli("handoff", "verify", "example", "--handoff", delivery["handoff_id"])["valid"])
        report = (self.folder / "validation.md").read_text(encoding="utf-8")
        self.assertIn("456/458", report)
        self.assertIn("external delivery", report)
        unit["baseline"]["failures"] = ["guards"]
        self.submit("validator", "revise", dict(coverage=[unit], findings=[dict(id="bug", evidence="buttons")]))
        self.assertEqual(self.ledger()["handoffs"][-1]["coverage"][0]["regressions"], ["buttons"])
        del unit["baseline"]
        self.submit("validator", "accept", data)
        unknown = self.ledger()["handoffs"][-1]["coverage"][0]
        self.assertEqual(unknown["unclassified"], unit["failures"])
        self.assertFalse(unknown["previous"] or unknown["regressions"])

    def test_verification_fails_on_the_static_gate_before_running_the_suites(self):
        self.handoff_ready()
        marker = self.root / "suite-ran"
        (self.root / "init.sh").write_bytes(f"#!/bin/bash\ntouch {shlex.quote(marker.as_posix())}\nexit 0\n".encode())
        environment = self.root / "ENVIRONMENT.md"
        text = environment.read_text(encoding="utf-8") if environment.exists() else "# Environment\n"
        environment.write_text(text + "\n## Static checks\n\n- `exit 3`\n", encoding="utf-8")
        failed = self.run_cli("verify-handoff", "example", "--actor", "validator")
        self.assertEqual((failed["passed"], failed["steps"]["static"]["outcome"]), (False, "fail"))
        self.assertIn("exit 3", failed["cause"])
        self.assertFalse(marker.exists())
        self.assertEqual(self.run_cli("attempts", "example")[-1]["outcome"], "failed")

    def test_repair_brief_includes_both_categories_without_crossing_validator_scopes(self):
        self.plan()
        for role, outcome in (("validator", "revise"), ("visual", "polish")):
            self.submit(role, outcome, {"findings": [{"id": "EX-1", "evidence": role}]})

        def findings(role):
            return self.run_cli("handoff", "brief", "example", "--role", role)["open_findings"]

        functional = {"id": "EX-1", "evidence": "validator"}
        visual = {"id": "EX-1", "evidence": "visual"}
        self.assertEqual(findings("validator"), [functional])
        self.assertEqual(findings("visual"), [visual])
        self.assertEqual(findings("implementer"), [dict(functional, category="functional"),
                                                   dict(visual, category="visual")])
        self.run_cli("handoff", "defer", "example", "--item", "visual:EX-1",
                     "--reason", "device unavailable", "--approval", "user")
        self.submit("validator", "accept", {"verified": [{"id": "EX-1", "evidence": "fixed"}]})
        self.assertEqual(findings("implementer"), [])

    def test_repeated_returns_count_once_until_the_next_delivery(self):
        self.handoff_ready()
        data = {"findings": [{"id": "EXP-VAL-01", "evidence": "CSV vacío"}], "report": "Repair"}
        self.assertEqual(self.submit("validator", "revise", {"findings": []})["repair_counts"], {})
        first = self.submit("validator", "revise", data)
        self.assertEqual(self.submit("validator", "revise", data)["repair_counts"], {"functional": 1})
        self.assertEqual(self.ledger()["handoffs"][-1]["duplicate_of"], first["handoff_id"])
        self.assertEqual(first["recurring_findings"], [])
        self.assertEqual(self.run_cli("handoff", "brief", "example", "--role", "implementer")["recurring_findings"], [])
        self.run_cli("verify-handoff", "example", "--actor", "implementer")
        self.assertTrue(self.submit("implementer", "implemented", {"summary": "updated"})["ok"])
        data["findings"][0]["evidence"] = "CSV aún vacío"
        second = self.submit("validator", "revise", data)
        self.assertEqual(second["repair_counts"], {"functional": 2})
        self.assertEqual(second["recurring_findings"], ["functional:EXP-VAL-01"])
        self.assertEqual(self.run_cli("handoff", "brief", "example", "--role", "implementer")["recurring_findings"],
                         second["recurring_findings"])

    def test_handoff_submit_records_what_the_role_gives_and_states_what_differs_from_the_contract(self):
        self.handoff_ready()
        brief = self.run_cli("handoff", "brief", "example", "--role", "validator")
        self.assertEqual(brief["open_findings"], [])
        self.assertEqual(brief["criteria"], ["EX-001-run"])
        # revise opens EXP-VAL-01 and writes validation.md from the data; one without findings is recorded as given
        empty = self.submit("validator", "revise", {"findings": []})
        self.assertEqual((empty["recorded"], empty["ok"]), (True, False))
        self.assertIn("revise needs findings", " ".join(empty["problems"]))
        opened = self.submit("validator", "revise", {"findings": [{"id": "EXP-VAL-01", "evidence": "CSV vacío"}],
                                                    "report": "## Repair brief\n\nExporta las filas."})
        self.assertTrue(opened["ok"])
        self.assertIn("- Finding: EXP-VAL-01 | CSV vacío", (self.folder / "validation.md").read_text(encoding="utf-8"))
        self.assertEqual(self.ledger()["findings"]["functional:EXP-VAL-01"]["state"], "open")
        brief = self.run_cli("handoff", "brief", "example", "--role", "validator")
        self.assertEqual([item["id"] for item in brief["open_findings"]], ["EXP-VAL-01"])
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        criteria = [{"id": "EX-001-run", "result": "exit 0"}]
        # An accept without the closure is recorded; the finding stays open and the problem names it
        partial = self.submit("validator", "accept", {"criteria": criteria, "report": "ok"})
        self.assertIn("still open: ['EXP-VAL-01']", " ".join(partial["problems"]))
        self.assertEqual((partial["open"], self.ledger()["handoffs"][-1]["problems"]),
                         (["functional:EXP-VAL-01"], partial["problems"]))
        extra = self.submit("validator", "accept", {"verified": [{"id": "OTHER-1", "evidence": "y"}],
                                                    "criteria": criteria})
        self.assertIn("OTHER-1", " ".join(extra["problems"]))
        self.assertNotIn("functional:OTHER-1", self.ledger()["findings"])
        missing = self.submit("validator", "accept", {"verified": [{"id": "EXP-VAL-01", "evidence": "x"}]})
        self.assertIn("EX-001-run", " ".join(missing["problems"]))
        self.assertEqual(len(self.ledger()["handoffs"]), 5)
        # The verified closure of that last one closed the finding; reopen it to close it again below
        ledger = self.ledger()
        ledger["findings"]["functional:EXP-VAL-01"]["state"] = "open"
        (self.folder / "handoff-ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
        accepted = self.submit("validator", "accept", {"verified": [{"id": "EXP-VAL-01", "evidence": "7 filas"}],
                                                       "criteria": criteria, "report": "Todo correcto"})
        self.assertEqual((accepted["recorded"], accepted["problems"]), (True, []))
        finding = self.ledger()["findings"]["functional:EXP-VAL-01"]
        self.assertEqual((finding["state"], finding["closure"]), ("closed", "7 filas"))
        record = (self.folder / "validation.md").read_text(encoding="utf-8")
        self.assertIn("- Verdict: accept", record)
        self.assertIn("- Verified: EXP-VAL-01 | 7 filas", record)
        self.run_cli("check-role", "example", "--role", "validator", "--outcome", "accept")
        verify = ("handoff", "verify", "example", "--handoff", accepted["handoff_id"], "--role", "validator",
                  "--outcome", "accept")
        checked = self.run_cli(*verify)
        self.assertEqual((checked["valid"], checked["open"], checked["submit_problems"]), (True, [], []))
        # A forged, stale or mismatched handoff_id is stated as such, with exit 0
        for args, problem in (((*verify[:4], "h-99"), "not a sealed handoff"),
                              ((*verify[:4], opened["handoff_id"]), "not the role's latest"),
                              ((*verify, "--since", str(time.time() + 60)), "before this turn")):
            result = self.run_cli(*args)
            self.assertFalse(result["valid"])
            self.assertIn(problem, " ".join(result["problems"]))
        self.assertIn("still open", " ".join(self.run_cli(*verify[:4], partial["handoff_id"])["submit_problems"]))
        ledger = self.ledger()
        ledger["handoffs"][-1]["verified"][0]["evidence"] = "edited by hand"
        (self.folder / "handoff-ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
        self.assertIn("seal", " ".join(self.run_cli(*verify)["problems"]))

    def test_handoff_block_implementer_and_legacy_markdown(self):
        self.handoff_ready()
        incomplete = self.submit("validator", "block", {"blocker": {"impediment": "VPN caída", "owner": "IT"}})
        self.assertIn("resume_when", " ".join(incomplete["problems"]))
        self.assertTrue(self.submit("validator", "block", {"blocker": {
            "impediment": "VPN caída", "owner": "IT", "resume_when": "ping ok"}})["ok"])
        unverified = self.submit("implementer", "implemented", {"summary": "hecho"})
        self.assertIn("verify-handoff", " ".join(unverified["problems"]))
        # An interim phase needs no verification: the implementer ran the focal tests of what it touched.
        self.run_cli("status", "example", "in_progress", "--role", "implementer")
        self.run_cli("log", "example", "--title", "Phase 1", stdin="- Done: phase 1\n")
        phase = self.submit("implementer", "phase", {"summary": "fase 1"})
        self.assertFalse([item for item in phase["problems"] if "verif" in item], phase["problems"])
        self.run_cli("status", "example", "implemented", "--role", "implementer")
        # An outcome outside the role's vocabulary is input the CLI cannot record.
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "empty.json").write_text("{}", encoding="utf-8")
        self.assertIn("not one of", self.run_cli("handoff", "submit", "example", "--role", "implementer", "--outcome",
                                                 "accept", "--input", str(Path(outside.name) / "empty.json"),
                                                 fails=True))
        # For one version a markdown report is accepted and parsed with the old lines
        self.submit("validator", "revise", "# Validation\n\n- Verdict: revise\n- Finding: EXP-VAL-01 | vacío\n")
        self.run_cli("verify-handoff", "example", "--actor", "validator")
        partial = self.submit("validator", "accept", "- Verdict: accept\n- Criterion: EX-001-run | ok\n")
        self.assertIn("EXP-VAL-01", " ".join(partial["problems"]))
        accepted = self.submit("validator", "accept", "- Verdict: accept\n- Criterion: EX-001-run | ok\n"
                                                      "- Verified: EXP-VAL-01 | 7 filas\n")
        self.assertEqual((accepted["recorded"], accepted["open"]), (True, []))
        self.assertTrue(self.ledger()["handoffs"][-1]["legacy_markdown"])

    def test_handoff_migrate_imports_contract_7_findings_mid_revalidation(self):
        self.handoff_ready()
        (self.folder / "workflow-policy.json").write_text(json.dumps({"mode": "manual", "contract": 7, "findings": {
            "functional:EXP-VAL-01": {"id": "EXP-VAL-01", "category": "functional", "evidence": "CSV vacío",
                                      "state": "open", "tree": "t1"}}, "repair_counts": {"functional": 1}}),
            encoding="utf-8")
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        state = Path(outside.name) / "state.json"
        state.write_text(json.dumps({"findings": {"visual:VIS-02": {"id": "VIS-02", "category": "visual",
                                                                    "evidence": "solape", "state": "closed"}},
                                     "repair_counts": {"functional": 2}}), encoding="utf-8")
        self.assertTrue(self.run_cli("policy", "example", "--review")["problems"])
        result = self.run_cli("handoff", "migrate", "example", "--input", str(state), "--contract", "7")
        self.assertEqual(result["open"], ["functional:EXP-VAL-01"])
        again = self.run_cli("handoff", "migrate", "example", "--input", str(state), "--contract", "7")
        self.assertEqual(again["open"], ["functional:EXP-VAL-01"])
        ledger = self.ledger()
        self.assertEqual(ledger["repair_counts"], {"functional": 2})
        self.assertEqual(ledger["findings"]["visual:VIS-02"]["state"], "closed")
        self.assertEqual(ledger["migrated"]["from_contract"], 7)
        brief = self.run_cli("handoff", "brief", "example", "--role", "validator")
        self.assertEqual([item["id"] for item in brief["open_findings"]], ["EXP-VAL-01"])
        self.assertIn("Open findings", self.problems("policy", "example", "--review"))
        self.run_cli("verify-handoff", "example", "--actor", "validator")
        accepted = self.submit("validator", "accept", {"verified": [{"id": "EXP-VAL-01", "evidence": "7 filas"}],
                                                       "criteria": [{"id": "EX-001-run", "result": "ok"}]})
        self.assertEqual((accepted["recorded"], accepted["open"]), (True, []))
        self.assertEqual(self.ledger()["findings"]["functional:EXP-VAL-01"]["state"], "closed")

    def bash_ready(self):
        if not self.run_cli("gate", "example", "--preflight", env={**os.environ, "PROJECT_WORKFLOW_REQUIRED_TOOLS": ""})[
                "passed"]:
            self.skipTest("No working Bash")

    def commit(self, message):
        for args in (("add", "."), ("commit", "-qm", message)):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, check=True, capture_output=True,
                              text=True).stdout.strip()

    def test_failure_ids_name_failing_tests_of_common_runners(self):
        spec = __import__("importlib.util").util.spec_from_file_location("workflow_cli", CLI)
        module = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(module)
        output = ("FAILED tests/test_a.py::test_old - AssertionError: x\n--- FAIL: TestThing (0.01s)\n"
                  "com.acme.FooTest > savesItem() FAILED\n FAIL  src/a.test.ts > cart > adds 12ms\n"
                  "  ✘  2 [chromium] › e2e/c.spec.ts:10:5 › adds (1.2s)\n"
                  "  1) [chromium] › e2e/c.spec.ts:10:5 › adds ─────\n\x1b[31m × src/b.test.ts > total (3 ms)\x1b[0m\n"
                  "ok all good\n"
                  "======================================================================\n"
                  "FAIL: test_new (tests.test_board.BoardTest.test_new)\n"
                  "ERROR: test_old (tests.test_portal.PortalTest)\n"
                  "FAIL: test_many (tests.test_board.BoardTest.test_many) (i=2)\n"
                  "ERROR: something unrelated happened\n")
        self.assertEqual(module.failure_ids(output), [
            "TestThing", "[chromium] › e2e/c.spec.ts:10:5 › adds", "com.acme.FooTest > savesItem()",
            "src/a.test.ts > cart > adds", "src/b.test.ts > total", "tests.test_board.BoardTest.test_many",
            "tests.test_board.BoardTest.test_new", "tests.test_portal.PortalTest.test_old",
            "tests/test_a.py::test_old"])

    def test_gate_baseline_accepts_only_failures_that_predate_the_feature(self):
        self.bash_ready()
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\necho 'FAILED tests/test_a.py::test_old - x'\nexit 1\n")
        base = self.commit("Base with a failing test")
        subprocess.run(["git", "checkout", "-qb", "feature/example"], cwd=self.root, check=True)
        (self.root / "app.txt").write_text("feature")
        failed = self.run_cli("gate", "example")
        self.assertEqual((failed["outcome"], failed["passed"]), ("fail", False))
        explained = self.run_cli("gate", "example", "--fresh", "--baseline", base)
        self.assertEqual((explained["outcome"], explained["passed"]), ("baseline", True), explained)
        self.assertEqual(explained["known_failures"], ["tests/test_a.py::test_old"])
        self.assertEqual(explained["baseline"]["commit"], base)
        # The result the baseline explained holds for that baseline only, never for a plain gate.
        self.assertEqual(self.run_cli("gate", "example", "--status")["outcome"], "not-run")
        self.assertEqual(self.run_cli("gate", "example", "--baseline", base)["outcome"], "baseline")
        self.assertTrue(self.run_cli("gate", "example", "--baseline", base)["cached"])
        self.assertFalse(any("workflow-baseline-" in line for line in subprocess.run(
            ["git", "worktree", "list"], cwd=self.root, capture_output=True, text=True).stdout.splitlines()))
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\necho 'FAILED tests/test_a.py::test_old - x'\n"
                                            b"echo 'FAILED tests/test_b.py::test_new - y'\nexit 1\n")
        new = self.run_cli("gate", "example", "--fresh", "--baseline", base)
        self.assertEqual((new["outcome"], new["passed"]), ("fail", False))
        self.assertEqual(new["new_failures"], ["tests/test_b.py::test_new"])
        # A failure the output does not name is never explained by the baseline.
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\necho broken\nexit 1\n")
        unnamed = self.run_cli("gate", "example", "--fresh", "--baseline", base)
        self.assertFalse(unnamed["passed"])
        # Nothing to explain: the baseline is not even run.
        self.assertNotIn("baseline", unnamed)
        self.assertIn("baseline was not run", unnamed["details"])

    def test_gate_timeout_is_its_own_outcome_and_is_not_recorded(self):
        self.bash_ready()
        (self.root / "init.sh").write_bytes(b"#!/usr/bin/env bash\nsleep 5\n")
        result = self.run_cli("gate", "example", "--timeout", "1")
        self.assertEqual((result["outcome"], result["passed"], result["exit"]), ("timeout", False, None))
        self.assertIn("longer --timeout", result["details"])
        self.assertEqual(self.run_cli("gate", "example", "--status")["outcome"], "not-run")

    def test_an_adjustment_without_prototype_measures_only_the_geometry_of_its_dumps(self):
        (self.folder / "feature.md").write_text("# Example\n\n## Visual states\n\n- `portal/reposo`\n",
                                                encoding="utf-8")
        (self.folder / "screenshots").mkdir()
        for size, frame in (("default", [16, 60, 358, 40]), ("stress", [16, 60, 420, 40])):
            (self.folder / f"screenshots/portal-reposo-{size}.json").write_text(json.dumps(
                {"screen": "portal", "state": "reposo", "size": size, "viewport": {"width": 390, "height": 844},
                 "elements": [{"id": "portal.salir", "frame": frame}]}), encoding="utf-8")
        findings = self.run_cli("check-visual", "example", "--stage", "implementation")["findings"]
        # No fixed elements to miss or reorder: only what the dumps measure.
        self.assertEqual(findings, ["portal-reposo-stress.json: portal.salir leaves the screen (x 16, width 420 of 390)"])

        precheck = ("check-visual", "example", "--stage", "precheck")
        self.assertIsNone(self.run_cli(*precheck)["fingerprint"])
        stress = self.folder / "screenshots/portal-reposo-stress.json"
        stress.write_text(stress.read_text().replace("420", "358"))
        self.assertIsNone(self.run_cli(*precheck)["fingerprint"])
        for path in stress.parent.glob("*.json"):
            path.with_suffix(".png").write_bytes(b"fixture")
        fingerprint = self.run_cli(*precheck)["fingerprint"]
        self.assertTrue(fingerprint)
        self.assertEqual(self.run_cli(*precheck)["fingerprint"], fingerprint)
        (self.folder / "screens.json").write_text("{}")
        self.assertNotEqual(self.run_cli(*precheck)["fingerprint"], fingerprint)

    def accept_for_close(self):
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        self.submit("validator", "accept", {"criteria": [{"id": "EX-001-run", "result": "exit 0"}], "report": "ok"})
        self.approve_for_close()

    def approve_for_close(self):
        review = self.run_cli("policy", "example", "--review")
        self.assertTrue(review["ok"], review)
        self.run_cli("policy", "example", "--approve", review["token"], "--channel", "conversation")

    def test_close_carries_nine_scenarios_baseline_failures_and_untested_delivery(self):
        self.handoff_ready()
        path = self.folder / "verification-plan.json"
        template = json.loads(path.read_bytes())["scenarios"][0]
        scenarios = [dict(template, id=f"case-{i}") for i in range(9)]
        path.write_text(json.dumps({"scenarios": scenarios}), encoding="utf-8")
        self.run_cli("revision", "example", "--confirm", self.run_cli("revision", "example")["revision"])
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        failures = ["guards", "buttons"]
        data = {"criteria": [dict(id=s["id"], result="passed") for s in scenarios],
                "coverage": [dict(suite="Unitarias", environment="local", source="reused", evidence="test log",
                                  passed=456, total=458, failures=failures,
                                  baseline=dict(revision="abc123", evidence="baseline log", failures=failures)),
                             dict(suite="Entrega externa", environment="device", source="skipped", evidence="sin proveedor")]}
        self.assertTrue(self.submit("validator", "accept", data)["ok"])
        self.approve_for_close()
        self.run_cli("measure", "example", "--phase", "close")
        self.assertTrue(self.run_cli("close", "example", "--check")["ready"])
        self.run_cli("measure", "example", "--stop", "--ready", "yes")
        self.assertEqual(self.run_cli("close", "example", "--apply")["closed"], "example")
        info = self.run_cli("metrics", "example")
        self.assertEqual(info["coverage"]["known_failures"], [])
        self.assertTrue(info["timing"]["first_close_ready"])
        self.assertTrue(info["coverage"]["limited"])
        self.assertEqual(len(info["coverage"]["scenarios"]["checks"]), 9)
        self.assertEqual(info["coverage"]["scenarios"]["checks"][0]["environment"], "any")
        text = (self.folder.parent / "archive/example/feature.md").read_text(encoding="utf-8")
        for marker in ("9 de 9", "456/458", "2 fallos previos", "Entrega externa", "Sin ejecutar", "sin proveedor"):
            self.assertIn(marker, text)
            self.assertIn(marker, str(info["summary"]))

    def test_close_checks_only_its_entry_and_preserves_local_review_files(self):
        self.handoff_ready()
        self.accept_for_close()
        self.run_cli("close", "example", "--apply")
        closed = self.index()
        self.index([dict(closed[0], title="Wrong title")])
        self.commit("Incomplete close")
        self.index(closed)
        self.assertIsNone(self.run_cli("close", "--finish")["finished"])
        self.commit("Commit exact entry")
        shots = self.folder.parent / "archive/example/screenshots"
        shots.mkdir()
        (shots / "extra.png").write_bytes(b"local")
        self.index([*closed, dict(closed[0], id="other", path="docs/features/other", status="draft", closed=None)])
        local = self.index()
        subprocess.run(["git", "add", str(shots)], cwd=self.root, check=True)
        self.assertIsNone(self.run_cli("close", "--finish")["finished"])
        subprocess.run(["git", "restore", "--staged", str(shots)], cwd=self.root, check=True)
        self.assertEqual(self.run_cli("close", "--finish")["finished"], "example")
        self.assertEqual(self.index(), local)
        self.assertEqual((shots / "extra.png").read_bytes(), b"local")

    def test_old_journal_finishes_before_archive_migration(self):
        self.handoff_ready()
        self.accept_for_close()
        original = (self.folder / "feature.md").read_bytes()
        self.run_cli("close", "example", "--apply")
        journal = self.root / ".git/project-workflow/closing.json"
        plan = json.loads(journal.read_bytes())
        plan.pop("archive_updates")
        journal.write_text(json.dumps(plan), encoding="utf-8")
        feature = self.folder.parent / "archive/example/feature.md"
        feature.write_bytes(original)
        self.assertEqual(self.run_cli("close", "--resume")["closed"], "example")
        self.assertEqual(feature.read_bytes(), original)
        self.commit("Complete historical closure")
        self.assertEqual(self.run_cli("close", "--finish")["finished"], "example")
        self.assertEqual(self.run_cli("migrate", "--archive", "--apply")["changed"], 1)
        self.assertIn(b"](validation.md)", feature.read_bytes())

    def test_close_resolves_session_inputs_and_resumes(self):
        self.handoff_ready()
        self.accept_for_close()
        design = self.run_cli("revision", "example")["revision"]
        delta = self.run_cli("check-delta", "example")["revision"]
        self.assertNotEqual(design, delta)
        close = ("close", "example")
        before = {p: p.read_bytes() for p in (self.root / "docs").rglob("*") if p.is_file()}
        result = self.run_cli(*close, "--check")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["revisions"], {"design": design, "current_delta": delta,
                                               "accepted_delta": delta, "recorded_delta": delta})
        self.assertNotIn("token", json.dumps(result))
        self.assertIsNone(result["checks"]["visual_accepted"])
        self.assertTrue(result["checks"]["final_approval_current"])
        self.assertIn("changed since independent acceptance", self.problems(*close, "--check",
                                                                           "--approved-revision", design))
        self.assertEqual(before, {p: p.read_bytes() for p in (self.root / "docs").rglob("*") if p.is_file()})
        applied = self.run_cli(*close, "--apply")
        self.assertEqual(applied["closed"], "example")
        self.assertEqual(applied["checks"], result["checks"])
        archived = self.folder.parent / "archive/example/validation.md"
        self.assertEqual(archived.read_bytes(), before[self.folder / "validation.md"])
        header = archived.with_name("feature.md").read_bytes()
        self.assertIn(b"](validation.md)", header)
        self.assertIn("Aprobada", header.decode())
        self.assertIn("interrupted close", self.run_cli("migrate", "--archive", fails=True))
        archived.with_name("feature.md").write_bytes(header + b"unexpected edit")
        self.assertIn("changed during close", self.run_cli("close", "--resume", fails=True))
        archived.with_name("feature.md").write_bytes(before[self.folder / "feature.md"])
        # Simulate interruption after the spec write, before the archive move and index update.
        archived.parent.rename(self.folder)
        index = self.folder.parent / "feature_list.json"
        index.write_bytes(before[index])
        self.assertEqual(self.run_cli("close", "--resume"), applied)
        self.assertEqual(archived.with_name("feature.md").read_bytes(), header)
        self.assertEqual(self.index()[0]["status"], "done")
        self.commit("Close")
        self.assertEqual(self.run_cli("close", "--finish")["finished"], "example")

    def test_close_requires_acceptance_of_replacement_verification(self):
        self.handoff_ready()
        self.accept_for_close()
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        check = self.run_cli("close", "example", "--check")
        self.assertIsNone(check["revisions"]["accepted_delta"])
        self.assertIn("differs from the accepted handoff", " ".join(check["problems"]))
        self.submit("validator", "block", {"blocker": {"impediment": "missing tool", "owner": "host",
                                                       "resume_when": "installed"}})
        self.assertIn("no sealed acceptance", self.problems("close", "example", "--check"))

    def test_close_cannot_infer_acceptance_from_the_live_delta(self):
        self.handoff_ready()
        close = ("close", "example")
        missing = self.run_cli(*close, "--check")
        self.assertFalse(missing["ready"])
        self.assertIsNone(missing["revisions"]["accepted_delta"])
        self.assertIn("No validator verification", " ".join(missing["problems"]))
        self.assertFalse((self.folder / "workflow-policy.json").exists())
        self.assertFalse((self.folder / "validation.md").exists())
        self.assertIsNone(self.run_cli(*close, "--apply")["closed"])
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        self.submit("validator", "revise", {"findings": [{"id": "EX-VAL-01", "evidence": "failure"}]})
        revised = self.run_cli(*close, "--check")
        self.assertFalse(revised["checks"]["functional_accepted"])
        self.assertEqual(revised["checks"]["open_findings"], 1)
        self.assertIsNone(revised["revisions"]["accepted_delta"])
        self.assertFalse((self.root / ".git/project-workflow/closing.json").exists())

    def test_close_rechecks_candidate_and_visual_requirements_before_applying(self):
        self.handoff_ready()
        self.accept_for_close()
        close = ("close", "example")
        self.assertTrue(self.run_cli(*close, "--check")["ok"])
        (self.root / "app.py").write_text("print('changed')\n")
        changed = self.run_cli(*close, "--apply")
        self.assertIsNone(changed["closed"])
        self.assertFalse(changed["checks"]["final_approval_current"])
        self.assertFalse(changed["checks"]["evidence_current"])
        self.assertTrue(self.folder.exists())
        self.assertFalse((self.root / "docs/specs/example.md").exists())
        self.assertFalse((self.root / ".git/project-workflow/closing.json").exists())
        entries = self.index()
        entries[0]["visual"] = True
        self.index(entries)
        visual = self.run_cli(*close, "--check")
        self.assertFalse(visual["checks"]["visual_accepted"])
        self.assertIn("No visual verification", " ".join(visual["problems"]))

    def test_close_spec_change_requires_current_evidence_and_final_review(self):
        self.handoff_ready()
        spec = self.root / "docs/specs/example.md"
        spec.write_text("# Example\n\n- Prefix: `EX`\n\n## Requirements\n\n### EX-002 — Stop\n\nIt stops.\n\n"
                        "## History\n\n| Date | Source | Change |\n|---|---|---|\n", encoding="utf-8")
        (self.folder / "feature.md").write_text(DELTA.replace("New spec: ", "").replace(
            "- Prefix: `EX`\n- Purpose: Example spec.\n\n", ""), encoding="utf-8")
        self.accept_for_close()
        close = ("close", "example", "--check")
        previous = self.run_cli(*close)["revisions"]
        spec.write_text(spec.read_text(encoding="utf-8").replace("It stops.", "It stops now."), encoding="utf-8")
        changed = self.run_cli(*close)
        self.assertFalse(changed["checks"]["delta_matches"])
        self.assertFalse(changed["checks"]["final_approval_current"])
        self.assertEqual(previous["design"], changed["revisions"]["design"])
        self.assertEqual(previous["accepted_delta"], changed["revisions"]["recorded_delta"])
        self.assertNotEqual(previous["accepted_delta"], changed["revisions"]["current_delta"])
        self.assertIsNone(changed["revisions"]["accepted_delta"])
        self.run_cli("reuse", "example", "--actor", "validator", "--reason", "EX-002 is independent of EX-001")
        reused = self.run_cli(*close)
        self.assertEqual(reused["reused"], ["validator"])
        self.assertEqual(reused["revisions"]["accepted_delta"], changed["revisions"]["current_delta"])
        self.assertFalse(reused["ok"])
        self.approve_for_close()
        self.assertTrue(self.run_cli(*close)["ok"])

    def test_an_adjustment_that_changes_no_requirement_checks_verifies_and_closes(self):
        self.handoff_ready()
        (self.folder / "feature.md").write_text(
            "# Example\n\n## Client Summary\n\n- El botón es rojo.\n\n## Delta\n\nNo requirement changes: a "
            "presentation adjustment.\n", encoding="utf-8")
        (self.folder / "verification-plan.json").unlink()
        self.assertEqual(self.run_cli("check-delta", "example")["specs"], {})
        self.run_cli("revision", "example", "--confirm", self.run_cli("revision", "example")["revision"])
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        self.submit("validator", "accept", {"criteria": [], "report": "ok"})
        self.approve_for_close()
        self.assertTrue(self.run_cli("close", "example", "--check")["ok"])
        fixed = self.folder / "defects.json"
        fixed.write_text('{"fixed_defects": {}}', encoding="utf-8")
        self.assertTrue(self.run_cli("close", "example", "--check", "--input", str(fixed))["ok"])
        fixed.unlink()
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        source = Path(outside.name) / "close.json"
        source.write_text(json.dumps({"validation": (self.folder / "validation.md").read_text(encoding="utf-8")}))
        self.commit("Implementation")
        revision = self.run_cli("check-delta", "example")["revision"]
        applied = self.run_cli("close", "example", "--approved-revision", revision, "--input", str(source), "--apply",
                               "--board-approved")
        self.assertEqual((applied["closed"], applied["specs"]), ("example", []))

    def test_manual_scenarios_and_deferred_items_close_into_the_pending_doc(self):
        self.handoff_ready()
        plan = json.loads((self.folder / "verification-plan.json").read_text(encoding="utf-8"))
        plan["scenarios"].append({"id": "EX-001-deploy", "mode": "manual", "entry": "deployed app", "data": "none",
                                  "expected": "the banner shows", "environment": "staging"})
        plan["scenarios"].append({**plan["scenarios"][-1], "id": "EX-001-device", "environment": "device"})
        (self.folder / "verification-plan.json").write_text(json.dumps(plan), encoding="utf-8")
        self.submit("validator", "revise", {"findings": [{"id": "EX-VAL-01", "evidence": "copy unclear"}]})
        # A deferral without the user's approval is recorded as given, and the problem says what it lacks.
        self.assertIn("no --approval", self.problems("handoff", "defer", "example", "--item", "functional:EX-VAL-01",
                                                     "--reason", "copy review"))
        self.assertEqual(self.ledger()["findings"]["functional:EX-VAL-01"]["deferred"]["approval"], "")
        self.assertIn("not a manual scenario", self.run_cli(
            "handoff", "defer", "example", "--item", "manual:EX-001-run", "--approval", "user", "--reason", "x",
            fails=True))
        for item, reason in (("functional:EX-VAL-01", "copy review with marketing"),
                             ("manual:EX-001-deploy", "only checkable on staging")):
            self.run_cli("handoff", "defer", "example", "--item", item, "--approval", "user on the board, 2026-12-09",
                         "--reason", reason)
        self.assertEqual(self.ledger()["findings"]["functional:EX-VAL-01"]["state"], "deferred")
        # The ledger's lock lives in the Git directory: it never enters the feature's commit or archive.
        self.assertFalse((self.folder / "handoff-ledger.json.lock").exists())
        self.assertTrue(self.run_cli("verify-handoff", "example", "--actor", "validator")["passed"])
        self.submit("validator", "accept", {"criteria": [{"id": "EX-001-run", "result": "exit 0"}], "report": "ok"})
        evidence = self.run_cli("check-evidence", "example")
        self.assertEqual(evidence["manual"], ["EX-001-deploy", "EX-001-device"])
        self.assertEqual([item["key"] for item in evidence["deferred"]],
                         ["functional:EX-VAL-01", "manual:EX-001-deploy"])
        self.assertEqual(self.run_cli("brief", "example")["findings"]["open"], [])
        revision = self.run_cli("check-delta", "example")["revision"]
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        source = Path(outside.name) / "close.json"
        source.write_text(json.dumps({"validation": (self.folder / "validation.md").read_text(encoding="utf-8")}))
        # An orchestrator on the board ran policy, which only a session approves: the board's approval closes it.
        self.run_cli("policy", "example")
        self.commit("Implementation")
        close = ("close", "example", "--approved-revision", revision, "--input", str(source))
        self.assertIn("final approval is not for the current candidate", self.problems(*close, "--check"))
        # The board flag only replaces session approval with the board's explicit inputs.
        implicit = self.run_cli("close", "example", "--apply", "--board-approved")
        self.assertIsNone(implicit["closed"])
        self.assertFalse(implicit["checks"]["final_approval_current"])
        checked = self.run_cli(*close, "--check", "--board-approved")
        self.assertEqual(checked["pending"], ["functional:EX-VAL-01", "manual:EX-001-deploy", "manual:EX-001-device"])
        self.assertIsNone(checked["checks"]["final_approval_current"])
        applied = self.run_cli(*close, "--apply", "--board-approved")
        self.assertEqual((applied["specs"], applied["pending"]), (["docs/specs/example.md"], True))
        summary = (self.folder.parent / "archive/example/feature.md").read_text(encoding="utf-8")
        self.assertIn("manual:EX-001-deploy", summary)
        self.assertIn("functional:EX-VAL-01", summary)
        self.assertIn("1 de 3", summary)
        pending = (self.root / "docs/PENDING.md").read_text(encoding="utf-8")
        self.assertIn("`example` functional:EX-VAL-01: copy review with marketing (approved: user on the board, "
                      "2026-12-09)", pending)
        self.assertEqual(pending.count("manual:EX-001-device:"), 1)
        self.assertIn("device — deployed app (none) → the banner shows", pending)
        self.assertIn("staging — deployed app (none) → the banner shows", pending)
        self.assertIn("`example` manual:EX-001-deploy: only checkable on staging", pending)
        self.assertEqual(self.run_cli("close", "--resume")["closed"], "example")
        self.assertEqual(pending, (self.root / "docs/PENDING.md").read_text(encoding="utf-8"))
        # Before the commit the journal stays: --finish states it and keeps the way to resume.
        early = self.run_cli("close", "--finish")
        self.assertEqual((early["finished"], early["problems"]), (None, ["The close has not been committed"]))
        self.commit("Close")
        self.assertEqual(self.run_cli("close", "--finish")["finished"], "example")

    def test_setup_uses_the_same_task_baseline_in_session_and_on_board(self):
        path = self.root / "ENVIRONMENT.md"
        baseline = "# Environment\n\n## Setup\n\n- Dependencies — `npm ci`\n"
        path.write_text(baseline, encoding="utf-8")
        self.commit("Baseline")
        base = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, text=True).strip()
        principal = subprocess.check_output(["git", "branch", "--show-current"], cwd=self.root, text=True).strip()
        for host, reference in [("session", base), ("board", principal)]:
            with self.subTest(host=host):
                if host == "board":
                    subprocess.run(["git", "checkout", "-qb", "feature/example"], cwd=self.root, check=True)
                path.write_text(baseline + "- Browser — `npx playwright install chromium`\n", encoding="utf-8")
                env = dict(os.environ, PROJECT_WORKFLOW_BASE=reference)
                brief = self.run_cli("brief", "example", env=env)
                self.assertEqual(brief["setup"], ["npm ci"])
                self.assertEqual(brief["setup_added"], ["npx playwright install chromium"])
                install = ("decide", "example", "--kind", "install", "--trigger", "Missing prerequisite", "--choice")
                self.assertEqual(self.run_cli(*install, "npm ci", env=env)["authorized"], "setup")
                added = self.run_cli(*install, "npx playwright install chromium", env=env)
                self.assertIsNone(added["authorized"])
                self.assertTrue(added["problems"])

    def test_decisions_are_chained_and_brief_resumes_the_feature(self):
        (self.root / "ENVIRONMENT.md").write_text(
            "# Environment\n\n## Required\n\n## Setup\n\n- Playwright browsers — `npx playwright install chromium`\n",
            encoding="utf-8")
        self.assertIn("trigger", self.run_cli("decide", "example", "--kind", "retry", "--trigger", " ",
                                              "--choice", "x", fails=True))
        first = self.run_cli("decide", "example", "--kind", "install", "--trigger", "Playwright browsers missing",
                             "--choice", "ran the Setup command", "--evidence", "npx playwright install chromium")
        second = self.run_cli("decide", "example", "--kind", "baseline", "--trigger", "test_old fails",
                              "--choice", "accepted as known failure")
        self.assertEqual((first["recorded"], second["recorded"]), (1, 2))
        # Who allowed an install is a fact: a Setup command already listed, the user's answer, or no one.
        self.assertEqual((first["authorized"], "problems" in first), ("setup", False))
        unallowed = self.run_cli("decide", "example", "--kind", "install", "--trigger", "Playwright missing",
                                 "--choice", "downloaded the wheels from PyPI into /tmp")
        self.assertIsNone(unallowed["authorized"])
        self.assertIn("did not allow it", unallowed["problems"][0])
        allowed = self.run_cli("decide", "example", "--kind", "install", "--trigger", "Playwright missing",
                               "--choice", "pip install --user playwright", "--approval", "Sí, instálalo")
        self.assertEqual(allowed["authorized"], "user")
        rows = [json.loads(line) for line in (self.folder / "decisions.jsonl").read_text().splitlines()]
        self.assertEqual(rows[1]["previous"], rows[0]["seal"])
        self.assertEqual([row.get("authorized") for row in rows], ["setup", None, None, "user"])
        brief = self.run_cli("brief", "example")
        self.assertEqual([item["kind"] for item in brief["decisions"]], ["install", "baseline", "install", "install"])
        self.assertEqual(brief["setup"], ["npx playwright install chromium"])
        self.assertEqual((brief["state"]["delta"], brief["state"]["plan"]), (False, False))
        self.assertNotIn("next", brief)
        self.assertFalse((self.folder / "workflow-policy.json").exists())

    def test_stage_plan_root_files(self):
        names = ["Dockerfile", ".dockerignore", ".gitignore", ".env.example", "Justfile"]
        (self.folder / "plan.md").write_text("## Expected File Changes\n" + "".join(f"- `./{n}`\n" for n in names)
                                            + "## Notes\n`.env`\n")
        for name in names + [".env", "forgotten.py", "debug.log"]:
            (self.root / name).write_text("x\n")
        result = self.run_cli("stage-plan", "example")
        self.assertEqual(sorted(names), result["writes"])
        self.assertTrue(set(names) <= set(result["stage"]))
        self.assertEqual(result["suspect"], ["forgotten.py"])
        self.assertIn(".env", result["unrelated"])

    def test_stage_plan_leaves_unrelated_untracked_folders_out(self):
        (self.root / "src").mkdir()
        (self.root / "src/app.py").write_text("x = 1\n")
        self.commit("Source")
        (self.folder / "plan.md").write_text("# Plan\n\n- Add `lib/newmod/` with the parser.\n")
        for name in ("src/new.py", "docs/features/example/notes.md", "lib/newmod/parse.py", "reports/out.html",
                     "debug.log"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x\n")
        (self.root / "src/app.py").write_text("x = 2\n")
        result = self.run_cli("stage-plan", "example")
        self.assertEqual(sorted(result["stage"]), ["docs/features/example/notes.md", "docs/features/example/plan.md",
                                                   "lib/newmod/parse.py", "src/new.py"])
        self.assertEqual(result["unrelated"], ["debug.log", "reports/"])
        self.assertTrue(result["tracked_changes"])

    def test_cli_reference_lists_every_command_and_option(self):
        reference = (CLI.parents[1] / "references/cli.md").read_text(encoding="utf-8")
        rows = {line.split("`")[1]: line for line in reference.splitlines() if line.startswith("| `")}
        usage = subprocess.run([sys.executable, CLI, "--help"], capture_output=True, text=True, check=True).stdout
        commands = re.search(r"\{([a-z,-]+)\}", usage).group(1).split(",")
        self.assertEqual(sorted(rows), sorted(commands))
        for command in commands:
            text = subprocess.run([sys.executable, CLI, command, "--help"], capture_output=True, text=True,
                                  check=True).stdout.split("\n\n")[0]
            for option in set(re.findall(r"--[a-z][a-z-]*", text)) - {"--help"}:
                self.assertIn(option, rows[command], command)



ATTEMPT_RUNNER = """
import sys, time, types, importlib.util
spec = importlib.util.spec_from_file_location("wf", sys.argv[1])
wf = importlib.util.module_from_spec(spec); spec.loader.exec_module(wf)
import os; os.chdir(sys.argv[2])
mode = sys.argv[3]
def run(args, steps):
    if mode == "keyboard": raise KeyboardInterrupt
    if mode == "exit": raise SystemExit(3)
    if mode == "fail":
        steps["gate"] = {"tree": "t", "outcome": "fail", "seconds": 4, "failures": ["a.T.test_x"]}
        raise ValueError("boom")
    time.sleep(float(mode))
    return dict(tree="t", revision="r", plan="p", environment_key="host", prototype=None,
                partial=False, dumps={}, known_failures=[])
wf.run_verification = run
wf.verify_handoff(types.SimpleNamespace(id="example", actor="implementer", partial=False, fresh=False))
"""


class EnvironmentKeyTest(unittest.TestCase):
    def test_resource_capacity_crosses_checkout_and_temp_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            env = dict(os.environ, WORKFLOW_RESOURCE_DIR=folder, WORKFLOW_BROWSER_LIMIT="1")
            probe = ("import sys; sys.path.insert(0,sys.argv[1]); import workflow as wf\n"
                     "with wf.resource_slot('browser', 0):\n"
                     "    with wf.resource_slot('browser', 0): print('ready', flush=True)\n")
            command = [sys.executable, "-B", "-c", probe, str(CLI.parent)]
            with subprocess.Popen([*command[:3], probe + "    input()\n", command[-1]], env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as holder:
                try:
                    self.assertEqual(holder.stdout.readline().strip(), "ready")
                    blocked = subprocess.run(command, env=env, cwd=folder, capture_output=True, text=True)
                    self.assertIn("Timed out waiting for browser capacity", blocked.stderr)
                    subprocess.run(command, env=dict(env, WORKFLOW_BROWSER_LIMIT="2"), check=True, capture_output=True)
                finally:
                    holder.communicate("\n", timeout=5)
            subprocess.run(command, env=env, check=True, capture_output=True)

    def test_key_ignores_the_login_shell(self):
        # An agent's shell sets SHELL and the board's service does not: both must compute the same key.
        import importlib.util
        loader = importlib.util.spec_from_file_location("workflow_key", CLI)
        workflow = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(workflow)
        host = {"present": [{"tool": "python", "path": sys.executable, "version": "3"}]}
        # BASH_ENV runs before every gate command: editing it at the same path is another environment.
        with tempfile.TemporaryDirectory() as folder:
            bash_env = Path(folder) / "env.sh"
            bash_env.write_text("export A=1\n", encoding="utf-8")
            previous_env = os.environ.get("BASH_ENV")
            os.environ["BASH_ENV"] = str(bash_env)
            try:
                first = workflow.environment_key(host, sys.executable)
                bash_env.write_text("export A=2\n", encoding="utf-8")
                self.assertNotEqual(workflow.environment_key(host, sys.executable), first)
            finally:
                os.environ.pop("BASH_ENV")
                if previous_env is not None:
                    os.environ["BASH_ENV"] = previous_env
        previous = os.environ.pop("SHELL", None)
        try:
            without = workflow.environment_key(host, sys.executable)
            os.environ["SHELL"] = "/bin/bash"
            self.assertEqual(workflow.environment_key(host, sys.executable), without)
        finally:
            os.environ.pop("SHELL", None)
            if previous is not None:
                os.environ["SHELL"] = previous


class AttemptsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "docs/features/example"
        self.folder.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def spawn(self, mode):
        return subprocess.Popen([sys.executable, "-c", ATTEMPT_RUNNER, str(CLI), str(self.root), mode],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def attempts(self, *extra):
        result = subprocess.run([sys.executable, str(CLI), "--root", str(self.root), "attempts", "example", *extra],
                                capture_output=True, encoding="utf-8", check=True)
        return json.loads(result.stdout)

    def events(self):
        return [json.loads(line) for line in
                (self.folder / "verification-attempts.jsonl").read_text(encoding="utf-8").splitlines()]

    def test_legacy_records_are_normalized_and_migrated_on_first_write(self):
        legacy = [{"actor": "implementer", "started": 1.0, "partial": False, "passed": True, "tree": "a"},
                  {"actor": "validator", "started": 2.0, "partial": False, "passed": False, "error": "ValueError"},
                  {"actor": "implementer", "started": 3.0, "partial": False}]
        original = json.dumps(legacy)
        (self.folder / "verification-attempts.json").write_text(original, encoding="utf-8")
        expected = ["passed", "failed", "interrupted"]
        self.assertEqual([row["outcome"] for row in self.attempts()], expected)
        self.assertEqual([row["started"] for row in self.attempts("--since", "2")], [2.0, 3.0])
        self.assertEqual(self.spawn("0").wait(), 0)
        self.assertFalse((self.folder / "verification-attempts.json").exists())
        self.assertEqual((self.folder / "verification-attempts.json.v1").read_text(encoding="utf-8"), original)
        self.assertEqual([row["outcome"] for row in self.attempts()], [*expected, "passed"])
        self.assertTrue(all(event["schema"] == 2 for event in self.events()))

    def test_interruptions_are_recorded_as_cancelled(self):
        for mode, code in (("keyboard", -signal.SIGINT), ("exit", 3), ("fail", 1)):
            self.assertEqual(self.spawn(mode).wait(), code)
        rows = self.attempts()
        self.assertEqual([(row["outcome"], row["error"]) for row in rows],
                         [("cancelled", "KeyboardInterrupt"), ("cancelled", "SystemExit"), ("failed", "ValueError")])
        self.assertEqual([event["event"] for event in self.events()], ["started", "finished"] * 3)
        self.assertEqual((rows[2]["cause"], rows[2]["steps"]["gate"]["seconds"]), ("boom", 4))

    def test_a_test_that_fails_in_only_some_runs_of_a_tree_is_unstable(self):
        lines = []
        for number, failures in enumerate((["a.T.test_x", "b.T.test_y"], ["a.T.test_x"])):
            lines += [{"schema": 2, "attempt": str(number), "actor": "validator", "event": "started",
                       "started": float(number)},
                      {"schema": 2, "attempt": str(number), "event": "finished", "outcome": "failed", "ended": 1.0,
                       "steps": {"gate": {"tree": "t", "outcome": "fail", "failures": failures}}}]
        (self.folder / "verification-attempts.jsonl").write_text(
            "".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        self.assertEqual([row.get("unstable") for row in self.attempts()], [["b.T.test_y"]] * 2)

    def wait_started(self, count):
        path = self.folder / "verification-attempts.jsonl"
        deadline = time.time() + 10
        while time.time() < deadline:
            if path.exists() and path.read_text(encoding="utf-8").count('"event": "started"') >= count:
                return
            time.sleep(0.05)
        self.fail("attempt never started")

    def test_signals_cancel_and_kill_leaves_interrupted(self):
        for count, sig in enumerate((signal.SIGTERM, signal.SIGINT), 1):
            process = self.spawn("30")
            self.wait_started(count)
            process.send_signal(sig)
            process.wait(10)
        process = self.spawn("30")
        self.wait_started(3)
        process.kill()
        process.wait(10)
        self.assertEqual([row["outcome"] for row in self.attempts()], ["cancelled", "cancelled", "interrupted"])

    def test_concurrent_handoffs_keep_every_attempt(self):
        (self.folder / "verification-attempts.json").write_text(
            json.dumps([{"actor": "implementer", "started": 1.0, "passed": True}]), encoding="utf-8")
        processes = [self.spawn("0.2") for _ in range(8)]
        self.assertEqual([process.wait(30) for process in processes], [0] * 8)
        rows = self.attempts()
        self.assertEqual(len(rows), 9)
        self.assertTrue(all(row["outcome"] == "passed" for row in rows))
        self.assertEqual(len(self.events()), 17)
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()), ["verification-attempts.json.v1",
                                                                                "verification-attempts.jsonl"])

if __name__ == "__main__":
    unittest.main()
