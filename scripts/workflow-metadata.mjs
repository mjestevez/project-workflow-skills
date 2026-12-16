import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { responsibilities } from './workflow-responsibilities.mjs';

export const descriptions = {
  'build-brief': 'Guide discovery for a new software project or a substantial product change and capture the agreed scope in a build brief.',
  'feature-delta': 'Specify and plan one draft feature against the living specs. Use when the user wants a feature delta, acceptance criteria or an implementation plan.',
  'feature-flow': 'Run, resume or close features through planning, implementation and independent validation, in session or on the optional feature board.',
  'feature-implementer': 'Implement one specified feature from its existing delta and plan, and prepare the handoff for independent validation.',
  'feature-prototyper': 'Build a small interactive HTML prototype of only the screens and states one feature adds or changes, with the app\'s own assets and element ids shared with the implementation, for the user\'s approval before implementation.',
  'feature-propose': 'Register a draft feature, split an existing draft, or derive the initial MVP backlog.',
  'feature-validator': 'Independently review an implemented feature against its delta and existing specs, and return accept, revise or block.',
  'feature-visual-validator': 'Independently check that an implemented feature\'s real screens keep the approved prototype\'s structure and read well, measured from element dumps with captures only for contrast, and return accept or polish.',
  'harness-starter': 'Prepare a new or existing repository for spec-driven agent work with startup checks, agent instructions and initial specs.',
  'workflow-migrate': 'Adapt a project and its open features to the installed Project Workflow version after an upgrade, or normalize closed feature archives on request.',
  'spec-baseline': 'Create or complete living functional specs for a project from discovery documents or existing code.',
  'test-prune': 'Review a project\'s tests by requirement ID, find the ones that repeat a case another test already proves, and delete or merge them with the user\'s approval, one functional area at a time.',
};

const shared = name => `## Shared standards

Use \`work-standards\` when applicable. Respect project exceptions and the selected document and communication languages.

## Responsibilities

${responsibilities(name)}

## User decisions

On the board use its decision and approval mechanisms exclusively. When delegated, return questions to the orchestrator. In session prefer the native dialog for clarifications, choices, blockers and approvals (Codex \`request_user_input\`, Claude Code \`AskUserQuestion\`, OpenCode \`question\`). If unavailable, including an availability error, or the user prefers chat, ask the same question in conversation with the same scope and options. Keep the current mode. For bounded choices offer two to four options, recommendation first and marked, and accept free text. Wait for an unambiguous answer by number or in words. Silence, cancellation and errors leave the decision pending.

## Path resolution

Resolve project files from the target repository and references from the installed skill. Resolve ../<skill>/ from the packaged sibling skills. Pass absolute project and skill paths when delegating. Clarify an ambiguous target before writing. In generated project instructions, refer to installed skills by name or resolved path.`;

export function normalizeSkill(name, content) {
  const lines = content.replace(/\r\n/g, '\n').split('\n');
  const end = lines.indexOf('---', 1);
  const description = lines.findIndex(line => line.startsWith('description: '));
  const title = lines.findIndex((line, index) => index > end && line.startsWith('# '));
  if (lines[0] !== '---' || description < 1 || description >= end || title < 0) {
    throw new Error(`Unexpected SKILL.md layout for ${name}`);
  }
  lines[description] = `description: ${descriptions[name]}`;
  const body = lines.slice(title + 1).join('\n');
  // The generated sections are adjacent to the title and precede the role's introductory prose.
  const paragraphs = body.trimStart().split('\n\n');
  while (['## Shared standards', '## Responsibilities', '## User decisions', '## Path resolution'].includes(paragraphs[0])) {
    paragraphs.shift();
    paragraphs.shift();
    if (paragraphs[0]?.startsWith('When delegated by an orchestrator,')) paragraphs.shift();
  }
  return `${lines.slice(0, title + 1).join('\n')}\n\n${shared(name)}\n\n${paragraphs.join('\n\n')}`;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  for (const name of Object.keys(descriptions)) {
    const file = new URL(`../plugins/project-workflow/skills/${name}/SKILL.md`, import.meta.url);
    const original = fs.readFileSync(file, 'utf8');
    const normalized = normalizeSkill(name, original);
    if (original !== normalized) fs.writeFileSync(file, normalized);
  }
}
