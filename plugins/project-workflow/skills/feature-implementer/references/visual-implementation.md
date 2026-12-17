# Implement visual changes

Read the approval mode from the supplied visual contract. In project mode compare the original screen, approved frame and implementation together. Reuse shared project components across related forms. For wireframes follow structure and copy, deriving appearance from the kit. For visual mode reproduce the approved finish. Include references in the four-image budget. Document unavailable comparisons and give a reproducible route with a synthetic fixture for review. Never put passwords or session links in evidence.

Use the outline for ids, copy, assets and notes. Map each `data-id` to the same accessibility identifier (`data-testid` on web). Preserve approved composition, hierarchy, grouping, category and status cues, icon treatment and action prominence. Adapt indicative details to the kit, platform, text size and theme. Design unspecified states consistently. Follow recorded user overrides. Fix every blocker. Suggestions are optional.

For a prototype, render selected frames of `prototype/prototype.html` offline in isolation and inspect only relevant styles. At delivery compare up to two high-risk pairs (four images total, once each) with the running app or current dumps. Match synthetic data, viewport, theme, text scale and content region. On repairs focus on affected frames. Keep renders temporary. Correct lost intent and record adaptations or unavailable comparisons in `progress.md` with run command, route, setup and data. Leave acceptance to the visual validator.

For UI work, including repairs, follow the [visual inventory](../../feature-flow/references/visual-inventory.md). Reuse the named sources, keep changed components, tokens and examples in sync before verifying and record reuse or changes and checks in `progress.md`. When the inventory is missing, seed the affected entries from actual code. Do this even when visual review is skipped.

## Before delivery

For visual work with a configured screen dump command, prepare the frame data in the feature folder and run that command on the finished app before delivery. Run `check-visual <id> --stage precheck`. Fix measured geometry and fidelity deviations together, including all affected states at narrow width and enlarged text. Regenerate after changes. Record the clean fingerprint, command and sizes in progress.md. Report missing tooling, unmeasured traits or variants explicitly for the visual validator. Skip this step when visual review is disabled. Never run the dump inside the gate.
