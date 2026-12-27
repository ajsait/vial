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

async function load(root, skillsEnabled = true, reload = false) {
  if (!reload) delete globalThis[Symbol.for('vial.state.1')];   // a new Pi process
  // Pi canonicalizes the module path before importing, including on reload.
  const { default: extension } = await import(pathToFileURL(realpathSync(`${root}/pi/vial.ts`)));
  const on = {};
  extension({ on(name, fn) { on[name] = fn; } });
  // As Pi lists them: the configured (possibly linked) path, plus another package's skill.
  const skills = skillsEnabled ? [...SKILLS.map(name => ({ name, filePath: `${root}/skills/${name}/SKILL.md` })),
    { name: 'principle-x', filePath: `${root}/principles/pstack/principle-x/SKILL.md` },
    { name: 'other', filePath: '/elsewhere/skills/other/SKILL.md' }] : [];
  const prompt = async (ctx) => (await on.before_agent_start({ systemPrompt: 'Pi', systemPromptOptions: { skills } }, ctx)).systemPrompt;
  prompt.start = (reason = 'startup') => on.session_start({ reason }, {});   // Pi gives no list of skills here
  prompt.skills = skills;
  return prompt;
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

test('recorded Agent Vault that is not there, or never set up', async () => {
  const root = resolve('vault-gone');
  install(root, 'rules');
  const saved = { VIAL_AGENT_VAULT: process.env.VIAL_AGENT_VAULT, XDG_CONFIG_HOME: process.env.XDG_CONFIG_HOME, HOME: process.env.HOME };
  try {
    process.env.VIAL_AGENT_VAULT = `${root}/AV gone`;
    const gone = await (await load(root))();
    assert.ok(gone.includes(`\nAgent Vault: missing: ${root}/AV gone is recorded`) && gone.endsWith('rules'), gone.slice(0, 400));
    assert.doesNotMatch(gone.slice(0, 400), /not set up/);
    delete process.env.VIAL_AGENT_VAULT;
    // The recorded line is taken as it is, as the session hook and setup do: another folder's name must not match it.
    mkdirSync(`${root}/spaces/vial`, { recursive: true });
    mkdirSync(`${root}/Notes`, { recursive: true });
    writeFileSync(`${root}/spaces/vial/agent-vault`, `${root}/Notes \n`);
    process.env.XDG_CONFIG_HOME = `${root}/spaces`;
    assert.match(await (await load(root))(), /\nAgent Vault: missing: .*Notes  is recorded/);
    process.env.XDG_CONFIG_HOME = process.env.HOME = `${root}/none`;
    assert.match(await (await load(root))(), /\nAgent Vault: not set up /);
    mkdirSync(`${root}/none/Documents`, { recursive: true });
    writeFileSync(`${root}/none/Documents/AgentVault`, 'a file, never recorded');
    assert.match(await (await load(root))(), /\nAgent Vault: not set up /);
  } finally {
    for (const [name, value] of Object.entries(saved)) if (value === undefined) delete process.env[name]; else process.env[name] = value;
  }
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
  'skill removed': root => rmSync(`${root}/skills/vial-verify`, { recursive: true }),
  'skill emptied': root => writeFileSync(`${root}/skills/vial-verify/SKILL.md`, ''),
  'principle removed': root => rmSync(`${root}/principles/pstack/principle-x`, { recursive: true }),
  'switched to one without a listed skill': (root, link) => { install(`${root}-new`, 'new rules'); rmSync(`${root}-new/skills/vial-verify`, { recursive: true }); rmSync(link); symlinkSync(`${root}-new`, link); },
  'switched to a broken one': (root, link) => { install(`${root}-new`, 'new rules'); rmSync(`${root}-new/core/ENTRY.md`); rmSync(link); symlinkSync(`${root}-new`, link); },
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
    // A new session reuses the loaded module (Pi keeps it until /reload): it still warns.
    if (name === 'skill removed') assert.match(await (await load(link))(), /Vial installation changed/);
  });
}

