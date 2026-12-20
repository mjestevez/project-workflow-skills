"""Deterministic project-workflow operations. Run with Python 3.9+."""

import argparse
import contextlib
import hashlib
import fnmatch
import html
import json
import math
import os
import re
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None

BACKGROUND_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
FEATURES = Path("docs/features")
INDEX = FEATURES / "feature_list.json"
ENVIRONMENT = Path("ENVIRONMENT.md")
# Verifications and findings deferred with the user's approval, appended when their feature closes.
PENDING = Path("docs/PENDING.md")
WORKFLOW_MANIFEST = Path(__file__).resolve().parents[1] / "assets" / "workflow.json"
ENVIRONMENT_SECTIONS = {"required": {"required", "obligatorio"}, "optional": {"optional", "opcional"},
                        "services": {"services", "servicios"}, "integration": {"integration", "integración"}}
# Cheap checks without services (format, lint, typecheck, build) that `gate --static` runs before a validator.
STATIC_SECTIONS = {"static checks", "comprobaciones estáticas", "static"}
# Project-local installs (dependencies, browsers) that agents may run without asking the user.
SETUP_SECTIONS = {"setup", "preparación", "preparacion"}
PRESENTATION_SECTIONS = {"presentation", "presentación", "presentacion"}
# Host-wide devices (a simulator, an emulator, a phone) that only one verification at a time may use, from any
# checkout or repository on the host. Each item names one in backticks.
SHARED_SECTIONS = {"shared devices", "dispositivos compartidos"}
ENVIRONMENT_SKELETON = ("# Environment\n\nTools the checks need on every host. The preflight (`gate --preflight`) "
                        "resolves them on each host; keep host-specific paths out.\n\n## Required\n\n"
                        "## Optional\n\n## Setup\n\n## Services\n\n## Static checks\n\n## Known Issues\n")
# The project records the skills version it is migrated to; migrations.md lists what each version changes.
PROJECT_VERSION = Path(".project-workflow.json")
MIGRATIONS = Path(__file__).resolve().parents[2] / "workflow-migrate" / "references" / "migrations.md"
SPECS = Path("docs/specs")
# Review-only artifacts: the prototype and the screenshots die when the feature closes.
# The page that shows the user the final captures, built by `captures` in the screenshots folder.
CAPTURES_PAGE = "captures.html"
REVIEW_ONLY = {"prototype", "screenshots"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
# A prototype is one interactive HTML page bounded to the feature: more screens than this means it draws too much,
# and a page bigger than this costs the implementer and the visual validator too much context to read.
PROTOTYPE_SCREENS = 6
PROTOTYPE_BYTES = 60_000
# Count both reference and app images within the visual review budget.
REVIEW_CAPTURES = 8
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
REQUIREMENT = r"[A-Z][A-Z0-9]*-\d{3,}"
PLAN_LINES = 120
# Every role reads the last progress.md entry in full.
PROGRESS_ENTRY = 1500
# The size check warns only past this, so a plan near the target is not trimmed line by line.
PLAN_LINES_WARN = 150
PHASE_TASKS = 6
PHASES = 4
# progress.md lines that keep the contract confirmed: the user's approval, or a planner amendment of an
# approved delta that does not change the agreed behavior.
APPROVED = "Client summary approved"
AUTO_APPROVED = "Contract confirmed automatically"
AMENDED = "Delta amended without changing the agreed behavior"
STAMP = r"\(\d{4}-\d{2}-\d{2}\): `([a-f0-9]{64})`"
STATUSES = {"draft", "specified", "in_progress", "implemented", "blocked", "done"}
SELECTION = {
    "flow": ("in_progress", "implemented", "specified", "draft"),
    "delta": ("draft",),
    "implementer": ("in_progress", "specified"),
    "validator": ("implemented",),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
    try:
        with temp.open("wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        temp.chmod(mode)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def git(*args):
    result = subprocess.run(["git", *args], capture_output=True, check=True,
                            creationflags=BACKGROUND_FLAGS)
    return result.stdout.decode().strip()


def safe_path(name):
    path = Path(name)
    require(not path.is_absolute() and ".." not in path.parts, f"Invalid path: {name}")
    require(path.absolute() == path.resolve(), f"Symlink path: {name}")
    return path


def feature_path(feature_id, archived=False):
    require(isinstance(feature_id, str) and re.fullmatch(SLUG, feature_id), f"Invalid feature ID: {feature_id}")
    parent = FEATURES / "archive" if archived else FEATURES
    return safe_path(parent / feature_id)


def load_index(path=INDEX, check_folders=False):
    items = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(items, list), "Feature index must be an array")
    entries = {}
    for item in items:
        fields = {"id", "title", "areas", "depends_on", "status", "path", "created", "closed"}
        require(isinstance(item, dict) and fields <= item.keys(), "Incomplete feature index entry")
        ident = item["id"]
        status = item["status"]
        require(isinstance(status, str) and status in STATUSES, f"Invalid status for {ident}")
        folder = feature_path(ident, status == "done")
        require(ident not in entries, f"Duplicate feature: {ident}")
        require(item["path"] == folder.as_posix(), f"Invalid path for {ident}: expected {folder}")
        if status != "done":
            require(not feature_path(ident, True).exists(), f"ID already archived: {ident}")
        require(isinstance(item.get("visual", False), bool), f"Invalid visual for {ident}: use true or false")
        for field in ("areas", "depends_on"):
            values = item[field]
            require(isinstance(values, list) and all(isinstance(value, str) and re.fullmatch(SLUG, value) for value in values),
                    f"Invalid {field} for {ident}")
        if check_folders:
            require(all(safe_path(folder / name).is_file() for name in ("feature.md", "progress.md")),
                    f"Missing feature artifacts: {folder}")
        entries[ident] = item

    visited = set()
    stack = set()

    def visit(ident):
        require(ident in entries, f"Unknown dependency: {ident}")
        require(ident not in stack, f"Dependency cycle involving {ident}")
        if ident in visited:
            return
        stack.add(ident)
        for dependency in entries[ident]["depends_on"]:
            visit(dependency)
        stack.remove(ident)
        visited.add(ident)

    for ident in entries:
        visit(ident)
    validate_initiatives(entries)
    return entries


def validate_initiatives(entries):
    groups = {}
    for ident, entry in entries.items():
        paths = entry.get("writes", [])
        require(isinstance(paths, list) and all(
            isinstance(path, str) and path.strip() == path and path and
            not re.search(r'[\\:*?\[\]\x00-\x1f]', path) and
            all(part not in ("", ".", "..") for part in path.split("/")) for path in paths)
            and len({path.casefold() for path in paths}) == len(paths), f"Invalid writes for {ident}")
        if "initiative" in entry:
            key = entry["initiative"]
            require(isinstance(key, str) and re.fullmatch(SLUG, key) and paths,
                    f"{ident} needs an initiative slug and nonempty writes")
            groups.setdefault(key, []).append(ident)
        else:
            require("initiative_plan" not in entry, f"Missing initiative for {ident}")
    for key, members in groups.items():
        finals = [ident for ident in members if "initiative_plan" in entries[ident]]
        require(len(members) >= 2 and len(finals) == 1, f"{key} needs multiple members and one initiative_plan")
        final = entries[finals[0]]
        require(set(members) - set(finals) <= set(final["depends_on"]), f"{key}: final must depend on every other member")
        plan = final["initiative_plan"]
        require(isinstance(plan, dict) and isinstance(plan.get("goal"), str) and plan["goal"].strip()
                and isinstance(plan.get("shared"), list) and plan["shared"]
                and all(isinstance(item, str) and item.strip() for item in plan["shared"])
                and isinstance(plan.get("checks"), dict) and plan["checks"]
                and all(re.fullmatch(r"[\w.-]+", name) and isinstance(value, str) and value.strip()
                        for name, value in plan["checks"].items()), f"Invalid initiative_plan for {key}")
        require(final["status"] != "done" or not prerequisites(final, entries), f"{key}: unfinished dependencies")


def coordination(entries, entry):
    """Stable approval inputs, independent of status transitions and archive paths."""
    if not entry.get("initiative"):
        return {"writes": entry["writes"]} if entry.get("writes") else {}
    key = entry["initiative"]
    members = {i: {"writes": e["writes"], "depends_on": e["depends_on"]}
               for i, e in entries.items() if e.get("initiative") == key}
    final = next(i for i in members if "initiative_plan" in entries[i])
    return {"initiative": key, "members": members, "final": final, "plan": entries[final]["initiative_plan"]}


def schedule(entries):
    """Advisory waves assuming successful completion, including external dependencies."""
    pending = {i: e for i, e in entries.items() if e["status"] != "done"}
    owners = {}
    for ident, entry in pending.items():
        for path in entry.get("writes", []):
            owners.setdefault(path.casefold(), []).append(ident)
    batches = []
    while pending:
        batch, busy = [], set()
        for ident, entry in pending.items():
            paths = {path.casefold() for path in entry.get("writes", [])}
            if paths.isdisjoint(busy) and not pending.keys() & set(entry["depends_on"]):
                batch.append(ident)
                busy.update(paths)
        batches.append(batch)
        for ident in batch:
            del pending[ident]
    return {"overlaps": {path: ids for path, ids in owners.items() if len(ids) > 1}, "batches": batches}


def prerequisites(entry, entries):
    return [ident for ident in entry["depends_on"] if entries[ident]["status"] != "done"]


def select(args):
    if args.role == "flow":
        recovery = journal_path()
        if recovery.exists():
            # An interrupted close is a fact: the caller decides whether to resume it before anything else.
            pending = json.loads(recovery.read_bytes())["id"]
            if not args.id or args.id == pending:
                return {"resume_close": pending}
            return {**selected(args), "resume_close": pending}
    return selected(args)


def selected(args):
    entries = load_index()
    if args.id:
        require(args.id in entries, f"Unknown feature: {args.id}")
        item = entries[args.id]
        result = {"feature": item, "waiting_on": prerequisites(item, entries)}
        if info := coordination(entries, item):
            result["coordination"] = info
        if args.role == "flow":
            result["state"] = feature_state(item)
        return result
    ready = []
    waiting = {}
    for status in SELECTION[args.role]:
        for ident, entry in entries.items():
            if entry["status"] != status:
                continue
            missing = prerequisites(entry, entries) if status in {"draft", "specified"} or entry.get("initiative") else []
            if missing:
                waiting[ident] = missing
            else:
                ready.append(entry)
    result = {"feature": ready[0] if ready else None}
    if ready and (info := coordination(entries, ready[0])):
        result["coordination"] = info
    if args.role == "flow" and ready:
        result["state"] = feature_state(ready[0])
    if args.all:
        result["ready"] = [entry["id"] for entry in ready]
    if waiting:
        result["waiting_on"] = waiting if args.all or not ready else list(waiting)
    blocked = [ident for ident, entry in entries.items() if entry["status"] == "blocked"]
    if blocked:
        result["blocked"] = blocked
    return result


def check_index(args):
    entries = load_index(args.candidate or INDEX, args.folders)
    result = {"features": len(entries)}
    if any(e.get("writes") for e in entries.values()):
        result.update(schedule(entries))
        result["initiatives"] = {e["initiative"]: coordination(entries, e) for e in entries.values()
                                 if "initiative_plan" in e}
    if args.dependents:
        require(args.dependents in entries, f"Unknown feature: {args.dependents}")
        result["dependents"] = [ident for ident, entry in entries.items() if args.dependents in entry["depends_on"]]
    return result


def sections(text, level):
    """Split Markdown headings of one level, ignoring fenced examples."""
    headings = []
    fence = None
    for line in re.finditer(r".*(?:\n|$)", text):
        value = line.group().rstrip("\n")
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", value)
        if marker:
            run, tail = marker.groups()
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not tail.strip():
                fence = None
            continue
        if fence:
            continue
        heading = re.fullmatch(rf" {{0,3}}#{{{level}}}[ \t]+(.+?)\s*", value)
        if heading:
            headings.append((heading[1], line.start(), line.end()))
    return [(title, start, body, headings[index + 1][1] if index + 1 < len(headings) else len(text))
            for index, (title, start, body) in enumerate(headings)]


def heading_section(text, *titles):
    accepted = {title.casefold() for title in titles}
    matches = [section for section in sections(text, 2) if section[0].casefold() in accepted]
    require(len(matches) == 1, f"Expected one section: {' or '.join(titles)}")
    return matches[0]


def parse_delta(text):
    _, _, start, end = heading_section(text, "Delta")
    delta = text[start:end]
    areas = {}
    for title, _, body, stop in sections(delta, 3):
        match = re.fullmatch(rf"(New spec:\s*)?`(docs/specs/({SLUG})\.md)`", title, re.I)
        require(match, f"Unsupported delta heading: {title}")
        is_new, name, _ = match.groups()
        content = delta[body:stop]
        operations = sections(content, 4)
        metadata = content[:operations[0][1]] if operations else content
        prefix = re.search(r"^[-*]\s+Prefix:\s*`?([A-Z][A-Z0-9]*)`?\s*$", metadata, re.M)
        purpose = re.search(r"^[-*]\s+Purpose:[ \t]*(.+)$", metadata, re.M)
        changes = {}
        seen_operations = set()
        for operation, _, begin, finish in operations:
            operation = operation.casefold()
            require(operation in {"added", "modified", "removed"} and operation not in seen_operations,
                    f"Invalid operation in {name}: {operation}")
            seen_operations.add(operation)
            block = content[begin:finish]
            if operation == "removed":
                lines = [line for line in block.splitlines() if line.strip()]
                requirements = []
                for line in lines:
                    item = re.match(rf"^[-*]\s+`?({REQUIREMENT})`?(?:\s|$)", line)
                    require(item, f"Invalid removal in {name}: {line}")
                    requirements.append((item[1], ""))
            else:
                requirements = []
                parts = sections(block, 5)
                require(parts and not block[:parts[0][1]].strip(), f"Invalid {operation} block in {name}")
                for requirement, _, req_start, req_end in parts:
                    item = re.fullmatch(rf"({REQUIREMENT})(?:\s+[—–-]\s+.+)", requirement)
                    require(item, f"Invalid requirement heading: {requirement}")
                    value = block[req_start:req_end].strip("\n")
                    value = re.sub(r"^>\s*Change:[^\n]*\n(?:[ \t]*\n)?", "", value.lstrip("\n"), count=1)
                    requirements.append((item[1], f"### {requirement}\n\n{value.strip()}"))
            require(requirements, f"Empty {operation} block in {name}")
            for ident, replacement in requirements:
                require(ident not in changes, f"Duplicate requirement in delta: {ident}")
                changes[ident] = (operation, replacement)
        if is_new:
            require(prefix and purpose, f"New spec needs Prefix and Purpose: {name}")
        metadata = (prefix[1], purpose[1]) if is_new else (None, None)
        if name in areas:
            old_prefix, old_purpose, previous = areas[name]
            require(bool(old_prefix) != bool(is_new) and not (previous and changes),
                    f"Duplicate delta area: {name}")
            metadata = metadata if is_new else (old_prefix, old_purpose)
            changes = changes or previous
        areas[name] = (*metadata, changes)
    for name, (prefix, _, changes) in areas.items():
        require(changes, f"No operations in {name}")
        require(not prefix or all(operation == "added" for operation, _ in changes.values()),
                f"New spec only accepts Added requirements: {name}")
    # A delta with no spec operations is an adjustment that changes no requirement (style, copy, configuration):
    # closing it leaves the specs as they are.
    return areas


SCENARIO = re.compile(r"^[-*]\s+\*\*Scenario:\s*(.+?)\*\*\s*$")
REMOVED_SCENARIO = re.compile(r"^[-*]\s+Removed scenario:\s*(.+?)\s*$", re.I)
UNCHANGED_SCENARIOS = re.compile(r"^[-*]\s+Unchanged scenarios?:\s*(.+?)\s*$", re.I)
# The Tests line older specs carry: test names cite their requirement instead, and the close drops it.
TESTS = re.compile(r"^[-*]\s+(?:Tests|Pruebas):", re.I)


def requirement_parts(text):
    """A requirement's heading, its statement and its top-level list items (scenarios, Tests, removals)."""
    heading, _, rest = text.strip("\n").partition("\n")
    statement, items = [], []
    for line in rest.splitlines():
        if re.match(r"^[-*]\s", line):
            items.append([line])
        elif items:
            items[-1].append(line)
        else:
            statement.append(line)
    return heading.strip(), "\n".join(statement).strip(), ["\n".join(item).rstrip() for item in items]


def merge_requirement(current, change):
    """A modified requirement: the delta's heading, its statement if it gives one, and the current scenarios with
    those the delta changes replaced, those it removes dropped and its new ones appended. Every current scenario must
    be named as changed, removed or unchanged, so a renamed or forgotten scenario never survives by accident."""
    _, statement, items = requirement_parts(current)
    heading, new_statement, changes = requirement_parts(change)
    first = lambda item: item.splitlines()[0]
    removed = [match[1] for item in changes if (match := REMOVED_SCENARIO.match(first(item)))]
    unchanged = [name.strip() for item in changes if (match := UNCHANGED_SCENARIOS.match(first(item)))
                 for name in match[1].split(";") if name.strip()]
    named = {match[1]: item for item in changes if (match := SCENARIO.match(first(item)))}
    others = [item for item in changes if not any(pattern.match(first(item)) for pattern in
                                                  (SCENARIO, REMOVED_SCENARIO, UNCHANGED_SCENARIOS, TESTS))]
    present = [match[1] for item in items if (match := SCENARIO.match(first(item)))]
    ident = heading.split()[1] if len(heading.split()) > 1 else heading
    for name in removed + unchanged:
        require(name in present, f"{ident} names a scenario it does not have: {name}")
    for name in present:
        marks = (name in named) + removed.count(name) + unchanged.count(name)
        require(marks == 1, f"{ident} must name its scenario once, as changed, removed or unchanged: {name}")
    merged = []
    for item in items:
        match = SCENARIO.match(first(item))
        if TESTS.match(item) or (match and match[1] in removed):
            continue
        merged.append(named.pop(match[1]) if match and match[1] in named else item)
    merged += list(named.values()) + [item for item in others if item not in merged]
    body = "\n\n".join(part for part in (new_statement or statement, "\n".join(merged)) if part)
    return f"{heading}\n\n{body}"


def spec_requirements(text):
    _, _, begin, end = heading_section(text, "Requirements", "Requisitos")
    body = text[begin:end]
    parts = sections(body, 3)
    requirements = {}
    for title, start, _, finish in parts:
        match = re.match(rf"^({REQUIREMENT})(?=\s|$)", title)
        require(match and match[1] not in requirements, f"Invalid or duplicate spec requirement: {title}")
        requirements[match[1]] = body[start:finish].rstrip()
    lead = body[:parts[0][1]] if parts else body
    return begin, end, lead, requirements


def reserved_ids(exclude=None):
    names = [*SPECS.glob("*.md"), *FEATURES.glob("*/feature.md"),
             *(FEATURES / "archive").glob("*/feature.md")]
    ids = set()
    for candidate in names:
        if candidate == exclude:
            continue
        content = safe_path(candidate).read_text(encoding="utf-8")
        # Count historical references too, including removed IDs in History.
        ids.update(re.findall(rf"\b{REQUIREMENT}\b", content))
    return ids


def read_bytes(path):
    return path.read_bytes() if path.exists() else None


def read_text(path):
    content = read_bytes(path)
    return content.decode("utf-8").replace("\r\n", "\n") if content is not None else None


def spec_prefix(text):
    return re.search(r"^[-*]\s+(?:Prefix|Prefijo):\s*`?([A-Z][A-Z0-9]*)`?\s*$", text, re.M)


def review_delta(ident):
    folder = feature_path(ident)
    contract = safe_path(folder / "feature.md")
    text = contract.read_bytes()
    areas = parse_delta(text.decode("utf-8").replace("\r\n", "\n"))
    reserved = reserved_ids(contract)
    existing_prefixes = {}
    for path in SPECS.glob("*.md"):
        prefix = spec_prefix(read_text(safe_path(path)))
        if prefix:
            existing_prefixes[prefix[1]] = path.as_posix()
    added = set()
    reviewed = {}
    for name, (prefix, purpose, changes) in areas.items():
        path = safe_path(name)
        before = read_text(path)
        if prefix is not None:
            require(before is None and prefix not in existing_prefixes, f"Spec or prefix already exists: {name} ({prefix})")
            existing_prefixes[prefix] = name
            requirements = {}
        else:
            require(before is not None, f"Missing spec: {name}")
            _, _, _, requirements = spec_requirements(before)
            match = spec_prefix(before)
            require(match, f"Missing prefix: {name}")
            prefix = match[1]
        for req, (operation, content) in changes.items():
            require(req.startswith(prefix + "-"), f"Incorrect prefix for {req} in {name}")
            if operation == "added":
                require(req not in reserved and req not in added, f"Requirement ID already reserved: {req}")
                added.add(req)
            else:
                require(req in requirements, f"Requirement missing from {name}: {req}")
                if operation == "modified":
                    merge_requirement(requirements[req], content)
        reviewed[name] = (before, prefix, purpose, changes)
    snapshot = [digest(text), {name: digest(before.encode()) if before is not None else None
                               for name, (before, _, _, _) in reviewed.items()}]
    return reviewed, digest(encoded(snapshot))


def visual_workflow(entry):
    return bool(entry.get("visual"))


def check_delta(args):
    if args.next_id:
        require(re.fullmatch(r"[A-Z][A-Z0-9]*", args.next_id), "Invalid requirement prefix")
        ids = reserved_ids()
        numbers = [int(ident.rsplit("-", 1)[1]) for ident in ids if ident.startswith(args.next_id + "-")]
        return {"next_id": f"{args.next_id}-{max(numbers, default=0) + 1:03d}"}
    require(args.id, "Supply a feature ID or --next-id PREFIX")
    reviewed, fingerprint = review_delta(args.id)
    result = {"revision": fingerprint, "specs": {name: list(changes) for name, (_, _, _, changes) in reviewed.items()}}
    plan = read_text(safe_path(feature_path(args.id) / "plan.md")) or ""
    warnings = phase_warnings(plan)
    lines = len(plan.splitlines())
    if lines > PLAN_LINES_WARN:
        warnings.insert(0, f"plan.md has {lines} lines; every role reads it, aim for about {PLAN_LINES}. Shorten it in "
                           "one rewrite by cutting what repeats the delta, research or code, not line by line")
    if warnings:
        result["warnings"] = warnings
    return result


# Every test names the requirement it verifies (`BEB-001 rejects an empty name`, `testBEB_001RejectsEmpty`), or
# `TECH` when it verifies none (schema, startup, protocol); the specs no longer list their tests.
TEST_ID = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]*)[-_](\d{3,})(?![0-9])")
TEST_TECH = re.compile(r"(?<![A-Za-z0-9])TECH(?![a-z0-9])")
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e|[\w.-]+-e2e|spec|androidTest|\w+Tests?)/"
                       r"|\.(?:test|spec)\.[cm]?[jt]sx?$|Tests?\.(?:kt|kts|java|swift|cs)$"
                       r"|(?:^|/)test_\w+\.py$|_test\.(?:py|go)$|_spec\.rb$")
TEST_ANNOTATION = re.compile(r"@(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate)\b"
                             r"|\[(?:Fact|Theory|Test|TestMethod|TestCase)\b|#\[(?:tokio::)?test\]")
TEST_DISPLAY = re.compile(r"@(?:DisplayName|Test)\s*\(\s*\"((?:\\.|[^\"])*)\"")
TEST_TITLE = re.compile(r"^\s*(?:test|it)(?:\.(?:only|skip|fixme|fail|failing|slow|concurrent|todo))*\s*\(\s*"
                        r"(['\"`])((?:\\.|(?!\1).)*)\1")
TEST_FUNCTION = re.compile(r"\b(?:fun|func|fn|void|def)\s+(`[^`]+`|\w+)\s*[(<]|\bpublic\s+(?:async\s+)?\w+\s+(\w+)\s*\(")
TEST_PLAIN = {"python": re.compile(r"^\s*(?:async\s+)?def\s+(test\w*)\s*\("),
              "go": re.compile(r"^func\s+(Test\w+)\s*\(\s*\w+\s+\*testing\.T"),
              "swift": re.compile(r"^\s*func\s+(test\w*)\s*\("),
              "ruby": re.compile(r"^\s*it\s*\(?\s*(['\"])(.+?)\1")}


def test_declarations(path):
    """Each test a source file declares, as (line, name): titled tests, annotated tests and naming conventions."""
    language = LANGUAGES.get(path.suffix.lower())
    text = read_text(path) if language else None
    if text is None:
        return []
    found, pending, display = [], None, ""
    for number, line in enumerate(text.split("\n"), 1):
        if language in ("ts", "dart"):
            match = TEST_TITLE.match(line)
            if match:
                found.append((number, match[2]))
            continue
        if language in ("python", "go", "ruby") or (language == "swift" and pending is None):
            match = TEST_PLAIN[language].match(line)
            if match:
                found.append((number, match[match.lastindex]))
                continue
        if TEST_ANNOTATION.search(line):
            pending, display = number, ""
        if pending is not None:
            label = TEST_DISPLAY.search(line)
            display = label[1] if label else display
            function = TEST_FUNCTION.search(line)
            if function:
                name = (function[1] or function[2]).strip("`")
                found.append((pending, f"{display} {name}".strip()))
                pending = None
            elif number - pending > 8:
                pending = None
    return found


def test_ids(name, prefixes):
    """The requirement IDs a test name cites, of the project's spec prefixes only (not `ISO-8601`)."""
    name = re.sub(r"^test_?", "", name, flags=re.I)
    return sorted({f"{prefix}-{number}" for prefix, number in TEST_ID.findall(name) if prefix in prefixes})


def added_lines(base):
    """The lines added since `base` in each file (every line of an untracked one), for tests a feature wrote."""
    added = {}
    try:
        diff = git("diff", "-U0", "--no-renames", "--no-color", base or "HEAD")
        untracked = git("ls-files", "--others", "--exclude-standard")
    except subprocess.CalledProcessError:
        return added
    current = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and current:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(match[1]), int(match[2] or 1)
            added.setdefault(current, set()).update(range(start, start + count))
    for name in untracked.splitlines():
        added[name] = None
    return added


def project_tests():
    """Every test the project's test files declare, as (file, line, name)."""
    for name in git("ls-files", "--cached", "--others", "--exclude-standard").splitlines():
        if not TEST_PATH.search(name) or name.startswith(SPECS.as_posix() + "/"):
            continue
        path = Path(name)
        if path.is_file() and not path.is_symlink():
            for line, title in test_declarations(path):
                yield name, line, title


def check_tests(args):
    """Tests without a requirement ID, IDs no spec has and requirements no test names: the whole project, or the
    tests a feature added and the requirements its delta adds or modifies, with their `problems` as facts."""
    requirements = {}
    for path in sorted(SPECS.glob("*.md")):
        text = read_text(safe_path(path))
        if spec_prefix(text):
            requirements.update(dict.fromkeys(spec_requirements(text)[3], path.as_posix()))
    scope, added = None, None
    if args.id:
        reviewed, _ = review_delta(args.id)
        scope = {req for _, _, _, changes in reviewed.values() for req, (operation, _) in changes.items()
                 if operation != "removed"}
        removed = {req for _, _, _, changes in reviewed.values() for req, (operation, _) in changes.items()
                   if operation == "removed"}
        requirements.update(dict.fromkeys(scope, "delta"))
        for req in removed:
            requirements.pop(req, None)
        added = added_lines(map_base())
    prefixes = {req.rsplit("-", 1)[0] for req in requirements}
    tests, covered = [], {}
    for name, line, title in project_tests():
        ids = test_ids(title, prefixes)
        for req in ids:
            covered.setdefault(req, []).append(f"{name}:{line}")
        if added is None or (name in added and (added[name] is None or line in added[name])):
            tests.append({"file": name, "line": line, "name": title, "ids": ids, "tech": bool(TEST_TECH.search(re.sub(r"^test_?", "", title, flags=re.I)))})
    unnamed = [test for test in tests if not test["ids"] and not test["tech"]]
    unknown = sorted(f"{test['file']}:{test['line']} cites {req}" for test in tests for req in test["ids"]
                     if req not in requirements)
    untested = sorted((req for req in (scope if scope is not None else requirements) if req not in covered),
                      key=lambda req: (req.rsplit("-", 1)[0], int(req.rsplit("-", 1)[1])))
    result = {"tests": len(tests), "named": len(tests) - len(unnamed), "requirements": len(requirements),
              "untested": untested, "unknown": unknown}
    if args.id:
        result["unnamed"] = [f"{test['file']}:{test['line']} {test['name']}" for test in unnamed]
        problems = [f"{entry} names no requirement ID and is not TECH" for entry in result["unnamed"]]
        problems += [f"{req} has no test that names it" for req in untested]
        problems += [f"{entry}, a requirement no spec or delta has" for entry in result["unknown"]]
        result["problems"] = problems
        result["passed"] = not problems
        return result
    files = {}
    for test in unnamed:
        files[test["file"]] = files.get(test["file"], 0) + 1
    result["unnamed_by_file"] = dict(sorted(files.items(), key=lambda item: -item[1]))
    if args.list:
        result["list"] = [{key: test[key] for key in ("file", "line", "name", "ids")} for test in tests]
    return result


def phase_warnings(plan):
    """Phases too big for one implementer session: too many tasks, or too many phases."""
    section = [part for part in sections(plan, 2)
               if part[0].casefold() in {"implementation phases", "fases de implementación"}]
    if not section:
        return []
    _, _, body, end = section[0]
    text = plan[body:end]
    phases = sections(text, 3)
    warnings = [f"{title} has {tasks} tasks; split it to keep each phase near {PHASE_TASKS} tasks and one area"
                for title, _, start, stop in phases
                if (tasks := len(re.findall(r"^\s*[-*] \[[ xX]\]", text[start:stop], re.M))) > PHASE_TASKS]
    if len(phases) > PHASES:
        warnings.append(f"plan.md has {len(phases)} phases; more than {PHASES} means the feature should be split")
    return warnings


def images(folder):
    return sorted(path.name for path in folder.glob("*") if path.is_file() and path.suffix.lower() in IMAGES) \
        if folder.is_dir() else []


def visual_contract(folder, frames=None):
    """Legacy prototypes keep their original approval and evidence digests."""
    root = folder / "prototype"
    text = read_text(safe_path(root / "visual.json"))
    if text is None:
        return None
    data = json.loads(text)
    require(isinstance(data, dict) and data.get("mode") in ("project", "visual", "wireframe"),
            "visual.json: mode must be project, visual or wireframe")
    refs = data.get("references", [])
    require(isinstance(refs, list) and len(refs) <= 2, "visual.json: use up to two shared references")
    covered = set()
    for ref in refs:
        require(isinstance(ref, dict) and all(isinstance(ref.get(key), str) and ref[key].strip()
                for key in ("source", "image", "criteria")), "Each reference needs source, image and criteria")
        require(re.fullmatch(r"assets/[a-zA-Z0-9_-]+\.png", ref["image"]), "Expected assets/<name>.png")
        path = safe_path(root / ref["image"])
        require(path.is_file() and path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), f"Missing or invalid PNG: {path}")
        keys = ref.get("frames")
        require(isinstance(keys, list) and keys and all(isinstance(key, str) for key in keys),
                "Each reference needs a non-empty frames list")
        require(len(set(keys)) == len(keys) and not covered.intersection(keys), "Duplicate reference for a frame")
        covered.update(keys)
    if frames is None:
        frames = prototype_inventory(folder)[0]
    require(covered <= set(frames), f"Unknown reference frames: {sorted(covered - set(frames))}")
    if data["mode"] == "project":
        require(covered == set(frames), f"Missing project references: {sorted(set(frames) - covered)}")
    return {"mode": data["mode"], "references": refs}


