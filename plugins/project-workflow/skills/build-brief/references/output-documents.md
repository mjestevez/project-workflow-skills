# Output Documents

Use agreed facts for each template. Document uncertainty without inventing requirements. Keep them short and deduplicated. Preserve the document language chosen by the user; ask before generating or rewriting if no language has been chosen. Prefer the compact set first; split optional documents only when they make the result clearer.


## Default Compact Set

All four are required for new projects. For existing projects update only relevant documents:

1. `CONTEXT.md`
2. `docs/build-brief.md`
3. `docs/domain-model.md`
4. `docs/risks-and-open-questions.md`

Only add optional files when the user, domain, or quality gate shows that one file would become too dense.

## `docs/build-brief.md`

```md
# Build Brief

## Problem

## Current Workaround / Existing System

## Target Users

## Goals

## Non-Goals

## MVP Slice

## Validation Plan

## Success Criteria

## Notes
```

## Optional Split Criteria

Split `docs/user-and-access-model.md` when permissions are a product risk.

Split `docs/technical-discovery.md` when technology, integrations, deployment, or operations shape the solution.

Split `docs/mvp-scope.md` when MVP boundaries are too large for `docs/build-brief.md`.

Record existing UI references and constraints in the brief when applicable.

Create ADRs only for confirmed, hard-to-reverse decisions.

## `CONTEXT.md`

Purpose: shared vocabulary for the project. No implementation details, plans, tasks, or decisions.

```md
# Context

## Glossary

### Term
Definition.

### Another Term
Definition.

## Rejected / Ambiguous Terms

### Ambiguous Term
Use `Preferred Term` instead. Reason: ...
```

## `docs/product-brief.md`

```md
# Product Brief

## Problem

## Current Workaround / Existing System

## Target Users

## Goals

## Non-Goals

## Success Criteria

## Notes
```

## `docs/domain-model.md`

```md
# Domain Model

## Core Concepts

## Relationships

## States and Lifecycles

## Important Scenarios

## Edge Cases
```

## `docs/user-and-access-model.md`

```md
# User and Access Model

## User Types

## Roles

## Permissions

## Ownership Boundaries

## Access Rules

## Revocation / Expiry

## Edge Cases
```

## `docs/technical-discovery.md`

```md
# Technical Discovery

## Product Surface

## Candidate Stack

## Data and Storage

## Integrations

## Authentication and Authorization

## Deployment and Operations

## Testing and Verification

## Observability

## Constraints
```

## `docs/mvp-scope.md`

```md
# MVP Scope

## MVP Thesis

## Included

## Excluded

## First Vertical Slice

## Validation Plan

## Definition of Success
```

## `docs/risks-and-open-questions.md`

```md
# Risks and Open Questions

## Blocking Next Phase

## Implementation-Time Questions

## Later / Not MVP

## Assumptions

## Risks

## Research Tasks
```

## ADR Template

Create `docs/adr/0001-short-title.md` only for meaningful, hard-to-reverse decisions.

```md
# ADR 0001: Title

## Status
Accepted

## Context

## Decision

## Alternatives Considered

## Consequences
```