const NOTE = /Vial was updated while Pi was open[^\n]+read the skill again/;
for (const [name, change] of Object.entries({
  updated: root => writeFileSync(`${root}/core/ENTRY.md`, entry + 'new rules'),
  version: root => { writeFileSync(`${root}/core/ENTRY.md`, entry + 'new rules'); writeFileSync(`${root}/VERSION`, '1.1.0\n'); },
  extension: root => { writeFileSync(`${root}/core/ENTRY.md`, entry + 'new rules'); writeFileSync(`${root}/pi/vial.ts`, '// replacement'); },
  switched: (root, link) => { install(`${root}-new`, 'new rules'); rmSync(link); symlinkSync(`${root}-new`, link); },
  'switched, old folder gone': (root, link) => { install(`${root}-new`, 'new rules'); rmSync(link); symlinkSync(`${root}-new`, link); rmSync(root, { recursive: true }); },
  'removed, then installed again': root => { rmSync(root, { recursive: true }); install(root, 'new rules'); },
})) {
  // Before the first prompt nothing has shown the linked path yet, so a switched link is a changed installation.
  if (name.startsWith('switched')) test(`${name} before the first prompt: Vial is off until /reload`, async () => {
    const root = resolve(`${name}-first`), link = `${root}-link`;
    install(root, 'old rules');
    symlinkSync(root, link);
    const prompt = await load(link);
    prompt.start();
    change(root, link);
    const result = await prompt();
    assert.match(result, /restart Pi/);
    assert.doesNotMatch(result, /Vial home:|old rules|new rules/);
    const after = await load(link, true, true);
    after.start('reload');
    assert.match(await after(), /new rules$/);
  });
  for (const early of name.startsWith('switched') ? [false] : [false, true]) test(`${name}: goes on with the new version${early ? ', switched before the first prompt' : ''}`, async () => {
    const root = resolve(`${name}-${early}`), link = `${root}-link`;
    install(root, 'old rules');
    symlinkSync(root, link);
    const prompt = await load(link);
    prompt.start();
    if (!early) assert.match(await prompt(), /old rules$/);
    change(root, link);
    const notices = [], ctx = { hasUI: true, ui: { notify: (message, kind) => notices.push(`${kind}: ${message}`) } };
    for (let i = 0; i < 2; i++) {
      const result = await prompt(ctx);
      assert.ok(result.startsWith(`Pi\n\nVial home: ${realpathSync(link)}\nAgent Vault: ${vault}\n\n`), result.slice(0, 300));
      assert.match(result, /new rules$/);
      assert.match(result, NOTE);
      assert.doesNotMatch(result, /old rules|changed or damaged|unavailable/);
    }
    assert.equal(notices.length, 1, 'one notice, not one per run');
    assert.match(notices[0], /^info: Vial was updated/);
    assert.equal(globalThis[Symbol.for('vial.home')], realpathSync(link));
    // A new session of the same program begins with the new version: nothing from before to read again.
    prompt.start('new');
    const fresh = await prompt(ctx);
    assert.match(fresh, /new rules$/);
    assert.doesNotMatch(fresh, NOTE);
    // A resumed or forked conversation may hold skills from before.
    for (const reason of ['resume', 'fork']) { prompt.start(reason); assert.match(await prompt(ctx), NOTE); }
    assert.equal(notices.length, 1);
  });
}

for (const [i, name] of [[0, 'vial-task'], [1, 'vial-verify'], [2, 'principle-x']]) for (const gone of [false, true]) {
  test(`${name} linked on its own to the old version${gone ? ', which is gone' : ''}: never mixed with new rules`, async () => {
    const root = resolve(`mixed-${name}-${gone}`), link = `${root}-link`, place = i === 2 ? 'principles/pstack' : 'skills';
    install(root, 'old rules');
    symlinkSync(root, link);
    mkdirSync(`${root}-agents/skills`, { recursive: true });
    symlinkSync(`${root}/${place}/${name}`, `${root}-agents/skills/${name}`);
    const prompt = await load(link);
    prompt.skills[i].filePath = `${root}-agents/skills/${name}/SKILL.md`;
    assert.match(await prompt(), /old rules$/);
    install(`${root}-new`, 'new rules'); rmSync(link); symlinkSync(`${root}-new`, link);
    if (gone) rmSync(root, { recursive: true });
    assert.match(await prompt(), /^Pi\n\nVial installation changed/);
  });
}