def prototype_hash(folder):
    page = path_hash(safe_path(folder / "prototype/prototype.html"))
    contract = visual_contract(folder)
    if not contract:
        return page
    assets = safe_path(folder / "prototype/assets")
    files = {path.relative_to(assets).as_posix(): path_hash(safe_path(path))
             for path in sorted(assets.rglob("*")) if path.is_file()}
    return digest(encoded([page, contract, files]))


def design_revision(folder):
    feature = digest(safe_path(folder / "feature.md").read_bytes())
    entries = load_index() if INDEX.exists() else {}
    if info := coordination(entries, entries.get(folder.name, {})):
        feature = digest(encoded([feature, info]))
    if not (folder / "prototype/visual.json").exists():
        return feature
    return digest(encoded([feature, prototype_hash(folder)]))


def check_prototype(folder):
    """The frames and element ids of an interactive prototype, and what makes it costly to read."""
    page = folder / "prototype/prototype.html"
    if not page.is_file():
        return {"visual": True, "frames": [], "ids": 0, "inventory": {}, "problems": [f"No prototype: {page}"]}
    text = read_text(page)
    try:
        frames, copies, fidelity = prototype_inventory(folder)
        contract = visual_contract(folder, frames)
    except ValueError as error:
        return {"visual": True, "frames": [], "ids": 0, "inventory": {}, "problems": [str(error)]}
    ids = {ident for frame in frames.values() for ident in frame}
    problems = []
    if not ids:
        problems.append(f"{page} has no element ids: give every fixed element a data-id")
    warnings = []
    renders = images(folder / "prototype")
    if renders:
        warnings.append(f"The prototype is HTML only; delete the rendered images {renders} (assets go in prototype/assets/)")
    screens = {frame.split("/")[0] for frame in frames}
    if len(screens) > PROTOTYPE_SCREENS:
        warnings.append(f"The prototype draws {len(screens)} screens; keep it to the screens the feature adds or "
                        f"changes, at most {PROTOTYPE_SCREENS}")
    if len(text.encode("utf-8")) > PROTOTYPE_BYTES:
        warnings.append(f"prototype.html is {len(text.encode('utf-8')) // 1000} KB; keep it under "
                        f"{PROTOTYPE_BYTES // 1000} KB of plain HTML and CSS")
    if "data:image" in text or "data:font" in text:
        warnings.append("prototype.html inlines data: URIs; reference the files in prototype/assets/ instead")
    declared = visual_states(folder)
    expected = declared or []
    if expected and (len(expected) != len(set(expected)) or set(expected) != frames.keys()):
        problems.append(f"{page}: prototype states differ from feature.md; missing "
                        f"{sorted(set(expected) - frames.keys())}, unexpected {sorted(frames.keys() - set(expected))}")
    result = {"visual": True, "frames": list(frames), "ids": len(ids), "problems": problems,
              "inventory": {key: [{"id": ident,
                                   **({"fidelity": fidelity[key][ident]} if ident in fidelity[key] else {}),
                                   **({"text": copies[key][ident]} if ident in copies.get(key, {}) else {})}
                                  for ident in frame] for key, frame in frames.items()}}
    if contract:
        result["design"] = contract
    if warnings:
        result["warnings"] = warnings
    return result


def visual_states(folder):
    text = read_text(folder / "feature.md") or ""
    for title, _, start, end in sections(text, 2):
        if title.casefold() in {"visual states", "estados visuales"}:
            return re.findall(r"^\s*[-*]\s+`([^/`]+/[^/`]+)`", text[start:end], re.M)
    return None


class PrototypeInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.frames, self.copies, self.fidelity, self.stack = {}, {}, {}, []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        frame = self.stack[-1][1] if self.stack else None
        excluded = (self.stack and self.stack[-1][3]) or tag in PrototypeDigest.SKIPPED
        line = self.getpos()[0]
        copy = None
        if not excluded and ("data-screen" in values or "data-state" in values):
            screen, state = (values.get(key) or "" for key in ("data-screen", "data-state"))
            require(not frame and tag not in PrototypeDigest.VOID
                    and all(re.fullmatch(r"[\w.-]+", key) for key in (screen, state)),
                    f"prototype.html:{line}: expected explicit data-screen and data-state on a frame")
            frame = f"{screen}/{state}"
            require(frame not in self.frames, f"prototype.html:{line}: duplicate frame {frame}")
            self.frames[frame], self.copies[frame], self.fidelity[frame] = [], {}, {}
        if not excluded and ("data-id" in values or "data-copy" in values or "data-fidelity" in values):
            ident = values.get("data-id")
            require(frame and ident and re.fullmatch(r"[\w.:-]+", ident) and ident not in self.frames[frame],
                    f"prototype.html:{line}: missing or duplicate data-id {ident!r} in {frame}")
            self.frames[frame].append(ident)
            if "data-fidelity" in values:
                traits = (values["data-fidelity"] or "").split()
                expected = self.fidelity[frame][ident] = {}
                for trait in traits:
                    key, _, value = trait.partition(":")
                    require(key not in expected and all(re.fullmatch(SLUG, part) for part in (key, value)),
                            f"prototype.html:{line}: invalid or duplicate data-fidelity trait {trait!r}")
                    expected[key] = value
                require(expected, f"prototype.html:{line}: empty data-fidelity for {ident}")
            if "data-copy" in values:
                copy = self.copies[frame][ident] = [values.get("alt") or values.get("value") or ""]
        if tag not in PrototypeDigest.VOID:
            self.stack.append((tag, frame, copy, excluded))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.stack and not self.stack[-1][3]:
            for _, _, copy, _ in self.stack:
                if copy is not None:
                    copy.append(data)


def prototype_inventory(folder):
    page = folder / "prototype/prototype.html"
    parser = PrototypeInventory()
    parser.feed(read_text(page) or "")
    parser.close()
    require(parser.frames, f"{page} has no frames: use data-screen and data-state")
    require(all(parser.frames.values()), f"{page} has frames without fixed data-id elements")
    return parser.frames, {frame: {ident: " ".join("".join(parts).split()) for ident, parts in copies.items()}
                           for frame, copies in parser.copies.items()}, parser.fidelity


def dump_findings(dump, name):
    """Overlapping, off-screen and truncated elements of one screen dump, from their frames."""
    width = dump["viewport"]["width"]
    boxes = []
    findings = []
    for element in dump["elements"]:
        label = element.get("id") or element.get("label") or "?"
        x, y, w, h = element["frame"]
        if x < -1 or x + w > width + 1:
            findings.append(f"{name}: {label} leaves the screen (x {x:g}, width {w:g} of {width:g})")
        if element.get("truncated"):
            findings.append(f"{name}: {label} is truncated")
        boxes.append((label, x, y, w, h))
    inside = lambda a, b: a[1] >= b[1] - 1 and a[2] >= b[2] - 1 and a[1] + a[3] <= b[1] + b[3] + 1 \
        and a[2] + a[4] <= b[2] + b[4] + 1
    for index, first in enumerate(boxes):
        for second in boxes[index + 1:]:
            across = min(first[1] + first[3], second[1] + second[3]) - max(first[1], second[1])
            down = min(first[2] + first[4], second[2] + second[4]) - max(first[2], second[2])
            if across > 1 and down > 1 and not inside(first, second) and not inside(second, first):
                findings.append(f"{name}: {first[0]} overlaps {second[0]}")
    return findings


def check_dumps(folder, review):
    """Compare every frame and size with its prototype inventory. An adjustment has no prototype: its frames are the
    delta's `## Visual states` (any frame the dumps show when it lists none), with no fixed elements to compare, so
    only the geometry is measured."""
    if (folder / "prototype/prototype.html").is_file():
        frames, copies, fidelity = prototype_inventory(folder)
        any_frame = False
    else:
        states = visual_states(folder) or []
        frames, copies, fidelity, any_frame = {state: [] for state in states}, {}, {}, not states
    dumps, findings = {}, []
    number = lambda value: type(value) in (int, float) and math.isfinite(value)
    for path in sorted(review.glob("*.json")) if review.is_dir() else []:
        try:
            dump = json.loads(read_text(path))
            key = (f"{dump['screen']}/{dump['state']}", dump["size"])
            if any_frame:
                frames.setdefault(key[0], [])
            require(key[0] in frames and isinstance(key[1], str) and re.fullmatch(r"[a-z][a-z0-9-]*", key[1]),
                    f"unexpected frame or size {key}")
            # Elements the layout hides at this size have no box: they are not on screen.
            require(isinstance(dump["elements"], list), "elements is empty or invalid")
            hidden = lambda element: (isinstance(element, dict) and isinstance(element.get("frame"), list)
                                      and len(element["frame"]) == 4 and all(map(number, element["frame"]))
                                      and min(element["frame"][2:]) == 0)
            dump["elements"] = [element for element in dump["elements"] if not hidden(element)]
            require(key not in dumps, f"duplicate dump {key}")
            require(all(number(dump["viewport"][axis]) and dump["viewport"][axis] > 0 for axis in ("width", "height")),
                    "invalid viewport geometry")
            require(isinstance(dump["elements"], list) and dump["elements"], "elements is empty or invalid")
            ids = [element.get("id") for element in dump["elements"] if element.get("id")]
            require(all(isinstance(ident, str) for ident in ids) and len(ids) == len(set(ids)), "duplicate or invalid id")
            require(all(isinstance(element["frame"], list) and len(element["frame"]) == 4
                        and all(map(number, element["frame"])) and min(element["frame"][2:]) > 0
                        for element in dump["elements"]), "invalid element geometry")
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            findings.append(f"{path.name}: not a screen dump ({error}); see visual-review.md")
            continue
        dumps[key] = (path.name, dump)
    for frame in frames:
        for size in ("default", "stress"):
            if (frame, size) not in dumps:
                findings.append(f"{frame}: no {size} dump")
    for (frame, size), (name, dump) in dumps.items():
        ids = frames[frame]
        present = [element.get("id") for element in dump["elements"] if element.get("id")]
        missing = [ident for ident in ids if ident not in present]
        if missing:
            findings.append(f"{name}: missing {', '.join(missing)}")
        order = [ident for ident in present if ident in ids]
        # Extra viewports (e.g. desktop) may lay the same controls out in another order.
        if size in ("default", "stress") and order != [ident for ident in ids if ident in order]:
            findings.append(f"{name}: order {', '.join(order)} differs from the prototype's")
        labels = {element.get("id"): " ".join(str(element.get("label") or "").split()) for element in dump["elements"]}
        for ident, copy in copies.get(frame, {}).items():
            if ident in labels and labels[ident] != copy:
                findings.append(f"{name}: copy of {ident} is «{labels[ident]}», the prototype fixes «{copy}»")
        for element in dump["elements"]:
            ident = element.get("id")
            observed = element.get("fidelity")
            for trait, expected in fidelity.get(frame, {}).get(ident, {}).items():
                actual = observed.get(trait) if isinstance(observed, dict) else None
                if actual != expected:
                    value = actual if isinstance(actual, str) and re.fullmatch(SLUG, actual) else "unmeasured"
                    findings.append(f"{name}: {ident} {trait} expected {expected}, observed {value}")
        findings += dump_findings(dump, name)
    return sorted(name for name, _ in dumps.values()), findings


def check_visual(args):
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    if not visual_workflow(entry):
        return {"visual": False}
    folder = feature_path(args.id)
    if args.stage == "design":
        return check_prototype(safe_path(folder))
    review = safe_path(folder / "screenshots")
    shots = images(review)
    dumps, findings = check_dumps(safe_path(folder), review)
    if args.stage == "precheck":
        # Identical inputs let the reviewer inspect an existing complete run without repeating the capture.
        inventory = dump_inventory(folder)
        complete = bool(dumps) and len(dumps) == len(inventory) and all(row["png"] for row in inventory.values())
        inputs = {"tree": code_tree(), "files": inventory, "states": visual_states(folder),
                  "screens": path_hash(folder / "screens.json"), "plan": path_hash(folder / "verification-plan.json"),
                  "prototype": prototype_hash(folder)}
        return {"visual": True, "dumps": len(dumps), "findings": findings,
                "fingerprint": digest(encoded(inputs)) if complete and not findings else None}
    result = {"visual": True, "verdict": verdict(folder / "visual-review.md"), "screenshots": shots, "dumps": dumps,
              "findings": findings}
    if len(shots) > REVIEW_CAPTURES:
        result["warnings"] = [f"The visual review has {len(shots)} captures; measure from the screen dumps and "
                              f"sample for fidelity and contrast, at most {REVIEW_CAPTURES} images including references"]
    return result


def capture_frames(folder, review):
    """The final captures grouped by frame (screen and state) in the prototype's order, each with its size."""
    try:
        order = list(prototype_inventory(folder)[0])
    except ValueError:
        order = []
    frames = {}
    for name in images(review):
        try:
            dump = json.loads(read_text(review / (Path(name).stem + ".json")) or "")
            frame, size = f"{dump['screen']}/{dump['state']}", str(dump["size"])
        except (ValueError, KeyError, TypeError):
            frame, size = Path(name).stem, "default"
        frames.setdefault(frame, []).append((size, name))
    rank = lambda frame: (order.index(frame) if frame in order else len(order), frame)
    sizes = lambda size: (size != "default", size != "stress", size)
    return {frame: sorted(frames[frame], key=lambda item: sizes(item[0])) for frame in sorted(frames, key=rank)}


CAPTURES_STYLE = """*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui,sans-serif;background:#1d1f24;color:#e8e8ea}
nav{position:sticky;top:0;z-index:1;display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:10px 14px;
background:#26292f;border-bottom:1px solid #383c44}nav h1{font-size:14px;margin:0 10px 0 0}
button{font:inherit;color:inherit;background:#33373f;border:1px solid #454a54;border-radius:6px;padding:4px 10px;cursor:pointer}
button[aria-pressed=true]{background:#4b6cd6;border-color:#4b6cd6}#sizes{margin-left:auto;display:flex;gap:6px}
main{display:flex;justify-content:center;padding:18px}figure{margin:0;text-align:center}figure[hidden]{display:none}
img{max-width:100%;max-height:calc(100vh - 140px);border:1px solid #454a54;border-radius:8px;background:#fff}
figcaption{margin-top:8px;color:#a3a7b0;font-size:12px}"""

CAPTURES_SCRIPT = """const figures=[...document.querySelectorAll('figure')];let frame=figures[0]?.dataset.frame,size='default';
function show(){const here=figures.filter(f=>f.dataset.frame===frame);if(!here.some(f=>f.dataset.size===size))size=here[0].dataset.size;
figures.forEach(f=>f.hidden=f.dataset.frame!==frame||f.dataset.size!==size);
document.querySelectorAll('[data-go]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.go===frame));
const sizes=document.getElementById('sizes');sizes.innerHTML='';here.forEach(f=>{const b=document.createElement('button');
b.textContent=f.dataset.size;b.setAttribute('aria-pressed',f.dataset.size===size);b.onclick=()=>{size=f.dataset.size;show()};sizes.append(b)})}
document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>{frame=b.dataset.go;show()});
document.addEventListener('keydown',e=>{const all=[...new Set(figures.map(f=>f.dataset.frame))],i=all.indexOf(frame);
if(e.key==='ArrowRight'&&i<all.length-1){frame=all[i+1];show()}if(e.key==='ArrowLeft'&&i>0){frame=all[i-1];show()}});
if(frame)show();"""


def captures_page(args):
    """Build the page that shows the user the final captures of a visual feature, one frame at a time."""
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    if not visual_workflow(entry):
        return {"visual": False}
    folder = safe_path(feature_path(args.id))
    review = safe_path(folder / "screenshots")
    frames = capture_frames(folder, review)
    page = review / CAPTURES_PAGE
    if not frames:
        page.unlink(missing_ok=True)
        return {"visual": True, "page": None, "captures": 0}
    escape = lambda text: html.escape(str(text), quote=True)
    nav = "".join(f'<button data-go="{escape(frame)}">{escape(frame.replace("/", " · "))}</button>' for frame in frames)
    figures = "".join(f'<figure data-frame="{escape(frame)}" data-size="{escape(size)}" hidden>'
                      f'<img src="{escape(name)}" alt="{escape(frame)} ({escape(size)})" loading="lazy">'
                      f'<figcaption>{escape(frame.replace("/", " · "))} · {escape(size)} · {escape(name)}</figcaption></figure>'
                      for frame, shots in frames.items() for size, name in shots)
    title = f"Capturas · {entry.get('title') or args.id}"
    text = (f'<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            f'<style>{CAPTURES_STYLE}</style></head>\n<body><nav><h1>{escape(title)}</h1>{nav}<div id="sizes"></div></nav>'
            f'\n<main>{figures}</main>\n<script>{CAPTURES_SCRIPT}</script></body></html>\n')
    atomic_write(page, text.encode())
    return {"visual": True, "page": page.as_posix(), "captures": sum(map(len, frames.values())), "frames": list(frames)}


# Statuses each role may set, and the statuses it may set them from. `done` is only set by `close`.
# The statuses each role declares: only the implementer says the implementation is done, and only the close sets
# `done`. Which transition is right at each moment is the orchestrator's call.
ROLE_STATUS = {
    "planner": {"specified"},
    "implementer": {"in_progress", "implemented", "blocked"},
}
CLIENT_SUMMARY = ("Client Summary", "Resumen para el cliente")
VERDICT = re.compile(r"(?m)^\s*-\s*Verdict:\s*(\w+)\s*$")


def delta_areas(ident):
    text = read_text(safe_path(feature_path(ident) / "feature.md")) or ""
    return [Path(name).stem for name in parse_delta(text)]


def set_status(args):
    index = load_index()
    entry = index.get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    allowed = ROLE_STATUS[args.role]
    previous = entry["status"]
    # A closed feature is archived: its index entry points to the archive, and only `done` keeps that consistent.
    require(previous != "done", f"{args.id} is closed and archived; only a new feature changes it")
    result = {"id": args.id, "from": previous, "status": args.status}
    if args.status not in allowed:
        result["warnings"] = [f"The {args.role} usually declares {', '.join(sorted(allowed))}, not {args.status}"]
    if args.role == "planner":
        review_delta(args.id)
        entry["areas"] = result["areas"] = delta_areas(args.id)
    entry["status"] = args.status
    atomic_write(safe_path(INDEX), encoded(list(index.values())))
    return result


def verdict(path):
    found = VERDICT.findall(read_text(path) or "")
    return found[0].lower() if len(found) == 1 else None


def has_section(path, *titles):
    text = read_text(path) or ""
    accepted = {title.casefold() for title in titles}
    return any(section[0].casefold() in accepted for section in sections(text, 2))


def feature_state(entry):
    """What a feature has, as facts: the orchestrator reads them and decides which role runs next."""
    ident, status = entry["id"], entry["status"]
    folder = feature_path(ident)
    state = {"status": status, "visual": entry.get("visual")}
    if not folder.is_dir():
        return state
    try:
        review_delta(ident)
        state["delta"] = has_section(folder / "feature.md", *CLIENT_SUMMARY)
    except (OSError, ValueError):
        state["delta"] = False
    state["prototype"] = (folder / "prototype/prototype.html").is_file() if visual_workflow(entry) else None
    state["plan"] = (folder / "plan.md").is_file()
    try:
        state["approved"] = revision(argparse.Namespace(id=ident, confirm=None, amend=None))["confirmed"]
    except (OSError, ValueError):
        state["approved"] = False
    state["verdicts"] = {"validation": verdict(folder / "validation.md"),
                         "visual": verdict(folder / "visual-review.md") if visual_workflow(entry) else None}
    ledger = read_ledger(ident)
    last = ledger["handoffs"][-1] if ledger["handoffs"] else None
    state["last_handoff"] = {key: last.get(key) for key in ("role", "outcome", "at")} if last else None
    state["recurring_findings"] = recurring_findings(ledger)
    state["repair_counts"] = ledger["repair_counts"]
    state["open_findings"] = [key for key, item in ledger["findings"].items() if item["state"] == "open"]
    return state


def changed(*paths):
    """The paths changed since the last commit. During a merge of the principal branch, a path that matches the
    merged commit came from it and does not count."""
    names = [path.as_posix() for path in paths]
    status = git("status", "--porcelain", "--", *names)
    if not status or not merging():
        return status
    untracked = set(git("ls-files", "--others", "--exclude-standard", "--", *names).splitlines())
    ours, theirs = ({*git("diff", "--name-only", "--no-renames", commit, "--", *names).splitlines(), *untracked}
                    for commit in ("HEAD", "MERGE_HEAD"))
    return "\n".join(sorted(ours & theirs))


def merging():
    try:
        git("rev-parse", "-q", "--verify", "MERGE_HEAD")
    except subprocess.CalledProcessError:
        return False
    return True


def check_role(args):
    return checked_role(args)


def checked_role(args):
    """What a role left, as facts: `problems` lists where its artifacts, statuses and evidence differ from what its
    outcome usually leaves. It decides nothing: the orchestrator reads them and chooses what to do."""
    index = load_index()
    entry = index.get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    folder = feature_path(args.id)
    status = entry["status"]
    problems = []
    result = {"id": args.id, "role": args.role, "status": status}

    def check(condition, message):
        if not condition:
            problems.append(message)

    def attempt(run):
        try:
            return run()
        except (OSError, ValueError) as error:
            problems.append(str(error))

    def evidence(actor):
        found = attempt(lambda: verification_status(args.id, actor))
        if found:
            problems.extend(found[1])
            return found[0]
        return None

    check(not changed(SPECS), f"{SPECS}/ changed outside the close")
    outcome = getattr(args, "outcome", None)
    if outcome in {"block", "blocked", "replan"}:
        return {**result, "problems": problems, "ok": not problems}
    if args.role == "planner":
        allowed = ("draft", "specified") if outcome == "drafted" else ("specified",)
        check(outcome == "amended" or status in allowed, f"status is {status}, expected {' or '.join(allowed)}")
        if attempt(lambda: review_delta(args.id)):
            areas = delta_areas(args.id)
            check(outcome == "drafted" or sorted(entry["areas"]) == sorted(areas),
                  f"areas are {entry['areas']}, the delta touches {areas}")
        check(has_section(folder / "feature.md", *CLIENT_SUMMARY), "feature.md has no client summary")
        check(outcome == "drafted" or (folder / "plan.md").is_file(), "plan.md is missing")
        if outcome == "drafted" and visual_workflow(entry):
            check(visual_states(folder), "feature.md needs a Visual states section with the explicit screen/state pairs")
        if outcome == "design":
            plan = attempt(lambda: verification_plan(folder, entry))
            if plan:
                problems.extend(plan_problems(folder, plan))
    elif args.role == "prototyper":
        found = attempt(lambda: check_visual(argparse.Namespace(id=args.id, stage="design")))
        if found:
            problems.extend(found.pop("problems", []))
            if found.get("frames") and not found.get("design") and changed(folder / "prototype/prototype.html"):
                problems.append("New or revised prototypes need an approval mode in prototype/visual.json")
            result.update(found)
    elif args.role == "implementer":
        check(status in ROLE_STATUS["implementer"], f"status is {status}, expected in_progress, implemented or blocked")
        check(changed(folder / "progress.md"), "progress.md has no new entry")
        if outcome in {"implemented", "logic", "phase"}:
            expected = "in_progress" if outcome == "phase" else "implemented"
            check(status == expected, f"status is {status}, expected {expected}")
            check(revision(argparse.Namespace(id=args.id, confirm=None, amend=None))["confirmed"],
                  "feature.md changed after the user approved it")
        # An interim phase runs the focal tests of what it touched; the verification is for the candidate it
        # delivers at the end.
        if outcome in {"implemented", "logic"}:
            evidence("implementer")
    else:
        check(status == "implemented", f"status is {status}, expected implemented")
        if args.role == "validator":
            if outcome in (None, "accept"):
                check(verdict(folder / "validation.md") == "accept",
                      "validation.md needs exactly one `- Verdict: accept` line")
            if outcome == "accept":
                verified = evidence("validator")
                if verified:
                    text = read_text(folder / "validation.md") or ""
                    criteria = re.findall(r"^- Criterion: ([\w.-]+) \| (\S.*)$", text, re.M)
                    reported = {ident for ident, _ in criteria}
                    missing = set(verified["results"]) - reported
                    check(not missing, f"validation.md needs one `- Criterion: ID | result` line per criterion: {sorted(missing)}")
        else:
            found = attempt(lambda: check_visual(argparse.Namespace(id=args.id, stage="implementation")))
            if found:
                result.update(found)
            check(verdict(folder / "visual-review.md") in {"accept", "polish"},
                  "visual-review.md needs exactly one `- Verdict: accept` or `- Verdict: polish` line")
            if outcome in (None, "accept") and verdict(folder / "visual-review.md") == "accept":
                check(found and not found["findings"], f"Open visual findings: {(found or {}).get('findings')}")
            if outcome == "accept":
                evidence("visual")
    return {**result, "problems": problems, "ok": not problems}


# Handoff contract v8: the workflow owns the findings ledger and the sealed handoffs. A role submits its handoff
# inside its own session (`handoff submit`); the board only checks the seal (`handoff verify`).
LEDGER = "handoff-ledger.json"
HANDOFF_ROLES = {"implementer": ("implemented", "phase", "logic", "replan", "blocked"),
                 "validator": ("accept", "revise", "block"), "visual": ("accept", "polish", "block")}
CATEGORY = {"validator": "functional", "visual": "visual"}
REPORT = {"validator": "validation.md", "visual": "visual-review.md"}
BLOCKER_FIELDS = ("impediment", "owner", "resume_when")


def ledger_path(ident):
    return safe_path(feature_path(ident) / LEDGER)


def read_ledger(ident):
    text = read_text(ledger_path(ident))
    ledger = json.loads(text) if text else {}
    ledger.setdefault("schema", 1)
    ledger.setdefault("findings", {})
    ledger.setdefault("handoffs", [])
    ledger.setdefault("repair_counts", {})
    return ledger


# On Windows the lock is one byte far past the end of the file: a locked region cannot be read through another
# handle, even of the same process, and the data the lock guards must stay readable.
LOCK_OFFSET = 1 << 30


def lock_file(handle, block=True):
    """Take an exclusive lock on an open file, on POSIX and on Windows. Without `block`, False when another
    process holds it. The lock dies with its process."""
    if fcntl:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
            return True
        except BlockingIOError:
            return False
    if msvcrt:
        while True:
            handle.seek(LOCK_OFFSET)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                if not block:
                    return False
                time.sleep(0.1)
    return True


def unlock_file(handle):
    if fcntl:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    elif msvcrt:
        handle.seek(LOCK_OFFSET)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


class ledger_lock:
    """Exclusive lock for a read-modify-write of the ledger; the write itself is atomic. The lock file lives in
    the checkout's Git directory, so it never enters the feature folder, its commit or its archive."""

    def __init__(self, ident):
        self.path = Path(git("rev-parse", "--path-format=absolute", "--git-path",
                             f"workflow-gate/ledger-{feature_path(ident).name}.lock"))

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("ab")
        lock_file(self.file)
        return self

    def __exit__(self, *_):
        unlock_file(self.file)
        self.file.close()


def open_findings(ledger, category):
    return [item for item in ledger["findings"].values() if item["category"] == category and item["state"] == "open"]


def handoff_seal(handoff):
    return digest(encoded({key: value for key, value in handoff.items() if key != "seal"}))


