import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPT = (Path(__file__).resolve().parents[1]
          / "plugins/project-workflow/skills/feature-flow/scripts/github-review.py")
spec = importlib.util.spec_from_file_location("github_review", SCRIPT)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


def entry(ident, status="draft"):
    return dict(id=ident, title=ident, areas=[], depends_on=[], status=status,
                path=f"docs/features/{ident}", created="2026-01-01", closed=None)


class ReviewTest(unittest.TestCase):
    def test_feature_revisions_and_close(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.run_feature(Path(temporary))

    def run_feature(self, temporary):
        root = temporary / "project"
        root.mkdir()

        def git(*args):
            return review.command("git", *args, cwd=root)

        git("init", "--initial-branch=main")
        git("config", "user.name", "Integration Test")
        git("config", "user.email", "test@example.invalid")
        for ident in ("example", "other"):
            folder = root / "docs/features" / ident
            folder.mkdir(parents=True)
            (folder / "feature.md").write_text("# Draft\n", encoding="utf-8")
            (folder / "progress.md").write_text("# Progress\n", encoding="utf-8")
        (root / review.INDEX).write_text(json.dumps([entry("example"), entry("other")]), encoding="utf-8")
        git("add", ".")
        git("commit", "-m", "docs(features): add two drafts")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        opts = SimpleNamespace(repo="test/repo", base="main", reviewer=["owner"],
                               worktrees=temporary / "worktrees", auto_merge=True)
        with patch.object(review.Path, "cwd", return_value=root):
            runner = review.Runner(opts)
        real_git = runner.git
        pushed = {}
        def mock_git(*args, cwd=None):
            if args[0] == "fetch":
                return ""
            if args[0] == "push":
                head, ref = args[2].split(":refs/heads/")
                pushed[ref] = head
                return ""
            return real_git(*args, cwd=cwd)
        runner.git = mock_git
        runner.start("example")
        runner.start("other")

        comments, reviews = [], []
        remote = dict(state="open", merged=False, draft=True, mergeable_state="clean",
                      html_url="https://github.com/test/repo/pull/1", base={"ref":"main"},
                      head={"ref":"codex/feature-example", "repo":{"full_name":"test/repo"}})

        def api(suffix, paginate=False):
            if "?" in suffix:
                return []
            if suffix == "pulls/1":
                remote["head"]["sha"] = pushed[remote["head"]["ref"]]
                return remote
            if suffix.endswith("/reviews/4/comments"):
                return [{"path":"app.txt", "line":1, "body":"Ajusta este texto"}]
            return reviews if suffix.endswith("/reviews") else comments

        def pr(state, action, *options, stdin=None):
            if action == "ready":
                remote["draft"] = bool(options)
            if action == "merge":
                self.assertEqual(options[2], state["head"])
                remote.update(merged=True, state="closed")

        runner.gh = lambda *args, **kwargs: remote["html_url"]
        runner.api, runner.pr = api, pr

        def agent(state, action, feedback):
            path = Path(state["path"])
            folder = path / "docs/features/example"
            status = "design"
            if action == "plan":
                (folder / "feature.md").write_text(
                    "# Example\n\n## Delta\n\n### New spec: `docs/specs/example.md`\n\n"
                    "- Prefix: `EX`\n- Purpose: Example spec.\n\n#### Added\n\n"
                    "##### EX-001 — Example behavior\n\nThe system runs.\n\n"
                    "- **Scenario: Run**\n  - Given a user\n  - When they start\n"
                    "  - Then the system runs\n", encoding="utf-8")
            elif action == "design:revise":
                (folder / "progress.md").write_text(feedback + "\n", encoding="utf-8")
            elif action == "design:approve":
                digest = json.loads(runner.workflow(path, "revision", "example"))["revision"]
                runner.workflow(path, "revision", "example", "--confirm", digest)
                (path / "app.txt").write_text("initial", encoding="utf-8")
                (folder / "validation.md").write_text("- Verdict: accept\n", encoding="utf-8")
                (path / review.INDEX).write_text(json.dumps([entry("example", "implemented"), entry("other")]),
                                                encoding="utf-8")
                status = "implementation"
            elif action == "implementation:revise":
                self.assertIn("Ajusta este texto", feedback)
                (path / "app.txt").write_text("revised", encoding="utf-8")
                status = "implementation"
            elif action == "implementation:approve":
                (folder / "progress.md").write_text("Approved implementation\n", encoding="utf-8")
                status = "integration"
            return dict(stage=status, summary="Vista revisable", subject="feat(app): add feature")

        runner.agent = agent

        def state(ident="example"):
            return json.loads((runner.store / (ident + ".json")).read_text(encoding="utf-8"))

        def submit(action, head, feedback="", login="owner"):
            ident = len(comments) + 1
            comments.append(dict(id=ident, user={"login":login}, body=f"/workflow {action} {head}{feedback}",
                                 created_at=f"2026-01-01T00:00:{ident:02}Z"))
            runner.tick(state())

        runner.tick(state())
        original = state()["head"]
        self.assertNotEqual(state()["path"], state("other")["path"])
        submit("approve", original, login="outsider")
        self.assertEqual(state()["head"], original)
        submit("revise", original, "\nAjusta el boceto")
        proposal = state()["head"]
        self.assertNotEqual(proposal, original)
        submit("approve", original)
        self.assertEqual(state()["stage"], "design")
        submit("approve", proposal)
        implementation = state()["head"]
        self.assertEqual(state()["stage"], "implementation")
        self.assertTrue(remote["draft"])
        reviews.append(dict(state="CHANGES_REQUESTED", commit_id=implementation, id=4,
                            user={"login":"owner"}, submitted_at="2026-01-01T00:00:10Z", body="Ajustes"))
        runner.tick(state())
        updated = state()["head"]
        self.assertNotEqual(updated, implementation)
        submit("approve", updated)
        final = state()
        self.assertEqual(final["stage"], "integration")
        self.assertFalse(remote["draft"])
        self.assertTrue((Path(final["path"]) / "docs/specs/example.md").is_file())
        self.assertEqual((Path(final["path"]) / "app.txt").read_text(), "revised")
        runner.integrate({})
        runner.tick(state())
        self.assertEqual(state()["stage"], "merged")
        self.assertEqual(state("other")["stage"], "new")

    def test_index_merges_independent_entries_and_blocks_same_entry(self):
        base = [entry("first"), entry("second")]
        local = [entry("first", "implemented"), entry("second")]
        remote = [entry("first"), entry("second", "done")]
        self.assertEqual(review.merge_index(base, local, remote), [local[0], remote[1]])
        with self.assertRaises(review.WorkflowError):
            review.merge_index(base, local, [entry("first", "done"), entry("second")])

    def test_executors_return_the_result_object(self):
        result = {"stage": "design", "summary": "Resumen {x}", "subject": "feat(x): add y"}
        text = f'Done.\n```json\n{json.dumps(result)}\n```\n'
        self.assertEqual(review.parse_result(text), result)
        with self.assertRaises(review.WorkflowError):
            review.parse_result('{"stage": "design"}')
        outputs = {
            "claude": json.dumps({"is_error": False, "result": "", "structured_output": result}),
            "opencode": text,
        }
        for executor, output in outputs.items():
            with patch.object(review, "command", return_value=output) as command:
                self.assertEqual(review.execute(executor, "prompt", {}, Path("."), 60), result)
                self.assertEqual(command.call_args.args[0], executor)


if __name__ == "__main__":
    unittest.main()
