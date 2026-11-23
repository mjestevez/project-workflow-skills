import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { descriptions, normalizeSkill } from './workflow-metadata.mjs';
import { updateOpenCodeCatalog } from './opencode-catalogs.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const target = path.join(root, 'plugins/project-workflow/skills');

function run(command, args) {
  const result = spawnSync(command, args, { stdio: 'inherit' });
  if (result.error) throw result.error;
  return result.status;
}

function readTree(dir, relative = '') {
  const files = new Map();
  for (const entry of fs.readdirSync(path.join(dir, relative), { withFileTypes: true })) {
    const name = path.join(relative, entry.name);
    if (entry.isDirectory()) {
      for (const [key, value] of readTree(dir, name)) files.set(key, value);
    } else if (entry.isFile()) {
      files.set(name, fs.readFileSync(path.join(dir, name)));
    } else {
      throw new Error(`Unsupported entry: ${path.join(dir, name)}`);
    }
  }
  return files;
}

function adapt(dir) {
  const files = readTree(dir);
  for (const [name, data] of files) {
    if (!name.endsWith('.md')) continue;
    let content = data.toString('utf8').replace(/(?:\.\.\/){3,4}/g, '');
    content = content.replace('Skills for each step (`.agents/skills/`):', 'Skills for each step (installed Project Workflow plugin):');
    content = content.replace(/\.agents\/skills\/([a-z0-9<>-]+)\//g, '../$1/');
    const skill = path.dirname(name);
    if (path.basename(name) === 'SKILL.md' && Object.hasOwn(descriptions, skill)) {
      content = normalizeSkill(skill, content);
    }
    files.set(name, Buffer.from(content));
  }
  return files;
}

function same(first, second) {
  return first === undefined ? second === undefined : second !== undefined && first.equals(second);
}

function showDiff(before, after) {
  const status = run('git', ['diff', '--no-index', '--no-ext-diff', '--no-color', '--', before, after]);
  if (status !== 0 && status !== 1) throw new Error('Unable to display import diff');
}

function validate(candidate) {
  readTree(candidate);
  if (run(process.execPath, [path.join(root, 'scripts/validate.mjs'), candidate]) !== 0) {
    throw new Error('Invalid candidate');
  }
}

function mergeFile(name, base, local, incoming, scratch) {
  if (same(local, incoming) || same(base, incoming)) return local;
  if (same(base, local)) return incoming;
  if (!base || !local || !incoming) throw new Error(`Import conflict in ${name}: added or removed on one side and changed on the other`);
  const inputs = [local, base, incoming].map((data, index) => {
    const file = path.join(scratch, String(index));
    fs.writeFileSync(file, data);
    return file;
  });
  const result = spawnSync('git', ['merge-file', '-p', '--', ...inputs]);
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`Import conflict in ${name}; reconcile the source with the local version`);
  return result.stdout;
}

function prepare(previous, next) {
  const base = adapt(previous);
  const incoming = adapt(next);
  const bundle = fs.mkdtempSync(path.join(os.tmpdir(), 'workflow-skills-'));
  const snapshot = path.join(bundle, 'current');
  const candidate = path.join(bundle, 'candidate');
  try {
    fs.cpSync(target, snapshot, { recursive: true });
    const local = readTree(snapshot);
    fs.mkdirSync(candidate);
    for (const name of new Set([...base.keys(), ...local.keys(), ...incoming.keys()])) {
      const data = mergeFile(name, base.get(name), local.get(name), incoming.get(name), bundle);
      if (data === undefined) continue;
      const file = path.join(candidate, name);
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, data);
    }
    validate(candidate);
    showDiff(snapshot, candidate);
    console.log(`Candidate ready. Review the diff, then run node scripts/sync-skills.mjs apply "${bundle}"`);
  } catch (error) {
    fs.rmSync(bundle, { recursive: true, force: true });
    throw error;
  }
}

function apply(bundle) {
  const snapshot = readTree(path.join(bundle, 'current'));
  const current = readTree(target);
  if (snapshot.size !== current.size || [...snapshot].some(([name, data]) => !same(data, current.get(name)))) {
    throw new Error('Packaged skills changed after preparation; prepare a new candidate');
  }
  const transaction = fs.mkdtempSync(path.join(path.dirname(target), '.skills-import-'));
  const staged = path.join(transaction, 'candidate');
  const backup = path.join(transaction, 'backup');
  try {
    fs.cpSync(path.join(bundle, 'candidate'), staged, { recursive: true });
    validate(staged);
    updateOpenCodeCatalog(staged, Object.keys(descriptions).sort(), true);
    fs.renameSync(target, backup);
    try {
      fs.renameSync(staged, target);
    } catch (error) {
      fs.renameSync(backup, target);
      throw error;
    }
  } finally {
    if (fs.existsSync(target)) fs.rmSync(transaction, { recursive: true, force: true });
    else if (fs.existsSync(backup)) console.error(`Restore the packaged skills from ${backup}`);
  }
  console.log('Applied validated workflow skills');
}

const [action, first, second, ...extra] = process.argv.slice(2);
if (action === 'prepare' && first && second && !extra.length) prepare(first, second);
else if (action === 'apply' && first && !second) apply(first);
else throw new Error('Usage: sync-skills.mjs prepare <previous-upstream-skills> <next-upstream-skills> | apply <candidate-bundle>');
