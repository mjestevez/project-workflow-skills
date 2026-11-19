# Closing A Feature

Run only with a current validator `accept` and, for visible UI changes, explicit user approval of the same implementation recorded in `progress.md` as described in `references/visual-review.md`. After baseline creation or completion with `spec-baseline`, this is the only procedure that edits `docs/specs/`. All paths are relative to the repository root.

## 1. Prepare The Complete Close

Before changing any project artifact, check the accepted implementation and approvals, the index entry and source folder, every spec and requirement operation, and the archive destination. Require an unused archive destination, valid new spec names and prefixes, and no conflicting IDs, changed source requirements or unrelated edits to the files to be written. Check all affected specs before rendering their final contents.

Prepare the complete result for the specs, validation record, archive move and index. Keep a recovery record outside the worktree using `git rev-parse --git-path project-workflow/closing/<id>`. Before writing project files, save the baseline revision, approval evidence, old and proposed contents (including which paths did not exist), the source folder inventory and the move endpoints. Publish the complete recovery record with a rename from a temporary location in the same directory before starting the close. Keep it until the local commit and final checks succeed.

## 2. Apply The Prepared Changes

First save the prepared validator record at `docs/features/<id>/validation.md`. Write the prepared specs, then perform the archive move and publish the prepared index as described below. Replace each individual document via a temporary file in the same directory and a rename. Before each write, check it still matches the recorded old or proposed state. Follow the recovery procedure on any discrepancy.

When preparing the final contents for each spec section in the delta of `docs/features/<id>/feature.md`:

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

If preflight finds a conflict, report it before touching the specs, validation record, feature folder or index. Return the feature to `feature-delta` if the contract needs updating.

## 3. Archive And Mark Done

1. Move `docs/features/<id>/` to `docs/features/archive/<id>/` (use `git mv` when the folder is tracked).
2. In `docs/features/feature_list.json`, set the entry's `status` to `done`, `closed` to today's date and `path` to `docs/features/archive/<id>`.

## 4. Commit

1. Run the applicable verification on the prepared result. Run `git status --short` and inspect the diff.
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

## Resume An Interrupted Close

Look for a recovery record before selecting the next role or feature, including when the interrupted close already set the entry to `done`. Resume only one close at a time. Confirm the saved approvals still cover the implementation. Compare all affected files with the saved old and proposed contents, accounting for the folder move. If the archive matches the prepared folder and the source is absent, treat the move as complete. A file that already matches the proposed content needs no write. Complete only missing operations in their original order. This keeps requirement IDs and History rows stable across retries.

If any file differs from both states, both folder locations exist, both are absent, or the implementation changed, report the exact conflict and leave the affected files available for inspection. Restore saved originals only with authorization and only for files that still match the recorded proposed state. Never overwrite later edits during recovery. If the closing commit already exists, verify it and run any remaining final checks before Git delivery. Remove the recovery record once the checks and local commit are complete.
