import { phaseSkills } from './workflow-responsibilities.mjs';
import { normalizeSkill } from './workflow-metadata.mjs';
import { updateOpenCodeCatalog } from './opencode-catalogs.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const readJson = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const catalog = readJson(path.join(root, '.agents/plugins/marketplace.json'));
assert.equal(catalog.name, 'mjestevez-workflows');
const claudeCatalog = readJson(path.join(root, '.claude-plugin/marketplace.json'));
assert.equal(claudeCatalog.name, catalog.name);
assert.deepEqual(
  claudeCatalog.plugins.map(entry => [entry.name, entry.source]).sort(),
  catalog.plugins.map(entry => [entry.name, entry.source.path]).sort(),
);
const inventories = {
  'project-workflow': ['build-brief', 'feature-delta', 'feature-flow', 'feature-implementer', 'feature-propose', 'feature-prototyper', 'feature-validator', 'feature-visual-validator', 'harness-starter', 'spec-baseline', 'test-prune', 'workflow-migrate'],
};
assert.deepEqual(catalog.plugins.map(entry => entry.name).sort(), Object.keys(inventories).sort());
for (const entry of catalog.plugins) {
const pluginRoot = path.resolve(root, entry.source.path);
assert.ok(pluginRoot.startsWith(root));
const manifest = readJson(path.join(pluginRoot, 'plugin.json'));
assert.equal(manifest.name, entry.name);
assert.match(manifest.version, /^\d+\.\d+\.\d+$/);
const claudeManifest = readJson(path.join(pluginRoot, '.claude-plugin/plugin.json'));
assert.equal(claudeManifest.name, manifest.name);
assert.equal(claudeManifest.version, manifest.version);
assert.equal(entry.policy.installation, 'AVAILABLE');
assert.ok(entry.policy.authentication);
assert.ok(entry.category);

const hasCandidate = entry.name === 'project-workflow' && process.argv[2];
const skillsRoot = hasCandidate
  ? path.resolve(process.argv[2])
  : path.join(pluginRoot, 'skills');
const expected = inventories[entry.name];
assert.deepEqual(fs.readdirSync(skillsRoot).filter(name => name !== 'index.json').sort(), expected);
if (!hasCandidate) updateOpenCodeCatalog(skillsRoot, [...expected].sort());
for (const name of expected) {
  const dir = path.join(skillsRoot, name);
  const skill = fs.readFileSync(path.join(dir, 'SKILL.md'), 'utf8');
  if (entry.name === 'project-workflow') {
    assert.equal(skill.replace(/\r\n/g, '\n'), normalizeSkill(name, skill), `${name}: regenerate shared metadata`);
  }
  const frontmatter = skill.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  assert.ok(frontmatter, `${name}: missing frontmatter`);
  assert.ok(frontmatter[1].split(/\r?\n/).includes(`name: ${name}`), `${name}: wrong name`);
  assert.match(frontmatter[1], /^description: .+/m);
  assert.ok(fs.existsSync(path.join(dir, 'agents/openai.yaml')));
  function walk(current) {
    for (const item of fs.readdirSync(current, { withFileTypes: true })) {
      const file = path.join(current, item.name);
      if (item.isDirectory()) { walk(file); continue; }
      if (!item.name.endsWith('.md')) continue;
      const content = fs.readFileSync(file, 'utf8');
      assert.doesNotMatch(content, /(?:\.\.\/){3,}|[A-Za-z]:\\Users\\/, `${file}: project-specific path`);
      assert.doesNotMatch(content, /\.agents\/skills\//, `${file}: repo-local skill dependency`);
      for (const ref of content.matchAll(/\.\.\/([a-z0-9-]+)\/(SKILL\.md|references\/[a-z0-9-]+\.md|scripts\/[a-z0-9-]+\.py)/g)) {
        assert.ok(fs.existsSync(path.join(skillsRoot, ref[1], ref[2])), `${file}: missing sibling ${ref[0]}`);
      }
      const localContent = content.replace(/\.\.\/[a-z0-9<>-]+\/(?:references\/[a-z0-9-]+\.md|scripts\/[a-z0-9-]+\.py)/g, '');
      for (const ref of localContent.matchAll(/references\/[a-z0-9-]+\.md|scripts\/[a-z0-9-]+\.py/g)) {
        assert.ok(fs.existsSync(path.join(dir, ref[0])), `${file}: missing ${ref[0]}`);
      }
    }
  }
  walk(dir);
  console.log(`OK ${name}`);
}
if (entry.name === 'project-workflow') {
  const workflow = readJson(path.join(skillsRoot, 'feature-flow/assets/workflow.json'));
  assert.deepEqual([...new Set(Object.values(workflow.roles).map(role => role.skill))].sort(),
    [...phaseSkills].sort(), 'Every workflow role needs delegated and standalone instructions');
  for (const role of phaseSkills) {
    const skill = fs.readFileSync(path.join(skillsRoot, role, 'SKILL.md'), 'utf8');
    assert.doesNotMatch(skill, /The only exception is a command listed under `## Setup`|Run the commands listed under .*?`## Setup`|until then it is yours to start/i,
      role + ': conflicting delegated setup instructions');
  }
  const guide = fs.readFileSync(path.join(skillsRoot, 'feature-flow/references/orchestrator.md'), 'utf8');
  assert.doesNotMatch(guide, /^Never: commit, push/m, 'Scope Git restrictions to the board');
  const migrations = fs.readFileSync(path.join(skillsRoot, 'workflow-migrate/references/migrations.md'), 'utf8');
  assert.equal(migrations.match(/^## (\S+)$/m)?.[1], manifest.version, 'migrations.md: add an entry for the new version');
}
console.log(`OK ${manifest.name}@${manifest.version}: marketplace, manifest, ${expected.length} skills and references`);
}
