// Optional browser regression. Use a project with Playwright installed, without touching its files.
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(resolve(process.argv[2] || '.', 'package.json'))('playwright');
const cli = fileURLToPath(new URL('../plugins/project-workflow/skills/feature-flow/scripts/workflow.py', import.meta.url));
const root = mkdtempSync(join(tmpdir(), 'workflow-bebuna-'));
const folder = join(root, 'docs/features/reminders');
const dumps = join(folder, 'screenshots');
const kinds = ['feeding', 'sleep', 'diaper', 'activity', 'medication', 'custom', 'extraction'];
const palette = [...kinds, 'warning'];
const tokens = night => palette.map((kind, i) =>
  `--${kind}:hsl(${i * 43} 55% ${night ? 28 : 88}%);`).join('');
const picker = kinds.map(kind => `<button id="${kind}" style="background:var(--${kind})">${kind}</button>`).join('');
const html = `<style>
  body { margin:16px; ${tokens(false)} }
  @media (prefers-color-scheme:dark) { body { ${tokens(true)} background:#111; color:white } }
  button { display:block; font:inherit; color:inherit; border:0; padding:4px; background:transparent }
  section { border:1px solid; margin-bottom:8px }
  section button { width:100% }
  #second { border-top:1px solid }
  #review { background:var(--warning) }
  #create { width:100%; background:teal; color:white }
  .missing aside button { background:transparent!important }
  .swap #feeding { background:var(--sleep)!important }
  .swap #sleep { background:var(--feeding)!important }
  .cards section { border:0 }
  .cards section button { border:1px solid; margin-bottom:8px }
  .small #create { width:auto }
</style>
<section><button id="first">Toma</button><button id="second">Sueño</button></section>
<button id="review">Necesita revisión</button><button id="create">+ Crear recordatorio</button>
<aside>${picker}</aside>`;
const approved = { first: 'group:joined', second: 'group:joined', review: 'accent:warning', create: 'width:full',
  ...Object.fromEntries(kinds.map(kind => [kind, 'accent:' + kind])) };

function check() {
  const args = [cli, '--root', root, 'check-visual', 'reminders', '--stage', 'implementation'];
  return JSON.parse(execFileSync('python3', args, { encoding: 'utf8' })).findings;
}

let browser;
try {
  mkdirSync(dumps, { recursive: true });
  mkdirSync(join(folder, 'prototype'));
  writeFileSync(join(folder, '../feature_list.json'), JSON.stringify([
    { id: 'reminders', title: 'Mis recordatorios', areas: [], depends_on: [], created: '2026-12-16', closed: null,
      path: 'docs/features/reminders', status: 'implemented', visual: true }
  ]));
  const reference = join(folder, 'prototype/prototype.html');
  const template = '<!doctype html><main data-screen="lista" data-state="guardados">' +
    html.replace(/<button id="(\w+)"/g, (_, id) => `<button data-id="${id}" id="${id}" data-fidelity="${approved[id]}"`) + '</main>';
  browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent('<!doctype html>' + html);
  for (const [variant, count] of [['baseline', 0], ['missing', 7], ['swap', 2], ['cards', 2], ['small', 1]]) {
    for (const size of ['default', 'stress', 'night']) {
      const viewport = { width: size === 'stress' ? 320 : 390, height: 844 };
      await page.setViewportSize(viewport);
      await page.emulateMedia({ colorScheme: size === 'night' ? 'dark' : 'light' });
      const elements = await page.evaluate(({ variant, size, palette }) => {
        document.body.className = variant;
        document.body.style.fontSize = size === 'stress' ? '200%' : '100%';
        const probe = document.createElement('span');
        document.body.append(probe);
        const roles = new Map(palette.map(role => {
          probe.style.background = 'var(--' + role + ')';
          return [getComputedStyle(probe).backgroundColor, role];
        }));
        probe.remove();
        const group = document.querySelector('section');
        const joined = parseFloat(getComputedStyle(group).borderWidth) > 0 &&
          parseFloat(getComputedStyle(group.lastElementChild).borderTopWidth) > 0;
        return [...document.querySelectorAll('button')].map(button => {
          const { x, y, width, height } = button.getBoundingClientRect();
          const fidelity = group.contains(button) ? { group: joined ? 'joined' : 'card' } :
            button.id === 'create' ? { width: Math.abs(width - button.parentElement.getBoundingClientRect().width) <= 1 ? 'full' : 'content' } :
            { accent: roles.get(getComputedStyle(button).backgroundColor) || 'none' };
          return { id: button.id, frame: [x, y, width, height], fidelity };
        });
      }, { variant, size, palette });
      writeFileSync(join(dumps, size + '.json'), JSON.stringify({ screen: 'lista', state: 'guardados', size, viewport, elements }));
    }
    writeFileSync(reference, template.replace(/ data-fidelity="[^"]+"/g, ''));
    assert.deepEqual(check(), [], 'Legacy structural checks');
    writeFileSync(reference, template);
    const findings = check();
    for (const size of ['default', 'stress', 'night']) {
      assert.equal(findings.filter(item => item.startsWith(size + '.json:')).length, count, findings.join('\n'));
    }
    console.log(variant, findings.length, findings[0] || 'clean');
  }
} finally {
  await browser?.close();
  rmSync(root, { recursive: true, force: true });
}
