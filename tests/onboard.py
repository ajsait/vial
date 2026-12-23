"""Onboard: vault-only, idempotent, fail-closed on id collisions, ambiguity and a held lock."""
import os
import shutil
from pathlib import Path

from .harness import Section, has, snap

ONBOARD = os.path.join("skills", "vial-onboard", "scripts", "onboard.sh")
LOCATE = os.path.join("skills", "vial-task", "scripts", "locate.sh")


def run(t: Section) -> None:
    onb, loc = os.path.join(t.root, ONBOARD), os.path.join(t.root, LOCATE)
    ov = t.path("onboard vault")
    os.makedirs(ov)
    shop = t.init(t.path("Shop App"), "init")
    r = t.bash(onb, ov, shop)
    t.expect(r.rc == 0 and os.path.isfile(f"{ov}/shop-app/CONTEXT.md") and os.path.isfile(f"{ov}/CONTEXT.md"),
             "onboard: creates project and vault routing", f"rc={r.rc} {r.out}", fail_name="onboard: create")
    t.expect(t.git(shop, "status", "--porcelain", "--untracked-files=all") == "", "onboard: writes nothing to the project",
             fail_name="onboard: project untouched")
    # A mention is not a Claude import, but registration has no authority to fix it.
    existing = t.init(t.path("existing"), "init")
    Path(existing, "AGENTS.md").write_text("Run make test.\n")
    Path(existing, "CLAUDE.md").write_text("See AGENTS.md. Keep changes focused.\n")
    original = snap(existing)
    first = t.bash(onb, ov, existing)
    registered = snap(existing)
    again = t.bash(onb, ov, existing)
    t.expect(first.rc == again.rc == 0 and original == registered == snap(existing),
             "onboard: registration and reruns leave existing project instructions alone", first.out + again.out)
    before = snap(ov)
    check_instructions(t, onb)
    t.expect(snap(ov) == before, 'onboard: inspection does not change registration')
    r = t.bash(onb, ov, shop)
    t.expect(r.rc == 0 and has(r.out, f"^already onboarded: {ov}/shop-app$") and snap(ov) == before, "onboard: rerun is a no-op",
             f"rc={r.rc} {r.out}", fail_name="onboard: rerun")
    t.git(shop, "worktree", "add", "-q", t.path("shop-wt"), "-b", "wt")
    r = t.bash(onb, ov, t.path("shop-wt"))
    t.expect(r.rc == 0 and has(r.out, "^already onboarded"), "onboard: linked worktree is the same project", f"rc={r.rc}",
             fail_name="onboard: worktree")
    other = t.init(t.path("other", "shop-app"))
    rc = t.bash(onb, ov, other).rc
    t.expect(rc == 4, "onboard: id collision with another repo exits 4", f"rc={rc}", fail_name="onboard: id collision")
    rc = t.bash(onb, ov, "--id", "shop-app-legacy", other).rc
    t.expect(rc == 0 and os.path.isfile(f"{ov}/shop-app-legacy/CONTEXT.md"), "onboard: --id chooses a distinct project", f"rc={rc}",
             fail_name="onboard: --id")
    t.expect(has(t.bash(loc, ov, other).out, f"^project: {ov}/shop-app-legacy$") and has(t.bash(loc, ov, shop).out, f"^project: {ov}/shop-app$"),
             "onboard: similarly named projects resolve separately", fail_name="onboard: separate resolution")
    rc = t.bash(onb, ov, t.tmp).rc
    t.expect(rc == 3, "onboard: not a checkout exits 3", f"rc={rc}", fail_name="onboard: not a checkout")
    rc = t.bash(onb, ov, t.init(t.path("shared"))).rc
    t.expect(rc == 5 and not os.path.exists(f"{ov}/shared/CONTEXT.md"), "onboard: reserved project ids refused", f"rc={rc}",
             fail_name="onboard: reserved id")
    shutil.copytree(f"{ov}/shop-app", f"{ov}/shop-app-dup", symlinks=True)
    n_before = len(os.listdir(ov))
    rc = t.bash(onb, ov, "--id", "third", shop).rc
    t.expect(rc == 8 and len(os.listdir(ov)) == n_before, "onboard: ambiguous existing registration stops, adds nothing (exit 8)",
             f"rc={rc}", fail_name="onboard: ambiguous")
    shutil.rmtree(f"{ov}/shop-app-dup")
    t.expect(not any(n.startswith(".onboard.") for n in os.listdir(ov)), "onboard: no staging folders left behind")
    os.mkdir(f"{ov}/.onboard.lock")
    rc = t.bash(onb, ov, t.init(t.path("locked-repo"))).rc
    t.expect(rc == 7 and not os.path.exists(f"{ov}/locked-repo") and os.path.isdir(f"{ov}/.onboard.lock"),
             "onboard: refuses while another onboarding holds the lock (exit 7)", f"rc={rc}", fail_name="onboard: lock")
    os.rmdir(f"{ov}/.onboard.lock")


