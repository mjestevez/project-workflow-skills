# Visual inventory

Use this for UI work, including adjustments, repairs and work without a prototype or visual review. Skip it for non-UI changes. Follow the project's documentation language.

## Find the source

Start at the root `DESIGN.md`. Follow its links to the project's actual theme, shared components, icon set and living examples (such as Storybook or a native gallery). Keep one inventory. If a catalog already describes the components, a link and the command or route to inspect it suffice. Keep token values in their source. A feature prototype is temporary.

When adopting an existing UI, map shared foundations (color roles, type, spacing, shape, icons, motion) and component families from real code and representative screens. Identify the canonical implementation where there are duplicates and note unresolved differences without refactoring them. For a new product, separate approved design intent from implemented components. If a feature reaches a project without an inventory, start with the affected families and grow it as other surfaces change.

## Record each reusable choice

Use the project's existing format or a compact table in `DESIGN.md`. Link a separate file under `docs/design/` only when the index grows too large. For example:

| Purpose | Implementation and tokens | Variants and states | Usage and example |
| --- | --- | --- | --- |
| Confirm a destructive operation | `ui/Button`, `color.danger` | danger, focus, pending, disabled | Confirmation dialog, `Button/Danger` story |

Use real paths, symbols and examples. Include relevant accessibility and responsive constraints. Record a screen-specific exception with its reason and scope. Avoid listing each instance or copying generated HTML. Document how to regenerate a catalog when applicable.

## Decide and verify

1. Reuse an existing component and its tokens when they fit. Extend it with a named variant for a recurring difference. Introduce a new component only for a distinct need. Preserve approved behavior and fixed prototype decisions, and surface material conflicts to the planner.
2. Keep proposals in the prototype notes and plan until implemented. The implementer updates affected entries and examples alongside the code, including renames and removals. Check remaining consumers before retiring an entry. Leave an accurate inventory unchanged for pure reuse.
3. For shared changes, check affected consumers beyond the new screen. Include relevant states, sizes and keyboard or accessibility behavior. Use existing checks and the project's catalog command when applicable. Record what was actually checked and any limits in the feature log.
4. Review the diff against the named sources. A concrete inconsistency (for example a second danger button bypassing an existing variant or a broken example after a rename) needs a file, impact and repair. Keep aesthetic preferences for user review.
