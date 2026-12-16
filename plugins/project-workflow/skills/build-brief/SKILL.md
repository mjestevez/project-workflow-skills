---
name: build-brief
description: Guide discovery for a new software project or a substantial product change and capture the agreed scope in a build brief.
---

# Build Brief

## Shared standards

Use `work-standards` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

When delegated, return changes, evidence and questions to the orchestrator. Delegates must not write to Git, close a feature, install or download software, run `## Setup`, or manage shared services. Route preparation requests to the orchestrator.

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex `request_user_input`, Claude Code `AskUserQuestion`, OpenCode `question`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.

Use this skill to turn an unclear project, significant feature, or product change into a small set of durable, teachable brief documents. The goal is clarity before coding: shared language, user types, workflows, constraints, technology options, MVP boundaries, and unresolved questions.

## Hard Rules

In the Board, use its decision cards and final confirmation instead of native dialogs. During confirmed execution, skip all interview and confirmation prompts, including delegated ones.

- Do not implement code.
- Do not create `AGENTS.md`, `features.yaml`, `PROGRESS.md`, issue backlogs, task plans, or implementation plans until the user explicitly asks after discovery is complete.
- Ask one question at a time. Include a recommended answer when useful.
- If a repository or existing docs exist, inspect them before asking questions that the files can answer.
- Create or update only the controlled discovery documents listed below.
- Keep documents concise and maintainable. Avoid context rot, duplicated statements, and stale open questions.
- Before creating or updating discovery documents, ask which language to use for project documents if the user has not already chosen it. Do not assume from the conversation language.
- Record UI requirements and existing references in the brief. Leave visual direction, concept images, `DESIGN.md` and the visual inventory to `harness-starter`. Never request or generate concepts during discovery.
- Treat this as a teaching workflow: explain why each artifact exists when introducing it. If the user mentions training, a workshop, a course, or students, read `references/teaching-notes.md` before starting (see Teaching Mode below).

## Controlled Outputs

For a new project, include all four documents below in the confirmation summary. Write and verify all four after approval, even for a small MVP. Keep each concise, use only agreed facts and mark unknowns explicitly. For a change to an existing project, update only relevant documents.

Default compact set:

- `CONTEXT.md` — glossary and domain language only.
- `docs/build-brief.md` — problem, users, goals, non-goals, MVP slice, validation, and success criteria.
- `docs/domain-model.md` — domain entities, relationships, states, lifecycle rules.
- `docs/risks-and-open-questions.md` — unresolved decisions, assumptions, risks, research tasks.

Optional split-out documents, only when they would reduce confusion rather than add ceremony:

- `docs/user-and-access-model.md` — use when roles, permissions, ownership, revocation, or access rules are central to the project.
- `docs/technical-discovery.md` — use when stack, integrations, data, deployment, or operational constraints require focused treatment.
- `docs/mvp-scope.md` — use when the MVP boundaries are large enough that they would make `docs/build-brief.md` hard to read.
- `docs/adr/*.md` — use only for hard-to-reverse decisions with real trade-offs.

Read `references/output-documents.md` before writing or updating these files.

## Interaction Style

Run a decision interview as the default discovery workflow, even when the opening request sounds detailed. Inspect the project's evidence first and reuse decisions already made. Look for consequential gaps and contradictions in the proposal, including choices that a plausible alternative would change.