def scenario_ids(ident):
    try:
        entry = load_index().get(ident)
        return [row["id"] for row in verification_plan(feature_path(ident), entry)["scenarios"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def recurring_findings(ledger):
    """Open findings reported on distinct deliveries, even when the evidence text changed."""
    deliveries = {}
    delivery = 0
    for row in ledger["handoffs"]:
        if row.get("problems") or row.get("duplicate_of"):
            continue
        if row.get("role") == "implementer" and row.get("outcome") in ("implemented", "logic"):
            delivery += 1
        if row.get("outcome") in ("revise", "polish"):
            for finding in row.get("findings", []):
                key = f"{CATEGORY.get(row.get('role'))}:{finding['id']}"
                deliveries.setdefault(key, set()).add(delivery)
    return sorted(key for key, rounds in deliveries.items()
                  if len(rounds) >= 2 and ledger["findings"].get(key, {}).get("state") == "open")


def handoff_brief(args):
    require(args.role in HANDOFF_ROLES, f"Unknown handoff role {args.role}")
    ledger = read_ledger(args.id)
    category = CATEGORY.get(args.role)
    criteria = scenario_ids(args.id) if args.role == "validator" else []
    findings = [{"id": item["id"], "evidence": item.get("evidence", ""),
                 **({"category": kind} if not category else {})}
                for kind in ([category] if category else CATEGORY.values())
                for item in open_findings(ledger, kind)]
    formats = {"block": {"blocker": {field: "…" for field in BLOCKER_FIELDS}},
               "blocked": {"blocker": {field: "…" for field in BLOCKER_FIELDS}}}
    if category:
        formats["accept"] = {"verified": [{"id": item["id"], "evidence": "…"} for item in findings],
                             "criteria": [{"id": ident, "result": "…"} for ident in criteria],
                             "report": "Markdown record"}
        formats["revise" if args.role == "validator" else "polish"] = {
            "findings": [{"id": "ID", "evidence": "…"}], "report": "Markdown record and repair brief"}
    else:
        formats.update({outcome: {"summary": "…"} for outcome in ("implemented", "phase", "logic", "replan")})
    try:
        candidate = code_tree()
    except (OSError, subprocess.CalledProcessError):
        candidate = None
    return {"id": args.id, "role": args.role, "category": category, "candidate": candidate,
            "recurring_findings": recurring_findings(ledger),
            "open_findings": findings, "criteria": criteria,
            "outcomes": HANDOFF_ROLES[args.role], "formats": formats,
            "submit": f"handoff submit {args.id} --role {args.role} --outcome <outcome> --input <file.json>"}


def markdown_handoff(text):
    """A legacy markdown report as handoff data: `- Finding:`, `- Verified:`, `- Criterion:` and blocker lines."""
    blocker = dict(re.findall(r"^(Impediment|Owner|Resume when):\s*(\S.*)$", text, re.M))
    return {"report": text,
            "findings": [{"id": i, "evidence": e} for i, e in re.findall(r"^- Finding: ([\w.-]+) \| (\S.*)$", text, re.M)],
            "verified": [{"id": i, "evidence": e} for i, e in re.findall(r"^- Verified: ([\w.-]+) \| (\S.*)$", text, re.M)],
            "criteria": [{"id": i, "result": e} for i, e in re.findall(r"^- Criterion: ([\w.-]+) \| (\S.*)$", text, re.M)],
            "blocker": {key.lower().replace(" ", "_"): value for key, value in blocker.items()} if blocker else None,
            "legacy_markdown": True}


def handoff_input(path):
    text = read_text(path) if path else None
    require(text is not None, "--input needs the handoff file")
    try:
        data = json.loads(text)
    except ValueError:
        return markdown_handoff(text)
    require(isinstance(data, dict), "The handoff must be a JSON object")
    return data


def entries(data, key, value, problems):
    items = data.get(key) or []
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        problems.append(f"{key} must be a list of objects with id and {value}")
        return []
    for item in items:
        if not str(item.get("id") or "").strip() or not str(item.get(value) or "").strip():
            problems.append(f"each {key} entry needs a non-empty id and {value}: {item}")
    ids = [str(item.get("id")) for item in items]
    if len(set(ids)) != len(ids):
        problems.append(f"{key} has repeated IDs: {sorted({i for i in ids if ids.count(i) > 1})}")
    return items


def coverage_rows(rows):
    """Classify named failures only against a recorded comparison of the same suite and environment."""
    require(isinstance(rows, list), "coverage must be an array")
    result = []
    for row in rows:
        require(isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip()
                for k in ("suite", "environment", "source", "evidence")), "Incomplete coverage evidence")
        source = row["source"]
        require(source in ("run", "reused", "manual", "skipped", "unknown"), "Invalid coverage source")
        failures = row.get("failures", [])
        baseline = row.get("baseline")
        def valid_ids(ids):
            return (isinstance(ids, list) and all(isinstance(x, str) and x.strip() for x in ids)
                    and len(ids) == len(set(ids)))
        require(valid_ids(failures), "Expected distinct failure IDs")
        if baseline is not None:
            require(isinstance(baseline, dict) and valid_ids(baseline.get("failures"))
                    and all(isinstance(baseline.get(k), str) and baseline[k].strip() for k in ("revision", "evidence")),
                    "Provide baseline revision, evidence and failing IDs")
        passed, total = row.get("passed"), row.get("total")
        if source in ("skipped", "unknown"):
            require(not failures and passed is None and total is None and baseline is None,
                    "Unverified suites cannot have results")
            status = source
        else:
            require(type(passed) is int and type(total) is int and 0 <= passed <= total and total > 0
                    and passed + len(failures) == total, "Provide counts and every failed test ID")
            status = "pass" if not failures else "failed"
        comparison = set(baseline["failures"]) if baseline else None
        result.append({"suite": row["suite"], "environment": row["environment"], "source": source,
                       "evidence": row["evidence"], "status": status, "passed": passed, "total": total,
                       "baseline": baseline, "failures": failures,
                       "previous": [x for x in failures if comparison is not None and x in comparison],
                       "regressions": [x for x in failures if comparison is not None and x not in comparison],
                       "unclassified": failures if comparison is None else []})
    return result


def coverage_lines(rows):
    lines = []
    for row in rows:
        result = {"skipped": "Sin ejecutar", "unknown": "Sin datos"}.get(row["status"],
                  f"{row['passed']}/{row['total']}")
        parts = [row["suite"], result, row["environment"], row["source"], row["evidence"]]
        for key, label in (("previous", "Fallos previos"), ("regressions", "Regresiones"),
                           ("unclassified", "Sin comparación con la base")):
            if row[key]:
                parts.append(label + " — " + ", ".join(row[key]))
        if row["baseline"]:
            parts.extend([row["baseline"]["revision"], row["baseline"]["evidence"]])
        lines.append("- " + " · ".join(" ".join(part.split()) for part in parts))
    return lines


def render_report(role, outcome, data):
    """validation.md / visual-review.md from the structured handoff: the markdown is a view, not the source."""
    lines = [f"# {'Validation' if role == 'validator' else 'Visual review'}", "", f"- Verdict: {outcome}", ""]
    for key, label, value in (("criteria", "Criterion", "result"), ("verified", "Verified", "evidence"),
                              ("findings", "Finding", "evidence")):
        for item in data.get(key) or []:
            lines.append(f"- {label}: {item['id']} | {' '.join(str(item[value]).split())}")
    if role == "visual" and data.get("samples"):
        lines.extend(["", "## Comparación visual", ""])
        for sample in data["samples"]:
            lines.append(f"- {sample.get('id')} · {' '.join(str(sample.get('evidence')).split())}")
        if isinstance(data.get("consistency"), str):
            lines.extend(["", "Coherencia entre pantallas — " + " ".join(data["consistency"].split())])
    if role == "validator" and data.get("coverage"):
        lines.extend(["", "## Cobertura por suite", "", *coverage_lines(data["coverage"])])
    body = VERDICT.sub("", re.sub(r"(?m)^- (?:Criterion|Verified|Finding): .*$\n?", "", data.get("report") or "")).strip()
    return "\n".join(lines).rstrip() + ("\n\n" + body if body else "") + "\n"


def visual_samples(folder, data, problems):
    """Require a real default capture per sampled frame and coverage across related screens."""
    contract = visual_contract(folder)
    if not contract:
        return []
    samples = entries(data, "samples", "evidence", problems)
    if any(not isinstance(item.get("evidence"), str) for item in samples):
        problems.append("Each visual sample needs a written observation")
    frames = prototype_inventory(folder)[0]
    observed = {str(item.get("id")) for item in samples}
    captures = set()
    for path in (folder / "screenshots").glob("*.json"):
        try:
            dump = json.loads(safe_path(path).read_bytes())
        except ValueError:
            continue  # check_dumps reports malformed files.
        if isinstance(dump, dict) and dump.get("size") == "default" and safe_path(path.with_suffix(".png")).is_file():
            captures.add(f"{dump.get('screen')}/{dump.get('state')}")
    missing = observed - (captures & set(frames))
    if missing:
        problems.append(f"Samples without matching default capture and prototype: {sorted(missing)}")
    screens = lambda keys: {key.split("/")[0] for key in keys}
    if len(screens(observed)) < min(2, len(screens(frames))):
        problems.append("Sample two distinct screens when available, otherwise one")
    if len(screens(frames)) > 1:
        comparison = data.get("consistency")
        if not isinstance(comparison, str) or not comparison.strip():
            problems.append("Describe cross-screen consistency in consistency")
    for ref in contract["references"]:
        if not observed.intersection(ref["frames"]):
            problems.append(f"Missing comparison with {ref['source']}")
    return samples


def handoff_submit(args):
    require(args.role in HANDOFF_ROLES, f"Unknown handoff role {args.role}")
    folder = feature_path(args.id)
    data = handoff_input(args.input)
    problems = []
    outcome, category = args.outcome, CATEGORY.get(args.role)
    require(outcome in HANDOFF_ROLES[args.role],
            f"outcome {outcome} is not one of {', '.join(HANDOFF_ROLES[args.role])} for {args.role}")
    with ledger_lock(args.id):
        ledger = read_ledger(args.id)
        candidate = code_tree()
        handoff = {"id": f"h-{len(ledger['handoffs']) + 1}", "role": args.role, "outcome": outcome,
                   "candidate": candidate, "at": time.time(), "summary": str(data.get("summary") or ""),
                   "legacy_markdown": bool(data.get("legacy_markdown"))}
        if outcome in ("block", "blocked"):
            blocker = data.get("blocker") if isinstance(data.get("blocker"), dict) else {}
            missing = [field for field in BLOCKER_FIELDS if not str(blocker.get(field) or "").strip()]
            if missing:
                problems.append(f"blocker needs impediment, owner and resume_when; missing: {missing}")
            handoff["blocker"] = {field: blocker.get(field) for field in BLOCKER_FIELDS}
        verified = findings = []
        if category and outcome == "accept":
            verified = entries(data, "verified", "evidence", problems)
            expected = {item["id"] for item in open_findings(ledger, category)}
            given = {str(item.get("id")) for item in verified}
            if expected - given:
                problems.append(f"open {category} findings without a verified entry, still open: "
                                f"{sorted(expected - given)}")
            if given - expected and not data.get("legacy_markdown"):
                problems.append(f"verified IDs that are not open {category} findings: {sorted(given - expected)}")
            # Only open findings can close: the other verified entries stay in the handoff as the role wrote them.
            handoff["verified"] = verified
            verified = [item for item in verified if str(item.get("id")) in expected]
            if args.role == "validator":
                criteria = entries(data, "criteria", "result", problems)
                handoff["criteria"] = criteria
        if category and outcome in ("revise", "polish"):
            findings = entries(data, "findings", "evidence", problems)
            if not findings:
                problems.append(f"{outcome} needs findings: a list of {{id, evidence}}")
            handoff["findings"] = findings
        if args.role == "validator" and "coverage" in data:
            handoff["coverage"] = data["coverage"] = coverage_rows(data["coverage"])
            if outcome == "accept" and any(row["regressions"] for row in data["coverage"]):
                problems.append("coverage reports new failures on the candidate")
        if args.role == "visual" and outcome == "accept":
            handoff["samples"] = data["samples"] = visual_samples(folder, data, problems)
            if handoff["samples"]:
                handoff["consistency"] = data.get("consistency")
        else:
            data.pop("samples", None)
        report = REPORT.get(args.role)
        if report and outcome in ("accept", "revise", "polish"):
            atomic_write(safe_path(folder / report), render_report(args.role, outcome, data).encode())
        problems.extend(checked_role(argparse.Namespace(id=args.id, role=args.role, outcome=outcome,
                                                        input=None))["problems"])
        # An interim phase hands off without a verification: it ran the focal tests of what it touched.
        if outcome in ("implemented", "logic", "accept"):
            record, _ = verification_status(args.id, args.role)
            if record:
                handoff["evidence_record"] = digest(encoded(record))
                if record.get("tree") != candidate:
                    problems.append("the candidate changed after the evidence was recorded")
                if args.role == "validator":
                    missing = set(record.get("results", {})) - {str(item.get("id")) for item in handoff["criteria"]}
                    if missing:
                        problems.append(f"criteria has no {{id, result}} for the verified scenarios {sorted(missing)}")
        # The handoff is recorded as the role gave it, with what differs from the contract: the orchestrator decides.
        problems = list(dict.fromkeys(problems))
        handoff["problems"] = problems
        if category and outcome == "accept":
            for item in verified:
                ledger["findings"][f"{category}:{item['id']}"].update(
                    state="closed", closed={"handoff": handoff["id"], "candidate": candidate},
                    closure=item["evidence"])
        if category and outcome in ("revise", "polish"):
            for item in findings:
                ledger["findings"][f"{category}:{item['id']}"] = {
                    "id": item["id"], "category": category, "state": "open", "evidence": item["evidence"],
                    "opened": {"handoff": handoff["id"], "candidate": candidate}}
            counts = ledger["repair_counts"]
            # Repeated submissions before another implementation are events, not new repair cycles.
            for previous in reversed(ledger["handoffs"]):
                if previous.get("role") == "implementer" or previous.get("outcome") == "accept":
                    break
                if not previous.get("problems") and previous.get("outcome") == outcome and previous.get("findings") == findings:
                    handoff["duplicate_of"] = previous.get("duplicate_of") or previous["id"]
                    break
            if not problems and not handoff.get("duplicate_of"):
                counts[category] = counts.get(category, 0) + 1
        handoff["seal"] = handoff_seal(handoff)
        ledger["handoffs"].append(handoff)
        atomic_write(ledger_path(args.id), encoded(ledger))
    # How many repair rounds each category took is a fact; when that is too many is the orchestrator's call.
    return {"recorded": True, "handoff_id": handoff["id"], "seal": handoff["seal"], "problems": problems,
            "recurring_findings": recurring_findings(ledger),
            "ok": not problems, "repair_counts": ledger["repair_counts"],
            "open": [key for key, item in ledger["findings"].items() if item["state"] == "open"]}


def handoff_verify(args):
    ledger = read_ledger(args.id)
    handoff = next((item for item in ledger["handoffs"] if item["id"] == args.handoff), None)
    if handoff is None:
        return {"valid": False, "problems": [f"handoff_id {args.handoff!r} is not a sealed handoff of {args.id}"],
                "handoff": None, "open": [key for key, item in ledger["findings"].items() if item["state"] == "open"]}
    problems = []
    if handoff.get("seal") != handoff_seal(handoff):
        problems.append(f"handoff {args.handoff} does not match its seal")
    for key in ("role", "outcome"):
        expected = getattr(args, key)
        if expected and handoff[key] != expected:
            problems.append(f"handoff {args.handoff} is a {key} {handoff[key]}, the result says {expected}")
    if args.since is not None and handoff["at"] < args.since:
        problems.append(f"handoff {args.handoff} was submitted before this turn; submit this turn's handoff")
    if handoff is not ledger["handoffs"][-1] and any(item["role"] == handoff["role"]
                                                     for item in ledger["handoffs"][ledger["handoffs"].index(handoff) + 1:]):
        problems.append(f"handoff {args.handoff} is not the role's latest handoff")
    current = args.candidate or code_tree()
    if handoff["candidate"] != current:
        problems.append(f"the candidate changed after handoff {args.handoff}")
    # `valid` says whether this is the role's sealed, latest handoff for the current candidate; what its submit
    # found differs from the contract stays apart, in `submit_problems`.
    return {"valid": not problems, "problems": problems, "submit_problems": handoff.get("problems") or [],
            "handoff": handoff, "findings": ledger["findings"],
            "open": [key for key, item in ledger["findings"].items() if item["state"] == "open"]}


def handoff(args):
    if args.action in ("brief", "submit"):
        require(args.role, f"handoff {args.action} needs --role")
    if args.action == "brief":
        return handoff_brief(args)
    if args.action == "submit":
        require(args.outcome, "handoff submit needs --outcome")
        return handoff_submit(args)
    if args.action == "verify":
        require(args.handoff is not None, "handoff verify needs --handoff")
        return handoff_verify(args)
    if args.action == "defer":
        return handoff_defer(args)
    return handoff_migrate(args)


def manual_scenarios(ident):
    try:
        entry = load_index().get(ident)
        return [row["id"] for row in verification_plan(feature_path(ident), entry)["scenarios"]
                if row.get("mode") == "manual"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def handoff_defer(args):
    """Defer an open finding or a manual scenario that cannot be checked now, with the approval and reason given.

    A deferred item is no longer open; the close appends it to docs/PENDING.md with its approval. A deferral
    without an approval or a reason is recorded as given, and `problems` says what it lacks."""
    require(args.item and ":" in args.item, "handoff defer needs --item CATEGORY:ID (functional, visual or manual)")
    category, ident = args.item.split(":", 1)
    approval, reason = (" ".join((value or "").split()) for value in (args.approval, args.reason))
    problems = [message for value, message in ((approval, "no --approval: the deferral records no approval"),
                                               (reason, "no --reason: the deferral records no reason")) if not value]
    with ledger_lock(args.id):
        ledger = read_ledger(args.id)
        if category == "manual":
            require(ident in manual_scenarios(args.id), f"{ident} is not a manual scenario of verification-plan.json")
            item = ledger["findings"].setdefault(args.item, {"id": ident, "category": "manual", "state": "open",
                                                             "evidence": "manual scenario"})
        else:
            item = ledger["findings"].get(args.item)
            require(item, f"{args.item} is not a finding of {args.id}")
            if item["state"] != "open":
                problems.append(f"{args.item} was {item['state']}, not open")
        item.update(state="deferred", deferred={"approval": approval, "reason": reason, "at": time.time()})
        atomic_write(ledger_path(args.id), encoded(ledger))
    return {"deferred": args.item, "pending_doc": PENDING.as_posix(), "problems": problems, "ok": not problems}


def pending_items(ident):
    items = dict(deferred_items(ident))
    for row in verification_plan(feature_path(ident), load_index().get(ident))["scenarios"]:
        if row.get("mode") == "manual":
            key = "manual:" + row["id"]
            items.setdefault(key, {"deferred": {"reason": "Manual verification pending", "approval": ""}})
            items[key]["condition"] = " ".join(
                f"{row['environment']} — {row['entry']} ({row['data']}) → {row['expected']}".split())
    return list(items.items())


def deferred_items(ident):
    return [(key, item) for key, item in read_ledger(ident)["findings"].items() if item["state"] == "deferred"]


def handoff_migrate(args):
    """Import a contract < 8 feature's findings (board state and workflow-policy.json) into the ledger, once."""
    with ledger_lock(args.id):
        ledger = read_ledger(args.id)
        sources = []
        policy_text = read_text(safe_path(feature_path(args.id) / "workflow-policy.json"))
        if policy_text:
            policy = json.loads(policy_text)
            sources.append((policy.get("findings") or {}, policy.get("repair_counts") or {}))
        if args.input:
            state = json.loads(read_text(args.input) or "{}")
            sources.append((state.get("findings") or {}, state.get("repair_counts") or {}))
        imported = []
        for found, counts in sources:
            for key, item in found.items():
                category = item.get("category") or key.split(":", 1)[0]
                key = f"{category}:{item.get('id') or key.split(':', 1)[-1]}"
                current = ledger["findings"].get(key)
                if current and (current["state"] in ("closed", "deferred") or item.get("state") != "closed"):
                    continue
                ledger["findings"][key] = {"id": key.split(":", 1)[1], "category": category,
                                           "state": item.get("state", "open"),
                                           "evidence": item.get("evidence", ""),
                                           "opened": {"handoff": None, "candidate": item.get("candidate") or item.get("tree")},
                                           "migrated": True}
                imported.append(key)
            for category, count in counts.items():
                ledger["repair_counts"][category] = max(ledger["repair_counts"].get(category, 0), count)
        ledger["migrated"] = ledger.get("migrated") or {"from_contract": args.contract, "at": time.time()}
        atomic_write(ledger_path(args.id), encoded(ledger))
    return {"migrated": True, "imported": imported,
            "open": [key for key, item in ledger["findings"].items() if item["state"] == "open"]}


def ledger_open(ident):
    """Open findings, from the ledger, or from workflow-policy.json for a feature not migrated yet."""
    if ledger_path(ident).is_file():
        return [key for key, item in read_ledger(ident)["findings"].items() if item["state"] == "open"]
    policy_text = read_text(safe_path(feature_path(ident) / "workflow-policy.json")) or "{}"
    return [key for key, item in (json.loads(policy_text).get("findings") or {}).items() if item["state"] == "open"]


def log(args):
    progress = safe_path(feature_path(args.id) / "progress.md")
    require(progress.is_file(), f"Missing {progress}")
    title = " ".join(args.title.split())
    require(title, "Give the entry a title")
    body = (args.input.read_text(encoding="utf-8") if args.input else sys.stdin.read()).strip()
    require(body, "The entry is empty")
    require(not re.search(r"^#{1,2} ", body, re.M), "Use ### or deeper headings inside the entry")
    text = read_text(progress)
    heading = f"## {date.today()} — {title}"
    warnings = [] if len(body) <= PROGRESS_ENTRY else [
        f"The entry has {len(body)} characters; every role reads the last one, keep it under {PROGRESS_ENTRY}: "
        "what was done, decisions and the next step, with details in the plan, the code or the commit"]
    with progress.open("a", encoding="utf-8") as output:
        output.write(("" if text.endswith("\n\n") or not text else "\n" if text.endswith("\n") else "\n\n")
                     + f"{heading}\n\n{body}\n")
    result = {"id": args.id, "entry": heading}
    if warnings:
        result["warnings"] = warnings
    return result


# Sections a role does not need at startup, by lowercase heading (English and Spanish). A role with `keep` for a file
# gets only those sections of it; `specs: False` leaves out the touched specs.
CONTEXT_SKIPPED = {
    "implementer": {
        "feature.md": {"motivation", "motivación", "client summary",
                       "resumen para el cliente", "job story"},
        "plan.md": {"repository research", "investigación del repositorio", "validator checklist",
                    "checklist del validador"},
    },
    "validator": {
        "feature.md": {"motivation", "motivación", "job story"},
        "plan.md": {"repository research", "investigación del repositorio", "technical approach", "enfoque técnico",
                    "implementation steps", "pasos de implementación", "tasks", "tareas", "implementation phases",
                    "fases de implementación"},
    },
    "prototyper": {
        "feature.md": {"motivation", "motivación", "job story", "users and permissions", "usuarios y permisos",
                       "acceptance criteria", "criterios de aceptación", "open questions", "preguntas abiertas"},
        "plan.md": set(),
    },
    "visual": {
        "feature.md": {"motivation", "motivación", "job story", "users and permissions", "usuarios y permisos",
                       "delta", "open questions", "preguntas abiertas"},
        "plan.md": {"keep": {"visual design impact", "impacto en el diseño visual", "evidence to capture",
                             "evidencia que capturar"}},
        "specs": False,
    },
}
PHASES_SECTION = {"implementation phases", "fases de implementación"}
SPEC_SKIPPED = {"related areas", "áreas relacionadas", "history", "historial"}


def without_sections(text, skipped):
    """The text without the skipped level-2 sections, or with only those in `{"keep": ...}`."""
    parts = sections(text, 2)
    kept = text[:parts[0][1]] if parts else text
    dropped = []
    keep = skipped.get("keep") if isinstance(skipped, dict) else None
    for title, start, _, end in parts:
        if (title.casefold() not in keep) if keep is not None else (title.casefold() in skipped):
            dropped.append(title)
        else:
            kept += text[start:end]
    return kept.strip(), dropped


def progress_context(text):
    """The last entry in full; earlier entries only as their heading and recorded decisions."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    parts = sections(text, 2)
    if len(parts) < 2:
        return text.strip(), 0
    lines = [text[:parts[0][1]].strip()]
    for title, _, body, end in parts[:-1]:
        decisions = re.findall(r"^[-*]\s+(?:Decisions or deviations|Decisiones o desviaciones):.*$", text[body:end], re.M | re.I)
        lines.append("\n".join([f"## {title}", *decisions]))
    lines.append(text[parts[-1][1]:].strip())
    return "\n\n".join(lines), len(parts) - 1


def phase_context(plan, number):
    """The plan with only one implementation phase in full; the others keep their heading."""
    for title, _, body, end in sections(plan, 2):
        if title.casefold() not in PHASES_SECTION:
            continue
        phases = sections(plan[body:end], 3)
        require(1 <= number <= len(phases), f"plan.md has {len(phases)} phases, not phase {number}")
        text = plan[body:end]
        kept = [text[:phases[0][1]].strip()] + [
            text[start:stop].strip() if index == number else f"### {heading} (see plan.md)"
            for index, (heading, start, _, stop) in enumerate(phases, 1)]
        return plan[:body] + "\n".join(part for part in kept if part) + "\n\n" + plan[end:]
    raise ValueError("plan.md has no Implementation Phases section")


def spec_context(text, changed):
    """Spec rules in full; unchanged requirements only as headings, touched ones in full."""
    begin, end, lead, requirements = spec_requirements(text)
    head, _ = without_sections(text[:begin], SPEC_SKIPPED)
    body = [lead.strip()] + [value if ident in changed else value.splitlines()[0]
                             for ident, value in requirements.items()]
    tail, _ = without_sections(text[end:], SPEC_SKIPPED)
    return "\n\n".join(part for part in (head, "\n".join(body).strip(), tail) if part)


def context_tools(folder, role):
    """Only narrow optional probes for a complete automated plan. Visual dumps have separate needs."""
    if role not in MAP_ROLES:
        return None
    try:
        scenarios = verification_plan(folder, None)["scenarios"]
    except (OSError, ValueError):
        return None
    if not scenarios or any("requires" not in row for row in scenarios):
        return None
    return {name for row in scenarios for name in row["requires"].get("tools", [])}


def environment_excerpt(text, role, tools):
    """Keep local policies and free text. Strip only operational fields owned by the orchestrator."""
    parts = sections(text, 2)
    result = text[:parts[0][1]] if parts else text
    for title, start, body, end in parts:
        key = title.casefold()
        content = text[body:end]
        if key in SETUP_SECTIONS:
            # Keep restrictions alongside commands, even in a section normally used just for installation.
            content = re.sub(r"(?m)^([-*] +(?:[^\n`]*? — )?)`[^`\n]+`[ \t]*$", r"\1[setup]", content)
        elif key in ENVIRONMENT_SECTIONS["services"] | ENVIRONMENT_SECTIONS["integration"]:
            content = re.sub(r" — (?:start|stop|logs): *`[^`\n]+`(?= — |$)", "", content, flags=re.M)
        elif key in ENVIRONMENT_SECTIONS["optional"] and (role == "prototyper" or tools is not None):
            # An annotated item can contain a project exception. Only omit bare declarations.
            content = re.sub(r"(?m)^[-*] +`([\w.+-]+)`[ \t]*$",
                             lambda match: match[0] if match[1] in (tools or ()) else "", content)
        result += text[start:body] + content
    return result.strip()


def environment_context(folder, role):
    text = read_text(safe_path(ENVIRONMENT)) or "ENVIRONMENT.md: missing"
    tools = context_tools(folder, role)
    excerpt = environment_excerpt(text, role, tools)
    lines = [excerpt]
    if excerpt != text.strip() or tools is not None:
        lines.append("Full commands and optional tools: ENVIRONMENT.md")
    if role == "prototyper":
        return "\n".join(lines)
    host = environment(optional_tools=tools)
    describe = lambda item: f"{item['tool']} {item.get('version') or ''} ({item['path']})".replace("  ", " ")
    groups = [("Present", list(map(describe, host["present"]))),
              ("Required but missing or old", host["missing"] + list(map(describe, host["outdated"]))),
              ("Optional missing", host["optional_missing"]),
              ("Services down", [item["service"] for item in host["services_down"]]),
              ("Invalid entry", host["invalid"])]
    summary = [f"- {label}: {', '.join(values)}" for label, values in groups if values]
    if summary:
        lines.extend(["", "## This host", *summary])
    return "\n".join(lines)


# The code map: the files a feature changed or its phase anchors, with their declarations and line ranges, so a
# new session reads a symbol's range instead of exploring code an earlier session already read.
MAP_ROLES = {"implementer", "validator"}
MAP_SYMBOLS = 40
MAP_LINES = 200
MAP_FILE_LINES = 5000
MODIFIERS = {
    "swift": "public|private|fileprivate|internal|open|final|static|class|override|mutating|nonisolated|convenience"
             "|required|indirect|lazy|weak|unowned|dynamic",
    "kotlin": "public|private|protected|internal|open|abstract|data|sealed|inline|value|override|suspend|enum"
              "|annotation|companion|inner|operator|infix|tailrec|expect|actual",
    "c": "public|private|protected|internal|static|final|abstract|sealed|partial|async|override|virtual|readonly"
         "|synchronized|default|unsafe|extern|new",
    "ts": "export|default|declare|abstract|async|public|private|protected|static|readonly|override|get|set",
}
DECLARATIONS = {
    "swift": [rf"^(\s*)(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:{MODIFIERS['swift']})\s+)*"
              r"(class|struct|enum|protocol|extension|actor|func|init|typealias)\b\s*([\w.]*)",
              rf"^(\s*)(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:{MODIFIERS['swift']})\s+)*(var)\s+(\w+)[^=]*\{{\s*$"],
    "kotlin": [rf"^(\s*)(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:{MODIFIERS['kotlin']})\s+)*"
               r"(class|interface|object|fun)\b\s*(?:<[^>]*>\s*)?([\w.]*)"],
    "c": [rf"^(\s*)(?:\[[^\]]*\]\s*)*(?:(?:{MODIFIERS['c']})\s+)*(class|interface|enum|record|struct)\s+(\w+)",
          rf"^(\s+)(?:(?:{MODIFIERS['c']})\s+)+()[\w<>\[\],.?]+(?:<[^>]*>)?\s+(\w+)\s*\("],
    "ts": [rf"^(\s*)(?:(?:{MODIFIERS['ts']})\s+)*(class|interface|type|enum|function\*?)\s+(\w+)",
           r"^(\s*)(?:export\s+)?(?:const|let)\s+()(\w+)\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::[^=]+)?=>",
           rf"^(\s+)(?:(?:{MODIFIERS['ts']})\s+)*()(?!(?:if|for|while|switch|catch|return|function)\b)(\w+)\s*"
           r"(?:<[^>]*>)?\([^)]*\)\s*(?::\s*[^{]+)?\{\s*$"],
    "python": [r"^(\s*)(?:async\s+)?(def|class)\s+(\w+)"],
    "go": [r"^()(func|type)\s+(?:\([^)]*\)\s*)?(\w+)"],
    "rust": [r"^(\s*)(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+|const\s+)*(fn|struct|enum|trait|impl|mod)\b\s*"
             r"(?:<[^>]*>\s*)?([\w:]+)"],
    "ruby": [r"^(\s*)(class|module|def)\s+([\w.:?!]+)"],
    "php": [r"^(\s*)(?:(?:abstract|final|public|private|protected|static)\s+)*(class|interface|trait|enum|function)\s+(\w+)"],
    "dart": [r"^(\s*)(?:abstract\s+|sealed\s+|base\s+|final\s+)*(class|mixin|extension|enum)\s+(\w+)"],
}
LANGUAGES = {".swift": "swift", ".kt": "kotlin", ".kts": "kotlin", ".java": "c", ".cs": "c", ".ts": "ts",
             ".tsx": "ts", ".js": "ts", ".jsx": "ts", ".mjs": "ts", ".cjs": "ts", ".vue": "ts", ".svelte": "ts",
             ".py": "python", ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php", ".dart": "dart"}
DECLARATION_PATTERNS = {language: [re.compile(pattern) for pattern in patterns]
                        for language, patterns in DECLARATIONS.items()}


def symbols(path):
    """Each declaration of a source file as (depth, `kind name`, first line, last line), or None if not source."""
    language = LANGUAGES.get(path.suffix.lower())
    text = read_text(path) if language else None
    if text is None:
        return None
    lines = text.split("\n")
    found = []
    for number, line in enumerate(lines, 1):
        for pattern in DECLARATION_PATTERNS[language]:
            match = pattern.match(line)
            if match:
                indent, kind, name = match.groups()
                found.append((len(indent.expandtabs(4)), f"{kind} {name}".strip(), number))
                break
    while lines and not lines[-1].strip():
        lines.pop()
    result, levels = [], sorted({indent for indent, _, _ in found})
    for index, (indent, label, first) in enumerate(found):
        last = next((start - 1 for other, _, start in found[index + 1:] if other <= indent), len(lines))
        # Not the blank lines and closing braces of the enclosing declaration that follow it.
        while last > first and (not lines[last - 1].strip() or (
                re.fullmatch(r"[}\])]+;?", lines[last - 1].strip())
                and len(lines[last - 1]) - len(lines[last - 1].lstrip()) < indent)):
            last -= 1
        result.append((levels.index(indent), label, first, last))
    return result


def map_base():
    """The commit the feature branch started from: its merge base with the principal branch."""
    names = [os.environ.get("PROJECT_WORKFLOW_BASE", ""), "develop", "main", "master"]
    try:
        current = git("rev-parse", "--abbrev-ref", "HEAD")
    except (OSError, subprocess.CalledProcessError):
        return None
    for name in filter(None, names):
        if name == current:
            continue
        try:
            return git("merge-base", "HEAD", name)
        except subprocess.CalledProcessError:
            continue
    return None


def changed_files(base):
    """The files changed since `base` (or uncommitted, without a base), with their git status letter."""
    changes = {}
    try:
        diff = git("diff", "--name-status", "--no-renames", base or "HEAD")
        untracked = git("ls-files", "--others", "--exclude-standard")
    except subprocess.CalledProcessError:
        return changes
    for line in diff.splitlines():
        status, _, name = line.partition("\t")
        changes[name] = status[:1]
    for name in untracked.splitlines():
        changes[name] = "A"
    return changes


def plan_anchors(plan, tracked):
    """The repository files a plan text names in backticks, resolved to tracked paths when it shortens them."""
    found = []
    for token in re.findall(r"`([^`\s]+\.[A-Za-z0-9]{1,6})`", plan):
        token = token.lstrip("./")
        if Path(token).is_file():
            found.append(token)
            continue
        matches = [name for name in tracked if name.endswith("/" + token)]
        if len(matches) == 1:
            found.append(matches[0])
    return list(dict.fromkeys(found))


def code_map(folder, plan, phase):
    """The code map block: changed and anchored files, each with its declarations and line ranges."""
    base = map_base()
    changes = changed_files(base)
    try:
        tracked = git("ls-files").splitlines()
    except subprocess.CalledProcessError:
        tracked = []
    scope = phase_text(plan, phase) if plan and phase is not None else plan or ""
    anchored = plan_anchors(scope, sorted({*tracked, *changes}))
    skipped = (folder.as_posix() + "/", SPECS.as_posix() + "/", INDEX.as_posix())
    files = [name for name in dict.fromkeys([*anchored, *sorted(changes)]) if not name.startswith(skipped)]
    lines, budget = [], MAP_LINES
    for name in files:
        status = {"A": "new", "D": "deleted"}.get(changes.get(name), "changed" if name in changes else "unchanged")
        tags = [status] + (["anchored in this phase" if phase is not None else "anchored in the plan"]
                           if name in anchored else [])
        path = Path(name)
        if status == "deleted" or not path.is_file():
            lines.append(f"- `{name}` ({', '.join(tags)})")
            continue
        try:
            total = len((read_text(path) or "").splitlines())
        except (OSError, UnicodeDecodeError):
            lines.append(f"- `{name}` ({', '.join(tags)}, binary)")
            continue
        found = symbols(path) if total <= MAP_FILE_LINES else None
        # Types and their members for the files the work anchors; only the types for the rest.
        found = [item for item in found or [] if item[0] <= (1 if name in anchored or phase is None else 0)]
        lines.append(f"- `{name}` ({', '.join(tags)}, {total} lines)")
        if not found:
            continue
        if budget <= 0:
            lines[-1] += ": declarations omitted, search it"
            continue
        shown = found[:min(MAP_SYMBOLS, budget)]
        lines += [f"{'  ' * (depth + 1)}- {first}-{last} `{label}`" for depth, label, first, last in shown]
        if len(shown) < len(found):
            lines.append(f"{'  ' * 1}- … {len(found) - len(shown)} more declarations: search them")
        budget -= len(shown)
    since = f"since commit `{base[:12]}` (`git diff {base[:12]} -- <file>` shows a file's change)" if base \
        else "uncommitted"
    head = ["Files this feature changed " + since + (" and the files this phase anchors" if phase is not None
            else " and the files the plan anchors") + ", recomputed from the worktree now, with each declaration's "
            "line range. Read a symbol's range (offset and limit) instead of searching for it or reading the whole "
            "file; search only for what the map does not list."]
    return "\n".join(head + [""] + (lines or ["- none yet"]))


def phase_text(plan, number):
    """The text of one implementation phase of the plan, or the whole plan when it has no such phase."""
    for title, _, body, end in sections(plan, 2):
        if title.casefold() in PHASES_SECTION:
            phases = sections(plan[body:end], 3)
            if 1 <= number <= len(phases):
                _, start, _, stop = phases[number - 1]
                return plan[body:end][start:stop]
    return plan


class PrototypeDigest(HTMLParser):
    """The text outline of a prototype: per frame, its data-ids nested as in the page with their copy, and the
    notes in full. Styles, scripts and drawings are left out."""

    SKIPPED = {"style", "script", "svg", "head", "template"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        # Open elements as (tag, index of the line of their data-id or None); skipping counts open skipped tags.
        self.lines, self.stack, self.skipping, self.inside = [], [], 0, False

    def depth(self):
        return sum(1 for _, line in self.stack if line is not None)

    def handle_starttag(self, tag, attrs):
        values = {key: value or "" for key, value in attrs}
        if self.skipping or tag in self.SKIPPED:
            self.skipping += tag not in self.VOID
            return
        if values.get("data-screen") or values.get("id") == "notes":
            self.inside, self.stack = True, []
            self.lines.append("\n### " + (f"{values['data-screen']}/{values.get('data-state') or 'main'}"
                                           if values.get("data-screen") else "Notes"))
        if not self.inside:
            return
        line, indent = None, "  " * self.depth()
        if values.get("data-id"):
            line = len(self.lines)
            traits = values.get("data-fidelity")
            self.lines.append(f"{indent}- `{values['data-id']}`" + (f" [{traits}]" if traits else ""))
            indent += "  "
        if tag == "img" and values.get("src"):
            self.lines.append(f"{indent}- img `{values['src']}`" + (f" «{values['alt']}»" if values.get("alt") else ""))
        if tag in ("input", "textarea") and (values.get("value") or values.get("placeholder")):
            self.lines.append(f"{indent}- {tag} «{values.get('value') or values['placeholder']}»")
        if tag not in self.VOID:
            self.stack.append((tag, line))

    def handle_endtag(self, tag):
        if self.skipping:
            self.skipping -= tag not in self.VOID
            return
        if tag in self.VOID or not any(open_tag == tag for open_tag, _ in self.stack):
            return
        while self.stack.pop()[0] != tag:
            pass
        self.inside = self.inside and bool(self.stack)

    def handle_data(self, data):
        text = " ".join(data.split())
        if self.skipping or not self.inside or not text:
            return
        owner = next((line for _, line in reversed(self.stack) if line is not None), None)
        if owner is not None and owner == len(self.lines) - 1:
            self.lines[owner] += (" · «" if "«" in self.lines[owner] else " «") + text + "»"
        else:
            self.lines.append(f"{'  ' * self.depth()}- «{text}»")


def prototype_digest(folder):
    """The prototype as a text outline, or None when the feature has none."""
    text = read_text(safe_path(folder / "prototype/prototype.html"))
    if text is None:
        return None
    parser = PrototypeDigest()
    parser.feed(text)
    parser.close()
    return ("Text outline of prototype/prototype.html: per frame, each data-id nested as in the page with its copy, "
            "images, declared traits and notes. Render selected frames for fidelity. Plan and notes "
            "say what is fixed.\n" + "\n".join(parser.lines).strip())


# The records of earlier rounds a role reads again in every round: served with the context instead.
ROLE_RECORDS = {"validator": ("validation.md",), "visual": ("visual-review.md",)}
# The subcommands each role runs, so the role does not read the CLI reference to find them.
ROLE_COMMANDS = {
    "planner": "`revision <id>`, `check-delta <id>`, `status <id> specified --role planner`, `log <id> --title T`.",
    "prototyper": "`check-visual <id> --stage design`, `check-role <id> --role prototyper`, `log <id> --title T`.",
    "implementer": "`verify-handoff <id> --actor implementer` (add `--partial` for interim phases), `check-tests <id>`, "
                   "`status <id> <status> --role implementer`, `log <id> --title T`.",
    "validator": "`verify-handoff <id> --actor validator`, `check-delta <id>`, `check-tests <id>`, `log <id> --title T`.",
    "visual": "`verify-handoff <id> --actor visual`, `check-visual <id> --stage implementation`, `log <id> --title T`.",
}


def context(args):
    folder = feature_path(args.id)
    skipped = CONTEXT_SKIPPED[args.role]
    require(args.phase is None or args.role == "implementer", "--phase is only for the implementer")
    blocks, notes = [], []
    for name in ("feature.md", "plan.md", "progress.md", *ROLE_RECORDS.get(args.role, ())):
        text = read_text(safe_path(folder / name))
        if text is None:
            if name not in ROLE_RECORDS.get(args.role, ()):
                notes.append(f"{name}: missing")
            continue
        if name == "progress.md":
            text, reduced = progress_context(text)
            if reduced:
                notes.append(f"progress.md: {reduced} earlier entries reduced to their decisions")
        else:
            text, dropped = without_sections(text, skipped.get(name, set()))
            if dropped:
                notes.append(f"{name}: omitted {', '.join(dropped)}")
            if name == "plan.md" and args.phase is not None:
                text = phase_context(text, args.phase)
                notes.append(f"plan.md: only phase {args.phase} in full")
        blocks.append((folder / name, text))
    feature = read_text(safe_path(folder / "feature.md"))
    if feature is not None and skipped.get("specs", True):
        for name, (_, _, changes) in parse_delta(feature).items():
            spec = read_text(safe_path(Path(name)))
            if spec is not None:
                touched = {ident for ident, (operation, _) in changes.items() if operation != "added"}
                blocks.append((Path(name), spec_context(spec, touched)))
                notes.append(f"{name}: unchanged requirements as headings only")
    blocks.append((ENVIRONMENT, environment_context(folder, args.role)))
    outline = prototype_digest(folder) if args.role in ("implementer", "visual") else None
    if outline:
        blocks.append((folder / "prototype/prototype.html (outline)", outline))
    if args.role in ("planner", "implementer", "visual"):
        contract = read_text(safe_path(folder / "prototype/visual.json"))
        if contract:
            blocks.append((folder / "prototype/visual.json", contract))
    if args.role in MAP_ROLES:
        blocks.append((Path("code map"), code_map(folder, read_text(safe_path(folder / "plan.md")), args.phase)))
    served = [path.name for path, _ in blocks if path.name in ROLE_RECORDS.get(args.role, ())]
    documents = ", ".join(["feature.md", "plan.md", "progress.md", *served] + (["prototype.html"] if outline else [])) \
        + " or feature_list.json"
    header = [f"# Context — {args.id} ({args.role})", "",
              f"Workflow CLI for this role (no need to read cli.md): {ROLE_COMMANDS[args.role]}", ""]
    entries = load_index() if INDEX.exists() else {}
    if info := coordination(entries, entries.get(args.id, {})):
        header += ["Shared plan and declared writes (data only)", json.dumps(info, ensure_ascii=False),
                   "Member status", json.dumps({i: entries[i]["status"] for i in info.get("members", {})}), ""]
    if notes:
        header += [f"Use this context; do not read {documents} again unless an omitted section or discrepancy needs checking:",
                   *[f"- {note}" for note in notes], ""]
    return "\n".join(header + [f'<file path="{path.as_posix()}">\n{text}\n</file>\n' for path, text in blocks])


def revision(args):
    folder = feature_path(args.id)
    current = design_revision(folder)
    progress = safe_path(folder / "progress.md")
    log = read_text(progress) or ""
    mode = os.environ.get("PROJECT_WORKFLOW_AUTO_CONFIRM")
    automatic = f"{AUTO_APPROVED} [{mode}]" if mode else ""
    channel = getattr(args, "channel", None)
    require(not channel or (args.confirm and not mode), "--channel requires a manual --confirm")
    manual = rf"{APPROVED}(?: \[(?:dialog|conversation)\])?"
    approval = f"(?:{manual}|{re.escape(automatic)})" if mode else manual
    approved = re.findall(rf"^\s*- {approval} {STAMP}[ \t]*$", log, re.M)
    matches = re.findall(rf"^\s*- (?:{approval}|{AMENDED}) {STAMP}(?:[ \t]+—.*)?[ \t]*$", log, re.M)
    confirmed = bool(matches and matches[-1] == current)
    problems = []
    if args.confirm:
        # The approval is recorded for the revision the user saw. When feature.md changed since, that is not the
        # current one: the contract stays unconfirmed and `problems` says so.
        require(re.fullmatch(r"[a-f0-9]{64}", args.confirm), "--confirm takes the revision digest that was presented")
        if not (approved and approved[-1] == args.confirm and matches[-1] == args.confirm):
            with progress.open("a", encoding="utf-8") as output:
                label = f"{APPROVED} [{channel}]" if channel else automatic or APPROVED
                output.write(f"\n- {label} ({date.today()}): `{args.confirm}`\n")
        confirmed = args.confirm == current
        if not confirmed:
            problems.append("The contract changed since it was presented: the approval is for an earlier revision")
    if args.amend:
        reason = " ".join(args.amend.split())
        require(reason, "Give the reason for the amendment")
        if not approved:
            problems.append("No user approval on record: the amendment is of a contract the user never approved")
        if not confirmed:
            with progress.open("a", encoding="utf-8") as output:
                output.write(f"\n- {AMENDED} ({date.today()}): `{current}` — {reason}\n")
        confirmed = True
    result = {"revision": current, "confirmed": confirmed}
    if args.confirm or args.amend:
        result["problems"] = problems
    return result


def make_file(path, contents, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(contents)
    if mode is not None:
        path.chmod(mode)


def harness_agents(summary, language):
    docs = [name for name in ("CONTEXT.md", "docs/build-brief.md", "docs/domain-model.md",
                             "docs/specs/", "DESIGN.md") if Path(name).exists() or name == "docs/specs/"]
    links = "\n".join(f"- `{name}`" for name in docs)
    if "DESIGN.md" in docs:
        links += (" — Reutiliza el inventario visual y actualízalo al cambiar componentes, variantes o estilos compartidos."
                  if language == "es" else
                  " — Reuse the visual inventory and update it when shared components, variants or styles change.")
    if language == "es":
        return f"""# Instrucciones del proyecto

{summary}

## Referencias

{links}

## Flujo de trabajo

- Usa `docs/features/feature_list.json` como índice y fuente de estados. Los contratos, planes y registros viven en `docs/features/<id>/`.
- Trabaja en una feature a la vez en cada checkout; el tablero de features las ejecuta en paralelo, cada una en su propio worktree. Usa `feature-flow` para seleccionar o reanudar una feature y registrar el progreso. Usa `feature-propose` para añadir trabajo al backlog.
- `ENVIRONMENT.md` lista las herramientas obligatorias y opcionales y los problemas de entorno conocidos. Ejecuta `./init.sh` para las comprobaciones habituales. Sigue el plan y registra evidencias en `progress.md`.
- Tras la validación independiente y las aprobaciones aplicables, `feature-flow` actualiza las specs y archiva la feature.
"""
    return f"""# Project Agent Instructions

{summary}

## References

{links}

## Workflow

- Use `docs/features/feature_list.json` for the index and statuses. Contracts, plans and session logs live in `docs/features/<id>/`.
- Work on one feature at a time in each checkout; the feature board runs features in parallel, each in its own worktree. Use `feature-flow` to select or resume a feature and record progress. Use `feature-propose` to add work to the backlog.
- `ENVIRONMENT.md` lists the required and optional tools and known environment issues. Run `./init.sh` for standard checks. Follow the plan and capture evidence in `progress.md`.
- After independent validation and applicable approvals, `feature-flow` updates the specs and archives the feature.
"""


def scaffold(args):
    if args.kind == "feature":
        require(args.id and args.input, "Feature scaffold needs an ID and --input JSON")
        folder = feature_path(args.id)
        require(not feature_path(args.id, True).exists(), f"ID already archived: {args.id}")
        data = json.loads(args.input.read_bytes())
        require(isinstance(data, dict), "Expected a JSON object for a feature")
        labels = data.get("headings", {})
        require(all(isinstance(data.get(key), str) and data[key].strip() for key in ("title", "summary", "motivation", "scope", "impact")),
                "Feature input needs title, summary, motivation, scope and impact")
        require(isinstance(labels, dict) and all(isinstance(value, str) and value.strip() and len(value.splitlines()) == 1 for value in labels.values()),
                "Scaffold headings must be single lines")
        title = data["title"]
        require(len(title.splitlines()) == 1, "Feature title must be one line")
        body = f"# {title}\n\n- Id: `{args.id}`\n"
        for key, heading in (("summary", "Summary"), ("motivation", "Motivation"), ("scope", "Agreed Scope"),
                             ("impact", "Impact On Specs")):
            body += f"\n## {labels.get(key, heading)}\n\n{data[key]}\n"
        body += "\n## Delta\n\n## Acceptance Criteria\n"
        files = {folder / "feature.md": body,
                 folder / "progress.md": f"# {labels.get('progress', 'Progress')} — {title}\n"}
        for path, data in files.items():
            existing = read_text(safe_path(path))
            require(existing in (None, data), f"Existing feature artifact differs: {path}")
        for path, data in files.items():
            if not path.exists():
                make_file(path, data)
        return {"paths": [str(path) for path in files]}

    agents = safe_path("AGENTS.md")
    init = safe_path("init.sh")
    index = safe_path(INDEX)
    claude = Path("CLAUDE.md")
    require(not os.path.lexists(claude) or (claude.is_symlink() and os.readlink(claude) == "AGENTS.md"),
            "Existing CLAUDE.md needs separate reconciliation before scaffolding")
    agents_text = args.agents.read_text(encoding="utf-8") if args.agents else None
    if args.summary and not agents_text:
        agents_text = harness_agents(args.summary, args.language)
    init_text = args.init.read_text(encoding="utf-8") if args.init else None
    require(agents.exists() or agents_text, "Provide --agents or --summary for a new AGENTS.md")
    require(init.exists() or init_text or args.pre_bootstrap, "Provide --init or --pre-bootstrap")
    if not agents.exists():
        make_file(agents, agents_text)
    if not init.exists():
        pending = "Preparación de la aplicación pendiente." if args.language == "es" else "Application bootstrap pending."
        make_file(init, init_text or f'#!/usr/bin/env bash\nset -euo pipefail\nprintf "%s\\n" "{pending}"\n', 0o755)
    if not index.exists():
        make_file(index, "[]\n")
    if not claude.is_symlink():
        claude.symlink_to(agents.name)
    if not ENVIRONMENT.exists():
        make_file(ENVIRONMENT, ENVIRONMENT_SKELETON)
    if not PROJECT_VERSION.exists():
        record_version(migrations()[0]["version"])
    return {"paths": [str(path) for path in (agents, claude, init, ENVIRONMENT, PROJECT_VERSION, index)]}


def render_spec(name, before, prefix, purpose, changes, ident, fixed, today):
    if before is None:
        title = Path(name).stem.replace("-", " ").capitalize()
        before = (f"# {title}\n\n- Prefix: `{prefix}`\n- Status: active\n\n"
                  f"## Purpose\n\n{purpose}\n\n## Domain Concepts\n\n## Business Rules\n\n"
                  "## Requirements\n\n## Related Areas\n\n## History\n\n"
                  "| Date | Source | Change |\n|---|---|---|\n")
    begin, end, lead, requirements = spec_requirements(before)
    deltas = []
    operations = {"added": "+", "modified": "~", "removed": "-"}
    for req, (operation, content) in changes.items():
        deltas.append(operations[operation] + req)
        if operation == "removed":
            del requirements[req]
            continue
        if operation == "modified":
            content = merge_requirement(requirements[req], content)
        requirements[req] = re.sub(r"^[-*]\s+(?:Tests|Pruebas):[^\n]*\n?", "", content, flags=re.M | re.I).rstrip()
    lead = lead.replace("_No requirements implemented yet._", "").strip()
    body = [lead] if lead else []
    body.extend(requirements[key] for key in sorted(requirements, key=lambda key: int(key.rsplit("-", 1)[1])))
    if not requirements:
        body.append("_No requirements implemented yet._")
    result = before[:begin] + "\n" + "\n\n".join(body) + "\n\n" + before[end:]
    if requirements:
        result = re.sub(r"^(- Status:) no requirements implemented yet[ \t]*$", r"\1 active", result, flags=re.M)
    if fixed:
        _, _, start, end = heading_section(result, "Known Defects", "Defectos conocidos")
        lines = result[start:end].splitlines(keepends=True)
        for defect in fixed:
            require(isinstance(defect, str) and defect.startswith(("- ", "* ")) and len(defect.splitlines()) == 1,
                    "Fixed defects must match complete Markdown list lines")
            matches = [index for index, line in enumerate(lines) if line.rstrip("\n") == defect]
            require(len(matches) == 1, f"Ambiguous or missing fixed defect in {name}: {defect}")
            index = matches[0]
            require(index + 1 == len(lines) or not lines[index + 1].startswith((" ", "\t")),
                    f"Multiline defect needs manual review in {name}")
            del lines[index]
        result = result[:start] + "".join(lines) + result[end:]
    _, _, start, end = heading_section(result, "History", "Historial")
    history = result[start:end].strip()
    require(history.startswith("|") and re.search(r"^\|\s*:?-+", history, re.M), f"Unsupported History table in {name}")
    require(not re.search(rf"^\|[^|]+\|\s*{re.escape(ident)}\s*\|", history, re.M),
            f"History already contains {ident} in {name}")
    suffix = "\n\n" if result[end:] else "\n"
    return result[:start] + f"\n{history}\n| {today} | {ident} | {', '.join(deltas)} |" + suffix + result[end:]


def path_hash(path):
    content = read_bytes(path)
    return digest(content) if content is not None else None


def inventory(folder):
    require(folder.is_dir(), f"Missing feature folder: {folder}")
    result = {}
    for entry in folder.rglob("*"):
        if entry.relative_to(folder).parts[0] in REVIEW_ONLY:
            continue
        safe_path(entry)
        require(entry.is_file() or entry.is_dir(), f"Unsupported artifact: {entry}")
        result[entry.relative_to(folder).as_posix()] = path_hash(entry) if entry.is_file() else "directory"
    return result


def discard_review_artifacts(folder):
    for name in REVIEW_ONLY:
        path = folder / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()


ARCHIVE_MARKER = "<!-- project-workflow:archive-v1 -->"
REVIEW_LINK = re.compile(r"!?\[([^\]\n]+)\]\((?:\./)?(?:prototype|screenshots)/[^)\n]*\)")


METRICS_MARKER = "<!-- project-workflow:metrics-v1 -->"


def metric_lines(data, archive=False):
    """Compact human view. Keep times from two overlapping sources separate."""
    coverage = data["coverage"]
    lines = []
    scenarios = coverage["scenarios"]
    if coverage["limited"]:
        lines.append("Validación funcional aprobada con limitaciones")
    if not archive and coverage["known_failures"]:
        lines.append("Fallos conocidos del control automático — " + ", ".join(coverage["known_failures"]))
    if not archive and scenarios and scenarios["passed"] is not None:
        lines.append(f"Escenarios automáticos aprobados — {scenarios['passed']} de {scenarios['total']}")
    if coverage["suites"]:
        for row in coverage["suites"]:
            result = {"skipped": "Sin ejecutar", "unknown": "Sin datos"}.get(row["status"],
                      f"{row['passed']}/{row['total']}")
            details = [row["suite"], result, row["environment"]]
            for key, label in (("previous", "fallos previos"), ("regressions", "regresiones"),
                               ("unclassified", "fallos sin comparación con la base")):
                if row[key]:
                    details.append(f"{len(row[key])} {label}")
            if row["status"] in ("skipped", "unknown"):
                details.append(row["evidence"])
            lines.append(" · ".join(" ".join(part.split()) for part in details))
    elif coverage["report"]:
        lines.append("Suites complementarias — Sin datos estructurados. Consultar el informe de validación.")
    implementation = data["implementation"]
    if implementation:
        repairs = implementation["repairs"]
        lines.append(f"Entregas — {implementation['deliveries']} · Reparaciones funcionales — {repairs['functional']} "
                     f"· Visuales — {repairs['visual']} · Hallazgos recurrentes — {len(implementation['recurring'])}")
    attempts_summary = data["attempts"]
    if attempts_summary:
        line = f"Verificaciones — {attempts_summary['count']} · Reintentos sobre el mismo candidato — {attempts_summary['same_candidate_retries']}"
        if attempts_summary["environment_retries"] is not None:
            line += f" · Por entorno — {attempts_summary['environment_retries']}"
        if repeats := attempts_summary["repeated_passes"]:
            line += f" · Verificaciones repetidas tras pasar — {repeats['count']} ({repeats['seconds']:.1f} s)"
        lines.append(line)
        if failures := attempts_summary["failures_by_kind"]:
            labels = {"environment": "entorno", "check": "comprobación", "unknown": "sin clasificar"}
            lines.append("Fallos — " + " · ".join(f"{label} {failures[key]}" for key, label in labels.items()
                                                 if key in failures))
    timing = data["timing"]
    if timing and timing["phase_seconds"]:
        totals = {}
        for phase in timing["phase_seconds"].values():
            for kind, seconds in phase.items():
                totals[kind] = totals.get(kind, 0) + seconds
        names = {"active": "Trabajo", "repeat": "Repetición", "human": "Espera humana", "service": "Servicio",
                 "channel": "Canal", "environment": "Entorno"}
        lines.append(" · ".join(f"{names[kind]} — {seconds:.1f} s" for kind, seconds in totals.items()))
        lines.append(f"Aprobaciones previstas — {timing['planned_approvals']} · Pausas — {sum(timing['pauses'].values())}")
        if timing["first_close_ready"] is not None:
            lines.append("Cierre listo al primer intento — " + ("Sí" if timing["first_close_ready"] else "No"))
    else:
        lines.append("Tiempos de fase — Sin datos")
    return lines


def archive_metrics(folder):
    data = feature_metrics(folder)
    lines = [METRICS_MARKER, "### Métricas", ""]
    for line in metric_lines(data, archive=True):
        # Evidence can mention retired links. Keep it plain text inside this navigation header.
        lines.append("- " + html.escape(line).replace("[", "&#91;").replace("]", "&#93;"))
    return "\n".join(lines) + "\n\n"


def archive_header(folder, entry, feature, validation):
    """Report only recorded facts. Old archives may predate any of the structured records."""
    unknown = "Sin información registrada"

    def record(name):
        data = json.loads(read_bytes(safe_path(folder / name)) or b"{}")
        require(isinstance(data, dict), f"Invalid archive record: {folder / name}")
        return data

    def verdict(text):
        values = VERDICT.findall(single_verdict(text))
        labels = {"accept": "Aprobada", "revise": "Revisión solicitada", "polish": "Ajustes solicitados",
                  "block": "Bloqueada"}
        return labels.get(values[0], unknown) if len(values) == 1 else unknown

    def literal(value):
        return "`" + " ".join(str(value).replace("`", "'").split()) + "`"

    visual = read_text(safe_path(folder / "visual-review.md"))
    visual_result = verdict(visual or "") if visual is not None or entry.get("visual") is not False else "No aplica"
    decision_log = read_text(safe_path(folder / "decisions.jsonl"))
    decisions = sum(bool(line.strip()) for line in decision_log.splitlines()) if decision_log is not None else unknown
    findings = record("handoff-ledger.json").get("findings")
    opened = deferred = unknown
    limits = []
    if isinstance(findings, dict):
        require(all(isinstance(row, dict) for row in findings.values()), f"Invalid findings: {folder}")
        opened = sum(row.get("state") == "open" for row in findings.values())
        pending = [key for key, row in findings.items() if row.get("state") == "deferred"]
        deferred = len(pending)
        if pending:
            limits.append("Aplazados — " + ", ".join(map(literal, pending)))
    validator = record("verification-validator.json")
    scenarios = record("verification-plan.json").get("scenarios")
    coverage = manual = unknown
    if isinstance(scenarios, list) and scenarios:
        require(all(isinstance(row, dict) and isinstance(row.get("id"), str) for row in scenarios),
                f"Invalid scenarios: {folder}")
        manual_ids = [row["id"] for row in scenarios if row.get("mode") == "manual"]
        manual = len(manual_ids)
        if manual_ids:
            limits.append("Comprobación manual — " + ", ".join(map(literal, manual_ids)))
        results = validator.get("results")
        if isinstance(results, dict):
            passed = sum(row.get("mode") != "manual" and results.get(row["id"]) == 0 for row in scenarios)
            coverage = f"{passed} de {len(scenarios)}"
    known = set()
    for evidence in (validator, record("verification-implementer.json")):
        failures = evidence.get("known_failures", [])
        require(isinstance(failures, list), f"Invalid known failures: {folder}")
        known.update(map(literal, failures))
    if known:
        limits.append("Fallos conocidos — " + ", ".join(sorted(known)))

    links = []
    for title, _, _, _ in sections(feature, 2):
        if title.lower() in ("alcance acordado", "alcance confirmado", "agreed scope", "alcance", "scope"):
            links.append(f"[Alcance](#{title.lower().replace(' ', '-')})")
            break
    for name, label in (("plan.md", "Plan"), ("decisions.jsonl", "Decisiones"), ("validation.md", "Validación"),
                        ("visual-review.md", "Revisión visual"), ("verification-plan.json", "Escenarios"),
                        ("verification-validator.json", "Resultados"), ("handoff-ledger.json", "Hallazgos"),
                        ("progress.md", "Progreso")):
        if (name == "validation.md" and validation) or safe_path(folder / name).is_file():
            links.append(f"[{label}]({name})")
    lines = [ARCHIVE_MARKER, "## Resumen del cierre", "", f"**Cerrada** · {entry.get('closed') or unknown}", "",
             f"- Validación funcional — {verdict(validation)}", f"- Revisión visual — {visual_result}",
             f"- Escenarios con éxito automático sobre el total — {coverage}", f"- Escenarios manuales — {manual}",
             f"- Hallazgos abiertos — {opened}", f"- Aplazados — {deferred}", f"- Decisiones — {decisions}",
             "", " · ".join(links), "", "### Limitaciones", ""]
    lines.extend("- " + item for item in limits)
    if validation:
        notes = next((title.lower() for title, *_ in sections(validation, 2)
                      if title.lower() in ("notes", "notas", "limitaciones")), "")
        target = "validation.md" + ("#" + notes if notes else "")
        lines.append(f"- [Consultar informe de validación]({target})")
    elif not limits:
        lines.append(unknown)
    return "\n".join(lines) + "\n\n"


def archive_updates(folder, entry, validation):
    updates = {}
    for name in ("feature.md", "plan.md"):
        path = safe_path(folder / name)
        original = read_bytes(path)
        require(original is not None or name != "feature.md", f"Missing {path}")
        if original is None:
            continue
        text = original.decode("utf-8")
        revised = REVIEW_LINK.sub(r"\1 (artefacto de revisión retirado)", text)
        if name == "feature.md" and ARCHIVE_MARKER not in revised.splitlines():
            header = archive_header(folder, entry, revised, validation)
            headings = sections(revised, 2)
            pos = headings[0][1] if headings else len(revised)
            lead = revised[:pos]
            separator = "" if not lead or lead.endswith("\n\n") else "\n" if lead.endswith("\n") else "\n\n"
            revised = lead + separator + (header + revised[pos:] if headings else header.rstrip() + "\n")
        if name == "feature.md" and METRICS_MARKER not in revised.splitlines():
            start = revised.index(ARCHIVE_MARKER) + len(ARCHIVE_MARKER)
            limit = re.search(r"(?m)^### Limitaciones\r?$", revised[start:])
            if limit:
                pos = start + limit.start()
                revised = revised[:pos] + archive_metrics(folder) + revised[pos:]
        if revised != text:
            updates[name] = revised
    return updates


def migrate_archive(apply, *, upgrade=False, confirmation=None):
    require(not journal_path().exists(), "Finish the interrupted close before migrating archives")
    archive = safe_path(FEATURES / "archive")
    index = load_index(safe_path(INDEX))
    closed = {key: entry for key, entry in index.items() if entry["status"] == "done"}
    plans = []
    removed = growth = 0
    for ident, entry in closed.items():
        folder = feature_path(ident, True)
        validation = read_text(safe_path(folder / "validation.md")) or ""
        updates = archive_updates(folder, entry, validation)
        artifacts = []
        for name in sorted(REVIEW_ONLY):
            root = safe_path(folder / name)
            if root.exists():
                require(root.is_dir(), f"Expected a review directory: {root}")
                for path in root.rglob("*"):
                    safe_path(path)
                    require(path.is_file() or path.is_dir(), f"Unsupported artifact: {path}")
                    if path.is_file():
                        artifacts.append(path)
        if updates or artifacts or any((folder / name).exists() for name in REVIEW_ONLY):
            plans.append((folder, updates, artifacts))
            growth += sum(len(value.encode()) - (folder / name).stat().st_size for name, value in updates.items())
            removed += sum(path.stat().st_size for path in artifacts)
    summary = {"applied": False, "closed": len(closed), "changed": len(plans),
               "features": [folder.name for folder, _, _ in plans],
               "removed_files": sum(len(files) for _, _, files in plans),
               "removed_bytes": removed, "saved_bytes": removed - growth}
    if upgrade:
        # Bind one decision to the exact cleanup across all closed features, including equal-size replacements.
        token = None
        if summary["removed_files"]:
            manifest = [(path.as_posix(), path_hash(path)) for _, _, files in plans for path in sorted(files)]
            changes = [(folder.name, name, path_hash(folder / name), digest(value.encode()))
                       for folder, updates, _ in plans for name, value in updates.items()]
            token = digest(encoded([path_hash(INDEX), manifest, changes]))
        summary["confirmation"] = token
        if apply and confirmation != token:
            return summary
    if apply and plans:
        require(not git("status", "--porcelain", "--untracked-files=all", "--ignored", "--", str(archive), str(INDEX)),
                "Commit or move local, untracked and ignored archive changes before migration")
        tracked = set(git("ls-files", "-z", "--", str(archive)).split("\0"))
        for folder, _, artifacts in plans:
            require(all(path.as_posix() in tracked for path in artifacts), f"Untracked review files: {folder}")
        for folder, updates, artifacts in plans:
            for name, value in updates.items():
                atomic_write(safe_path(folder / name), value.encode())
            # Never recursively delete files added after the inventory was taken.
            for path in artifacts:
                safe_path(path).unlink()
            for name in REVIEW_ONLY:
                root = safe_path(folder / name)
                if root.is_dir():
                    for path in sorted(root.rglob("*"), reverse=True):
                        if path.is_dir():
                            safe_path(path).rmdir()
                    root.rmdir()
    return {**summary, "applied": apply}


def journal_path():
    require(Path(git("rev-parse", "--show-toplevel")).resolve() == Path.cwd(), "Use the repository root")
    return Path(git("rev-parse", "--git-path", "project-workflow/closing.json"))


def prepare_close(args):
    source = feature_path(args.id)
    destination = feature_path(args.id, True)
    require(not destination.exists(), f"Archive already exists: {destination}")
    index_path = safe_path(INDEX)
    original_index = path_hash(index_path)
    index = load_index(index_path)
    require(path_hash(index_path) == original_index, "Feature index changed during preflight")
    entry = index.get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    files = inventory(source)
    reviewed, fingerprint = review_delta(args.id)
    extra = json.loads(args.input.read_bytes()) if args.input else {}
    require(isinstance(extra, dict), "Expected a JSON object for close")
    explicit = args.approved_revision is not None and "validation" in extra
    candidate, problems, details = review_details(args.id, entry, explicit_close=explicit)
    require(candidate["revision"] == fingerprint, "Delta changed during close preparation")
    checks = details["checks"]
    waiting = prerequisites(entry, index)
    checks["dependencies_done"] = not waiting
    require(not waiting or "initiative_plan" not in entry, f"Initiative awaiting integration: {', '.join(waiting)}")
    if waiting:
        problems.append(f"dependencies not done: {', '.join(waiting)}")
    accepted = details["revisions"]["accepted_delta"]
    supplied = accepted if args.approved_revision is None else args.approved_revision
    checks["delta_matches"] = supplied is not None and supplied == fingerprint
    if not checks["delta_matches"]:
        if supplied is None:
            problems.append("No current independent acceptance of the delta and specs")
        else:
            problems.append("the delta or specs changed since independent acceptance (--approved-revision is "
                            f"{supplied}, the current revision is {fingerprint})")
    policy_path = safe_path(source / "workflow-policy.json")
    # The board records and checks its own final approval. Older explicit callers may have no policy.
    final = None
    if not explicit or (policy_path.is_file() and not args.board_approved):
        policy = json.loads(read_text(policy_path) or "{}")
        final = policy.get("approved") == candidate
        if not final:
            problems.append("the final approval is not for the current candidate (none recorded, or the candidate "
                            "or its evidence changed after it)")
    checks["final_approval_current"] = final
    if "validation" in extra:
        existing = read_text(source / "validation.md")
        record = extra["validation"]
        require(isinstance(record, str) and record.strip(), "Provide accepted validation record in --input JSON")
        record = record.rstrip() + "\n"
        require(existing in (None, record), "Existing validation.md differs from the accepted record")
    else:
        # Archive the exact validation bytes, including CRLF, without a normalization rewrite.
        record = (read_bytes(source / "validation.md") or b"").decode("utf-8")
        if not record.strip():
            problems.append("No validation.md to archive")
    require("tests" not in extra, "The close takes no tests: each test names its requirement ID (check-tests)")
    fixed = extra.get("fixed_defects", {})
    require(isinstance(fixed, dict), "Use an object for fixed_defects")
    merged = {}
    today = date.today().isoformat()
    for name, (before, prefix, purpose, changes) in reviewed.items():
        current = safe_path(name)
        initial_hash = path_hash(current)
        require(read_text(current) == before and path_hash(current) == initial_hash, f"Spec changed during preflight: {name}")
        defects = fixed.get(name, [])
        require(isinstance(defects, list), f"Expected list of fixed defects for {name}")
        after = render_spec(name, before, prefix, purpose, changes, args.id, defects, today)
        merged[name] = [initial_hash, after]
    require(not (fixed.keys() - reviewed.keys()), "Fixed defects refer to a spec outside the delta")
    deferred = pending_items(args.id)
    if deferred:
        pending = safe_path(PENDING)
        text = read_text(pending) or "# Pending\n\nVerifications and findings deferred when their feature closed.\n"
        lines = [f"- [ ] {today} `{args.id}` {key}: {item['deferred']['reason'] or 'no reason given'} "
                 f"(approved: {item['deferred']['approval'] or 'no approval recorded'})" + (" — " + item["condition"] if "condition" in item else "") for key, item in deferred]
        merged[PENDING.as_posix()] = [path_hash(pending), text.rstrip("\n") + "\n" + "\n".join(lines) + "\n"]
    entry.update({"status": "done", "closed": today, "path": destination.as_posix()})
    updates = archive_updates(source, entry, record)
    require(inventory(source) == files, "Feature files changed during close preparation")
    return {
        "ready": explicit or not problems,
        "id": args.id, "head": git("rev-parse", "HEAD"), "revision": fingerprint, "problems": problems,
        "specs": merged, "files": files, "archive_updates": updates, "validation": record, "details": details,
        "index": [original_index, encoded(list(index.values())).decode()],
    }


def close_documents(plan):
    updates = plan.get("archive_updates", {})  # Journals from earlier releases only wrote validation.
    require(set(updates) <= {"feature.md", "plan.md"}, "Invalid archive updates")
    return {"validation.md": plan["validation"], **updates}


def inspect_close(plan, finishing=False):
    source = feature_path(plan["id"])
    destination = feature_path(plan["id"], True)
    require(source.exists() != destination.exists(), "Expected the feature in exactly one archive location")
    moved = destination.exists()
    folder = destination if moved else source
    expected = dict(plan["files"])
    actual = inventory(folder)
    for name, text in close_documents(plan).items():
        updated = digest(text.encode())
        if moved or actual.get(name) == updated:
            expected[name] = updated
    require(actual == expected, f"Feature files changed during close: {folder}")
    pending = {}
    for name, (old, value) in [*plan["specs"].items(), (INDEX.as_posix(), plan["index"])]:
        path = safe_path(name)
        if finishing and path == INDEX:
            # Other entries may still be local drafts. Never rewrite them on finalization.
            expected_entry = next(item for item in json.loads(value) if item["id"] == plan["id"])
            require(load_index(path).get(plan["id"]) == expected_entry, "Closing index entry changed")
            continue
        current = path_hash(path)
        updated = digest(value.encode())
        require(current in (old, updated), f"Unexpected changes during close: {path}")
        if current != updated:
            pending[path] = (old, value)
    return folder, moved, pending


def apply_close(plan):
    folder, moved, pending = inspect_close(plan)
    require(git("rev-parse", "HEAD") == plan["head"] or (moved and not pending),
            "HEAD changed during a partial close")
    for name, text in close_documents(plan).items():
        path = safe_path(folder / name)
        if path_hash(path) != digest(text.encode()):
            require(path_hash(path) == plan["files"].get(name), f"{name} changed during close")
            atomic_write(path, text.encode())
    for path, (old, value) in pending.items():
        if path == INDEX:
            continue
        require(path_hash(path) == old, f"Spec changed during close: {path}")
        atomic_write(path, value.encode())
    discard_review_artifacts(folder)
    if not moved:
        destination = feature_path(plan["id"], True)
        destination.parent.mkdir(exist_ok=True)
        require(not destination.exists(), f"Archive already exists: {destination}")
        folder.rename(destination)
    if INDEX in pending:
        old, value = pending[INDEX]
        require(path_hash(safe_path(INDEX)) == old, "Feature index changed during close")
        atomic_write(INDEX, value.encode())
    folder, moved, pending = inspect_close(plan)
    require(moved and not pending, "Close is incomplete")
    require(not any((folder / name).exists() for name in REVIEW_ONLY), "Review artifacts survived the close")
    problems = plan.get("problems") or []
    return {**plan.get("details", {}), "closed": plan["id"],
            "specs": [name for name in plan["specs"] if name != PENDING.as_posix()],
            "pending": PENDING.as_posix() in plan["specs"], "awaiting_commit": True, "problems": problems,
            "ok": not problems}


def close(args):
    journal = journal_path()
    if args.resume or args.finish:
        if args.finish and args.id and not journal.is_file():
            entry = load_index().get(args.id)
            if entry and entry["status"] == "done" and feature_path(args.id, archived=True).is_dir():
                return {"finished": args.id}
        require(journal.is_file(), "No interrupted close")
        plan = json.loads(journal.read_bytes())
        require(args.id is None or args.id == plan["id"], f"Pending close is for {plan['id']}")
        if args.resume:
            return apply_close(plan)
        folder, moved, pending = inspect_close(plan, finishing=True)
        # The journal is the only way to resume an uncommitted close: it stays until the close is in a commit.
        if not (moved and not pending and git("rev-parse", "HEAD") != plan["head"]):
            return {"finished": None, "pending": plan["id"], "problems": ["The close has not been committed"]}
        committed = json.loads(git("show", f"HEAD:{INDEX.as_posix()}")) if git("ls-tree", "HEAD", "--", str(INDEX)) else []
        entries = [item for item in committed if item["id"] == plan["id"]]
        expected = [item for item in json.loads(plan["index"][1]) if item["id"] == plan["id"]]
        paths = [*plan["specs"], str(feature_path(plan["id"])), str(folder)]
        # Ignore only untracked review material. A staged change or a committed capture is still a problem.
        review = [str(folder / name) for name in REVIEW_ONLY]
        if (entries != expected or git("status", "--porcelain", "-uno", "--", *paths)
                or git("ls-tree", "-r", "--name-only", "HEAD", "--", *review)
                or git("ls-files", "--others", "--", *paths, *(f":(exclude){path}/**" for path in review))):
            return {"finished": None, "pending": plan["id"], "problems": ["Closing artifacts are not committed"]}
        journal.unlink()
        return {"finished": plan["id"]}
    require(not journal.exists(), "Resume the pending close first")
    require(args.id, "Supply a feature ID")
    plan = prepare_close(args)
    # Automatic inputs are only resolved for a current, accepted candidate. Never journal an
    # incomplete plan if the inputs changed after --check. Explicit calls retain their apply contract.
    ready = plan["ready"]
    if ready:
        inspect_close(plan)
    if args.check or not ready:
        return {**plan["details"], "feature": args.id,
                "specs": [name for name in plan["specs"] if name != PENDING.as_posix()],
                "pending": [key for key, _ in pending_items(args.id)], "ready": ready,
                **({"closed": None} if args.apply else {}),
                "problems": plan["problems"], "ok": not plan["problems"]}
    journal.parent.mkdir(parents=True, exist_ok=True)
    # Publish a complete journal without replacing a concurrently prepared close.
    with tempfile.TemporaryDirectory(dir=journal.parent) as temporary:
        candidate = Path(temporary) / "closing.json"
        atomic_write(candidate, encoded(plan))
        os.link(candidate, journal)
    return apply_close(plan)


GATE_TAIL = 40


def resolved_tool(name):
    tool = shutil.which(name)
    if tool and os.name == "nt" and Path(tool).parent.name.casefold() == "windowsapps":
        return None
    return tool


def environment_tools(text):
    """Parse the host requirements and retain the source of each diagnostic."""
    tools = {kind: [] for kind in ENVIRONMENT_SECTIONS}
    for title, _, body, end in sections(text, 2):
        kind = next((kind for kind, names in ENVIRONMENT_SECTIONS.items() if title.casefold() in names), None)
        if not kind:
            continue
        for match in re.finditer(r"^[-*]\s+(.+)$", text[body:end], re.M):
            item = match[1]
            where = f"{ENVIRONMENT}:{text.count(chr(10), 0, body + match.start()) + 1}"
            name = re.match(r"`([^`]+)`", item)
            tool = name[1] if name else item
            qualifiers = item[name.end():].split(" — ", 1)[0].strip() if name else ""
            version = re.fullmatch(r"(?:>=|≥)\s*v?(\d+(?:\.\d+)*)", qualifiers)
            platform = re.search(r"\bplatform:\s*(windows|linux|macos)(?=\s*(?:—|$))", item, re.I)
            check = re.search(r"(?:check|health):\s*`([^`]+)`", item)
            start = re.search(r"start:\s*`([^`]+)`", item)
            stop = re.search(r"stop:\s*`([^`]+)`", item)
            logs = re.search(r"logs:\s*`([^`]+)`", item)
            project = re.search(r"project:\s*`?([\w.{}-]+)`?", item)
            numbers = {key: re.search(rf"\b{key}:\s*(\d+)\b", item) for key in INTEGRATION_DEFAULTS}
            try:
                valid_commands = all(field and shlex.split(field[1]) for keyword, field in
                                     (("check", check), ("health", check), ("start", start), ("stop", stop),
                                      ("logs", logs))
                                     if re.search(rf"\b{keyword}:", item))
                valid_commands = valid_commands and all(
                    numbers[key] and int(numbers[key][1]) > 0 for key in INTEGRATION_DEFAULTS
                    if re.search(rf"\b{key}:", item))
            except ValueError:
                valid_commands = False
            valid = (name and re.fullmatch(r"[\w.+-]+", tool) and ("platform:" not in item.lower() or platform)
                     and (not re.search(r"(?:>=|≥)", qualifiers) or version) and valid_commands
                     and (kind in ("required", "optional") or check))
            tools[kind].append({"tool": tool, "minimum": version[1] if version else None,
                                "platform": platform[1].lower() if platform else None,
                                "check": check[1] if check else f"{tool} --version",
                                "start": start[1] if start else None, "stop": stop[1] if stop else None,
                                "logs": logs[1] if logs else None, "project": project[1] if project else None,
                                **{key: int(numbers[key][1]) if numbers[key] else default
                                   for key, default in INTEGRATION_DEFAULTS.items()},
                                "error": None if valid else f"{where}: {item}"})
    return tools


def host_platform():
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)


def applicable(item):
    return item.get("platform") in (None, host_platform())


def command_arguments(check):
    parts = shlex.split(check, posix=os.name != "nt")
    if os.name != "nt":
        return parts
    return [part[1:-1] if part[:1] == part[-1:] and part[:1] in ("'", '"') else part for part in parts]


def tool_version(check):
    command = command_arguments(check)
    path = resolved_tool(command[0])
    if not path:
        return None
    try:
        result = subprocess.run([path, *command[1:]], capture_output=True, encoding="utf-8", errors="replace",
                                timeout=15, creationflags=BACKGROUND_FLAGS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"\d+(?:\.\d+)*", result.stdout + result.stderr)
    return found[0] if result.returncode == 0 and found else None


SERVICE_WAIT = 120
# `## Integration` v2 fields and their defaults for an ENVIRONMENT.md that predates them.
INTEGRATION_DEFAULTS = {"start_timeout": 600, "health_interval": 5, "health_failures": 2}
INTEGRATION_STOP_WAIT = 300
LOG_TAIL = 30
# Only the board owns the integration backend: `integration-stop` refuses to run without this variable.
ENV_OWNER = "WORKFLOW_BOARD_ENV_OWNER"


def start_service(item):
    """Start a stopped service with its `start:` command and wait until its check passes."""
    command = command_arguments(item["start"])
    path = resolved_tool(command[0])
    if not path:
        return False
    try:
        subprocess.run([path, *command[1:]], capture_output=True, timeout=60, creationflags=BACKGROUND_FLAGS)
    except (OSError, subprocess.TimeoutExpired):
        return False
    deadline = time.time() + SERVICE_WAIT
    while time.time() < deadline:
        if service_running(item["check"]):
            return True
        time.sleep(3)
    return False


def service_running(check, env=None):
    """Whether a service's check command (`docker info`) exits with 0 on this host."""
    command = command_arguments(check)
    path = resolved_tool(command[0])
    if not path:
        return False
    try:
        return subprocess.run([path, *command[1:]], capture_output=True, timeout=20, env=env,
                              creationflags=BACKGROUND_FLAGS).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def integration_home():
    """This worktree's integration state, outside /tmp: `project-workflow-board/env/<id>` in the common Git
    directory, so it survives a reboot and every worktree has its own."""
    top = Path(git("rev-parse", "--show-toplevel")).resolve()
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    ident = hashlib.sha256(str(top).encode()).hexdigest()[:24]
    home = common / "project-workflow-board" / "env" / ident
    home.mkdir(parents=True, exist_ok=True)
    return top, ident, home


def integration_record(folder, /, **changes):
    path = folder / "env.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        record = {}
    if changes:
        record.update(changes, updated=time.time())
        atomic_write(path, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())
    return record


def reserve_port(home, ident):
    """A loopback port leased to this worktree: a lease file per port, created exclusively, closes the window
    between finding a free port and binding it. A lease whose worktree state is gone is taken over."""
    ports = home.parent / "ports"
    ports.mkdir(exist_ok=True)
    port = integration_record(home).get("port")
    lease = ports / f"{port}.lease"
    if port and lease.is_file() and lease.read_text(encoding="utf-8").strip() == ident:
        return port
    for _ in range(50):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        lease = ports / f"{port}.lease"
        try:
            with open(lease, "x", encoding="utf-8") as handle:
                handle.write(ident)
        except FileExistsError:
            if (home.parent / lease.read_text(encoding="utf-8").strip()).is_dir():
                continue
            lease.write_text(ident, encoding="utf-8")
        integration_record(home, port=port)
        return port
    raise ValueError("No free port to lease for the integration backend")


def release_port(home, ident):
    port = integration_record(home).get("port")
    lease = home.parent / "ports" / f"{port}.lease"
    if port and lease.is_file() and lease.read_text(encoding="utf-8").strip() == ident:
        lease.unlink()
    integration_record(home, port=None)


def integration_project(item, top):
    """The Compose project name: the item's `project:` with {worktree} filled in, or the repository's name and a
    hash of the worktree for an ENVIRONMENT.md without it. The prefix, before {worktree}, is all the board prunes."""
    if item.get("project"):
        pattern = item["project"] if "{worktree}" in item["project"] else item["project"] + "-{worktree}"
    else:
        common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()
        name = re.sub(r"[^a-z0-9]+", "-", common.parent.name.lower()).strip("-") or "workflow"
        pattern = f"{name}-wf-{{worktree}}"
    worktree = hashlib.sha256(str(top).encode()).hexdigest()[:24]
    return pattern.replace("{worktree}", worktree), pattern.split("{worktree}", 1)[0]


def integration_environment(item):
    """The process environment of an integration command: its state folder, Compose project and leased port."""
    top, ident, home = integration_home()
    project, prefix = integration_project(item, top)
    env = {key: value for key, value in os.environ.items() if key != ENV_OWNER}
    env.update(WORKFLOW_INTEGRATION_STATE=str(home), WORKFLOW_INTEGRATION_PROJECT=project,
               WORKFLOW_INTEGRATION_PORT=str(reserve_port(home, ident)))
    env["WORKFLOW_INTEGRATION_WORKTREE"] = str(top)
    return env, home, project, prefix, ident


def integration_adapter(env):
    """Optional operator-owned adapter, scoped to one Compose project family."""
    adapter = os.environ.get("WORKFLOW_INTEGRATION_ADAPTER")
    prefix = os.environ.get("WORKFLOW_INTEGRATION_PREFIX")
    if adapter and prefix and re.fullmatch(re.escape(prefix) + "[0-9a-f]{24}", env["WORKFLOW_INTEGRATION_PROJECT"]):
        require(Path(adapter).is_absolute(), "Integration adapter must be an absolute path")
        return [sys.executable, "-I", adapter]
    return []


def integration_probe(item, env):
    if not service_running(item["check"], env):
        return False
    adapter = integration_adapter(env)
    if not adapter:
        return True
    try:
        return subprocess.run([*adapter, "identity"], env=env, capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def integration_healthy(item, env, failures=None):
    """Healthy unless `health` fails `health_failures` times in a row, `health_interval` seconds apart: one failed
    probe while a container restarts is not a down backend."""
    for attempt in range(failures or item["health_failures"]):
        if attempt:
            time.sleep(item["health_interval"])
        if integration_probe(item, env):
            return True
    return False


def log_tail(path, lines=LOG_TAIL):
    return "\n".join((read_text(path) or "").strip().splitlines()[-lines:])


def kill_group(process):
    """Kill a start command and every process left in its group, so none keeps the backend's lock."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        pass


def start_integration(item):
    with resource_slot("backend", item["start_timeout"]):
        return prepare_integration(item)


def prepare_integration(item):
    """Bring one `## Integration` item to ready within its `start_timeout`.

    `start` runs in its own process group under one total deadline while `health` is probed until it passes. At the
    deadline the whole group is killed, so a slow synchronous start leaves no orphan holding the backend's lock.
    A failure says why: slow_start (the deadline passed with start still running), start_failed (start exited
    non-zero and health never passed) or health_failed (start finished, health never passed)."""
    env, home, project, prefix, _ = integration_environment(item)
    began = time.time()
    base = {"item": item["tool"], "project": project, "prefix": prefix, "home": str(home),
            "worktree": env["WORKFLOW_INTEGRATION_WORKTREE"],
            "port": int(env["WORKFLOW_INTEGRATION_PORT"])}
    if integration_healthy(item, env):
        since = integration_record(home).get("since") or began
        integration_record(home, state="ready", since=since, **base)
        return {**base, "state": "ready", "started": False, "elapsed": 0, "since": since}
    integration_record(home, state="starting", since=None, **base)
    log = home / "start.log"
    failed = {**base, "state": "failed", "elapsed": 0, "exit": None, "started": False}
    if not item["start"]:
        integration_record(home, state="absent")
        return {**failed, "cause": "health_failed", "log_tail": log_tail(log)}
    command = command_arguments(item["start"])
    adapter = integration_adapter(env)
    if adapter:
        command = [*adapter, "start", *command]
    with open(log, "ab") as output:
        output.write(f"\n--- start {time.strftime('%Y-%m-%dT%H:%M:%S')} ---\n".encode())
        output.flush()
        try:
            process = subprocess.Popen(
                [resolved_tool(command[0]) or command[0], *command[1:]], stdout=output, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, env=env, start_new_session=os.name != "nt",
                creationflags=BACKGROUND_FLAGS | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except OSError as error:
            output.write(f"{error}\n".encode())
            integration_record(home, state="absent")
            return {**failed, "cause": "start_failed", "log_tail": log_tail(log)}
    deadline = began + item["start_timeout"]
    while True:
        code = process.poll()
        if (not adapter or code == 0) and integration_probe(item, env):
            now = time.time()
            integration_record(home, state="ready", since=now)
            return {**base, "state": "ready", "started": True, "elapsed": round(now - began, 1), "since": now,
                    "exit": code}
        if code not in (None, 0):
            cause = "start_failed"
            break
        if time.time() >= deadline:
            cause = "slow_start" if code is None else "health_failed"
            break
        time.sleep(max(0.2, min(item["health_interval"], deadline - time.time())))
    # Whether start is still running or exited leaving children (a nohup'd build), the group dies here.
    kill_group(process)
    integration_record(home, state="absent", since=None)
    return {**failed, "cause": cause, "elapsed": round(time.time() - began, 1), "started": True,
            "exit": None if cause == "slow_start" else process.returncode, "log_tail": log_tail(log)}


def integration_items():
    text = read_text(safe_path(ENVIRONMENT))
    return [item for item in environment_tools(text)["integration"]
            if not item["error"] and applicable(item)] if text else []


def integration_ensure(args):
    """The board's readiness step before each role: start what is down within its deadline and say how it went."""
    results = [start_integration(item) for item in integration_items()]
    failed = next((item for item in results if item["state"] != "ready"), None)
    return {"state": "failed" if failed else "ready", "passed": not failed, "items": results,
            "since": max((item.get("since") or 0 for item in results), default=0) or None,
            **({key: failed[key] for key in ("item", "cause", "elapsed", "exit", "log_tail")} if failed else {})}


def integration_stop(args):
    """Stop this worktree's integration backend with the `stop:` command of each `## Integration` item, so a removed
    worktree leaves no containers, volumes or networks behind. The board owns the backend and passes
    WORKFLOW_BOARD_ENV_OWNER=1; without it the stop still runs, and `warnings` says the board did not ask for it."""
    result = {"stopped": [], "failed": []}
    if os.environ.get(ENV_OWNER) != "1":
        result["warnings"] = [f"Stopped without {ENV_OWNER}=1: the board owns the backend and the next role "
                              "expects it up"]
    for item in (item for item in integration_items() if item["stop"]):
        command = command_arguments(item["stop"])
        path = resolved_tool(command[0])
        if not path:
            result["failed"].append({"item": item["tool"], "details": f"{command[0]} not found"})
            continue
        env, home, _, _, ident = integration_environment(item)
        integration_record(home, state="stopping")
        try:
            done = subprocess.run([path, *command[1:]], capture_output=True, encoding="utf-8", errors="replace",
                                  timeout=INTEGRATION_STOP_WAIT, env={**env, ENV_OWNER: "1"},
                                  creationflags=BACKGROUND_FLAGS)
        except (OSError, subprocess.TimeoutExpired) as error:
            result["failed"].append({"item": item["tool"], "details": str(error)})
            continue
        if done.returncode == 0:
            result["stopped"].append(item["tool"])
            integration_record(home, state="absent", since=None, stopped=time.time())
            release_port(home, ident)
        else:
            result["failed"].append({"item": item["tool"],
                                     "details": "\n".join((done.stdout + done.stderr).strip().splitlines()[-GATE_TAIL:])})
    result["passed"] = not result["failed"]
    return result


def environment(start=False, live=True, optional_tools=None):
    """This host against ENVIRONMENT.md: what is present, what is missing and what is required but missing or old."""
    text = read_text(safe_path(ENVIRONMENT))
    if text is None:
        tools = {"required": [{"tool": tool, "minimum": None, "check": None}
                              for tool in os.environ.get("PROJECT_WORKFLOW_REQUIRED_TOOLS", "").split()],
                 "optional": []}
    else:
        tools = environment_tools(text)
    host = {"source": str(ENVIRONMENT) if text is not None else "PROJECT_WORKFLOW_REQUIRED_TOOLS",
            "present": [], "missing": [], "outdated": [], "optional_missing": [], "services_down": []}
    host["invalid"] = [item["error"] for items in tools.values() for item in items if item.get("error")]
    tools = {kind: [item for item in items if not item.get("error") and applicable(item)]
             for kind, items in tools.items()}
    if optional_tools is not None:
        tools["optional"] = [item for item in tools["optional"] if item["tool"] in optional_tools]
    # The integration backend of `## Integration` is checked and started like a service: its health check must pass.
    services, integration = tools.pop("services", []), tools.pop("integration", [])
    host["services"] = [item["tool"] for item in (*services, *integration)]
    # live=False checks the delivery's evidence, which depends on the candidate and the environment it was made
    # with, not on whether the backend is still up now.
    for item in services if live else ():
        # A service is a running process the checks need, such as the Docker engine: its check must succeed.
        if service_running(item["check"]):
            continue
        if start and item["start"] and start_service(item):
            host.setdefault("services_started", []).append(item["tool"])
            continue
        host["services_down"].append({"service": item["tool"], "check": item["check"]})
    for item in integration if live else ():
        # The isolated backend starts under its deadline and is down only after health_failures probes in a row.
        if start:
            started = start_integration(item)
            if started["state"] == "ready":
                if started["started"]:
                    host.setdefault("services_started", []).append(item["tool"])
                continue
            host.setdefault("integration_failures", []).append(started)
        elif integration_healthy(item, integration_environment(item)[0]):
            continue
        host["services_down"].append({"service": item["tool"], "check": item["check"]})
    for kind, items in tools.items():
        for item in items:
            path = resolved_tool(item["tool"].split()[0])
            if not path:
                host["missing" if kind == "required" else "optional_missing"].append(item["tool"])
                continue
            found = {"tool": item["tool"], "path": path,
                     "version": tool_version(item["check"] or f"{item['tool']} --version")}
            if item["minimum"]:
                version = found["version"]
                as_tuple = lambda value: tuple(int(part) for part in value.split("."))
                if kind == "required" and (not version or as_tuple(version) < as_tuple(item["minimum"])):
                    host["outdated"].append({**found, "version": version or "desconocida", "minimum": item["minimum"]})
                    continue
            host["present"].append(found)
    return host


def gate_bash():
    candidates = [resolved_tool("bash")]
    if os.name == "nt":
        git = resolved_tool("git")
        if git:
            candidates.append(Path(git).parent.parent / "bin" / "bash.exe")
    for candidate in candidates:
        if not candidate:
            continue
        try:
            probe = subprocess.run([str(candidate), "--noprofile", "--norc", "-c", "exit 0"],
                                   capture_output=True, timeout=5, creationflags=BACKGROUND_FLAGS)
            if probe.returncode == 0:
                return str(candidate)
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def code_tree():
    """The worktree as a Git tree without the feature folders: what the standard gate judges."""
    with tempfile.TemporaryDirectory() as temporary:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(temporary) / "index")}
        # Do not stage changing captures or journals even transiently. Remove tracked features
        # from the private HEAD index first, then collect only application inputs.
        for args in (["read-tree", "HEAD"], ["rm", "-r", "-q", "--cached", "--ignore-unmatch", str(FEATURES)],
                     ["add", "--all", "--", ".", f":(exclude){FEATURES.as_posix()}"]):
            subprocess.run(["git", *args], capture_output=True, check=True, env=env, creationflags=BACKGROUND_FLAGS)
        return subprocess.run(["git", "write-tree"], capture_output=True, check=True, env=env,
                              creationflags=BACKGROUND_FLAGS).stdout.decode().strip()


# Exit codes and output that mean the host could not run a check, not that the code failed it. Such a result
# is never recorded: the next call on the same tree runs again once the host is fixed.
ENVIRONMENT_EXITS = {126, 127}
ENVIRONMENT_OUTPUT = re.compile(r"command not found|: not found$|No such file or directory: '?(?:node|npm|npx|java)\b",
                                re.M)


def static_checks():
    """The commands of ENVIRONMENT.md's `## Static checks`, one `command` per item, in order."""
    return section_commands(STATIC_SECTIONS)


def setup_commands():
    """ENVIRONMENT.md's `## Setup` as the task baseline had it: the project-local installs (dependencies, browsers)
    agents may run without asking. A line added during the feature is not among them: it needs the user's
    permission, and setup_added lists it."""
    base = map_base()
    if not base:
        return section_commands(SETUP_SECTIONS)
    try:
        text = git("show", f"{base}:{ENVIRONMENT.as_posix()}")
    except subprocess.CalledProcessError:
        text = ""
    return section_commands(SETUP_SECTIONS, text)


def setup_added():
    """The `## Setup` commands added since the task baseline, which no one has allowed yet."""
    listed = setup_commands()
    return [command for command in section_commands(SETUP_SECTIONS) if command not in listed]


def shared_devices():
    return sorted(set(section_commands(SHARED_SECTIONS)))


# The run locks this process holds, with their depth: a gate inside verify-handoff takes them again.
HELD_LOCKS = {}


@contextlib.contextmanager
def resource_slot(name, wait):
    """Bound heavy runs across worktrees and projects even with per-turn TMPDIRs."""
    root = os.environ.get("WORKFLOW_RESOURCE_DIR")
    if not root or (fcntl is None and msvcrt is None):
        yield
        return
    limit = int(os.environ.get("WORKFLOW_" + name.upper() + "_LIMIT", "1"))
    require(1 <= limit <= 64, "Invalid resource limit")
    folder = Path(root)
    folder.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + wait
    while True:
        for index in range(limit):
            path = folder / f"{name}-{index}.lock"
            if path in HELD_LOCKS:
                yield
                return
            with path.open("a+") as handle:
                if lock_file(handle, block=False):
                    HELD_LOCKS[path] = [handle, 1]
                    try:
                        yield
                    finally:
                        HELD_LOCKS.pop(path)
                        unlock_file(handle)
                    return
        if time.monotonic() >= deadline:
            raise ValueError(f"Timed out waiting for {name} capacity")
        time.sleep(0.25)


def run_locks():
    """One lock per checkout, so two verifications never run the project's commands at once in it, and one per
    shared device of ENVIRONMENT.md, held across checkouts and repositories of this host."""
    paths = [Path(git("rev-parse", "--path-format=absolute", "--git-path", "workflow-gate/run.lock"))]
    for device in shared_devices():
        slug = re.sub(r"[^a-z0-9]+", "-", device.casefold()).strip("-") or "device"
        paths.append(Path(tempfile.gettempdir()) / "project-workflow-locks" / f"{slug}.lock")
    return paths


@contextlib.contextmanager
def exclusive_run(what, wait):
    """Hold the run locks while the project's commands run, waiting up to `wait` seconds for another holder.

    Yields the seconds waited. The lock dies with its process, so a killed run never leaves it taken."""
    if fcntl is None and msvcrt is None:
        yield 0
        return
    started, taken = time.monotonic(), []
    try:
        for path in run_locks():
            if path in HELD_LOCKS:
                HELD_LOCKS[path][1] += 1
                taken.append(path)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            handle = path.open("a+")
            while not lock_file(handle, block=False):
                if time.monotonic() - started > wait:
                    handle.seek(0)
                    holder = handle.read().strip() or "unknown"
                    handle.close()
                    raise ValueError(f"Another verification still holds {path.name} after {wait} s ({holder}): "
                                     "wait for it to finish, never run two at once")
                time.sleep(1)
            handle.seek(0)
            handle.truncate()
            handle.write(json.dumps({"pid": os.getpid(), "run": what, "checkout": str(Path.cwd()),
                                     "since": time.time()}))
            handle.flush()
            HELD_LOCKS[path] = [handle, 1]
            taken.append(path)
        yield round(time.monotonic() - started)
    finally:
        for path in reversed(taken):
            HELD_LOCKS[path][1] -= 1
            if not HELD_LOCKS[path][1]:
                handle = HELD_LOCKS.pop(path)[0]
                unlock_file(handle)
                handle.close()


def section_commands(names, text=None):
    text = (read_text(safe_path(ENVIRONMENT)) or "") if text is None else text
    for title, _, body, end in sections(text, 2):
        if title.casefold() in names:
            return [code[0] for item in re.findall(r"^[-*]\s+(.+)$", text[body:end], re.M)
                    if (code := re.findall(r"`([^`]+)`", item))]
    return []


def executable_identity(path):
    """The resolved executable: with the tool's version it identifies the host, without invalidating evidence for
    a reinstall or a touched file that leaves the same version at the same path."""
    return [str(Path(path).resolve())]


def executor_probe(bash):
    """Run in the gate's Bash, with the gate's environment, the commands every gate and verification needs: Git in
    this checkout, and this interpreter with this workflow script. A Bash that only runs `exit 0` can still fail
    them (a GIT_CONFIG_* variable, a BASH_ENV that breaks, a PATH without Python), and the long gate would fail late.
    Returns the failing probes with their output."""
    probes = {"git": "git rev-parse --show-toplevel",
              "python": f"{shlex.quote(Path(sys.executable).as_posix())} -I -c 'import sys; print(sys.version)'",
              "workflow": f"test -r {shlex.quote(Path(__file__).resolve().as_posix())}"}
    failures = []
    for name, command in probes.items():
        code, output = run_commands([[bash, "-c", command]], 20)
        if code != 0:
            failures.append(f"{name} (`{command}` exit {code}: {' '.join(output.split())[:300]})")
    return failures


def environment_key(host, bash):
    # Not SHELL: the commands run with the resolved bash, and an agent's shell sets SHELL where the board's service
    # does not, so the board would never accept evidence an agent recorded.
    # BASH_ENV runs before every gate command: its content changes the results as much as its path.
    tools = [(item["tool"], executable_identity(item["path"]), item["version"]) for item in host["present"]]
    bash_env = os.environ.get("BASH_ENV", "")
    content = path_hash(Path(bash_env)) if bash_env and Path(bash_env).is_file() else None
    return digest(encoded([sys.platform, bash_env, content, executable_identity(bash), tools]))


PORT_CONFLICT = re.compile(r"\bEADDRINUSE\b|\baddress already in use\b|\bport \d+ is already in use\b|"
                           r"https?://(?:127\.0\.0\.1|localhost):\d+ is already used", re.I)


def gate_outcome(code, output):
    if code is None:
        return "timeout"
    if code in ENVIRONMENT_EXITS or ENVIRONMENT_OUTPUT.search(output) or (code and PORT_CONFLICT.search(output)):
        return "environment"
    return "pass" if code == 0 else "fail"


def run_commands(commands, timeout, joined=False, cwd=None, env=None):
    """Run commands in order until one fails, within one deadline; a timeout gives exit None."""
    code, output = 0, ""
    deadline = time.monotonic() + timeout
    for command in commands:
        try:
            done = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", cwd=cwd, env=env,
                                  timeout=max(1, deadline - time.monotonic()), creationflags=BACKGROUND_FLAGS)
            code, text = done.returncode, (done.stdout + done.stderr).strip()
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout.decode(errors="replace") if isinstance(error.stdout, bytes) else error.stdout or ""
            code, text = None, f"{command[-1]} timed out after {timeout} s.\n{stdout}"
        output = f"{output}\n$ {command[-1]}\n{text}".strip() if joined else text
        if code != 0:
            break
    return code, output


