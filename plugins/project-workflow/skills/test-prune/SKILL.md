---
name: test-prune
description: Review a project's tests by requirement ID, find the ones that repeat a case another test already proves, and delete or merge them with the user's approval, one functional area at a time.
---

# Test Prune

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill when a project has more tests than its specs justify: a suite slow to run, the same rule checked in several layers, or a user who asks to review or simplify the tests. It groups the tests by the requirement ID their names cite, proposes per functional area which ones repeat what another already proves, and deletes or merges only what the user approves. It never adds behavior or changes what a kept test asserts.

All paths are relative to the repository root. Write the proposals and the summary in the repository's document language.

## Hard Rules

- Every test must name its requirement ID first (see [migrations.md](../workflow-migrate/references/migrations.md), 0.24.0). If `check-tests` reports `unnamed_by_file`, stop and run `workflow-migrate`'s renaming step for those areas first: tests without an ID cannot be grouped.
- Never delete, merge or move a test the user has not approved in this session, and never touch `docs/specs/`, application code or a feature in progress (`docs/features/` other than `archive/`).
- Keep at least one test per requirement scenario. A requirement that would lose its last test is not redundant: leave it.
- A merged test keeps every assertion of the tests it replaces that checks something the others do not.
- One functional area (spec) per commit, after its tests pass.

## Workflow

### 1. Measure

Run the installed [workflow.py](../feature-flow/scripts/workflow.py) `check-tests --list` from a clean main checkout. Group `list` by requirement ID, and inside each ID by layer, taken from the test's path and the project's test commands in `AGENTS.md`, `init.sh` and `ENVIRONMENT.md`: unit, integration, E2E with mocked services, E2E against the real backend, and any other suite the project runs apart (protocol, release). Note which commands run each layer and, when the project's commands report it, how long each takes. Show the user one table per area: requirement, tests per layer, and the areas with the most tests per requirement first. Ask which area to start with.

### 2. Find What Repeats

For the chosen area, read the spec and, per requirement, only the tests that cite it. A test is a candidate when:

- **Same scenario, several layers.** Another test in a lower layer already proves the same rule with the same inputs. Keep the lowest layer that can prove it; an E2E test keeps only what the user's flow needs (the screen, the navigation, the call reaching the backend), not every case of the rule.
- **Same layer, same check.** Two tests set up the same state and assert the same result with different literal data. Merge them into one parameterized test (`test.each`, `@ParameterizedTest`, `@Test(arguments:)`) or keep one.
- **Mock and real twins.** An E2E test with mocked services and one against the real backend walk the same flow. Keep the real one when the contract is what matters; keep the mocked one only for states the backend cannot reach on demand.
- **Shadowed.** A broader test asserts everything a narrower one does.

When the project can measure coverage per test, a test that covers no line no other test covers backs the case; without it, judge from the setup and the assertions. Do not count a test as redundant because its name looks like another's.

### 3. Propose

Follow [User decisions](#user-decisions) and present the area's proposal a few requirements at a time: for each candidate, the test to delete or the tests to merge (`file:line` and name), the test that keeps the case, and one line on why. Offer to apply all of it, to choose case by case, or to skip the area. Record nothing for what the user rejects.

### 4. Apply

Compare the old and retained cases by inputs, assertions and environments, including negative paths. Check open verification plans for references to renamed or removed tests. Keep a test if its removal loses a variant or breaks a plan, even when another test shares its requirement ID.

Delete or merge only what was approved, keeping the requirement ID first in every name. Remove fixtures, helpers and mocks left without users. Run the commands of every layer touched and `check-tests`: no requirement the area had covered may appear in `untested`. When delegated, return the changes and results. When standalone, commit the area as one task (`test(<area>): drop tests that repeat a requirement already covered`), following the applicable Git delivery policy, and go back to step 1 for the next area while the user wants to continue.

## Output Summary

Report per area the tests and cases before and after, by layer, the ones deleted and merged with the test that now covers each, the candidates the user kept, the time of each touched suite before and after when it was measured, and the requirements still without tests (`untested`).
