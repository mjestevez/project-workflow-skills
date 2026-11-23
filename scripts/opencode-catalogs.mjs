import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));

function listFiles(directory, prefix = '') {
  const files = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (entry.name.startsWith('.') || entry.name === '__pycache__') continue;
    const relative = prefix + entry.name;
    if (entry.isDirectory()) {
      files.push(...listFiles(path.join(directory, entry.name), relative + '/'));
    } else if (entry.isFile()) {
      files.push(relative);
    } else {
      throw new Error(`Unsupported catalog file: ${relative}`);
    }
  }
  return files.sort();
}

export function updateOpenCodeCatalog(skillsRoot, names, write = false) {
  const skills = names.map(name => {
    const directory = path.join(skillsRoot, name);
    const files = listFiles(directory);
    const version = createHash('sha256');
    for (const file of files) {
      const contents = fs.readFileSync(path.join(directory, file));
      const normalized = contents.toString('latin1').replace(/\r\n/g, '\n');
      version.update(JSON.stringify([file, normalized]));
    }
    return { name, version: version.digest('hex'), files };
  });
  const index = path.join(skillsRoot, 'index.json');
  const expected = JSON.stringify({ skills }, null, 2) + '\n';
  if (write) {
    fs.writeFileSync(index, expected);
  } else if (!fs.existsSync(index) || fs.readFileSync(index, 'utf8').replace(/\r\n/g, '\n') !== expected) {
    throw new Error(`${index}: regenerate with node scripts/opencode-catalogs.mjs`);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const marketplace = JSON.parse(fs.readFileSync(path.join(root, '.agents/plugins/marketplace.json'), 'utf8'));
  for (const plugin of marketplace.plugins) {
    const skillsRoot = path.resolve(root, plugin.source.path, 'skills');
    const names = fs.readdirSync(skillsRoot, { withFileTypes: true })
      .filter(entry => entry.isDirectory())
      .map(entry => entry.name)
      .sort();
    updateOpenCodeCatalog(skillsRoot, names, true);
  }
}