# Lines that name a failing test in the output of common runners (pytest, Go, Gradle/JUnit, Vitest/Jest,
# Playwright). A failing gate is compared with the baseline's failures by these names, never by exit code alone.
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
FAILURE_LINES = re.compile(
    r"^\s*(?:FAILED\s+(\S+)(?:\s+-\s.*)?"
    r"|--- FAIL: (\S+)"
    r"|(\S.* > .+?)\s+FAILED"
    r"|(?:FAIL|×|✗|✘)\s+(?:\d+\s+)?(\S.*?)"
    r"|\d+\)\s+(\[[^\]]+\]\s+›.+?))"
    r"[\s─-]*(?:\(\d[\d.]*\s*m?s\))?[\s─-]*$", re.M)
# unittest names a failure or an error as `FAIL: test_x (pkg.Case.test_x)` from Python 3.11, and as
# `FAIL: test_x (pkg.Case)` before; a subtest adds its parameters after it.
UNITTEST_LINES = re.compile(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", re.M)


def failure_ids(output):
    """The failing tests a gate output names, normalized so the same failure compares equal across runs."""
    found = set()
    for match in FAILURE_LINES.finditer(ANSI.sub("", output)):
        name = next(group for group in match.groups() if group)
        name = " ".join(re.sub(r"\(\d[\d.]*\s*m?s\)", "", name).split()).rstrip(" ─-")
        found.add(re.sub(r"\s+\d[\d.]*\s*m?s$", "", name))
    for method, where in UNITTEST_LINES.findall(ANSI.sub("", output)):
        found.add(where if where.endswith("." + method) else f"{where}.{method}")
    return sorted(found)


def baseline_failures(commit, timeout, key):
    """The standard gate's failing tests at `commit`, run once in a temporary worktree and kept sealed."""
    commit = git("rev-parse", f"{commit}^{{commit}}")
    store = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "workflow-gate" / \
        f"baseline-{commit}-{key}.json"
    try:
        record = json.loads(store.read_text(encoding="utf-8"))
        if record.get("seal") == handoff_seal(record):
            return {**record, "cached": True}
    except (OSError, ValueError):
        pass
    bash = gate_bash()
    require(bash, "The baseline gate requires a working Bash")
    started = time.monotonic()
    temporary = Path(tempfile.mkdtemp(prefix="workflow-baseline-"))
    folder = temporary / "tree"
    try:
        git("worktree", "add", "--detach", str(folder), commit)
        script = folder / "init.sh"
        require(script.is_file(), f"The baseline {commit[:12]} has no init.sh")
        code, output = run_commands([[bash, str(script)]], timeout, cwd=folder)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(folder)], capture_output=True,
                       creationflags=BACKGROUND_FLAGS)
        shutil.rmtree(temporary, ignore_errors=True)
    record = {"commit": commit, "environment_key": key, "outcome": gate_outcome(code, output), "exit": code,
              "failures": failure_ids(output), "at": time.time(), "seconds": round(time.monotonic() - started)}
    record["seal"] = handoff_seal(record)
    if record["outcome"] in ("pass", "fail"):
        store.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(store, encoded(record))
    return {**record, "cached": False}