1. Start with the unresolved decision whose answer most affects the others. Ask one concrete question and wait. Use a realistic scenario when an abstract answer could hide two different behaviors.
2. Explain the consequence of the choice and recommend an answer when the evidence supports one. Follow [User decisions](#user-decisions) for bounded decisions with 2-3 options, the recommendation first and free-text available. Use an open question when you still need to learn how the user's work happens.
3. Use each reply to decide what to ask next. Follow up on answers that leave the behavior ambiguous or conflict with an earlier decision. Reuse answers and facts established by the conversation, docs or code where they apply.
4. Treat an unaccepted recommendation as open. If the user is unsure, agree whether to investigate it or defer it and record what the pending answer blocks. A decision explicitly delegated by the user can be made and recorded with its rationale.

## Workflow

### 1. Establish the Discovery Frame

First establish the language for generated project documents; ask only if the user has not already chosen it. Then clarify what is being discovered:

- What is the product/system/tool?
- What existing workflow or system does it replace or improve?
- Who needs it and why now?
- What would make the proof of concept successful?

If the user only has a vague idea, start with the problem and current workaround. Do not jump to architecture.

### 2. Build Shared Language

Use domain-modeling discipline:

- Detect vague or overloaded terms.
- Propose precise canonical terms.
- Ask for confirmation.
- Add resolved terms to `CONTEXT.md` only after they are stable.

`CONTEXT.md` is a glossary, not a PRD, scratchpad, or decision log.

### 3. Discover Users and Access

Identify user types, roles, ownership boundaries, permissions, and access edge cases. Prefer concrete scenarios over abstract permission matrices.

Examples:

- "Can a user belong to more than one organization/team/cohort/workspace?"
- "Who can see a private resource, and what revokes that access?"
- "Is the buyer always the end user?"

### 4. Discover Workflows and Domain State

Map the important workflows as lifecycle stories:

- creation,
- activation/publication,
- use,
- modification,
- completion/archive/deletion,
- failure or exception states.

Prefer state transitions over vague nouns. If a concept has statuses, define what causes each transition.

### 5. Discover Technology and Constraints

Do not assume the project is web. Ask about the required surface and constraints:

- web, mobile, desktop, CLI, API, automation, data pipeline, internal tool, embedded system, AI agent workflow, or hybrid,
- target users and devices,
- data storage and migration,
- integrations,
- authentication and authorization,
- deployment and hosting,
- privacy/security/compliance,
- testability and observability,
- budget/time/operational constraints.

Read `references/question-patterns.md` for phase-specific questions.

### 6. Define MVP Scope

Narrow the project to a vertical slice that proves the riskiest useful behavior. A good MVP:

- has real users or realistic actors,
- exercises core domain rules,
- includes one end-to-end workflow,
- avoids optional platform breadth,
- can be verified without hand-waving.

Capture explicit non-goals. Non-goals are part of the product definition.

### 7. Record Existing UI Constraints

For a visual product, record target surfaces, accessibility needs, existing references and their authority in the brief. If there are no references, say so and continue. Pass any explicit design requests along as requirements for the harness. Skip this step for projects without a UI.

### 8. Record Decisions Sparingly

Create an ADR only when all are true:

1. The decision is hard to reverse.
2. A future maintainer would wonder why it was chosen.
3. There were real alternatives with trade-offs.

Before creating an ADR, show a short decision preview and ask for confirmation unless the user has already clearly accepted the choice. Otherwise keep the point in the relevant discovery document or open questions.

### 9. Run a Discovery Quality Gate

Record the supported user roles, devices, browsers and accessibility settings that change an acceptance decision. Distinguish commitments from examples. Let later plans refer to this matrix instead of asking the same questions again.

Run this step when discovery is about to close, or when the user explicitly asks to apply the quality gate to existing discovery docs without re-running the interview. Before editing, ask which language to preserve/use for project documents if it is not already documented. Review the generated documents and fix structure without adding new product assumptions:

- Remove duplicated goals, assumptions, and repeated notes.
- Move resolved questions out of open questions.
- Mark remaining questions as `Blocking next phase`, `Implementation-time`, or `Later`.
- Mark unresolved critical sections with the decision needed and why it blocks or can be deferred.
- Check that relevant access revocation/expiry, verification/testing, observability, operational ownership, and MVP validation have an agreed position or an explicit open decision.
- For UI projects, check that agreed constraints and any existing references are recorded. Missing design assets never block discovery.
- Keep each document concise enough to be reread by an agent; if a document grows large, summarize decisions and move details to later planning docs only when the user asks.

### 10. Stop Condition

Stop discovery when there is enough information to answer:

- What are we building?
- Who is it for?
- What are the core domain concepts?
- What access rules matter?
- What technology constraints shape the project?
- What is the MVP vertical slice?
- If visual UI exists: which UI requirements and existing references apply?
- What is explicitly out of scope?
- What remains unknown?

Before writing, settle decisions required for discovery, including document language and any ADR approvals. Present the decisions, scope, deferred items and files for confirmation. A confirmed Board summary is the final approval. Apply and verify only that summary, report the result and stop. Do not reopen questions or launch the harness.

## Teaching Mode

When the user says this is for training, a workshop, a course, or students, read `references/teaching-notes.md`. Make the reasoning explicit: each document must be introduced as a response to a concrete ambiguity or risk, not as ceremony.