def check_instructions(t: Section, script: str) -> None:
    """Inspect from a subdirectory, including both sides of an incomplete pair."""
    agents, claude = 'AGENTS.md', 'CLAUDE.md'
    local, nested = 'CLAUDE.local.md', '.claude/CLAUDE.md'
    cases = [
        ('create-both', {}),
        ('create-both', {claude: 'Keep my notes.'}),
        ('create-agents', {claude: '@AGENTS.md\n'}),
        ('add-import', {agents: 'Test with make.'}),
        ('add-import', {agents: '', claude: 'See AGENTS.md. Example: `@AGENTS.md`'}),
        ('add-import', {agents: '', claude: '```md\n@AGENTS.md\n```\n'}),
        ('ready', {agents: 'Notes', claude: '```md\nexample\n````\n@AGENTS.md\n'}),
        ('add-import', {agents: '', local: 'Personal notes.'}),
        ('ready', {agents: '', claude: 'See @./AGENTS.md\r\n'}),
        ('ready', {agents: '', nested: '@../AGENTS.md'}),
        ('ready', {agents: '', local: '@AGENTS.md'}),
        ('conflict', {agents: '@CLAUDE.md'}),
        ('conflict', {agents: '', claude: 'binary\x00content'}),
        ('conflict', {agents: '', claude: '    @AGENTS.md'}),
        ('conflict', {agents: '', claude: '(@AGENTS.md)'}),
        ('conflict', {'.claude': 'not a directory'}),
        ('conflict', {'.claude/rules/sub/team.md': '@../../../AGENTS.md'}),
        ('conflict', {'.claude/rules': Path('missing')}),
        ('conflict', {'agents.md': 'wrong case'}),
        ('conflict', {'.Claude/CLAUDE.md': 'wrong directory case'}),
        ('conflict', {'.claude/Claude.md': 'wrong file case'}),
        ('conflict', {claude: 'note\r@elsewhere.md'}),
        ('conflict', {claude: '```\n    ```\n'}),
        ('conflict', {agents: 'Notes', claude: '```js`\n@AGENTS.md\n```\n'}),
        ('conflict', {agents: '', claude: '@other.md'}),
        ('conflict', {agents: '', claude: '```\n@AGENTS.md'}),
        ('conflict', {agents: '', nested: '@AGENTS.md'}),
        ('conflict', {agents: '', claude: '@AGENTS.md\n@./AGENTS.md'}),
    ]
    for path in (agents, claude, local, nested, '.claude'):
        cases.append(('conflict', {path: Path('missing')}))
    for source, target in ((agents, claude), (claude, agents)):
        cases.append(('conflict', {source: Path(target), target: 'Keep me.'}))
    cases.append(('conflict', {'.claude': Path('sub')}))
    for i, (state, files) in enumerate(cases):
        repo = t.init(t.path(f'check instructions {i}'))
        sub = Path(repo, 'sub')
        sub.mkdir()
        for name, value in files.items():
            path = Path(repo, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(value, Path):
                path.symlink_to(value)
            else:
                path.write_text(value)
        before = snap(repo)
        result = t.bash(script, 'inspect-instructions', cwd=str(sub))
        again = t.bash(script, 'inspect-instructions', repo)
        if state == 'ready' or state == 'create-agents':
            source = next(name for name in files if name != agents)
            t.expect(f'import: {source}' in result.out.splitlines(),
                     f'onboard: reports import source {source}', result.out)
        rc = 2 if state == 'conflict' else 0
        t.expect(all(r.rc == rc and r.out.splitlines()[:1] == [state] for r in (result, again))
                 and before == snap(repo), f'onboard: read-only {state} for {files}',
                 f'rc={result.rc} {result.out} / {again.out}')
    repo = t.init(t.path('shared inode'))
    Path(repo, agents).write_text('Shared text')
    os.link(Path(repo, agents), Path(repo, claude))
    result = t.bash(script, 'inspect-instructions', repo)
    t.expect(result.rc == 2 and result.out.startswith('conflict'),
             'onboard: appending an import would also edit the hard-linked source', result.out)
    Path(repo, agents).rename(Path(repo, 'other.md'))
    result = t.bash(script, 'inspect-instructions', repo)
    t.expect(result.rc == 2, 'onboard: appending would edit an unrelated hard link', result.out)
    t.expect(t.bash(script, 'inspect-instructions', t.tmp).rc == 3,
             'onboard: inspection outside a checkout fails closed')
