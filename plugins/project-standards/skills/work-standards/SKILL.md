---
name: work-standards
description: Apply personal engineering standards when implementing, fixing, refactoring, testing or delivering project changes, with or without Project Workflow. Covers autonomy, scope, code quality and Git delivery.
---

# Work Standards

Apply these standards to project changes, including small tasks outside a formal feature workflow. They complement the task's functional requirements; they do not create a new feature process.

Read [references/git.md](references/git.md) before starting or resuming repository work and before delivery or an explicitly requested integration into main.

## Language

For each user request, use an English working formulation before carrying out the task. Preserve the original meaning, constraints and domain terminology; the original request remains authoritative. Do not translate code, identifiers, paths, commands, secrets or literal text whose exact form matters.

Do not display or repeat the English translation unless requested. Write all user-facing communication in Spanish, including questions, progress updates and final answers. Keep code, identifiers, literal quotations and Git commit messages in their required language; commit messages remain in English under the Git standard. Generated project artifacts retain the document language selected by the user or established in the repository; this does not change the language of messages to the user. This is a language preference, not a guarantee of improved effectiveness.

## Autonomy and scope

Make technical decisions autonomously when consistent with what was agreed. Minimize questions during implementation.

Ask before taking a decision that contradicts an agreed requirement. Honor explicit user or project exceptions already agreed. For an unresolved conflict, explain the specific conflict and ask which to apply before the affected action, subject to higher-priority instructions.

Consult the user before acting on improvements or defects outside the current scope. Let them decide whether to include the finding or leave it for a later feature. Continue independent in-scope work while waiting where possible.

Before adding a third-party dependency, explain the recommendation and its reason, offer an alternative if one exists, and wait for the user's decision.

## Implementation

Choose the simplest solution that meets the current need. Do not create abstractions for hypothetical future reuse; use them when there is real reuse in multiple places.

Proactively refactor and improve code touched by the task when it leaves that code better. Keep this within scope; broader improvements require consultation.

Avoid code comments by default. Add one only when it conveys real value that the code itself cannot clearly express, such as a non-obvious constraint or decision. Do not narrate the code.

Update existing documentation affected by the change. Create new documents only when they add clear value. When using Project Workflow, respect ownership of its artifacts and spec updates.

## Verification

Select automated tests that add confidence in behavior or prevent meaningful regressions. Avoid redundant tests, implementation mirrors and tests whose only benefit is more coverage at the cost of suite speed. Choose checks proportional to the change and follow applicable project checks.

A checkpoint must be functional and checked before committing. Run relevant checks for each checkpoint; run the applicable final validation before delivery. Do not rerun unrelated expensive checks without a reason.

If a check fails, establish whether the task caused it. Delivery may continue with a demonstrated pre-existing failure unrelated to the change. Record the evidence and report the failed check accurately; do not claim it passed. Fixing the unrelated defect requires the scope consultation above. If its origin is uncertain, do not treat it as a proven baseline failure.

## Delivery

Complete the applicable validation and Git delivery described in the reference. For Project Workflow, wait for its required acceptance before final delivery.

Provide a brief, structured report covering:

- What changed.
- What was checked and the results.
- Pending issues, including demonstrated pre-existing failures.
- Commit and push status, accurately distinguishing completed and blocked actions.
