# UI harness design guide

## `DESIGN.md`

Purpose: persistent visual direction for coding agents. Prefer the root filename `DESIGN.md` so agents and design tooling can discover it easily. Inspired by the DESIGN.md format: machine-readable YAML front matter for design tokens plus Markdown rationale for how to apply them.

Create this only when the project/MVP/feature has a visual interface.

If the user already has design assets, include them first and state their authority:

```md
## Existing Design Assets

- Figma/Pencil/screenshots/reference: <link/path>
- Authority: source of truth / inspiration only / outdated / partial
- Notes: <how agents should use it>
```

If `imagegen` was used, save the images in the repo and include them as directional assets:

```md
## Generated Concept Images

| Image | Role | Status |
| --- | --- | --- |
| `docs/design/concepts/learner-dashboard-v1.png` | Primary learner dashboard concept | Inspiration / accepted direction |

Prompt notes:

- `learner-dashboard-v1.png`: <short prompt summary and important constraints>

Generated images are visual direction only. `DESIGN.md` tokens, layout rules, and component guidance are authoritative when image details conflict with written guidance.
```

If there are no design assets, document the direction agreed during the harness interview:

```md
---
name: <product or feature design name>
description: <short visual identity summary>
designAssets:
  sourceOfTruth: []
  generatedConcepts:
    - path: docs/design/concepts/<image-name>.png
      role: <why this image exists>
      status: inspiration
colors:
  primary: "#..."
  secondary: "#..."
  accent: "#..."
  background: "#..."
  surface: "#..."
  text: "#..."
typography:
  h1:
    fontFamily: <font stack>
    fontSize: <size>
    fontWeight: <weight>
  body:
    fontFamily: <font stack>
    fontSize: <size>
rounded:
  sm: <value>
  md: <value>
spacing:
  sm: <value>
  md: <value>
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "#..."
    rounded: "{radius-md}"
---

# Design Direction

## Overview

## Existing Design Assets

## Generated Concept Images

## Product Feel

## Colors

## Typography

## Layout

## Shapes

## Components

### Visual inventory

[Link the canonical catalog and its preview command, or list purpose, source, variants, states and a real example per family. Label planned components separately.]

## Core Screens

## Responsive Baseline

## Accessibility Baseline

## Do's and Don'ts

## Open Design Questions
```

Keep this as product/feature direction, not a full implementation plan. Feature specs can later reference it and add feature-specific visual impact.

## Generated Design Asset Rules

Use `imagegen` for high-level UI mockups, mood references, product illustrations, or visual concepts when a raster concept image helps agents and stakeholders align. Keep the batch small: 1-3 images is enough for most MVPs.

Do not use generated images as pixel-perfect UI specs. Generated text, exact component placement, and spacing are not authoritative unless the user explicitly accepts them. Capture durable decisions in `DESIGN.md` tokens and guidance.

Save project-bound concepts under `docs/design/concepts/` with stable, descriptive filenames. Do not leave referenced design assets only under Codex's default generated-image folder.