def compare_baseline(result, output, commit, timeout, key):
    """Accept a failing gate whose failing tests all fail at the baseline too; report the new ones otherwise."""
    commit = commit or map_base()
    if not commit:
        result["details"] = "No baseline to compare with (give --baseline COMMIT or set PROJECT_WORKFLOW_BASE).\n" \
                            + result["details"]
        return
    failures = failure_ids(output)
    result["failures"] = failures
    if not failures:
        # Nothing the baseline could explain: running it would only cost the time of another suite.
        result["new_failures"] = []
        result["details"] = "No failing test could be identified in the output: the baseline was not run.\n" \
                            + result["details"]
        return
    base = baseline_failures(commit, timeout, key)
    result["baseline_seconds"] = base.get("seconds")
    result["baseline_cached"] = base["cached"]
    known = set(base["failures"]) if base["outcome"] == "fail" else set()
    result["baseline"] = {"commit": base["commit"], "outcome": base["outcome"], "seal": base["seal"]}
    if failures and set(failures) <= known:
        result.update(passed=True, outcome="baseline", known_failures=failures)
        result["details"] = ("Every failing test also fails at the baseline " + base["commit"][:12] + ": "
                             + ", ".join(failures) + "\n" + result["details"])
        return
    result["new_failures"] = sorted(set(failures) - known) if failures else []
    result["details"] = ("Not explained by the baseline " + base["commit"][:12] + (
        ": new failures " + ", ".join(result["new_failures"]) if result["new_failures"] else
        ": no failing test could be identified in the output") + "\n" + result["details"])


