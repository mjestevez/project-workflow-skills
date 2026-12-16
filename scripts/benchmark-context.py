"""Measure a fixed session itinerary in temporary projects. No model or client telemetry."""
import argparse
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DEFAULT_SKILLS = HERE.parent / "plugins/project-workflow/skills"
FIXTURES = runpy.run_path(str(HERE / "test-workflow.py"))
ROLES = {"flow": "flow", "planner": "delta", "prototyper": "prototyper", "implementer": "implementer",
         "validator": "validator", "visual": "visual-validator"}
CASES = {"copy": ("flow", "planner", "implementer", "validator"),
         "visual": tuple(ROLES), "repair": ("flow", "implementer", "validator")}


# Count the references used by this itinerary, including procedures moved out of SKILL.md.
def references(case, role, skill):
    if case == "visual" and role == "implementer" and b"references/visual-implementation.md" in skill:
        yield "implementer/references/visual-implementation.md"
    if case == "repair" and role == "validator" and b"references/revalidation.md" in skill:
        yield "validator/references/revalidation.md"
    if role == "flow":
        yield "flow/references/orchestrator.md"
    if role == "planner":
        yield "delta/references/feature-templates.md"
    if role == "implementer":
        yield "implementer/references/implementation-rules.md"
    if role == "validator":
        yield "validator/references/validation-rubric.md"
    if case == "visual" and role in ("planner", "prototyper", "implementer", "validator"):
        yield "flow/references/visual-inventory.md"


def write_fixture(test, case, cli):
    test.plan()
    index = test.index()
    index[0].update(visual=case == "visual", status="implemented" if case == "repair" else "specified")
    test.index(index)
    (test.root / "AGENTS.md").write_text("Project exception: never publish from a delegated role.\n", encoding="utf-8")
    (test.root / "ENVIRONMENT.md").write_text(
        "# Environment\n\n## Optional\n\n- `example-runner` — live test runner\n"
        "- `example-linter` — offline lint\n\n## Setup\n\n- Browser — `npx playwright install chromium`\n"
        "- Dependencies — `npm ci`\n\n## Services\n\n- `example-api` — check: `true` — start: `example-api start`\n"
        "\n## Security\n\nUse isolated accounts only.\n\n## Known Issues\n\nKeep the test database isolated.\n",
        encoding="utf-8")
    delta = FIXTURES["DELTA"]
    if case == "copy":
        delta = delta.split("## Delta")[0] + "## Delta\n\nNo requirement changes: copy.\n"
    else:
        test.write_scenarios({"requires": {"tools": ["example-runner"]}}, {"requires": {}})
    if case == "visual":
        test.prototype()
        delta += "\n## Visual states\n\n- `inicio/vacio`\n- `inicio/lleno`\n"
    (test.folder / "feature.md").write_text(delta.replace("## Delta", "## Agreed Scope\n\nScope A.\n\n"
        "## Acceptance Criteria\n\nKeep the saved value.\n\n## Delta"), encoding="utf-8")
    (test.folder / "progress.md").write_text("# Progress\n\n## Decision\n\nKeep the offline fallback.\n", encoding="utf-8")
    if case == "repair":
        report = test.folder / "repair.json"
        report.write_text(json.dumps({"findings": [{"id": "EX-VAL-01", "evidence": "Lost value after retry"}],
                                      "report": "Repair persistence."}), encoding="utf-8")
        cli("handoff", "submit", "example", "--role", "validator", "--outcome", "revise", "--input", str(report))
        report.unlink()


def measure(skills, case):
    test = FIXTURES["WorkflowTest"]()
    test.setUp()

    def cli(*args):
        return subprocess.check_output([sys.executable, str(skills / "feature-flow/scripts/workflow.py"), *args],
                                       cwd=test.root).replace(b"\r\n", b"\n")

    def read(name):
        return (skills / ("feature-" + name)).read_bytes().replace(b"\r\n", b"\n")

    try:
        write_fixture(test, case, cli)
        project = (test.root / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n")
        guide = read("flow/references/orchestrator.md")
        rows = {}
        for role in CASES[case]:
            skill = read(ROLES[role] + "/SKILL.md")
            refs = list(references(case, role, skill))
            if role == "flow" and b"(measurement.md)" in guide:
                refs.append("flow/references/measurement.md")
            if role == "validator" and b"references/coverage.md" in skill:
                refs.append("flow/references/coverage.md")
            instructions = len(project) + len(skill) + sum(len(read(ref)) for ref in refs)
            context = handoff = repeated = b""
            if role == "flow":
                context = re.sub(rb'"at":[0-9.]+', b'"at":1700000000.0000000', cli("brief", "example"))
            elif role != "planner":
                context = cli("context", "example", "--role", role)
                for marker in (b"Use isolated accounts only.", b"Keep the offline fallback.",
                               b"Scope A." if role == "prototyper" else b"Keep the saved value."):
                    if marker not in context:
                        raise ValueError(f"{case}/{role} lost {marker!r}")
                if role in ("validator", "implementer") and case != "copy" and b"EX-001" not in context:
                    raise ValueError("Missing functional requirement")
                if role in ("visual", "implementer") and case == "visual" and b"inicio.lista" not in context:
                    raise ValueError("Missing screen state")
            if role in ("implementer", "validator", "visual"):
                handoff = cli("handoff", "brief", "example", "--role", role)
                if (role in ("validator", "visual") and b"Pass each the `handoff brief` output" in guide
                        and b"Run `handoff brief" in skill):
                    repeated = cli("handoff", "brief", "example", "--role", role)
                    if repeated != handoff:
                        raise ValueError("Fixture changed during handoff")
                if role == "validator" and case != "copy" and json.loads(handoff)["criteria"] != ["EX-1", "EX-2"]:
                    raise ValueError("Missing validation scenarios")
                if case == "repair" and role == "validator" and b"Lost value after retry" not in handoff:
                    raise ValueError("Validator lost the discrepancy")
                if case == "repair" and role == "implementer":
                    present = b"EX-VAL-01" in handoff and b"Lost value after retry" in handoff
                    print("Repair finding in implementer handoff:", present, file=sys.stderr)
                    if skills == DEFAULT_SKILLS and not present:
                        raise ValueError("Implementer lost the repair finding")
            rows[role] = [instructions, len(context), len(handoff), len(repeated), len(refs)]
        return rows
    finally:
        test.doCleanups()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills", type=Path, default=DEFAULT_SKILLS)
    args = parser.parse_args()
    print("| Caso | Rol | Instrucciones | Contexto | Handoff | Repetido | Referencias | Total B |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for case in CASES:
        rows = measure(args.skills.resolve(), case)
        for role, values in rows.items():
            print("| " + " | ".join(map(str, (case, role, *values, sum(values[:4])))) + " |")


if __name__ == "__main__":
    main()
