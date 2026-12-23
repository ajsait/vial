// Exercise the actual extension callback, without a Pi install, model or user settings.
import assert from 'node:assert/strict';
import { copyFileSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import test from 'node:test';

const source = new URL('../../pi/vial.ts', import.meta.url);
const entry = readFileSync(new URL('../../core/ENTRY.md', import.meta.url), 'utf8');
const vault = realpathSync(process.env.VIAL_AGENT_VAULT);
const SKILLS = ['vial-task', 'vial-verify'];

function install(root, marker) {
  for (const dir of ['pi', 'core', 'skills/vial-task', 'skills/vial-verify', 'principles/pstack/principle-x']) mkdirSync(`${root}/${dir}`, { recursive: true });
  writeFileSync(`${root}/principles/pstack/principle-x/SKILL.md`, 'principle');
  copyFileSync(source, `${root}/pi/vial.ts`);
  writeFileSync(`${root}/core/ENTRY.md`, entry + marker);
  writeFileSync(`${root}/VERSION`, '1.0.0\n');
  for (const skill of SKILLS) writeFileSync(`${root}/skills/${skill}/SKILL.md`, skill);
}

async function load(root, skillsEnabled = true) {
  // Pi canonicalizes the module path before importing, including on reload.
  const { default: extension } = await import(pathToFileURL(realpathSync(`${root}/pi/vial.ts`)));
  let callback;
  extension({ on(name, fn) { if (name === 'before_agent_start') callback = fn; } });
  // As Pi lists them: the configured (possibly linked) path, plus another package's skill.
  const skills = skillsEnabled ? [...SKILLS.map(name => ({ name, filePath: `${root}/skills/${name}/SKILL.md` })),
    { name: 'principle-x', filePath: `${root}/principles/pstack/principle-x/SKILL.md` },
    { name: 'other', filePath: '/elsewhere/skills/other/SKILL.md' }] : [];
  return async (ctx) => (await callback({ systemPrompt: 'Pi', systemPromptOptions: { skills } }, ctx)).systemPrompt;
}

test('skills disabled, CRLF checkout', async () => {
  const root = resolve('plain');
  install(root, 'plain rules');
  writeFileSync(`${root}/core/ENTRY.md`, (entry + 'plain rules').replaceAll('\n', '\r\n'));
  const prompt = await load(root, false);
  for (let i = 0; i < 2; i++) assert.match(await prompt(), /^Pi\n\nVial home: [^\n]+\nAgent Vault: [^\n]+\n\n# Vial\r\n[\s\S]*plain rules$/);
});

test('vial-task linked from a user skills folder, next to an unrelated user skill', async () => {
  const root = resolve('user-link');
  install(root, 'rules');
  mkdirSync(`${root}-agents/skills/mine`, { recursive: true });
  writeFileSync(`${root}-agents/skills/mine/SKILL.md`, 'mine');
  symlinkSync(`${root}/skills/vial-task`, `${root}-agents/skills/vial-task`);
  const { default: extension } = await import(pathToFileURL(realpathSync(`${root}/pi/vial.ts`)));
  let callback;
  extension({ on(name, fn) { if (name === 'before_agent_start') callback = fn; } });
  const skills = [{ name: 'vial-task', filePath: `${root}-agents/skills/vial-task/SKILL.md` },
                  { name: 'mine', filePath: `${root}-agents/skills/mine/SKILL.md` },
                  { name: 'vial-verify', filePath: `${root}/skills/vial-verify/SKILL.md` }];
  const prompt = async () => (await callback({ systemPrompt: 'Pi', systemPromptOptions: { skills } })).systemPrompt;
  for (let i = 0; i < 2; i++) assert.match(await prompt(), /Vial home: [\s\S]*rules$/);
  // Another skill kept inside the installation folder, outside its layouts, is not Vial's.
  mkdirSync(`${root}/.agents/skills/own`, { recursive: true });
  writeFileSync(`${root}/.agents/skills/own/SKILL.md`, 'own');
  skills.push({ name: 'own', filePath: `${root}/.agents/skills/own/SKILL.md` });
  rmSync(`${root}/.agents`, { recursive: true });
  assert.match(await prompt(), /Vial home: [\s\S]*rules$/);
  skills.pop();
  // A package skill listed directly is still checked.
  rmSync(`${root}/skills/vial-verify`, { recursive: true });
  for (let i = 0; i < 2; i++) assert.match(await prompt(), /^Pi\n\nVial installation changed/);
});

test('unreadable Agent Vault location', async () => {
  const root = resolve('vault-config');
  install(root, 'rules');
  mkdirSync(`${root}-config/vial/agent-vault`, { recursive: true });
  const saved = { VIAL_AGENT_VAULT: process.env.VIAL_AGENT_VAULT, XDG_CONFIG_HOME: process.env.XDG_CONFIG_HOME };
  delete process.env.VIAL_AGENT_VAULT;
  process.env.XDG_CONFIG_HOME = `${root}-config`;
  try {
    const result = await (await load(root))();
    assert.match(result, /^Pi\n\nVial unavailable: cannot read the configured Agent Vault location/);
    assert.doesNotMatch(result, /## Authority/);
  } finally {
    for (const [k, v] of Object.entries(saved)) { if (v === undefined) delete process.env[k]; else process.env[k] = v; }
  }
});

for (const [name, change] of Object.entries({
  moved: root => renameSync(root, `${root}-moved`),
  removed: root => rmSync(root, { recursive: true }),
  missing: root => rmSync(`${root}/core/ENTRY.md`),
  empty: root => writeFileSync(`${root}/core/ENTRY.md`, '  '),
  unreadable: root => { rmSync(`${root}/core/ENTRY.md`); mkdirSync(`${root}/core/ENTRY.md`); },
  updated: root => writeFileSync(`${root}/core/ENTRY.md`, entry + 'new rules'),
  version: root => writeFileSync(`${root}/VERSION`, '1.1.0\n'),
  'skill removed': root => rmSync(`${root}/skills/vial-verify`, { recursive: true }),
  'principle removed': root => rmSync(`${root}/principles/pstack/principle-x`, { recursive: true }),
  extension: root => writeFileSync(`${root}/pi/vial.ts`, '// replacement'),
  switched: (root, link) => { install(`${root}-new`, 'new rules'); rmSync(link); symlinkSync(`${root}-new`, link); },
})) {
  test(name, async () => {
    const root = resolve(name), link = `${root}-link`;
    install(root, 'old rules');
    symlinkSync(root, link);
    const prompt = await load(link);
    const expected = `Pi\n\nVial home: ${realpathSync(root)}\nAgent Vault: ${vault}\n\n${entry}old rules`;
    assert.equal(await prompt(), expected);
    assert.equal(await prompt(), expected);
    change(root, link);
    const notices = [];
    for (const ctx of [undefined, { hasUI: true, ui: { notify: message => notices.push(message) } }]) {
      const result = await prompt(ctx);
      assert.ok(result.startsWith('Pi\n\n') && /Vial.*(restart|reload)/is.test(result), 'expected recovery advice');
      assert.doesNotMatch(result, /Vial home:|Agent Vault:|old rules|new rules|## Authority|ENOENT/);
    }
    assert.match(notices.join(''), /restart|reload/i);
    if (name === 'switched') assert.match(await (await load(link))(), /new rules$/);
    // A new session reuses the loaded module (Pi keeps it until /reload): an in-place change still warns.
    if (['updated', 'version', 'extension', 'skill removed'].includes(name)) {
      const again = await (await load(link))();
      assert.match(again, /Vial installation changed/);
      assert.doesNotMatch(again, /Vial home:|## Authority/);
    }
  });
}