def gate_cases(path):
    """JSONL from this invocation only. A malformed report cannot prove any case."""
    if not path.is_file():
        return []
    try:
        cases = []
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not isinstance(row, dict) or row.get("status") not in ("passed", "failed", "skipped"):
                return []
            if not all(isinstance(row.get(k), str) and row[k].strip() for k in ("test", "environment")):
                return []
            cases.append({key: row[key] for key in ("test", "environment", "status")})
        return cases
    except (ValueError, OSError):
        return []


REQUIREMENT_KINDS = {"tools": ("required", "optional"), "services": ("services",), "integration": ("integration",)}
CAPABILITY_NAME = r"[\w.+-]+"
READINESS = ("available", "unknown", "start_required", "incompatible", "missing")


def declared_capabilities(text):
    """Group platform variants by their public identifiers. Commands stay private to the project."""
    parsed = environment_tools(text or "")
    if text is None:
        for name in os.environ.get("PROJECT_WORKFLOW_REQUIRED_TOOLS", "").split():
            parsed["required"].append({"tool": name, "minimum": None, "check": f"{name} --version"})
    groups = {}
    invalid = 0
    for kind, section_names in REQUIREMENT_KINDS.items():
        for section in section_names:
            for item in parsed[section]:
                if item.get("error") or not re.fullmatch(CAPABILITY_NAME, item["tool"]):
                    invalid += 1
                    continue
                groups.setdefault((kind, item["tool"]), []).append(item)
    return groups, invalid


def diagnostic_version(name, path):
    """Use a fixed version query only for known host binaries, never a project command or PATH shim."""
    try:
        binary = Path(path).resolve()
        if binary.samefile(sys.executable):
            return ".".join(map(str, sys.version_info[:3]))
        if (os.name != "posix" or binary.is_relative_to(Path.cwd()) or binary.name != name
                or name not in ("bash", "git", "node", "python3", "flock", "docker")):
            return None
        system = binary.parent in (Path("/usr/bin"), Path("/bin")) and binary.stat().st_uid == 0
        if sys.platform == "darwin":
            # Avoid /usr/bin developer-tool shims that can prompt to install software.
            system = (system and name == "bash") or bool(re.fullmatch(
                rf"/(?:opt/homebrew|usr/local)/Cellar/{name}(?:@[\d.]+)?/[\w.+-]+/bin/{name}", str(binary)))
            system = system or binary == Path("/Applications/Docker.app/Contents/Resources/bin/docker")
        if not system:
            return None
        result = subprocess.run([str(binary), "--version"], cwd="/", env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=3)
        version = re.search(rb"\d+(?:\.\d+)+", result.stdout)
        return version[0].decode() if not result.returncode and version else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def diagnose_tool(item, host):
    name = item["tool"]
    if host is None:
        path = resolved_tool(name)
        if not path:
            return {"status": "missing", "reason": "executable_missing"}
        if item["check"] != f"{name} --version":
            return {"status": "unknown", "reason": "custom_check"}
        version = diagnostic_version(name, path)
    else:
        found = next((row for row in host["present"] + host["outdated"] if row["tool"] == name), None)
        if not found:
            return {"status": "missing", "reason": "executable_missing"}
        version = found["version"]
    if not version or not re.fullmatch(r"\d+(?:\.\d+)*", version):
        if item["minimum"] or item["check"] != f"{name} --version":
            return {"status": "unknown", "reason": "version_unchecked"}
        return {"status": "available", "reason": "executable_present"}
    if item["minimum"] and tuple(map(int, version.split("."))) < tuple(map(int, item["minimum"].split("."))):
        return {"status": "incompatible", "reason": "version_too_old", "version": version}
    return {"status": "available", "reason": "version_checked", "version": version}


def diagnose_service(item, host):
    """Reuse preflight results or interpret a local marker without executing health scripts."""
    if host is not None:
        healthy = not any(row["service"] == item["tool"] for row in host["services_down"])
    else:
        # Never evaluate shell syntax, contact endpoints, create integration state or lease a port.
        marker = re.fullmatch(r"test -f ([\w./-]+)", item["check"])
        if not marker:
            return {"status": "unknown", "reason": "health_unchecked"}
        try:
            healthy = safe_path(marker[1]).is_file()
        except (ValueError, OSError):
            return {"status": "unknown", "reason": "health_unchecked"}
    if healthy:
        return {"status": "available", "reason": "health_passed"}
    return {"status": "start_required" if item["start"] else "missing", "reason": "health_failed"}


def diagnose_environment(ident, host=None):
    text = read_text(safe_path(ENVIRONMENT))
    groups, invalid = declared_capabilities(text)
    plan = None
    if ident:
        folder = feature_path(ident)
        if safe_path(folder / "verification-plan.json").is_file():
            plan = verification_plan(folder, None)
    capabilities = {}
    for (kind, name), variants in groups.items():
        matches = [item for item in variants if applicable(item)]
        capability = {"kind": kind, "name": name, "scenarios": []}
        if not matches:
            capability.update(status="incompatible", reason="other_platform",
                              platforms=sorted({item["platform"] for item in variants}))
        elif len(matches) > 1:
            capability.update(status="unknown", reason="ambiguous_declaration")
        else:
            item = matches[0]
            if kind == "tools":
                capability.update(diagnose_tool(item, host))
                if item["minimum"]:
                    capability["minimum"] = item["minimum"]
            else:
                capability.update(diagnose_service(item, host), start_declared=bool(item["start"]))
        capabilities[kind, name] = capability

    problems, warnings, scenarios = [], [], []
    if invalid:
        warnings.append(f"{invalid} invalid environment declarations")
    for row in (plan or {}).get("scenarios", []):
        manual = row.get("mode") == "manual"
        required = row.get("requires")
        statuses = []
        for kind, names in (required or {}).items():
            for name in names:
                capability = capabilities.setdefault((kind, name), {
                    "kind": kind, "name": name, "status": "unknown", "reason": "undeclared", "scenarios": []})
                capability["scenarios"].append(row["id"])
                statuses.append(capability["status"])
        status = "unknown" if manual or required is None else max(statuses, key=READINESS.index, default="available")
        impact = "info"
        if not manual and status != "available":
            impact = "warning" if status == "unknown" else "blocking"
            (warnings if impact == "warning" else problems).append(f"{row['id']}: {status}")
        scenarios.append({"id": row["id"], "status": status, "impact": impact, "manual": manual})
    return {"platform": host_platform(), "plan_present": plan is not None,
            "capabilities": list(capabilities.values()), "scenarios": scenarios,
            "problems": problems, "warnings": warnings, "passed": not problems,
            "ready": all(row["manual"] or row["status"] == "available" for row in scenarios) if plan else None}


def gate(args):
    """Run ./init.sh once per code tree and host; later calls on the same tree reuse the recorded result.

    --static runs ENVIRONMENT.md's `## Static checks` instead, the cheap gate the board runs before a validator."""
    if getattr(args, "diagnose", False):
        require(args.preflight and not (args.status or args.fresh or args.static or args.baseline is not None),
                "--diagnose requires --preflight without execution flags")
        return diagnose_environment(args.id)
    script = Path("init.sh")
    if args.preflight:
        host = environment(start=True)
        missing = [*host["missing"], *(f"{item['tool']} {item['version']} (requiere {item['minimum']})" for item in host["outdated"])]
        invalid = host.get("invalid", [])
        bash = gate_bash()
        if script.is_file() and not bash:
            missing.append("Bash (Git Bash o WSL operativo)")
        probe = executor_probe(bash) if bash else []
        causes = {item["item"]: item for item in host.get("integration_failures", [])}
        down = [f"{item['service']} (`{item['check']}` falla" + (
            f"; causa {causes[item['service']]['cause']} tras {causes[item['service']]['elapsed']} s, exit "
            f"{causes[item['service']]['exit']}; cola de start.log:\n{causes[item['service']]['log_tail']}"
            if item["service"] in causes else "") + ")" for item in host["services_down"]]
        details = "; ".join(part for part in (
            "Herramientas requeridas ausentes o antiguas: " + ", ".join(missing) if missing else "",
            "Servicios parados: " + ", ".join(down) + ". Arráncalos y reintenta" if down else "",
            "ENVIRONMENT.md: entradas no válidas en Required (una herramienta con su versión, no una orden): "
            + ", ".join(invalid) if invalid else "",
            "Bash no ejecuta lo que necesita el gate: " + "; ".join(probe) if probe else "") if part)
        diagnosis = diagnose_environment(args.id, host)
        return {"passed": not missing and not down and not invalid and not probe and diagnosis["passed"],
                "environment": host, "diagnosis": diagnosis,
                "details": "; ".join(filter(None, [details, *diagnosis["problems"]])), "probe": probe,
                "setup": setup_commands(), "setup_added": setup_added()}
    tree = code_tree()
    checks = static_checks() if args.static else None
    if args.static and not checks:
        return {"tree": tree, "passed": True, "outcome": "missing", "cached": False,
                "details": "ENVIRONMENT.md has no `## Static checks`: the static gate does not run."}
    if not args.static and not script.is_file():
        return {"tree": tree, "passed": False, "outcome": "missing", "cached": False,
                "details": "No init.sh: the repository has no executable standard gate."}
    bash = gate_bash()
    host = environment()
    if not bash or any(host[key] for key in ("invalid", "missing", "outdated", "services_down")):
        return {"tree": tree, "passed": False, "outcome": "environment", "cached": False,
                "environment": host, "details": "The gate environment is unavailable. Run gate --preflight."}
    key = environment_key(host, bash)
    name = f"{tree}-{key}{'.static' if args.static else ''}"
    folder = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "workflow-gate"
    store = folder / f"{name}.json"
    # A red gate the baseline explained holds only for that baseline: it is kept apart, keyed by its commit.
    asked = getattr(args, "baseline", None)
    commit = None
    if asked is not None and not args.static:
        commit = asked or map_base()
        commit = git("rev-parse", f"{commit}^{{commit}}") if commit else None
    stores = [store, *([folder / f"{name}.baseline-{commit}.json"] if commit else [])]

    def recorded():
        for path in stores:
            try:
                previous = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if previous.get("passed") is True:
                return previous
        return None

    # A result recorded for this tree and host is reused, services or not: it names the services it ran with, and
    # whoever doubts it because of them runs it again with --fresh.
    if not args.fresh and recorded():
        return {**recorded(), "cached": True}
    if args.status:
        return {"tree": tree, "passed": False, "outcome": "not-run", "cached": False,
                "details": "The standard gate has no successful result for this tree and environment."}
    with contextlib.ExitStack() as stack:
        waited = stack.enter_context(exclusive_run("gate", args.timeout))
        if not args.static:
            stack.enter_context(resource_slot("backend", args.timeout))
            stack.enter_context(resource_slot("browser", args.timeout))
        if waited and not args.fresh and recorded():
            # Another run of the same tree finished while this one waited: take its result.
            return {**recorded(), "cached": True, "lock_wait": waited}
        for path in stores:
            path.unlink(missing_ok=True)
        started, clock = date.today().isoformat(), time.monotonic()
        commands = [[bash, "-c", check] for check in checks] if args.static else [[bash, str(script)]]
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary) / "cases.jsonl"
            env = None if args.static else {**os.environ, "PROJECT_WORKFLOW_GATE_REPORT": str(report)}
            code, output = run_commands(commands, args.timeout, joined=args.static, env=env)
            cases = gate_cases(report)
        outcome = gate_outcome(code, output)
        lines = output.splitlines()
        result = {"tree": tree, "environment_key": key, "services": host["services"], "passed": outcome == "pass",
                  "outcome": outcome, "exit": code,
                  "date": started, "seconds": round(time.monotonic() - clock), "details": "\n".join(lines[-GATE_TAIL:])}
        if cases:
            result["cases"] = cases
        if waited:
            result["lock_wait"] = waited
        if outcome == "fail" and not args.static:
            result["failures"] = failure_ids(output)
            if asked is not None:
                compare_baseline(result, output, commit, args.timeout, key)
    if outcome == "environment":
        # The host failed, not the code: report it without recording it for this tree.
        result["details"] = "The host could not run the gate (missing tool, PATH or busy port); fix the host and " \
                            "run it again.\n" + result["details"]
        return {**result, "cached": False}
    if outcome == "timeout":
        result["details"] = f"The gate did not finish within {args.timeout} s: run it again with a longer " \
                            "--timeout, or find the step that hangs.\n" + result["details"]
        return {**result, "cached": False}
    if result["passed"]:
        try:
            atomic_write(stores[-1] if result["outcome"] == "baseline" else store, encoded(result))
        except OSError as error:
            result["record_error"] = str(error)
    return {**result, "cached": False}


def verification_plan(folder, entry):
    source = folder / "verification-plan.json"
    # An adjustment with no risk to run (style, copy) may have no plan or an empty one: the gate is its evidence.
    text = read_text(safe_path(source)) or '{"scenarios": []}'
    plan = json.loads(text)
    require(isinstance(plan, dict) and isinstance(plan.get("scenarios"), list),
            f"{source}: scenarios must be a list")
    seen, declared = set(), None
    for row in plan["scenarios"]:
        # A manual scenario (`mode: manual`) has no command: the user checks it in the final review, or it is
        # deferred with the user's approval (`handoff defer`). A gate scenario (`mode: gate`) names in `tests` the
        # tests of the standard gate that prove it, so it is not run a second time. Every other one runs its command.
        mode = row.get("mode", "command") if isinstance(row, dict) else None
        require(mode in ("command", "manual", "gate"), f"{source}: mode is command, manual or gate")
        require(all(isinstance(row.get(key), str) and row[key].strip()
                for key in ("id", "entry", "data", "expected", "environment", *(("command",) if mode == "command" else ()))),
                f"{source}: each scenario needs id, entry, data, expected, environment and a command, "
                "unless its mode is manual or gate")
        if "requires" in row:
            required = row["requires"]
            require(isinstance(required, dict) and all(
                kind in REQUIREMENT_KINDS and isinstance(names, list)
                and all(isinstance(name, str) and re.fullmatch(CAPABILITY_NAME, name) for name in names)
                and len(set(names)) == len(names) for kind, names in required.items()),
                f"{source}: requires must map tools, services or integration to lists of unique identifiers")
        if mode == "gate":
            tests = row.get("tests")
            require(isinstance(tests, list) and tests and all(isinstance(test, str) and test.strip() for test in tests)
                    and "command" not in row, f"{source}: gate scenario {row['id']} names its gate tests in `tests` "
                    "and has no command")
        require(row["id"] not in seen, f"{source}: duplicate scenario {row['id']}")
        seen.add(row["id"])
    return plan


def joint_problems(entries, entry, plan):
    if "initiative_plan" not in entry:
        return []
    problems = []
    if missing := prerequisites(entry, entries):
        problems.append(f"Initiative awaiting integration: {', '.join(missing)}")
    scenarios = {row["id"]: row for row in plan["scenarios"]}
    for name, expected in entry["initiative_plan"]["checks"].items():
        row = scenarios.get(name)
        if not row or row.get("mode") == "manual" or row["expected"] != expected:
            problems.append(f"Initiative needs automated scenario {name} with expected outcome: {expected}")
    return problems


def plan_problems(folder, plan):
    """What the verification plan leaves uncovered, as facts: risks of the delta without a scenario, and gate
    scenarios naming tests that no test file declares."""
    source = folder / "verification-plan.json"
    entries = load_index()
    problems, declared = joint_problems(entries, entries.get(folder.name, {}), plan), None
    capabilities, _ = declared_capabilities(read_text(safe_path(ENVIRONMENT)))
    for row in plan["scenarios"]:
        for kind, names in row.get("requires", {}).items():
            for name in names:
                if (kind, name) not in capabilities:
                    problems.append(f"{source}: {row['id']} requires undeclared {kind} identifier {name}")
        if row.get("mode") == "gate":
            declared = {title for _, _, title in project_tests()} if declared is None else declared
            unknown = [test for test in row["tests"] if test not in declared]
            if unknown:
                problems.append(f"{source}: gate scenario {row['id']} names tests no test file declares: {unknown}")
    seen = {row["id"] for row in plan["scenarios"]}
    delta = read_text(safe_path(folder / "feature.md")) or ""
    for title, _, start, end in sections(delta, 2):
        if title.casefold() in ("verification risks", "riesgos de verificación"):
            expected = set(re.findall(r"^\s*[-*]\s+`([\w.-]+)`", delta[start:end], re.M))
            if not expected <= seen:
                problems.append(f"{source}: risks without a scenario {sorted(expected - seen)}")
    return problems


def verification_input(ident, actor, partial, live=True):
    """The inputs a verification rests on, the scenario commands it runs and whether it records screen dumps.
    The host's state goes with them: whether it can run the commands is a fact for the run, not a refusal."""
    folder = feature_path(ident)
    entries = load_index()
    entry = entries.get(ident)
    require(entry, f"Unknown feature: {ident}")
    plan = verification_plan(folder, entry)
    info = coordination(entries, entry)
    executable = gate_bash()
    host = environment(live=live)
    inputs = {"tree": code_tree(), "environment_key": environment_key(host, executable) if executable else None,
              "revision": review_delta(ident)[1], "plan": digest(encoded([plan, info] if info else plan)), "partial": partial,
              "prototype": prototype_hash(folder)}
    commands = [] if partial or actor == "visual" else [(row["id"], row.get("command") or row["tests"])
                                                         for row in plan["scenarios"] if row.get("mode") != "manual"]
    # Only the visual validator records the independent assessment of the measured screens.
    dumping = not partial and visual_workflow(entry) and actor == "visual"
    host["bash"] = bool(executable)
    return folder, inputs, executable, commands, dumping, host


def verification_record_path(folder, actor):
    return safe_path(folder / f"verification-{actor}.json")


def dump_inventory(folder, previous=None, tree=None):
    """Every dump with the hash of its JSON and its PNG, and the code tree that produced it: a frame whose files
    did not change since the previous record keeps that record's tree."""
    inventory = {}
    for path in sorted((folder / "screenshots").glob("*.json")):
        png = path.with_suffix(".png")
        item = {"json": path_hash(path), "png": path_hash(png) if png.is_file() else None}
        before = (previous or {}).get(path.name)
        kept = isinstance(before, dict) and before.get("json") == item["json"] and before.get("png") == item["png"]
        inventory[path.name] = {**item, "tree": before.get("tree") if kept else tree}
    return inventory


def dump_hashes(inventory, legacy=False):
    """The files of an inventory without their provenance. A record from before 0.27.0 kept only the JSON hash:
    `legacy` compares only that."""
    return {name: item if isinstance(item, str) else item.get("json") if legacy else [item.get("json"), item.get("png")]
            for name, item in (inventory or {}).items()}


ATTEMPTS = "verification-attempts.jsonl"
LEGACY_ATTEMPTS = "verification-attempts.json"
OUTCOMES = ("passed", "failed", "cancelled", "interrupted")


def legacy_outcome(entry):
    return "interrupted" if "passed" not in entry else ("passed" if entry["passed"] else "failed")


def legacy_events(entries):
    return [{"schema": 2, "attempt": str(uuid.uuid4()), "actor": entry.get("actor"), "event": "finished",
             "outcome": legacy_outcome(entry), "started": entry.get("started"), "ended": None,
             "error": entry.get("error"), "partial": entry.get("partial", False), "tree": entry.get("tree"),
             "legacy": True} for entry in entries if isinstance(entry, dict)]


def append_attempt(folder, event):
    """Append one event under an exclusive lock, migrating the v1 JSON file on first write."""
    path = safe_path(folder / ATTEMPTS)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as output:
        lock_file(output)
        legacy = safe_path(folder / LEGACY_ATTEMPTS)
        if legacy.exists():
            lines = [json.dumps(item, ensure_ascii=False) + "\n"
                     for item in legacy_events(json.loads(read_text(legacy) or "[]"))]
            output.write("".join(lines).encode())
            output.flush()
            os.fsync(output.fileno())
            legacy.replace(legacy.with_name(LEGACY_ATTEMPTS + ".v1"))
        output.write((json.dumps({"schema": 2, **event}, ensure_ascii=False) + "\n").encode())
        output.flush()
        os.fsync(output.fileno())
        unlock_file(output)


def attempts(ident, since=None):
    """Normalized verification attempts: every entry has an explicit outcome."""
    return attempts_in(feature_path(ident), since)