for (const ran of [false, true]) test(`updated, then /reload${ran ? ' after a run' : ''}: the older skills are still named`, async () => {
  const root = resolve(`reload-${ran}`), link = `${root}-link`;
  install(root, 'old rules'), install(`${root}-new`, 'new rules');
  symlinkSync(root, link);
  const before = await load(link), notices = [], ctx = { hasUI: true, ui: { notify: message => notices.push(message) } };
  before.start();
  assert.match(await before(ctx), /old rules$/);
  rmSync(link), symlinkSync(`${root}-new`, link);
  if (ran) assert.match(await before(ctx), NOTE);
  const after = await load(link, true, true);   // another real path, so a fresh module, as /reload gives
  after.start('reload');
  for (let i = 0; i < 2; i++) assert.match(await after(ctx), NOTE);
  assert.equal(notices.length, 1);
  after.start('new');
  assert.doesNotMatch(await after(ctx), NOTE);
  after.start('reload');   // the same new conversation
  assert.doesNotMatch(await after(ctx), NOTE);
  assert.equal(notices.length, 1);
});

test('a principle linked on its own to the old version is still noticed after /reload', async () => {
  const root = resolve('reload-principle'), link = `${root}-link`, own = `${root}-agents/skills/principle-x`;
  install(root, 'old rules'), install(`${root}-new`, 'new rules');
  symlinkSync(root, link);
  mkdirSync(`${root}-agents/skills`, { recursive: true });
  symlinkSync(`${root}/principles/pstack/principle-x`, own);
  const before = await load(link);
  before.skills[2].filePath = `${own}/SKILL.md`;
  before.start();
  assert.match(await before(), /old rules$/);
  rmSync(link), symlinkSync(`${root}-new`, link);
  const after = await load(link, true, true);
  after.skills[2].filePath = `${own}/SKILL.md`;
  after.start('reload');
  assert.match(await after(), /^Pi\n\nVial installation changed/);
  rmSync(own), symlinkSync(`${root}-new/principles/pstack/principle-x`, own);
  assert.match(await after(), /new rules$/);
});

test('an older vial-verify listed from the start; a user skill with a similar name', async () => {
  const root = resolve('older-from-start');
  install(root, 'rules'), install(`${root}-old`, 'old rules');
  const prompt = await load(root);
  prompt.skills.push({ name: 'vial-mine', filePath: `${root}-mine/skills/vial-mine/SKILL.md` });
  assert.match(await prompt(), /rules$/);
  prompt.skills[1].filePath = `${root}-old/skills/vial-verify/SKILL.md`;
  assert.match(await prompt(), /^Pi\n\nVial installation changed/);
});

test('updated and rolled back: the older skills are named each time', async () => {
  const root = resolve('rollback'), link = `${root}-link`;
  install(root, 'old rules'), install(`${root}-new`, 'new rules');
  const to = target => { rmSync(link, { force: true }); symlinkSync(target, link); };
  to(root);
  const prompt = await load(link), notices = [], ctx = { hasUI: true, ui: { notify: message => notices.push(message) } };
  prompt.start();
  assert.doesNotMatch(await prompt(ctx), NOTE);
  for (const [target, rules] of [[`${root}-new`, /new rules$/], [root, /old rules$/], [`${root}-new`, /new rules$/]]) {
    to(target);
    const result = await prompt(ctx);
    assert.match(result, rules);
    assert.match(result, NOTE);
  }
  assert.equal(notices.length, 3);
  // Updated between two conversations: the new one is clean, the resumed one is not.
  prompt.start('new');
  to(root);
  prompt.start('new');
  assert.doesNotMatch(await prompt(ctx), NOTE);
  prompt.start('resume');
  assert.match(await prompt(ctx), NOTE);
});
