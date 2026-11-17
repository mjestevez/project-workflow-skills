import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const source = path.resolve(process.argv[2] ?? path.join(root, '../.agents/skills'));
const target = path.join(root, 'plugins/project-workflow/skills');
const names = fs.readdirSync(source).filter(name => fs.existsSync(path.join(source, name, 'SKILL.md')));
if (!names.includes('feature-delta') || !names.includes('spec-baseline')) {
  throw new Error('Expected the current workflow skills; check the source repository revision.');
}
// Remove only obsolete files inside this package's known skills directory.
function prune(dir, relative = '') {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    const rel = path.join(relative, ent.name);
    const dest = path.join(dir, ent.name);
    if (ent.isDirectory()) { prune(dest, rel); if (!fs.readdirSync(dest).length) fs.rmdirSync(dest); }
    else if (!fs.existsSync(path.join(source, rel))) fs.unlinkSync(dest);
  }
}
prune(target);
fs.cpSync(source, target, { recursive: true });
function adapt(dir) {
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    const file = path.join(dir, ent.name);
    if (ent.isDirectory()) { adapt(file); continue; }
    if (!ent.name.endsWith('.md')) continue;
    let s = fs.readFileSync(file, 'utf8').replace(/(?:\.\.\/){3,4}/g, '');
    s = s.replace(/\.agents\/skills\/([a-z0-9<>-]+)\//g, '../$1/');
    s = s.replace('Skills for each step (`.agents/skills/`):', 'Skills for each step (installed Project Workflow plugin):');
    if (ent.name === 'SKILL.md') {
      s = s.replace(/(^# [^\r\n]+)/m, '$1\n\n## Path resolution\n\nResolve project files from the target project root selected by the user, never from this installed plugin directory. Resolve references/ from this skill directory and ../<skill>/ from its packaged sibling skills. Pass absolute project and skill paths when delegating. If the target project is ambiguous, clarify before writing. When generating project instructions from templates, refer to installed skills by name or their resolved installed paths; do not copy package-relative skill paths into project files.');
    }
    if (file.endsWith(path.join('feature-flow', 'SKILL.md'))) {
      s = s.replace('Send only dynamic handoff context:', 'Use a fresh validator independent from the implementation agent. Resolve the packaged role skill path before delegation. If the runtime cannot launch independent subagents, stop and explain the requirement; the individual skills remain usable directly.\n\nSend only dynamic handoff context:');
    }
    fs.writeFileSync(file, s);
  }
}
adapt(target);
console.log(`Synced ${names.length} skills from ${source}`);