def attempts_in(folder, since=None):
    events = []
    legacy = safe_path(folder / LEGACY_ATTEMPTS)
    if legacy.exists():
        events += legacy_events(json.loads(read_text(legacy) or "[]"))
    for line in (read_text(safe_path(folder / ATTEMPTS)) or "").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue  # a line torn by a crash mid-write
        if isinstance(item, dict) and item.get("attempt"):
            events.append(item)
    merged = {}
    for item in events:
        row = merged.setdefault(item["attempt"], {"attempt": item["attempt"], "outcome": "interrupted",
                                                  "ended": None, "error": None})
        for key in ("actor", "started", "partial", "tree", "legacy"):
            if item.get(key) is not None:
                row.setdefault(key, item[key])
        if item.get("event") == "finished":
            outcome = item.get("outcome")
            row.update(outcome=outcome if outcome in OUTCOMES else "interrupted",
                       ended=item.get("ended"), error=item.get("error"))
            for key in ("cause", "steps", "failure_kind", "signature", "fresh"):
                if item.get(key):
                    row[key] = item[key]
    rows = sorted(merged.values(), key=lambda row: row.get("started") or 0)
    # A test that fails in one run of a tree and not in another run of the same tree is unstable: the list of
    # known failures changes with it, and the baseline cannot be trusted to explain it.
    by_tree = {}
    for row in rows:
        # Older clients tagged Playwright's busy-port diagnostic as a product check.
        if row["outcome"] == "failed" and PORT_CONFLICT.search(str(row.get("cause") or "")):
            row["failure_kind"] = "environment"
        gate_run = (row.get("steps") or {}).get("gate") or {}
        if gate_run.get("tree") and gate_run.get("outcome") in ("pass", "fail", "baseline"):
            by_tree.setdefault(gate_run["tree"], []).append((row, set(gate_run.get("failures") or [])))
    for runs in by_tree.values():
        found = [failures for _, failures in runs]
        unstable = sorted(set.union(*found) - set.intersection(*found))
        if unstable:
            for row, _ in runs:
                row["unstable"] = unstable
    return [row for row in rows if since is None or (row.get("started") or 0) >= since]


def delivery_metrics(handoffs):
    """Count a repair only when a new implementation follows the request on a different candidate."""
    if not handoffs:
        return None
    deliveries, requests, findings = [], {}, {}
    repairs = {"functional": 0, "visual": 0}
    for row in handoffs:
        if row.get("problems") or row.get("duplicate_of") or not row.get("candidate"):
            continue
        tree = row["candidate"]
        if row.get("role") == "implementer" and row.get("outcome") in ("implemented", "logic"):
            if not deliveries or tree != deliveries[-1]:
                deliveries.append(tree)
            for category, previous in list(requests.items()):
                if tree != previous:
                    repairs[category] += 1
                    del requests[category]
        category = CATEGORY.get(row.get("role"))
        if category and row.get("outcome") in ("revise", "polish"):
            requests[category] = tree
            for item in row.get("findings", []):
                key = f"{category}:{item['id']}"
                findings.setdefault(key, set()).add(tree)
        elif category and row.get("outcome") == "accept":
            requests.pop(category, None)
    return {"deliveries": len(deliveries), "repairs": repairs,
            "recurring": {key: len(trees) for key, trees in findings.items() if len(trees) > 1}}


def attempt_metrics(rows):
    if not rows:
        return None
    outcomes, duration, previous = {}, {}, {}
    failures = {}
    repeats = forced = repeat_seconds = measured = 0
    retries = infrastructure = 0
    for row in rows:
        outcome = row["outcome"]
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        actor = row.get("actor")
        start, end = row.get("started"), row.get("ended")
        if actor and start is not None and end is not None and end >= start:
            duration[actor] = duration.get(actor, 0) + end - start
        steps = row.get("steps") or {}
        tree = row.get("tree") or next((s["tree"] for s in steps.values() if isinstance(s, dict) and s.get("tree")), None)
        key = (actor, bool(row.get("partial")))
        last = previous.get(key)
        if outcome == "failed":
            kind = row.get("failure_kind")
            if kind not in ("environment", "check"):
                kind = "unknown"
            failures[kind] = failures.get(kind, 0) + 1
        signature = row.get("signature")
        if actor and outcome == "passed" and signature:
            measured += 1
            if last and last[1] == "passed" and last[3] == signature:
                repeats += 1
                forced += int(bool(row.get("fresh")))
                if start is not None and end is not None and end >= start:
                    repeat_seconds += end - start
        if actor and tree and last and last[0] == tree and last[1] == "failed":
            retries += 1
            if last[2] == "environment":
                infrastructure += 1
        previous[key] = (tree, outcome, row.get("failure_kind"), signature)
    return {"count": len(rows), "outcomes": outcomes, "verification_seconds": duration or None,
            "failures_by_kind": failures, "repeated_passes": {
                "count": repeats, "forced": forced, "seconds": repeat_seconds, "measured": measured
            } if measured else None,
            "same_candidate_retries": retries, "environment_retries": infrastructure if any(
                row.get("failure_kind") for row in rows) else None}


TIMELINE = "workflow-timing.json"
TIMING_PHASES = ("proposal", "delta", "prototype", "plan", "implementation", "validation", "visual", "close")
ACTIVITIES = ("active", "repeat", "service", "approval", "channel", "environment", "product", "permission")
USAGE = ("input_tokens", "output_tokens", "bytes_read", "repeated_bytes")
ACTORS = ("flow", "planner", "prototyper", "implementer", "validator", "visual")


def measure(args):
    """One clock per feature. A transition ends the preceding interval before starting the next."""
    folder = feature_path(args.id)
    entry = load_index().get(args.id)
    require(entry and entry["status"] != "done" and folder.is_dir(), "Measure an active feature only")
    path = safe_path(folder / TIMELINE)
    usage = {k: getattr(args, k) for k in USAGE if getattr(args, k) is not None}
    require(all(v >= 0 for v in usage.values()), "Negative usage")
    require("repeated_bytes" not in usage or usage["repeated_bytes"] <= usage.get("bytes_read", -1),
            "Repeated bytes need the total bytes read")
    require(not args.discard or not usage and args.ready is None, "Discarded intervals cannot have results")
    with ledger_lock(args.id):
        require(not journal_path().exists(), "Do not change timing during a journaled close")
        timeline = json.loads(read_bytes(path) or b"[]")
        current = timeline[-1] if timeline and "end" not in timeline[-1] else None
        now = time.time()
        if current:
            if args.discard:
                current.update(end=None)
            else:
                require(now >= current["start"], "Clock moved backwards, discard the unfinished interval")
                current.update(end=now, **usage)
            if args.ready is not None:
                require(current["phase"] == "close", "Record readiness only for a close check")
                current["ready"] = args.ready == "yes"
        else:
            require(args.phase and not usage and args.ready is None, "No running interval")
        if args.phase:
            timeline.append({"phase": args.phase, "kind": args.kind, "role": args.role, "start": now})
        atomic_write(path, encoded(timeline))
    return {"running": args.phase, "intervals": len(timeline)}


def timing_metrics(folder):
    timeline = json.loads(read_bytes(safe_path(folder / TIMELINE)) or b"[]")
    if not timeline:
        return None
    phases, pauses, usage = {}, {}, {}
    approvals = incomplete = 0
    checks = []
    for row in timeline:
        if row.get("end") is None:
            incomplete += 1
            continue
        kind = row["kind"]
        group = "human" if kind in ("approval", "product", "permission") else kind
        phase = phases.setdefault(row["phase"], {})
        phase[group] = phase.get(group, 0) + (row["end"] - row["start"])
        if kind == "approval":
            approvals += 1
        elif kind not in ("active", "repeat"):
            pauses[kind] = pauses.get(kind, 0) + 1
        if "ready" in row:
            checks.append(row["ready"])
        for key in USAGE:
            if key in row:
                totals = usage.setdefault(row["role"], dict.fromkeys(USAGE))
                totals[key] = (totals[key] or 0) + row[key]
    return {"phase_seconds": phases or None, "pauses": pauses if phases else None,
            "planned_approvals": approvals if phases else None, "incomplete": incomplete,
            "usage_by_role": usage or None, "first_close_ready": checks[0] if checks else None}


def feature_metrics(folder):
    def record(name):
        return json.loads(read_bytes(safe_path(folder / name)) or b"{}")

    ledger = record(LEDGER)
    raw = ledger.get("handoffs", [])
    valid = [h for h in raw if h.get("seal") == handoff_seal(h)]
    latest = next((h for h in reversed(raw) if h.get("role") == "validator"), None)
    validator = record("verification-validator.json")
    implementer = record("verification-implementer.json")
    visual = record("verification-visual.json")
    suites = None
    accepted = bool(latest and latest in valid and not latest.get("problems")
                    and not acceptance_problem(latest, validator))
    if accepted or (latest and latest in valid and latest.get("outcome") == "revise"):
        suites = latest.get("coverage")
    scenarios = record("verification-plan.json").get("scenarios")
    results = validator.get("results")
    summary = None
    if scenarios:
        manual = [s["id"] for s in scenarios if s.get("mode") == "manual"]
        passed = sum(s.get("mode") != "manual" and results.get(s["id"]) == 0
                     for s in scenarios) if isinstance(results, dict) else None
        checks = []
        for scenario in scenarios:
            ident = scenario["id"]
            code = results.get(ident) if isinstance(results, dict) else None
            checks.append({"id": ident, "environment": scenario.get("environment"),
                           "mode": scenario.get("mode", "command"),
                           "status": "manual" if ident in manual else "unknown" if code is None
                           else "passed" if code == 0 else "failed"})
        summary = {"total": len(scenarios), "passed": passed, "manual": manual, "checks": checks}
    records = [r for r in (implementer, validator, visual) if r]
    known = sorted({x for r in records for x in r.get("known_failures", [])})
    report = read_text(safe_path(folder / "validation.md"))
    historical = {}
    if report and not suites:
        for title, _, start, end in sections(report, 2):
            if title.lower() in ("notes", "notas", "limitaciones", "client summary", "resumen para el cliente"):
                historical[title] = report[start:end].strip()
    decisions = {}
    for item in decisions_in(folder):
        kind = item.get("kind", "other")
        decisions[kind] = decisions.get(kind, 0) + 1
    limited = accepted and bool(known or (summary and summary["passed"] != summary["total"])
                                or any(row["status"] != "pass" for row in suites or []))
    return {"timing": timing_metrics(folder),
            "coverage": {"scenarios": summary, "suites": suites, "limited": limited if accepted and (limited or suites) else None,
                         "candidate": latest.get("candidate") if latest and latest in valid else None,
                         "known_failures": known if any("known_failures" in r for r in records) else None,
                         "report": "validation.md" if report else None, "reported_notes": historical or None},
            "implementation": delivery_metrics(valid), "invalid_seals": len(raw) - len(valid) if raw else None,
            "attempts": attempt_metrics(attempts_in(folder)), "decisions": decisions or None,
            "evidence_reuses": sum(len(r.get("reused_for", [])) for r in records) if records else None}


def metrics(args):
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    folder = feature_path(args.id, entry["status"] == "done")
    require(folder.is_dir(), f"Missing feature folder: {folder}")
    data = feature_metrics(folder)
    return {"id": args.id, "status": entry["status"], "summary": metric_lines(data), **data}


def attempts_command(args):
    return attempts(args.id, args.since)


DECISIONS = "decisions.jsonl"
DECISION_KINDS = ("retry", "environment", "install", "baseline", "defer", "exclude", "repair", "replan", "escalate",
                  "reuse", "depth",
                  "budget", "conflict", "other")


def read_decisions(ident):
    return decisions_in(feature_path(ident))


def decisions_in(folder):
    rows = []
    for line in (read_text(safe_path(folder / DECISIONS)) or "").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue  # a line torn by a crash mid-write
        if isinstance(item, dict):
            rows.append(item)
    return rows


def decide(args):
    """Record an orchestrator decision: append-only, locked, each entry sealed and chained to the previous one."""
    folder = feature_path(args.id)
    require(folder.is_dir(), f"Missing feature folder: {folder}")
    require(args.kind in DECISION_KINDS, f"kind is one of {', '.join(DECISION_KINDS)}")
    for name in ("trigger", "choice"):
        require((getattr(args, name) or "").strip(), f"decide needs --{name}")
    path = safe_path(folder / DECISIONS)
    with path.open("ab") as output:
        lock_file(output)
        previous = read_decisions(args.id)
        event = {"at": time.time(), "kind": args.kind, "trigger": " ".join(args.trigger.split()),
                 "choice": " ".join(args.choice.split()), "evidence": " ".join((args.evidence or "").split()),
                 "approval": " ".join((args.approval or "").split()),
                 "previous": previous[-1].get("seal") if previous else None}
        if args.kind == "install":
            # Who allowed it, as a fact: the user's answer, or a Setup command the task baseline already listed.
            text = " ".join(f"{args.choice} {args.evidence or ''}".split())
            listed = any(" ".join(command.split()) in text for command in setup_commands())
            event["authorized"] = "user" if event["approval"] else "setup" if listed else None
        event["seal"] = handoff_seal(event)
        output.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
        output.flush()
        os.fsync(output.fileno())
        unlock_file(output)
    result = {"recorded": len(previous) + 1, "seal": event["seal"]}
    if args.kind == "install":
        result["authorized"] = event["authorized"]
        if not event["authorized"]:
            result["problems"] = ["An install with neither the user's approval (--approval) nor a `## Setup` command "
                                  "the task baseline listed: the user did not allow it"]
    return result


def planned_writes(plan):
    section = re.search(r"(?ims)^## (?:Expected File Changes|Cambios previstos en archivos) *$(.*?)(?=^## |\Z)", plan)
    return sorted({name.removeprefix("./") for name in re.findall(r"`([^`\n]+)`", section[1] if section else "")
                   if not Path(name).is_absolute() and ".." not in Path(name).parts and not re.search(r"[{}*<>]", name)})


def stage_plan(args):
    """What to commit: the feature's untracked files, apart from untracked folders and top-level files nothing in
    the feature accounts for (caches, reports, a tool's output). Tracked changes are always the feature's."""
    folder = feature_path(args.id)
    tracked = git("ls-files", "-z").split("\0")
    untracked = [name for name in git("ls-files", "-z", "--others", "--exclude-standard").split("\0") if name]
    directories = {parent.as_posix() for name in tracked for parent in Path(name).parents if parent.as_posix() != "."}
    plan = read_text(safe_path(folder / "plan.md")) or ""
    text = plan + "\n" + (read_text(safe_path(folder / "progress.md")) or "")
    writes = planned_writes(plan)
    anchors = {token.removeprefix("./").rstrip("/") for token in re.findall(r"`([^`\n]+)`", text)
               if not Path(token).is_absolute() and ".." not in Path(token).parts
               and ("/" in token or "." in token or token in writes or token in {"Dockerfile", "Makefile", "Procfile", "Containerfile"})}
    stage, unrelated, suspect = [], set(), []
    for name in untracked:
        path = Path(name)
        if path.name == ".env" or (path.name.startswith(".env.") and path.name not in {".env.example", ".env.sample", ".env.template"}):
            unrelated.add(name)
            continue
        if name.startswith(folder.as_posix() + "/") or name == INDEX.as_posix() or name in anchors or name in writes:
            stage.append(name)
            continue
        parents = [parent.as_posix() for parent in reversed(path.parents) if parent.as_posix() != "."]
        root = next((parent for parent in parents if parent not in directories), None)
        if root is None and parents:
            stage.append(name)  # a new file inside a folder the repository already has
            continue
        root = root or name
        if any(anchor == root or anchor.startswith(root + "/") or root.startswith(anchor.rstrip("/") + "/")
               for anchor in anchors):
            stage.append(name)
        else:
            unrelated.add(root + ("/" if root != name else ""))
            if (path.name in {"Dockerfile", "Containerfile", "Makefile", "Procfile", ".env.example", ".gitignore",
                              ".dockerignore", "compose.yaml", "compose.yml", "docker-compose.yml", "init.sh"}
                    or path.suffix in {".py", ".js", ".ts", ".tsx", ".go", ".java", ".rs", ".sql", ".sh"}
                    or name in text):
                suspect.append(name)
    return {"stage": stage, "unrelated": sorted(unrelated), "suspect": suspect, "writes": writes,
            "tracked_changes": bool(git("status", "--porcelain", "--untracked-files=no"))}


def last_progress_entry(folder):
    text = read_text(safe_path(folder / "progress.md")) or ""
    starts = [match.start() for match in re.finditer(r"^## ", text, re.M)]
    entry = text[starts[-1]:].strip() if starts else ""
    return entry[:PROGRESS_ENTRY] + ("…" if len(entry) > PROGRESS_ENTRY else "")


def brief(args):
    """Everything an orchestrator needs to resume a feature in a new session, read only."""
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    folder = feature_path(args.id)
    if not folder.is_dir():
        return {"feature": entry, "state": feature_state(entry)}
    try:
        state = feature_state(entry)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        state = {"status": entry["status"], "unavailable": str(error)}
    ledger = read_ledger(args.id)
    policy_text = read_text(safe_path(folder / "workflow-policy.json"))
    try:
        journal = journal_path()
        closing = json.loads(journal.read_bytes())["id"] if journal.is_file() else None
    except (OSError, ValueError, subprocess.SubprocessError):
        closing = None
    known = sorted({name for actor in ("implementer", "validator") for name in
                    json.loads(read_text(verification_record_path(folder, actor)) or "{}").get("known_failures", [])})
    return {
        "feature": entry, "state": state,
        "policy": {key: value for key, value in json.loads(policy_text).items() if key != "approved"}
        if policy_text else None,
        "findings": {state: [{"key": key, "evidence": item.get("evidence", ""), **(
            {"deferred": item["deferred"]} if state == "deferred" else {})}
            for key, item in ledger["findings"].items() if item["state"] == state] for state in ("open", "deferred")},
        "repair_counts": ledger["repair_counts"],
        "handoffs": [{key: item.get(key) for key in ("id", "role", "outcome", "summary")}
                     for item in ledger["handoffs"][-4:]],
        "decisions": [{key: item.get(key) for key in ("kind", "trigger", "choice", "approval")}
                      for item in read_decisions(args.id)[-10:]],
        "attempts": attempts(args.id)[-4:],
        "unexplained_failures": unexplained_failures(args.id),
        "known_failures": known, "manual": manual_scenarios(args.id), "closing": closing, "setup": setup_commands(), "setup_added": setup_added(),
        "progress": last_progress_entry(folder),
    }


def unexplained_failures(ident):
    """The failed verification attempts after the last decision on record: recoveries nobody explained yet."""
    decisions = read_decisions(ident)
    since = decisions[-1]["at"] if decisions else 0
    return [{key: row.get(key) for key in ("attempt", "actor", "started", "error", "cause")}
            for row in attempts(ident) if row["outcome"] == "failed" and (row.get("started") or 0) > since]


def raise_exit(signum, _frame):
    raise SystemExit(128 + signum)


class StepFailed(ValueError):
    """A verification step that did not pass: a fact of the attempt, not an error of the tool."""


class EnvironmentUnavailable(StepFailed):
    """A missing prerequisite prevented the attempt from reaching its checks."""


def verify_handoff(args):
    with exclusive_run(f"verify-handoff {args.id} --actor {args.actor}", getattr(args, "timeout", 1800)) as waited:
        with contextlib.ExitStack() as stack:
            if args.actor != "visual":
                stack.enter_context(resource_slot("backend", getattr(args, "timeout", 1800)))
            stack.enter_context(resource_slot("browser", getattr(args, "timeout", 1800)))
            result = verify_attempt(args)
        return {**result, "lock_wait": waited} if waited else result


def verify_attempt(args):
    folder = feature_path(args.id)
    attempt = {"attempt": str(uuid.uuid4()), "actor": args.actor, "started": time.time()}
    append_attempt(folder, {**attempt, "event": "started", "partial": args.partial})
    finished = {"outcome": "interrupted", "error": None}
    # What each step took and found, kept even when a step fails: the attempt's cost and cause are on record.
    steps = {}
    previous = signal.signal(signal.SIGTERM, raise_exit)
    try:
        result = run_verification(args, steps)
        signature = digest(encoded([result[k] for k in ("tree", "revision", "plan", "environment_key",
                                                         "prototype", "partial", "dumps", "known_failures")]))
        finished.update(outcome="passed", tree=result["tree"], signature=signature, fresh=bool(args.fresh))
        return result
    except StepFailed as error:
        # A step that did not pass is the attempt's result: the role reads the cause and decides what to do.
        cause = " ".join(str(error).split())[:500]
        environment_error = isinstance(error, EnvironmentUnavailable) or any(
            steps.get(name, {}).get("outcome") == "environment" for name in ("gate", "static"))
        finished.update(outcome="failed", error=type(error).__name__, cause=cause,
                        failure_kind="environment" if environment_error else "check")
        return {"actor": args.actor, "passed": False, "cause": str(error), "steps": steps,
                "failure_kind": finished["failure_kind"],
                "attempt": attempt["attempt"]}
    except (KeyboardInterrupt, SystemExit) as error:
        finished.update(outcome="cancelled", error=type(error).__name__)
        raise
    except BaseException as error:
        finished.update(outcome="failed", error=type(error).__name__, cause=" ".join(str(error).split())[:500])
        raise
    finally:
        try:
            append_attempt(folder, {**attempt, **finished, "steps": steps, "event": "finished", "ended": time.time()})
        finally:
            signal.signal(signal.SIGTERM, previous)


def gate_seal(result):
    """The digest of the gate result a verification rests on: two records with the same seal judged one run."""
    return digest(encoded({key: result.get(key) for key in ("tree", "environment_key", "outcome", "exit", "date",
                                                             "failures", "known_failures", "baseline", "cases")}))


def gate_step(result):
    """What an attempt keeps of a gate run: its time, whether it reused a result, and the failing tests."""
    keys = ("tree", "outcome", "seconds", "cached", "seal", "failures", "known_failures", "new_failures", "baseline_seconds",
            "baseline_cached")
    return {key: result[key] for key in keys if result.get(key) is not None}


def step(condition, message):
    if not condition:
        raise StepFailed(message)


def scenario_command(command):
    """Honor the board lease in older plans with a simple leading PLAYWRIGHT_PORT assignment."""
    port = os.environ.get("WORKFLOW_TEST_PORT", "")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 0 < int(port) <= 65535:
        return command
    # Only a plain numeric assignment in the initial environment prefix. Leave quoted data and scripts intact.
    return re.sub(r"^([ \t]*(?:[A-Za-z_][A-Za-z_0-9]*=[\w./:+-]*[ \t]+)*?PLAYWRIGHT_PORT=)[0-9]+(?=[ \t])",
                  lambda match: match[1] + port, command, count=1)


def run_verification(args, steps=None):
    steps = {} if steps is None else steps
    folder, inputs, executable, commands, dumping, host = verification_input(args.id, args.actor, args.partial)
    entries = load_index()
    entry = entries[args.id]
    if "initiative_plan" in entry and not args.partial:
        issues = joint_problems(entries, entry, verification_plan(folder, entry))
        step(not issues, "; ".join(issues))
    if not executable or any(host[key] for key in ("invalid", "missing", "outdated", "services_down")):
        steps["preflight"] = {"tree": inputs["tree"]}
        raise EnvironmentUnavailable("The verification environment is unavailable. Run gate --preflight." if executable
                                     else "The verification commands need a working Bash. Run gate --preflight.")
    evidence = verification_record_path(folder, args.actor)
    previous_dumps = (json.loads(read_text(evidence) or "{}").get("dumps") or {}) if dumping else {}
    evidence.unlink(missing_ok=True)
    known = []
    results = {}
    environments = {row["id"]: row["environment"] for row in verification_plan(folder, load_index()[args.id])["scenarios"]
                    if row.get("mode") == "gate"} if any(isinstance(command, list) for _, command in commands) else {}
    declared = {title for _, _, title in project_tests()} if environments else set()
    proof = {}

    def run(name, command):
        if isinstance(command, list):
            # A gate scenario passes with the standard gate, unless one of its tests is a failure the baseline
            # explained: the gate passed, but that test did not.
            unknown = [test for test in command if test not in declared]
            step(not unknown, f"{name}: gate scenario names tests no test file declares: {unknown}")
            failing = [failure for failure in known if any(test in failure for test in command)]
            step(not failing, f"{name}: its gate tests fail (also at the baseline): {', '.join(failing)}")
            # A green suite and a declaration alone say nothing about filters, skips or the engine used.
            environment_name = environments[name]
            missing = []
            for test in command:
                statuses = [case["status"] for case in result.get("cases", [])
                            if case["test"] == test and case["environment"] == environment_name]
                if not statuses or any(status != "passed" for status in statuses):
                    missing.append(test)
            step(not missing, f"{name}: no passing gate evidence in {environment_name} for {missing}. "
                 "Use exact test names and PROJECT_WORKFLOW_GATE_REPORT or a focused command.")
            proof[name] = {"environment": environment_name, "tests": command}
            results[name] = 0
            return
        code, output = run_commands([[executable, "-c", scenario_command(command)]], args.timeout)
        step(code is not None, f"{name} did not finish within {args.timeout} s: rerun with a longer --timeout")
        if code and gate_outcome(code, output) == "environment":
            reason = "port in use" if PORT_CONFLICT.search(output) else "command unavailable"
            raise EnvironmentUnavailable(f"{name}: {reason} (exit {code})\n" + "\n".join(output.splitlines()[-GATE_TAIL:]))
        step(code == 0, f"{name} exited with {code}\n" + "\n".join(output.splitlines()[-GATE_TAIL:]))
        results[name] = code

    # The cheap checks first, so a failure in them does not wait for the test suites: the static gate, then the
    # standard gate and the scenarios. A gate already recorded for this tree and host is reused, whoever ran it: the
    # role judges that result instead of running the suites again. --fresh runs them anyway; the record says which
    # result it rests on. The visual verification runs no command: it records the dumps the visual validator left
    # and their comparison with the prototype.
    fresh = bool(getattr(args, "fresh", False))
    gates, findings = {}, []
    if args.actor != "visual" and static_checks():
        result = gate(argparse.Namespace(preflight=False, static=True, fresh=fresh, status=False, timeout=args.timeout))
        steps["static"] = gate_step(result)
        gates["static"] = {"seal": gate_seal(result), "cached": result.get("cached", False)}
        step(result["passed"] and not result.get("record_error"), result["details"] or "Static gate failed")
    if dumping:
        visual = check_visual(argparse.Namespace(id=args.id, stage="implementation"))
        step(visual["dumps"], f"No screen dumps in {folder / 'screenshots'}: run the screen dump command first")
        findings = visual["findings"]
        steps["dump"] = {"dumps": len(visual["dumps"]), "findings": len(findings)}
    if args.actor != "visual":
        # A red gate passes when every failing test also fails at the baseline: the failure predates the feature.
        result = gate(argparse.Namespace(preflight=False, static=False, fresh=fresh, status=False, timeout=args.timeout,
                                         baseline=getattr(args, "baseline", None) or ""))
        steps["gate"] = gate_step(result)
        gates["standard"] = {"seal": gate_seal(result), "cached": result.get("cached", False),
                             "outcome": result.get("outcome")}
        step(result["passed"] and not result.get("record_error"), result["details"] or "Standard gate failed")
        known = result.get("known_failures", [])
    clock = time.monotonic()
    try:
        for name, command in commands:
            run(name, command)
    finally:
        if commands:
            steps["scenarios"] = {"seconds": round(time.monotonic() - clock)}
    results = {name: results[name] for name, _ in commands}
    step(verification_input(args.id, args.actor, args.partial)[1] == inputs,
         "The candidate or environment changed during verification")
    record = {**inputs, "actor": args.actor, "results": results,
              "dumps": dump_inventory(folder, previous_dumps, inputs["tree"]) if dumping else {},
              "gate": args.actor != "visual", "gates": gates, "passed": True, "known_failures": known,
              "at": time.time()}
    if proof:
        record["gate_cases"] = proof
    if dumping:
        # The measured findings are facts of this candidate's screens: the visual validator judges them.
        record["findings"] = findings
    atomic_write(evidence, encoded(record))
    return record


def verification_status(ident, actor, partial=False):
    record, problems, _ = verification_details(ident, actor, partial)
    return record, problems


def verification_details(ident, actor, partial=False):
    """The actor's verification record and what makes it stale for the current candidate, as facts: the record
    (None when there is none) and the problems. A reuse the orchestrator recorded for the current inputs counts."""
    # The recorded environment_key carries the host the evidence was made with: the backend need not be up now.
    folder, inputs, _, commands, dumping, _ = verification_input(ident, actor, partial, live=False)
    text = read_text(verification_record_path(folder, actor))
    if not text:
        return None, [f"No {actor} verification: verify-handoff {ident} --actor {actor} has not recorded one"], None
    record = json.loads(text)
    expected = {**inputs, "actor": actor, "passed": True, "gate": actor != "visual",
                "results": {name: 0 for name, _ in commands}}
    if any(isinstance(command, list) and (record.get("gate_cases") or {}).get(name, {}).get("tests") != command
           for name, command in commands):
        return record, ["Missing gate case evidence. Run verify-handoff again with the updated plan."], None
    stale = [key for key, value in expected.items() if record.get(key) != value]
    recorded = record.get("dumps") or {}
    legacy = any(isinstance(item, str) for item in recorded.values())
    dumps = dump_hashes(dump_inventory(folder), legacy) if dumping else {}
    if dump_hashes(recorded, legacy) != dumps:
        stale.append("dumps")
    if stale:
        if "initiative_plan" in load_index()[ident] and {"tree", "plan"}.intersection(stale):
            return record, [f"Repeat {actor} verification on the integrated initiative"], None
        for item in reversed(record.get("reused_for", [])):
            if reuse_covers(record, item, inputs, commands, dumps if dumping else None):
                return record, [], item
        return record, [f"Missing or stale {actor} verification ({', '.join(stale)})"], None
    return record, [], None


def reuse_covers(record, item, inputs, commands, dumps):
    """Whether a reuse entry carries the record over to the current inputs. Entries from before 0.30.0 kept only
    the tree and host: the rest of the record's inputs held for them."""
    carried = item.get("inputs") or {**{key: record.get(key) for key in inputs},
                                      **{key: item.get(key) for key in REUSABLE}}
    scenarios = item.get("scenarios", sorted(record.get("results") or {}))
    if carried != inputs or scenarios != sorted(name for name, _ in commands):
        return False
    if dumps is None:
        return True
    before = item.get("dumps", None)
    if before is None:
        recorded = record.get("dumps") or {}
        before = dump_hashes(recorded, any(isinstance(value, str) for value in recorded.values()))
    return before == dumps


REUSABLE = {"tree", "environment_key"}


