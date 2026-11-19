# Closing A Feature

Run only with a current validator `accept` and, for visible UI changes, explicit user approval of the same implementation recorded in `progress.md` as described in `references/visual-review.md`. After baseline creation or completion with `spec-baseline`, this is the only procedure that edits `docs/specs/`. All paths are relative to the repository root.

## 1. Save The Validation Record

Write the validator's record to `docs/features/<id>/validation.md`.

## 2. Apply The Delta To The Specs

For each spec section in the delta of `docs/features/<id>/feature.md`:

| Delta operation | Action in `docs/specs/<area>.md` |
|---|---|
| **New spec** | Create the file from `../spec-baseline/references/spec-template.md` with the declared prefix and purpose, status `active`. |
| **Added** | Append each requirement under "Requirements", in ID order, with its scenarios. Add `Tests:` with the tests that verify it (from `progress.md` / `validation.md`). Remove the "_No requirements implemented yet._" marker if present. |
| **Modified** | Replace the requirement with the same ID by its full new text and scenarios. Drop the "Change:" note. Update `Tests:`. |
| **Removed** | Delete the requirement. Its ID is never reused. |

Then, in each touched spec:

- if `Status` was `no requirements implemented yet`, set it to `active`;
- remove from "Known Defects" any defect the feature fixed;
- add a row to "History": `| YYYY-MM-DD | <feature-id> | +ABC-003, ~ABC-001, -ABC-002 |`.

Copy requirement text exactly as written in the delta; do not rewrite it while merging.

**Stop instead of improvising** when a modified or removed ID does not exist, an added ID already exists, or the requirement in the spec differs from what the delta assumed (the spec changed after the delta was written). Report the conflict and resolve it with the user or send the feature back to `feature-delta`.

## 3. Archive And Mark Done

1. Move `docs/features/<id>/` to `docs/features/archive/<id>/` (use `git mv` when the folder is tracked).
2. In `docs/features/feature_list.json`, set the entry's `status` to `done`, `closed` to today's date and `path` to `docs/features/archive/<id>`.

## 4. Commit

1. Run `git status --short` and inspect the diff.
2. Stage only the feature's changes: code, tests, durable docs, the updated specs, the archived feature folder and `feature_list.json`. Never stage unrelated user or other-agent changes.
3. If the feature's changes cannot be isolated from unrelated work, stop and report the commit blocker instead of making a mixed commit.
4. Follow the applicable one-commit policy: amend the verified unpublished commit belonging to this task if one exists; otherwise create it. Never amend another task's or a published commit. Use an English Conventional Commit subject with a functional or module scope, following repository terminology. Do not prefix the summary with the feature ID or use that ID as a scope merely for traceability:
   - `feat(<functionality>): <short summary>` for user-visible product or platform features,
   - `fix(<functionality>): <short summary>` when it fixes a known defect,
   - `docs(<area>): <short summary>` / `chore(<module>): <short summary>` for documentation-only or tooling-only features.
5. Follow applicable commit rules and explicit project exceptions. With `work-standards`, use a subject only, without body or attribution. Complete section 5 before publishing, then follow the applicable push policy: with `work-standards`, push automatically after final validation; without a configured policy, require an explicit user request.

## 5. Check

- `feature_list.json` is valid JSON and the entry points to an existing archive folder.
- Every requirement ID in the delta is now in (or removed from) its spec as stated.
- `git status` is clean for the feature's files.
- Required final checks passed, or demonstrated unrelated baseline failures are recorded under the applicable verification policy.
