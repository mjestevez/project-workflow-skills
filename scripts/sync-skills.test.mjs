import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const skills = 'plugins/project-workflow/skills';
const guide = 'feature-propose/SKILL.md';

function fixture(t) {
  const sandbox = fs.mkdtempSync(path.join(os.tmpdir(), 'skills-sync-test-'));
  const repo = path.join(sandbox, 'repo');
  for (const name of ['plugins', 'scripts', '.agents']) {
    fs.cpSync(path.join(root, name), path.join(repo, name), { recursive: true });
  }
  const local = path.join(repo, skills);
  const previous = path.join(sandbox, 'previous');
  const next = path.join(sandbox, 'next');
  fs.cpSync(local, previous, { recursive: true });
  fs.cpSync(local, next, { recursive: true });
  t.after(() => fs.rmSync(sandbox, { recursive: true, force: true }));
  const run = (...args) => spawnSync(process.execPath, ['scripts/sync-skills.mjs', ...args], {
    cwd: repo,
    encoding: 'utf8',
    env: { ...process.env, TMPDIR: sandbox, TEMP: sandbox, TMP: sandbox },
  });
  function prepare() {
    const result = run('prepare', previous, next);
    assert.equal(result.status, 0, result.stderr);
    const bundle = fs.readdirSync(sandbox).find(name => name.startsWith('workflow-skills-'));
    assert.ok(bundle);
    return path.join(sandbox, bundle);
  }
  return { local, next, prepare, previous, run };
}

test('prepares, previews and applies without losing local changes', t => {
  const { local, next, prepare, run } = fixture(t);
  const localGuide = path.join(local, guide);
  fs.appendFileSync(localGuide, '\nLocal instructions.\n');
  const incomingGuide = path.join(next, guide);
  fs.writeFileSync(incomingGuide, fs.readFileSync(incomingGuide, 'utf8').replace('## Hard Rules', '## Registration Rules'));
  const bundle = prepare();
  assert.doesNotMatch(fs.readFileSync(localGuide, 'utf8'), /Registration Rules/);
  const result = run('apply', bundle);
  assert.equal(result.status, 0, result.stderr);
  const merged = fs.readFileSync(localGuide, 'utf8');
  assert.match(merged, /Registration Rules/);
  assert.match(merged, /Local instructions/);
});

test('rejects overlapping edits and invalid candidates before changing the package', t => {
  const { local, next, previous, run } = fixture(t);
  const localGuide = path.join(local, guide);
  const incomingGuide = path.join(next, guide);
  const original = fs.readFileSync(localGuide, 'utf8');
  const changed = original.replace('## Hard Rules', '## Local Rules');
  assert.notEqual(changed, original);
  fs.writeFileSync(localGuide, changed);
  fs.writeFileSync(incomingGuide, original.replace('## Hard Rules', '## Source Rules'));
  const conflict = run('prepare', previous, next);
  assert.notEqual(conflict.status, 0);
  assert.match(conflict.stderr, /Import conflict/);
  fs.writeFileSync(incomingGuide, original);
  fs.rmSync(path.join(next, 'feature-delta/references/confirmation.md'));
  const invalid = run('prepare', previous, next);
  assert.notEqual(invalid.status, 0);
  assert.match(invalid.stderr, /missing references\/confirmation.md/);
  assert.equal(fs.readFileSync(localGuide, 'utf8'), changed);
});

test('rejects a prepared candidate if the package changed since review', t => {
  const { local, prepare, run } = fixture(t);
  const bundle = prepare();
  const localGuide = path.join(local, guide);
  fs.appendFileSync(localGuide, '\nLater local change.\n');
  const result = run('apply', bundle);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /changed after preparation/);
  assert.match(fs.readFileSync(localGuide, 'utf8'), /Later local change/);
});