def reuse(args):
    """Record the orchestrator's decision that a verification still holds for the current candidate: the record
    keeps the inputs it was made with and gains the current ones, with what differs, the files that changed and
    the reason. Carrying it over a new contract, plan, prototype, scenarios or dumps is the orchestrator's call
    too: the entry names them, and `warnings` says so."""
    require((args.reason or "").strip(), "reuse needs --reason: why the change leaves this verification valid")
    folder, inputs, _, commands, dumping, _ = verification_input(args.id, args.actor, False, live=False)
    path = verification_record_path(folder, args.actor)
    text = read_text(path)
    require(text, f"No {args.actor} verification to reuse: run verify-handoff {args.id} --actor {args.actor}")
    record = json.loads(text)
    differs = [key for key, value in inputs.items() if record.get(key) != value]
    if "initiative_plan" in load_index()[args.id] and {"tree", "plan"}.intersection(differs):
        return {"reused": False, "details": "Repeat verification on the integrated initiative."}
    if sorted(record.get("results") or {}) != sorted(name for name, _ in commands):
        differs.append("scenarios")
    before = record.get("dumps") or {}
    legacy = any(isinstance(item, str) for item in before.values())
    dumps = dump_hashes(dump_inventory(folder), legacy) if dumping else None
    if dumping and dump_hashes(before, legacy) != dumps:
        differs.append("dumps")
    if not differs:
        return {"reused": False, "details": "The record already matches the current candidate."}
    try:
        changed = classify_paths(git("diff", "--name-only", record["tree"], inputs["tree"]).splitlines())
    except subprocess.CalledProcessError:
        changed = None
    entry = {"tree": inputs["tree"], "environment_key": inputs["environment_key"], "inputs": inputs,
             "scenarios": sorted(name for name, _ in commands), **({"dumps": dumps} if dumping else {}),
             "differs": differs, "changed": changed, "reason": " ".join(args.reason.split()), "at": time.time()}
    record.setdefault("reused_for", []).append(entry)
    atomic_write(path, encoded(record))
    decide(argparse.Namespace(id=args.id, kind="reuse", trigger=f"{args.actor} verification of {record['tree'][:12]}"
                              f" kept for {inputs['tree'][:12]}: changed {json.dumps(changed, ensure_ascii=False)}",
                              choice=entry["reason"], evidence=f"evidence {args.id} --actor {args.actor}",
                              approval=None))
    beyond = sorted(set(differs) - REUSABLE)
    warnings = [f"Carried over a change of {', '.join(beyond)}, not only of code tree or host"] if beyond else []
    return {"reused": True, **{key: value for key, value in entry.items() if key not in ("inputs", "dumps")},
            **({"warnings": warnings} if warnings else {})}


# Files that change what the gate runs or with what, whatever they contain.
GATE_INPUTS = {"init.sh", "ENVIRONMENT.md", "package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
               "requirements.txt", "requirements-dev.txt", "pyproject.toml", "poetry.lock", "uv.lock", "setup.py",
               "setup.cfg", "go.mod", "go.sum", "Cargo.toml", "Cargo.lock", "Gemfile", "Gemfile.lock", "Podfile",
               "Podfile.lock", "Package.swift", "Package.resolved", "build.gradle", "build.gradle.kts",
               "settings.gradle", "settings.gradle.kts", "gradle.properties", "libs.versions.toml", "pom.xml",
               "tsconfig.json", "vite.config.ts", "vitest.config.ts", "jest.config.js", "playwright.config.ts"}


def presentation_globs():
    """ENVIRONMENT.md's `## Presentation`: the globs of files that only change how the product looks
    (stylesheets, themes), each in backticks."""
    return section_commands(PRESENTATION_SECTIONS)


def classify_paths(paths):
    """Group changed files by what they can affect: `gate` (what the gate runs or with what), `tests`, `specs`,
    `presentation` (ENVIRONMENT.md's `## Presentation`), `docs` and `code` for everything else, unclassified."""
    globs = presentation_globs()
    groups = {}
    for path in paths:
        if Path(path).name in GATE_INPUTS:
            group = "gate"
        elif path.startswith(SPECS.as_posix() + "/"):
            group = "specs"
        elif TEST_PATH.search(path):
            group = "tests"
        elif any(fnmatch.fnmatch(path, glob) for glob in globs):
            group = "presentation"
        elif path.endswith((".md", ".txt", ".rst")) or path.startswith("docs/"):
            group = "docs"
        else:
            group = "code"
        groups.setdefault(group, []).append(path)
    return groups


def evidence(args):
    """What changed since each verification record, as facts: the inputs that differ from the current ones, the
    files that changed since the recorded tree grouped by what they can affect, the frames whose dumps differ or
    were produced on another tree, and the gate result each record rests on. It judges nothing: whether a record
    still holds for the current candidate is the orchestrator's call."""
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    folder = feature_path(args.id)
    current = code_tree()
    records = {}
    for actor in ([args.actor] if args.actor else ["implementer", "validator", "visual"]):
        text = read_text(verification_record_path(folder, actor))
        if not text:
            records[actor] = None
            continue
        record = json.loads(text)
        item = {key: record.get(key) for key in ("at", "tree", "partial", "known_failures", "gates")}
        try:
            _, inputs, _, commands, dumping, _ = verification_input(args.id, actor, record.get("partial", False),
                                                                     live=False)
            item["differs"] = [key for key, value in inputs.items() if record.get(key) != value]
            if sorted(record.get("results") or {}) != sorted(name for name, _ in commands):
                item["differs"].append("scenarios")
            if dumping:
                now, before = dump_inventory(folder), record.get("dumps") or {}
                legacy = any(isinstance(value, str) for value in before.values())
                old, new = dump_hashes(before, legacy), dump_hashes(now, legacy)
                item["dumps"] = {
                    "changed": sorted(name for name in set(old) | set(new) if old.get(name) != new.get(name)),
                    "other_tree": sorted(name for name, value in before.items()
                                         if isinstance(value, dict) and value.get("tree") != current)}
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            item["differs"], item["unavailable"] = None, str(error)
        if record.get("tree") and record["tree"] != current:
            try:
                item["changed"] = classify_paths(git("diff", "--name-only", record["tree"], current).splitlines())
            except subprocess.CalledProcessError:
                item["changed"] = None  # the recorded tree is no longer in this repository
        records[actor] = item
    return {"tree": current, "records": records}


def review_candidate(ident, entry):
    candidate, problems, _ = review_details(ident, entry)
    return candidate, problems


def acceptance_problem(handoff, record):
    """A later block or replacement verification must not inherit an older accept in the report."""
    if handoff["outcome"] != "accept" or handoff.get("seal") != handoff_seal(handoff):
        return "latest handoff has no sealed acceptance"
    if any(row.get("regressions") for row in handoff.get("coverage", [])):
        return "coverage reports new failures on the candidate"
    # An explicit reuse appends to the record. Check its accepted prefix without changing the file.
    original = dict(record)
    reuses = list(original.get("reused_for", []))
    while digest(encoded(original)) != handoff.get("evidence_record"):
        if not reuses:
            return "verification differs from the accepted handoff"
        reuses.pop()
        if reuses:
            original["reused_for"] = reuses
        else:
            original.pop("reused_for")
    return None


def review_details(ident, entry, explicit_close=False):
    """Keep close diagnostics separate from the candidate hashed for final approval."""
    folder = feature_path(ident)
    problems = []
    checks = {"implemented": entry["status"] == "implemented", "visual_accepted": None,
              "evidence_current": True}
    if not checks["implemented"]:
        problems.append(f"status is {entry['status']}, not implemented")
    actors = [("validator", "functional", "validation.md")]
    if visual_workflow(entry):
        actors.append(("visual", "visual", "visual-review.md"))
    records = {}
    revisions = {"design": design_revision(folder), "accepted_delta": None,
                 "recorded_delta": None}
    latest = {item["role"]: item for item in read_ledger(ident)["handoffs"]}
    verification_problems = joint_problems(load_index(), entry, verification_plan(folder, entry))
    if "initiative_plan" in entry:
        if "validator" not in latest:
            verification_problems.append("Missing validator handoff for the integrated initiative")
        else:
            verification_problems.extend(latest["validator"].get("problems", []))
    reused = []
    for actor, kind, report in actors:
        accepted = verdict(safe_path(folder / report)) == "accept"
        record, stale, reuse_entry = verification_details(ident, actor)
        records[actor] = digest(encoded(record)) if record else None
        if not accepted:
            verification_problems.append(f"{report} has no {kind} accept")
        elif actor in latest and record:
            issue = acceptance_problem(latest[actor], record)
            if issue:
                accepted = False
                verification_problems.append(f"{actor}: {issue}")
        if accepted and actor == "visual" and (folder / "prototype/visual.json").exists():
            issues = []
            visual_samples(folder, latest.get(actor, {}), issues)
            if issues:
                accepted = False
                verification_problems.extend(issues)
        checks[f"{kind}_accepted"] = accepted
        if stale:
            checks["evidence_current"] = False
            verification_problems += stale
        if reuse_entry:
            reused.append(actor)
        if actor == "validator" and record:
            revisions["recorded_delta"] = record.get("revision")
            if accepted and not stale:
                # Read only the original record or the matching recorded reuse, never the live delta.
                inputs = reuse_entry.get("inputs") if reuse_entry else None
                revisions["accepted_delta"] = (inputs or record).get("revision")
    # Explicit callers (including the board) supply their own acceptance and validation record.
    if not explicit_close or "initiative_plan" in entry:
        problems += verification_problems
    branch = os.environ.get("PROJECT_WORKFLOW_BASE")
    if not branch:
        branch = next((name for name in ("develop", "main", "master") if subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"],
            creationflags=BACKGROUND_FLAGS).returncode == 0), "HEAD")
    open_findings = ledger_open(ident)
    if open_findings:
        problems.append(f"Open findings: {', '.join(open_findings)}")
    checks["open_findings"] = len(open_findings)
    revisions["current_delta"] = review_delta(ident)[1]
    candidate = {"base": git("rev-parse", branch), "tree": code_tree(), "revision": revisions["current_delta"],
                 "evidence": records, "validation": path_hash(folder / "validation.md"),
                 "visual_review": path_hash(folder / "visual-review.md")}
    return candidate, problems, {"checks": checks, "revisions": revisions, "reused": reused}


def check_evidence(args):
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    candidate, problems = review_candidate(args.id, entry)
    known = sorted({name for actor in ("validator", "implementer") for name in
                    json.loads(read_text(verification_record_path(feature_path(args.id), actor)) or "{}")
                    .get("known_failures", [])})
    ledger = read_ledger(args.id)
    deferred = [{"key": key, "reason": item.get("deferred", {}).get("reason", "")}
                for key, item in ledger["findings"].items() if item["state"] == "deferred"]
    reused = {actor: [item for item in json.loads(read_text(verification_record_path(feature_path(args.id), actor))
                                                  or "{}").get("reused_for", []) if item.get("tree") == candidate["tree"]]
              for actor in ("validator", "visual")}
    coverage = feature_metrics(feature_path(args.id))["coverage"]
    coverage.pop("reported_notes")  # The complete historical excerpts belong to metrics, not each review.
    if "initiative_plan" in entry:
        candidate = {**candidate, "initiative": entry["initiative"], "joint_checks": entry["initiative_plan"]["checks"]}
    return {**candidate, "coverage": coverage, "known_failures": known, "deferred": deferred, "manual": manual_scenarios(args.id),
            "reused": {actor: items for actor, items in reused.items() if items},
            "problems": problems, "ok": not problems}


def policy(args):
    require(not args.channel or args.approve, "--channel requires --approve")
    manifest = json.loads(WORKFLOW_MANIFEST.read_bytes())
    autonomy = manifest["autonomy"]
    entry = load_index().get(args.id)
    require(entry, f"Unknown feature: {args.id}")
    path = safe_path(feature_path(args.id) / "workflow-policy.json")
    known = read_text(path)
    warnings = []
    record = json.loads(known) if known else None
    if not record or (args.mode and args.mode != record["mode"]):
        mode = args.mode or autonomy["default"]
        require(mode in autonomy["modes"], f"Unknown autonomy mode {mode}")
        if record:
            # Changing the mode of a started feature is the caller's call: the record keeps what it was.
            warnings.append(f"The autonomy mode changed from {record['mode']} to {mode}")
            record.setdefault("previous_modes", []).append({"mode": record["mode"], "until": time.time()})
        record = {**(record or {}), "mode": mode, "policy_version": autonomy["version"],
                  "contract": manifest["contract"], "auto_gates": autonomy["modes"][mode]["auto_gates"],
                  "visual": visual_workflow(entry)}
        atomic_write(path, encoded(record))
    result = dict(record)
    if args.review or args.approve:
        candidate, problems = review_candidate(args.id, entry)
        token = digest(encoded(candidate))
        if args.approve:
            # The approval is recorded for the token the user approved; when that is not the current candidate's,
            # the record says so and the close reports it.
            approved = candidate if args.approve == token else {"token": args.approve}
            if record.get("approved") != approved:
                record["approved"] = approved
                record.pop("final_approval", None)
                if args.channel:
                    record["final_approval"] = {"channel": args.channel, "date": date.today().isoformat()}
                atomic_write(path, encoded(record))
            if args.approve != token:
                problems.append("The approved token is not the current candidate's: the candidate changed since "
                                "the final review")
        result = {**record, "candidate": candidate, "token": token, "problems": problems, "ok": not problems}
    if warnings:
        result["warnings"] = warnings
    return result


def version_key(value):
    return tuple(int(part) for part in value.split("."))


def migrations():
    """Entries of migrations.md, newest first: version, the automatic steps and the full text."""
    text = MIGRATIONS.read_text(encoding="utf-8")
    entries = []
    for title, start, body, end in sections(text, 2):
        require(re.fullmatch(r"\d+\.\d+\.\d+", title), f"Invalid migration heading: {title}")
        automatic = re.search(r"^- Automatic:(.*)$", text[body:end], re.M)
        entries.append({"version": title, "automatic": re.findall(r"`([a-z0-9-]+)`", automatic[1]) if automatic else [],
                        "text": text[start:end].strip()})
    require(entries, "migrations.md has no entries")
    return entries


def recorded_version():
    text = read_text(safe_path(PROJECT_VERSION))
    return json.loads(text).get("version") if text else None


def record_version(version):
    with PROJECT_VERSION.open("w", encoding="utf-8", newline="\n") as output:
        output.write(json.dumps({"version": version}, indent=2) + "\n")


def pending_migrations(start=None):
    """Entries newer than the recorded version, or than `start` for a project with no record."""
    entries = migrations()
    if start:
        require(re.fullmatch(r"\d+\.\d+\.\d+", start), f"Invalid version: {start}")
    recorded = start or recorded_version()
    pending = [entry for entry in entries if recorded is None or version_key(entry["version"]) > version_key(recorded)]
    return entries[0]["version"], recorded, list(reversed(pending))


def open_features():
    """Open features in every worktree: a feature on the board is migrated in its own worktree."""
    listing = git("worktree", "list", "--porcelain")
    worktrees = [line[len("worktree "):] for line in listing.splitlines() if line.startswith("worktree ")]
    found = []
    for worktree in worktrees:
        index = Path(worktree) / INDEX
        try:
            items = json.loads(index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for item in items:
            if item.get("status") != "done":
                found.append({"id": item["id"], "status": item["status"], "worktree": Path(worktree).as_posix(),
                              "plan": (Path(worktree) / FEATURES / item["id"] / "plan.md").is_file()})
    main = Path(worktrees[0]).as_posix() if worktrees else None
    elsewhere = {item["id"] for item in found if item["worktree"] != main}
    return [item for item in found if item["worktree"] != main or item["id"] not in elsewhere]


def rewrite(path, change):
    """Apply a text change to a project file only when it changes something."""
    text = read_text(safe_path(path))
    if text is None:
        return
    updated = change(text)
    if updated != text:
        with Path(path).open("w", encoding="utf-8", newline="") as output:
            output.write(updated)


def open_feature_files(name):
    """A file of every open feature in this checkout, read from the raw index so old entries still load."""
    try:
        items = json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [FEATURES / item["id"] / name for item in items if item.get("status") != "done" and re.fullmatch(SLUG, str(item.get("id", "")))]


def single_verdict(text):
    lines = re.findall(r"^[ \t]*[-*][ \t]*\**Verdict:?\**:?[ \t]*.*$", text, re.M)
    if len(lines) != 1:
        return text
    value = re.search(r"\b(accept|revise|polish|block)\b", lines[0], re.I)
    return text.replace(lines[0], f"- Verdict: {value[1].lower()}") if value else text


AGENTS_BULLETS = {
    "- Work on one feature at a time. Use `feature-flow`":
        "- Work on one feature at a time in each checkout; the feature board runs features in parallel, each in its own worktree. Use `feature-flow`",
    "- Trabaja en una feature a la vez. Usa `feature-flow`":
        "- Trabaja en una feature a la vez en cada checkout; el tablero de features las ejecuta en paralelo, cada una en su propio worktree. Usa `feature-flow`",
}


def migrate_agents_bullet(text):
    for old, new in AGENTS_BULLETS.items():
        text = text.replace(old, new)
    return text


def migrate_environment(text):
    edits = []
    for title, _, start, end in sections(text, 2):
        if title.casefold() not in ENVIRONMENT_SECTIONS["required"] | ENVIRONMENT_SECTIONS["optional"]:
            continue
        pattern = r"^([-*]\s+`[\w.+-]+`(?:\s*(?:>=|≥)\s*v?\d+(?:\.\d+)*)?\s*(?:—\s*)?)(`[^`]+`)(\s*)$"
        section = text[start:end]
        edits.append((start, end, re.sub(pattern, r"\1check: \2\3", section, flags=re.M)))
    for start, end, updated in reversed(edits):
        text = text[:start] + updated + text[end:]
    return text


def add_setup_section(text):
    """Add an empty `## Setup` before `## Services` (or at the end) when ENVIRONMENT.md has none."""
    if any(title.casefold() in SETUP_SECTIONS for title, *_ in sections(text, 2)):
        return text
    match = re.search(r"^## (?:Services|Servicios)\b", text, re.M)
    if match:
        return text[:match.start()] + "## Setup\n\n" + text[match.start():]
    return text.rstrip("\n") + "\n\n## Setup\n"


def drop_spec_tests(text):
    """Drop the `Tests`/`Pruebas` lines of a spec's requirements: each test names its requirement ID instead."""
    if not spec_prefix(text):
        return text
    begin, end, _, _ = spec_requirements(text)
    body = re.sub(r"^[-*]\s+(?:Tests|Pruebas):[^\n]*\n(?:[ \t]+\S[^\n]*\n)*", "", text[begin:end], flags=re.M | re.I)
    if body == text[begin:end]:
        return text
    return text[:begin] + re.sub(r"\n{3,}", "\n\n", body) + text[end:]


AUTOMATIC = {
    "spec-tests-lines": lambda: [rewrite(path, drop_spec_tests) for path in sorted(SPECS.glob("*.md"))],
    "environment-skeleton": lambda: None if ENVIRONMENT.exists() else make_file(ENVIRONMENT, ENVIRONMENT_SKELETON),
    "init-start-command": lambda: rewrite("init.sh", lambda text: re.sub(
        r'^if \[ "\$\{RUN_START_COMMAND:-0\}" = "1" \]; then\r?\n[ \t]*exec \$START_CMD\r?\nfi\r?\n?', "", text, flags=re.M)),
    "agents-one-feature-per-checkout": lambda: rewrite("AGENTS.md", migrate_agents_bullet),
    "validation-verdict-line": lambda: [rewrite(path, single_verdict) for path in open_feature_files("validation.md")],
    "environment-tool-fields": lambda: rewrite(ENVIRONMENT, migrate_environment),
    "environment-setup-section": lambda: rewrite(ENVIRONMENT, add_setup_section),
}


def migrate(args):
    require(args.confirm_archive is None or (args.apply and not args.archive),
            "Use --confirm-archive only with migrate --apply")
    if args.archive:
        require(not args.record and args.start is None, "Use migrate --archive with optional --apply only")
        return migrate_archive(args.apply)
    # An estimated starting version cannot skip an upgrade when recording over a known version.
    installed, recorded, pending = pending_migrations(None if args.record and recorded_version() else args.start)
    result = {"installed": installed, "recorded": recorded, "pending": [entry["version"] for entry in pending]}
    # Linked feature worktrees may contain older copies of the archive. Normalize the main checkout only.
    upgrade = "1.1.0" in result["pending"] and INDEX.is_file()
    if upgrade:
        upgrade = git("rev-parse", "--absolute-git-dir") == git("rev-parse", "--path-format=absolute", "--git-common-dir")
    require(upgrade or args.confirm_archive is None, "No archive upgrade pending here")
    applied = []
    if upgrade:
        archive = migrate_archive(args.apply, upgrade=True, confirmation=args.confirm_archive)
        result["archive"] = archive
        if args.apply and not archive["applied"]:
            issue = "Archive confirmation required" if args.confirm_archive is None else "Archive preview changed"
            return {**result, "ok": False, "applied": [], "problems": [issue + ". Review migrate before applying."]}
        if args.record and archive["changed"]:
            return {**result, "ok": False, "problems": ["Archive migration incomplete. Run migrate before recording."]}
        if args.apply and archive["changed"]:
            require(not migrate_archive(False)["changed"], "Archive migration incomplete")
            applied.append("archive")
    if args.record:
        environment_text = read_text(safe_path(ENVIRONMENT)) or ""
        invalid = [item["error"] for rows in environment_tools(environment_text).values()
                   for item in rows if item["error"]]
        record_version(installed)
        return {"recorded": installed, "problems": invalid, "ok": not invalid}
    if args.apply:
        for entry in pending:
            for step in entry["automatic"]:
                require(step in AUTOMATIC, f"Unknown automatic migration step: {step}")
                if step not in applied:
                    AUTOMATIC[step]()
                    applied.append(step)
    if args.apply:
        result["applied"] = applied
        result["ok"] = True
        result["environment_diagnostics"] = [item["error"] for rows in
                                             environment_tools(read_text(safe_path(ENVIRONMENT)) or "").values()
                                             for item in rows if item["error"]]
    elif pending:
        result["entries"] = [entry["text"] for entry in pending]
        result["features"] = open_features()
    return result


def select_flow(args):
    result = select(args)
    if "resume_close" in result:
        return result
    installed, recorded, pending = pending_migrations()
    if args.role == "flow" and pending and recorded != installed:
        result["migration"] = {"installed": installed, "recorded": recorded,
                               "pending": [entry["version"] for entry in pending]}
    return result


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="target project root")
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("select")
    command.add_argument("role", choices=SELECTION)
    command.add_argument("id", nargs="?")
    command.add_argument("--all", action="store_true")
    command.set_defaults(run=select_flow)

    command = commands.add_parser("migrate")
    command.add_argument("--confirm-archive", metavar="TOKEN", help="apply the archive cleanup approved for this preview")
    command.add_argument("--archive", action="store_true", help="preview closed feature cleanup, or run with --apply")
    mode = command.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="run the automatic steps of the pending migrations")
    mode.add_argument("--record", action="store_true", help="record the installed skills version as migrated")
    command.add_argument("--from", dest="start", help="version the project was set up or last migrated with, when it has no record")
    command.set_defaults(run=migrate)

    command = commands.add_parser("check-index")
    command.add_argument("--candidate", type=Path)
    command.add_argument("--folders", action="store_true")
    command.add_argument("--dependents")
    command.set_defaults(run=check_index)

    command = commands.add_parser("check-delta")
    command.add_argument("id", nargs="?")
    command.add_argument("--next-id", metavar="PREFIX")
    command.set_defaults(run=check_delta)

    command = commands.add_parser("check-tests", help="tests without a requirement ID and requirements without tests")
    command.add_argument("id", nargs="?", help="only the tests this feature added and the requirements its delta "
                                               "adds or modifies, with their problems")
    command.add_argument("--list", action="store_true", help="every test with its file, line, name and IDs")
    command.add_argument("--report", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=check_tests)

    command = commands.add_parser("check-visual")
    command.add_argument("id")
    command.add_argument("--stage", choices=("design", "precheck", "implementation"), required=True)
    command.set_defaults(run=check_visual)

    command = commands.add_parser("captures")
    command.add_argument("id")
    command.set_defaults(run=captures_page)

    command = commands.add_parser("status")
    command.add_argument("id")
    command.add_argument("status", choices=sorted(STATUSES - {"draft", "done"}))
    command.add_argument("--role", choices=ROLE_STATUS, required=True)
    command.set_defaults(run=set_status)

    command = commands.add_parser("gate")
    command.add_argument("id", nargs="?")
    command.add_argument("--fresh", action="store_true", help="run again even if this tree has a result")
    command.add_argument("--status", action="store_true", help="report the recorded result without running")
    command.add_argument("--timeout", type=int, default=1800)
    command.add_argument("--diagnose", action="store_true", help="inspect declared scenario requirements without starting services")
    command.add_argument("--preflight", action="store_true", help="verify tools required to run the gate")
    command.add_argument("--static", action="store_true", help="run only ENVIRONMENT.md's static checks")
    command.add_argument("--baseline", nargs="?", const="", metavar="COMMIT",
                         help="when tests fail, run the gate at COMMIT (default: the merge base) and pass if every "
                              "failing test fails there too")
    command.set_defaults(run=gate)

    command = commands.add_parser("integration-ensure", help="start this worktree's integration backend and wait "
                                  "until it is healthy (the board, before each role)")
    command.set_defaults(run=integration_ensure)
    command = commands.add_parser("integration-stop", help="stop this worktree's integration backend (board only)")
    command.set_defaults(run=integration_stop)

    command = commands.add_parser("check-role")
    command.add_argument("id")
    command.add_argument("--role", choices=("planner", "prototyper", "implementer", "validator", "visual"), required=True)
    command.add_argument("--outcome")
    command.add_argument("--report", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=check_role)

    command = commands.add_parser("handoff", help="handoff contract v8: brief, submit, verify, defer, migrate")
    command.add_argument("action", choices=("brief", "submit", "verify", "defer", "migrate"))
    command.add_argument("id")
    command.add_argument("--role", choices=tuple(HANDOFF_ROLES))
    command.add_argument("--outcome")
    command.add_argument("--input", type=Path, help="submit: handoff JSON (or a legacy markdown report); "
                                                     "migrate: the board state with its findings")
    command.add_argument("--handoff", help="verify: the handoff_id the role returned")
    command.add_argument("--candidate", help="verify: the expected code tree")
    command.add_argument("--since", type=float, help="verify: report a handoff submitted before this Unix time")
    command.add_argument("--contract", type=int, help="migrate: the feature's previous contract")
    command.add_argument("--item", help="defer: the finding (functional:ID, visual:ID) or manual:SCENARIO")
    command.add_argument("--approval", help="defer: who approved deferring it and when")
    command.add_argument("--reason", help="defer: what stays pending and why it cannot be checked now")
    command.add_argument("--report", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=handoff)

    command = commands.add_parser("verify-handoff")
    command.add_argument("id")
    command.add_argument("--actor", choices=("implementer", "validator", "visual"), required=True)
    command.add_argument("--partial", action="store_true", help="the gates without the scenarios, for an interim phase")
    command.add_argument("--timeout", type=int, default=1800)
    command.add_argument("--baseline", metavar="COMMIT", help="baseline for failing tests (default: the merge base)")
    command.add_argument("--fresh", action="store_true",
                         help="run the gates even when a result for this tree and host is recorded")
    command.add_argument("--keep-dumps", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=verify_handoff)

    command = commands.add_parser("reuse", help="record that a verification still holds for the current tree and host")
    command.add_argument("id")
    command.add_argument("--actor", choices=("implementer", "validator", "visual"), required=True)
    command.add_argument("--reason", required=True, help="why the change leaves the verification valid")
    command.set_defaults(run=reuse)

    command = commands.add_parser("evidence", help="what changed since each verification record, as facts")
    command.add_argument("id")
    command.add_argument("--actor", choices=("implementer", "validator", "visual"))
    command.set_defaults(run=evidence)

    command = commands.add_parser("measure", help="switch or end a measured workflow interval")
    command.add_argument("id")
    action = command.add_mutually_exclusive_group(required=True)
    action.add_argument("--phase", choices=TIMING_PHASES)
    action.add_argument("--stop", action="store_true")
    action.add_argument("--discard", action="store_true")
    command.add_argument("--role", choices=ACTORS, default="flow")
    command.add_argument("--kind", choices=ACTIVITIES, default="active")
    command.add_argument("--ready", choices=("yes", "no"), help="result of the preceding close check")
    for key in USAGE:
        command.add_argument("--" + key.replace("_", "-"), type=int, help="usage of the preceding interval")
    command.set_defaults(run=measure)

    command = commands.add_parser("metrics", help="summarize recorded workflow evidence and effort")
    command.add_argument("id")
    command.set_defaults(run=metrics)

    command = commands.add_parser("attempts", help="normalized verify-handoff attempts")
    command.add_argument("id")
    command.add_argument("--since", type=float, help="only attempts started at or after this Unix time")
    command.set_defaults(run=attempts_command)

    command = commands.add_parser("check-evidence")
    command.add_argument("id")
    command.add_argument("--report", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=check_evidence)

    command = commands.add_parser("decide", help="record an orchestrator decision in decisions.jsonl")
    command.add_argument("id")
    command.add_argument("--kind", choices=DECISION_KINDS, required=True)
    command.add_argument("--trigger", required=True, help="what happened")
    command.add_argument("--choice", required=True, help="what the orchestrator did")
    command.add_argument("--evidence", help="the command output, file or check that supports it")
    command.add_argument("--approval", help="the user's answer when the decision needed it")
    command.set_defaults(run=decide)

    command = commands.add_parser("brief", help="resume context for an orchestrator, read only")
    command.add_argument("id")
    command.set_defaults(run=brief)

    command = commands.add_parser("stage-plan", help="the untracked files to commit and the unrelated ones")
    command.add_argument("id")
    command.set_defaults(run=stage_plan)

    command = commands.add_parser("policy")
    command.add_argument("id")
    command.add_argument("--mode", choices=("manual", "review", "automatic"))
    command.add_argument("--review", action="store_true")
    command.add_argument("--approve", metavar="TOKEN")
    command.add_argument("--channel", choices=("dialog", "conversation"))
    command.set_defaults(run=policy)

    command = commands.add_parser("log")
    command.add_argument("id")
    command.add_argument("--title", required=True)
    command.add_argument("--input", type=Path, help="Markdown body; stdin when omitted")
    command.set_defaults(run=log)

    command = commands.add_parser("context")
    command.add_argument("id")
    command.add_argument("--role", choices=CONTEXT_SKIPPED, required=True)
    command.add_argument("--phase", type=int)
    command.set_defaults(run=context)

    command = commands.add_parser("revision")
    command.add_argument("id")
    approval = command.add_mutually_exclusive_group()
    approval.add_argument("--confirm", metavar="DIGEST")
    approval.add_argument("--amend", metavar="REASON")
    command.add_argument("--channel", choices=("dialog", "conversation"))
    command.set_defaults(run=revision)

    command = commands.add_parser("scaffold")
    command.add_argument("kind", choices=("feature", "harness"))
    command.add_argument("id", nargs="?")
    command.add_argument("--input", type=Path)
    command.add_argument("--agents", type=Path)
    command.add_argument("--summary")
    command.add_argument("--language", choices=("en", "es"), default="en")
    command.add_argument("--init", type=Path)
    command.add_argument("--pre-bootstrap", action="store_true")
    command.set_defaults(run=scaffold)

    command = commands.add_parser("close")
    command.add_argument("id", nargs="?")
    command.add_argument("--approved-revision")
    command.add_argument("--input", type=Path)
    command.add_argument("--board-approved", action="store_true")
    mode = command.add_mutually_exclusive_group(required=True)
    for option in ("check", "apply", "resume", "finish"):
        mode.add_argument(f"--{option}", action="store_true")
    command.add_argument("--report", action="store_true", help=argparse.SUPPRESS)
    command.set_defaults(run=close)

    args = parser.parse_args()
    for option in ("input", "agents", "init", "candidate"):
        value = getattr(args, option, None)
        if value is not None:
            setattr(args, option, value.resolve())
    try:
        os.chdir(args.root)
        # The commands state facts and problems and exit 0; only input they cannot process is an error.
        result = args.run(args)
    except subprocess.CalledProcessError as error:
        print(json.dumps({"error": error.stderr.decode().strip() or str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(cli())
