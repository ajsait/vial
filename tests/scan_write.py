"""Deliver: scan-write.sh in ordinary use, on disposable repositories with a local remote and real Gitleaks."""
import os
import re
import shutil
import time
from pathlib import Path

from .harness import Section, read, stub

ENV = dict(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
# Credentials built at runtime, so this file holds none.
TOKEN = 'gh' + 'p_' + 'Zq3Kx9Lm2Vb7Nc4Hd8Jf1Tg6Rs5Wy0Pa3Ue2'
TOKEN2 = 'gh' + 'p_' + 'Aq3Kx9Lm2Vb7Nc4Hd8Jf1Tg6Rs5Wy0Pa3Ue9'
KEY, KEY2 = 'token = ' + TOKEN + '\n', 'token = ' + TOKEN2 + '\n'
FOUND, UNSCANNED = 'Gitleaks found possible secrets', 'Not scanned for secrets'
PNG = b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'


class Repo:
    """A repository on branch task, with a local bare origin whose default branch, main, holds the given files."""

    def __init__(self, t: Section, name: str, **files) -> None:
        self.t, self.path, self.remote = t, t.path(name), t.path(name + '.git')
        self.script = os.path.join(t.root, 'skills/vial-deliver/scripts/scan-write.sh')
        self.git('init', '-q', '-b', 'main', self.path, cwd=t.tmp)
        self.git('init', '-q', '--bare', '-b', 'main', self.remote, cwd=t.tmp)
        self.git('config', 'user.name', 'Fixture'), self.git('config', 'user.email', 'test@example.invalid')
        self.add('note.txt', 'base\n')
        for file, content in files.items():
            self.add(file, content)
        self.git('commit', '-qm', 'base'), self.git('remote', 'add', 'origin', self.remote), self.git('push', '-q', 'origin', 'main')
        self.git('checkout', '-qb', 'task')

    def git(self, *args, cwd=None, ok=True):
        r = self.t.run(['git', *args], env=ENV, cwd=cwd or self.path)
        if ok and r.rc:
            raise RuntimeError(' '.join(args) + ': ' + r.err)
        return r.out.strip()

    def add(self, name, content):
        path = Path(self.path, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.git('add', '--', name)

    def by_hand(self, name, content, message='change'):
        self.add(name, content), self.git('commit', '-qm', message)

    def head(self):
        return self.git('rev-parse', 'HEAD')

    def tip(self, branch='task'):
        return self.git('rev-parse', '-q', '--verify', 'refs/heads/' + branch, cwd=self.remote, ok=False)

    def run(self, *args, env=None, cwd=None, **kw):
        return self.t.run([shutil.which('bash'), self.script, *args], cwd=cwd or self.path, env=dict(ENV, **(env or {})), **kw)

    def commit(self, *files, message='Update', **kw):
        return self.run('commit', 'task', message, *(['--', *files] if files else []), **kw)

    def push(self, *options, branch='task', base='main', url=None, **kw):
        return self.run('push', *options, branch, self.head(), url or self.remote, base, **kw)

    def ship(self, *files, **kw):
        return self.run('commit-push', 'task', 'Update', self.remote, 'main', *(['--', *files] if files else []), **kw)

    def passes(self, name, r, *says):
        self.t.expect(r.rc == 0 and self.tip() == self.head() and (says or r.err == '') and all(s in r.err for s in says), name, r.out + r.err)

    def refused(self, name, act, needle):
        """act() is refused with needle, and neither the local commit nor the remote branch moved (both read before it runs)."""
        before = self.head(), self.tip()
        r = act()
        self.t.expect(r.rc != 0 and needle in r.err and (self.head(), self.tip()) == before and TOKEN not in r.err + r.out, name, r.out + r.err)
        return r


def run(t: Section) -> None:
    parts = [writes, elsewhere, vault, replace, tag]
    if shutil.which('gitleaks'):
        parts += [findings, unscanned]
    else:
        t.optional_skip('scan-write with real Gitleaks', 'gitleaks not installed')
    t.parallel(parts)


def findings(t: Section) -> None:
    f = Repo(t, 'new')
    f.add('app/my conf.txt', 'one\n' + KEY)
    r = f.refused('finding: a new token stops the commit', lambda: f.ship('app/my conf.txt'), FOUND)
    t.expect('app/my conf.txt, line 2, rule github-pat' in r.err, 'finding: it is named by file, line and rule', r.err)
    f.git('commit', '-qm', 'by hand'), f.by_hand('app/my conf.txt', 'removed\n')
    r = f.refused('finding: a token in an outgoing commit stops the push', f.push, FOUND)
    t.expect('commit ' + f.git('rev-parse', 'HEAD~1')[:7] in r.err, 'finding: and its commit is named', r.err)
    f.add('b.txt', 'two\n')
    r = f.ship('b.txt')
    t.expect(r.rc != 0 and 'nothing was pushed' in r.err and 'Committed ' + f.head() in r.out and not f.tip(), 'finding: commit-push says that only the push did not happen', r.out + r.err)
    rule = "[extend]\nuseDefault = true\n[[rules]]\nid = 'internal-host'\nregex = 'corp-[0-9]{6}'\n[[allowlists]]\npaths = ['^fixtures/']\n"
    f = Repo(t, 'rule', **{'.gitleaks.toml': rule})
    f.add('a.txt', 'corp-123456\n')
    f.refused("finding: the project's own rule stops", lambda: f.ship('a.txt'), 'internal-host')
    for name, files in (('an old token nearby', {'conf.txt': 'zero\none\n' + KEY + 'three changed\n'}), ('an excepted folder', {'fixtures/a.txt': KEY}),
                        ('an allow note', {'b.txt': KEY.strip() + '  # gitleaks' + ':allow\n'}),
                        ('an ignore entry', {'c.txt': KEY, '.gitleaksignore': 'c.txt:github-pat:1\n'})):
        f = Repo(t, 'ok-' + name.replace(' ', '-'), **{'.gitleaks.toml': rule, 'conf.txt': 'one\n' + KEY + 'three\n'})
        for file, content in files.items():
            f.add(file, content)
        f.passes('finding: ' + name + ' passes', f.ship(*files))
    # Merges. What main brought in is not this change's; what resolving the merge adds is.
    f = Repo(t, 'merge')
    f.by_hand('mine.txt', 'mine\n')
    f.git('checkout', '-q', 'main'), f.by_hand('theirs.txt', KEY), f.git('push', '-q', 'origin', 'main'), f.git('checkout', '-q', 'task')
    f.git('merge', '-q', '--no-ff', '--no-commit', 'main')
    f.passes('merge: main with an old token merges and pushes', f.ship())
    t.expect(len(f.git('show', '-s', '--format=%P', 'HEAD').split()) == 2, 'merge: it is a merge commit')
    f.git('checkout', '-q', 'main'), f.git('merge', '-q', '--no-ff', '-m', 'merged', 'task'), f.git('push', '-q', 'origin', 'main'), f.git('checkout', '-q', 'task')
    before = f.head()
    f.git('merge', '-q', '--no-ff', '--no-commit', 'main')
    r = f.ship()
    f.passes('merge: one that changes no file passes', r)
    t.expect(f.head() != before, 'merge: and is committed')
    f.git('checkout', '-qb', 'local'), f.by_hand('local.txt', 'local\n'), f.git('checkout', '-q', 'task'), f.git('commit', '-q', '--allow-empty', '-m', 'more')
    f.git('merge', '-q', '--no-ff', '--no-commit', 'local')
    f.add('local.txt', 'local\n' + KEY2)
    f.refused('merge: a token added while merging stops', lambda: f.commit(), FOUND)
    f.add('local.txt', 'local\n')
    f.passes('merge: a local branch merges and pushes', f.ship())
    # Speed: one scan, however many files.
    f = Repo(t, 'many')
    names = [f'm{i}.py' for i in range(300)]
    for i, name in enumerate(names):
        Path(f.path, name).write_text(f'def f{i}():\n    return {i}\n')
    f.git('add', '.')
    start = time.time()
    r = f.ship(*names)
    took = time.time() - start
    f.passes(f'300 files commit and push ({took:.1f} s)', r)


def unscanned(t: Section) -> None:
    f = Repo(t, 'broken')
    Path(f.path, '.gitleaks.toml').write_text('[extend\n')
    f.add('a.txt', 'one\n')
    r = f.ship('a.txt')
    f.passes('not scanned: with broken settings the commit and push go through and say so', r, UNSCANNED, 'unable to load gitleaks config')
    t.expect(r.err.count(UNSCANNED) == 2 and '\x1b' not in r.err, 'not scanned: said at both stages', repr(r.err))


def writes(t: Section) -> None:
    """Everything but the scan, with no Gitleaks installed."""
    bare = t.path('bin')
    os.makedirs(bare)
    for tool in ('git', 'bash', 'sh', 'awk', 'sed', 'grep', 'mktemp', 'rm', 'tr', 'cat', 'wc'):
        os.symlink(shutil.which(tool), os.path.join(bare, tool))
    none = {'PATH': bare}
    f = Repo(t, 'plain')
    f.add('a b.txt', 'one\n')
    f.passes('write: without Gitleaks the commit and push go through and say so', f.ship('a b.txt', env=none), UNSCANNED + ': Gitleaks is not installed')
    f.add('mine.txt', 'mine\n'), f.add('sub/theirs.txt', 'theirs\n')
    f.refused('write: a staged file that was not named stops, and is listed', lambda: f.commit('mine.txt', env=none), 'sub/theirs.txt')
    f.refused('write: a named file with nothing staged stops', lambda: f.commit('mine.txt', 'sub/theirs.txt', 'note.txt', env=none), 'note.txt has nothing staged')
    r = f.commit('../mine.txt', 'theirs.txt', env=none, cwd=f.path + '/sub')
    t.expect(r.rc == 0 and r.out == f.head(), 'write: names are relative to the current folder; commit prints the new commit', r.out + r.err)
    f.add('shot 1.png', PNG)
    f.passes('write: an image passes and is named', f.ship('shot 1.png', env=none), 'Binary files, not scanned', '\n  shot 1.png\n')
    f.add('data.csv', 'version https://git-lfs.github.com/spec/v1\noid sha256:' + 'ab12cd34' * 8 + '\nsize 5\n')
    f.passes('write: a Git LFS file passes', f.ship('data.csv', env=none), UNSCANNED)
    f.git('update-index', '--add', '--cacheinfo', '160000,' + f.head() + ',lib')
    f.passes('write: a submodule passes', f.ship('lib', env=none), UNSCANNED)
    f.add('a.txt', 'zero\n')
    for act in (f.commit, f.ship):
        f.refused('write: without a list of files it stops', lambda: act(env=none), 'name the files to commit')
    stub(f.path + '/.git/hooks/pre-commit', 'echo formatted > made.txt; git add made.txt\n')
    f.add('a.txt', 'one\n')
    before = f.tip()
    r = f.ship('a.txt', env=none)
    t.expect(r.rc != 0 and 'hooks changed the commit' in r.err and 'then use push' in r.err and f.git('show', 'HEAD:made.txt') == 'formatted'
             and 'Committed ' + f.head() in r.out and f.tip() == before, "write: what the project's hooks add is committed, but not pushed until it is verified", r.out + r.err)
    f.passes('write: then push sends it', f.push(env=none), UNSCANNED)
    stub(f.path + '/.git/hooks/pre-commit', 'echo again > made.txt; git add made.txt\n')
    f.add('a.txt', 'one more\n')
    r = f.commit('a.txt', env=none)
    t.expect(r.rc == 0 and 'hooks changed the commit' in r.err and r.out == f.head(), 'write: commit alone goes on and says so', r.out + r.err)
    stub(f.path + '/.git/hooks/pre-commit', 'echo "lint failed" >&2; exit 1\n')
    f.add('a.txt', 'two\n')
    f.refused('write: a failing hook stops the commit and is shown', lambda: f.commit('a.txt', env=none), 'lint failed')
    f.git('commit', '-q', '--no-verify', '-m', 'two')
    before = f.tip()
    f.refused('write: another address stops', lambda: f.push(url=f.remote + '.other', env=none), 'origin does not push to')
    f.refused('write: another commit than the checked-out one stops', lambda: f.run('push', 'task', before, f.remote, 'main', env=none), 'is not at')
    f.git('remote', 'set-url', 'origin', f.remote + '.fork-parent'), f.git('remote', 'set-url', '--push', 'origin', f.remote)
    f.passes('write: a fork, with another fetch address, pushes', f.push(env=none), UNSCANNED)
    f = Repo(t, 'default')
    f.git('checkout', '-q', 'main'), f.by_hand('a.txt', 'one\n')
    base = f.tip('main')
    r = f.push(branch='main', base='other', env=none)
    t.expect(r.rc != 0 and 'default branch' in r.err and f.tip('main') == base, 'write: the default branch is refused', r.err)
    r = f.run('check-range', 'main', f.head(), f.remote, env=none)
    t.expect(r.rc == 0 and r.out == f'Unscanned range {base}..{f.head()}. No write or authorisation.', 'write: check-range writes nothing and does not call an unscanned range clean', r.out + r.err)
    if shutil.which('gitleaks'):
        r = f.run('check-range', 'main', f.head(), f.remote)
        t.expect(r.out == f'Clean range {base}..{f.head()}. No write or authorisation.', 'write: a scanned range is clean', r.out + r.err)
        f.by_hand('logo.png', PNG)
        r = f.run('check-range', 'main', f.head(), f.remote)
        t.expect(r.out == f'Clean text, unscanned binary files in range {base}..{f.head()}. No write or authorisation.' and 'logo.png' in r.err, 'write: one with an image is not', r.out + r.err)
    required(t, none)
    empty = Repo(t, 'empty')
    shutil.rmtree(empty.remote), empty.git('init', '-q', '--bare', '-b', 'main', empty.remote, cwd=t.tmp)
    empty.by_hand('a.txt', 'one\n')
    empty.refused('write: an empty repository stops, and says to ask first', lambda: empty.push(env=none), 'Ask the user; after a yes, and only in an onboarded project, push the base branch, main, with --first')
    empty.refused('write: the first push is not a task branch', lambda: empty.push('--first', env=none), 'the first push is the base branch, main')
    empty.git('checkout', '-q', 'main'), empty.git('merge', '-q', '--ff-only', 'task')
    empty.add('k.txt', KEY), empty.git('commit', '-qm', 'key')
    if shutil.which('gitleaks'):
        r = empty.push('--first', branch='main')
        t.expect(r.rc != 0 and FOUND in r.err and not empty.tip('main'), 'write: a first push is scanned whole', r.err)
    empty.git('reset', '-q', '--hard', 'HEAD~1')
    r = empty.push('--first', branch='main', env=none)
    t.expect(r.rc == 0 and empty.tip('main') == empty.head() and empty.git('rev-parse', '--abbrev-ref', '@{upstream}') == 'origin/main',
             'write: after a yes, the first push sends the base branch and sets its upstream', r.err)
    # Known commits of an earlier origin, a branch that appears meanwhile, and the Agent Vault.
    moved, late, own = Repo(t, 'moved'), Repo(t, 'late'), Repo(t, 'own-vault', **{'user/preferences.md': '- Use tabs.\n'})
    for f in (moved, late, own):
        f.git('checkout', '-q', 'main')
        if f is moved:
            f.by_hand('k.txt', KEY), f.git('push', '-q', 'origin', 'main')
        shutil.rmtree(f.remote), f.git('init', '-q', '--bare', '-b', 'main', f.remote, cwd=t.tmp)
    if shutil.which('gitleaks'):
        r = moved.push('--first', branch='main')
        t.expect(r.rc != 0 and FOUND in r.err and not moved.tip('main'), 'write: a first push scans what an earlier origin already had', r.err)
    parent = late.head()
    late.by_hand('b.txt', 'two\n')
    stub(late.path + '-bin/gitleaks', f'git -C "{late.path}" push -q "{late.remote}" {parent}:refs/heads/main\n')
    r = late.push('--first', branch='main', path=[late.path + '-bin'])
    t.expect(r.rc != 0 and late.tip('main') == parent, 'write: a first push does not follow one that came in between', r.err)
    Path(own.path + '-home', 'vial').mkdir(parents=True), Path(own.path + '-home', 'vial/agent-vault').write_text(own.path + '\n')
    r = own.push('--first', branch='main', env={'XDG_CONFIG_HOME': own.path + '-home'})
    t.expect(r.rc != 0 and "agents do not make its first push" in r.err and "push -u origin HEAD" in r.err and not own.tip('main'), "vault: its first push is the user's, with the command", r.err)
    empty.by_hand('b.txt', 'two\n')
    before, r, plain = empty.tip('main'), empty.push('--first', branch='main', env=none), empty.push(branch='main', env=none)
    t.expect(r.rc != 0 and 'is not empty' in r.err and plain.rc != 0 and 'open a pull request' in plain.err and empty.tip('main') == before,
             'write: --first works once; after it the base branch needs a pull request', r.err + plain.err)
    # What someone else stages while Gitleaks runs is neither committed nor pushed.
    for name, file in (('another file', 'theirs.txt'), ('more in the same file', 'mine.txt')):
        f = Repo(t, 'race-' + file)
        f.add('mine.txt', 'mine\n'), Path(f.path, file).write_text('theirs\n')
        stub(f.path + '-bin/gitleaks', f'[ "$2" != --staged ] || git -C "{f.path}" add {file}\n')
        f.refused(f'write: {name} staged during the scan stops the commit, and is named', lambda: f.ship('mine.txt', path=[f.path + '-bin']), 'committed:\n' + file)
    # After the push: another session may have pushed on top. Anything else is not confirmed.
    for name, then, confirmed in (('someone pushed on top', 'git update-ref $ref $(git -c user.name=t -c user.email=t@t commit-tree -p $new -m top $new^{tree})', True),
                                  ('the branch is elsewhere', 'git update-ref $ref refs/heads/main', False)):
        f = Repo(t, name.replace(' ', '-'))
        stub(f.remote + '/hooks/post-receive', 'read old new ref\n' + then + '\n')
        f.by_hand('a.txt', 'one\n')
        r = f.push(env=none)
        t.expect((r.rc == 0) == confirmed and ('Pushed ' + f.head() in r.out) == confirmed and ('someone has pushed on top since' if confirmed else 'the remote does not show') in r.err,
                 f"write: after the push, {name}: {'confirmed, and said' if confirmed else 'not confirmed'}", r.out + r.err)
    f = Repo(t, 'upstream')
    f.git('branch', '-q', '--set-upstream-to=origin/main'), f.by_hand('a.txt', 'one\n')
    r = f.push(env=none)
    t.expect(r.rc == 0 and f.git('rev-parse', '--abbrev-ref', 'task@{upstream}') == 'origin/task', 'write: a pushed task branch has its upstream', r.err)
    f = Repo(t, 'behind')
    f.by_hand('a.txt', 'one\n'), f.git('push', '-q', 'origin', 'task')
    theirs = teammate(f)
    f.by_hand('b.txt', 'two\n')
    f.refused('write: a push that is not a fast-forward stops', lambda: f.push(env=none), 'git push failed')


def required(t: Section, none: dict) -> None:
    """--require-scan: a scan that the project requires and that cannot run stops the push, and the direct push's check."""
    f = Repo(t, 'required')
    stub(f.path + '-bin/gitleaks', 'echo "FTL broken" >&2; exit 1\n')
    broken = dict(path=[f.path + '-bin'])
    f.by_hand('a.txt', 'one\n')
    for how, tool in (('is not installed', dict(env=none)), ('breaks', broken)):
        f.refused(f'required scan: Gitleaks {how}: no push', lambda: f.push('--require-scan', **tool), 'Nothing was pushed')
    f.add('b.txt', 'two\n')
    before = f.tip()
    r = f.run('commit-push', '--require-scan', 'task', 'two', f.remote, 'main', '--', 'b.txt', **broken)
    t.expect(r.rc != 0 and f.tip() == before and 'Committed ' + f.head() in r.out and 'Nothing was pushed' in r.err, 'required scan: commit-push commits here and does not push', r.out + r.err)
    if shutil.which('gitleaks'):
        # What counts is the scan of the commits that are sent.
        g = Repo(t, 'required-late')
        stub(g.path + '-bin/gitleaks', f'case "$*" in *--staged*) echo "FTL broken" >&2; exit 1 ;; esac\nexec {shutil.which("gitleaks")} "$@"\n')
        g.add('a.txt', 'one\n')
        r = g.run('commit-push', '--require-scan', 'task', 'one', g.remote, 'main', '--', 'a.txt', path=[g.path + '-bin'])
        t.expect(r.rc == 0 and g.tip() == g.head() and UNSCANNED in r.err, 'required scan: only the scan before the commit broke: pushed, after the scan of what is sent', r.out + r.err)
        t.expect(f.push('--require-scan').rc == 0 and f.tip() == f.head(), 'required scan: pushed once it is scanned')
    f.git('checkout', '-q', 'main'), f.by_hand('c.txt', 'three\n')
    r = f.run('check-range', '--require-scan', 'main', f.head(), f.remote, **broken)
    t.expect(r.rc != 0 and not r.out, 'required scan: the check before a direct push fails', r.out + r.err)
    f.add('d.txt', 'four\n')
    r = f.run('commit', '--require-scan', 'main', 'four', '--', 'd.txt', env=none)
    t.expect(r.rc == 2, 'required scan: not an option of commit, which publishes nothing', r.err)
    old = f.git('rev-parse', 'task')
    f.git('checkout', '-q', 'task'), f.git('push', '-q', 'origin', 'task'), f.git('commit', '-q', '--amend', '-m', 'again')
    for order in (('--require-scan', '--replace', old), ('--replace', old, '--require-scan')):
        r = f.push(*order, **broken)
        t.expect(r.rc != 0 and f.tip() == old and 'Nothing was pushed' in r.err, f'required scan: with --replace too ({order[0]} first)', r.err)


def teammate(f):
    """Someone else pushes to task; returns their commit."""
    other = f.path + '-other'
    f.git('clone', '-q', '-b', 'task', f.remote, other, cwd=f.t.tmp)
    f.git('-c', 'user.name=T', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'theirs', cwd=other)
    f.git('push', '-q', 'origin', 'task', cwd=other)
    return f.tip()


def elsewhere(t: Section) -> None:
    """Only the branch that is checked out is pushed: the project's own checks look at the files there."""
    f = Repo(t, 'elsewhere')
    f.by_hand('a.txt', 'one\n')
    done, no_scan = f.head(), {'PATH': t.path('elsewhere-bin') + os.pathsep + os.environ['PATH']}
    stub(t.path('elsewhere-bin') + '/gitleaks', 'exit 0\n')
    f.git('checkout', '-qb', 'next', 'main'), f.by_hand('c.txt', 'three\n')
    Path(f.path, 'note.txt').write_text('unfinished\n'), f.add('d.txt', 'staged\n')
    push = lambda *options, branch='task', sha=done, **kw: f.run('push', *options, branch, sha, f.remote, 'main', env=no_scan, **kw)
    state = f.git('status', '--porcelain'), f.head()
    says = 'the checked-out branch is not '
    f.refused('elsewhere: a branch that is not checked out is not pushed', push, says + 'task. Nothing was pushed')
    f.refused('elsewhere: nor one that replaces commits', lambda: push('--replace', done), says + 'task. Nothing was pushed')
    f.refused('elsewhere: a first push needs its branch checked out', lambda: push('--first', branch='main', sha=f.git('rev-parse', 'main')), says + 'main')
    f.refused('elsewhere: so does a commit', lambda: f.run('commit', 'task', 'Update', '--', 'd.txt', env=no_scan), says + 'task')
    f.refused('elsewhere: and a check before a direct push', lambda: f.run('check-range', 'main', f.git('rev-parse', 'main'), f.remote, env=no_scan), says + 'main')
    r = push(branch='none')
    t.expect(r.rc != 0 and says + 'none' in r.err and 'worktree' not in r.err, 'elsewhere: no folder is offered for a branch that does not exist', r.err)
    # The way it offers works as written, and leaves the work here alone.
    command = re.search(r'git worktree add .+? task(?=,)', push().err)
    made = t.run(['bash', '-c', command.group(0) if command else 'exit 1'], cwd=f.path, env=ENV)
    second = f.path + '-task'
    f.refused('elsewhere: a branch checked out in another folder: that folder is named', push, f'task is checked out in {os.path.realpath(second)}. Nothing was pushed')
    r = push(cwd=second) if made.rc == 0 else made
    t.expect(r.rc == 0 and f.tip() == done and not f.tip('next') and (f.git('status', '--porcelain'), f.head()) == state,
             'elsewhere: the command it gives makes a folder from which the push works', (command and command.group(0), r.out + r.err))
    shutil.rmtree(second, ignore_errors=True)
    f.refused('elsewhere: a folder that is gone is not named', push, says + 'task. Nothing was pushed')
    # Another session switches the branch while the scan runs.
    f = Repo(t, 'switched')
    f.git('branch', 'next', 'main'), f.by_hand('a.txt', 'one\n')
    stub(t.path('switching-bin') + '/gitleaks', f'git -C "{f.path}" checkout -q next\n')
    r = f.run('push', 'task', f.head(), f.remote, 'main', path=[t.path('switching-bin')])
    t.expect(r.rc != 0 and 'not checked out any more' in r.err and not f.tip(), 'write: a branch switched during the scan is not pushed', r.err)
    f.git('tag', 'next'), f.add('mine.txt', 'mine\n')
    r = f.run('commit', 'next', 'Update', '--', 'mine.txt', env=no_scan)
    t.expect(r.rc == 0, 'write: a tag with the same name as the checked-out branch does not matter', r.err)
    # Another session gives origin another address while the scan runs.
    f = Repo(t, 'moved-address')
    f.by_hand('a.txt', 'one\n')
    other = f.path + '-other.git'
    f.git('init', '-q', '--bare', other)
    stub(t.path('moving-bin') + '/gitleaks', f'git -C "{f.path}" remote set-url --push origin "{other}"\n')
    f.refused('write: an address changed during the scan gets nothing', lambda: f.run('push', 'task', f.head(), f.remote, 'main', path=[t.path('moving-bin')]), 'origin does not push to')
    t.expect(f.git('ls-remote', other) == '', 'write: and neither does the new address')
    # The scanner says that it failed, exits 0, and has another remark before that.
    for level in ('ERR', 'FTL'):
        f = Repo(t, f'late-{level}')
        f.by_hand('a.txt', 'one\n')
        stub(t.path('late-bin') + '/gitleaks', f'echo "WRN unknown key in panic.go" >&2; echo "1:00AM {level} cannot read the commits" >&2\n')
        f.refused(f'required scan: {level} after another remark counts', lambda: f.run('push', '--require-scan', 'task', f.head(), f.remote, 'main', path=[t.path('late-bin')]), 'Nothing was pushed')


def replace(t: Section) -> None:
    def pushed(name, *messages):
        f = Repo(t, name)
        for i, message in enumerate(messages or ('first', 'secnod')):
            f.by_hand(f'f{i}.txt', 'one\n', message)
        f.git('push', '-q', 'origin', 'task')
        return f
    f = pushed('reword')
    old = f.tip()
    f.git('commit', '-q', '--amend', '-m', 'second')
    f.refused('replace: without the option a rewritten branch is refused', lambda: f.push(), 'git push failed')
    f.git('branch', '-q', '--set-upstream-to=origin/main')
    f.t.expect(f.push('--replace', old).rc == 0 and f.tip() == f.head() and f.git('rev-parse', '--abbrev-ref', '@{upstream}') == 'origin/main',
               'replace: a reworded commit replaces the old one, and the upstream stays')
    old = f.tip()
    f.git('reset', '-q', '--soft', 'HEAD~2'), f.git('commit', '-qm', 'both')
    f.t.expect(f.push('--replace', old).rc == 0 and f.tip() == f.head() and f.git('rev-list', '--count', 'main..task', cwd=f.remote) == '1',
               'replace: a squashed branch replaces the old one')
    old, theirs = f.tip(), teammate(f)
    f.git('commit', '-q', '--amend', '-m', 'again')
    f.refused("replace: a teammate's commit pushed since stops it", lambda: f.push('--replace', old), 'ask the user again')
    f = pushed('default')
    f.git('checkout', '-q', 'main'), f.git('commit', '-q', '--amend', '-m', 'rewritten')
    old = f.tip('main')
    r = f.push('--replace', old, branch='main', base='main')
    t.expect(r.rc != 0 and 'default branch' in r.err and f.tip('main') == old, 'replace: the default branch is refused', r.err)
    if shutil.which('gitleaks'):
        f = pushed('finding')
        old = f.tip()
        f.add('f1.txt', KEY), f.git('commit', '-q', '--amend', '-m', 'second')
        f.refused('replace: a finding stops it', lambda: f.push('--replace', old), FOUND)
    # A simulated GitHub: gh answers from a stub, and ssh runs Git's own server side on the local remote.
    for name, answer, allowed in (('an unprotected', 'echo false', True), ('a protected', 'echo true', False), ('an unknown', 'exit 1', False)):
        f = pushed(name.replace(' ', '-'))
        old, url = f.tip(), 'git@github.com:me/app.git'
        f.git('commit', '-q', '--amend', '-m', 'second'), f.git('remote', 'set-url', 'origin', url)
        tools = f.path + '-tools'
        stub(tools + '/ssh', f'for a; do :; done\nexec ${{a%% *}} "{f.remote}"\n')
        stub(tools + '/gh', f'[ "$*" = "api --hostname github.com repos/me/app/branches/task --jq .protected" ] || exit 1\n{answer}\n')
        r = f.push('--replace', old, url=url, path=[tools], env={'GIT_SSH_COMMAND': tools + '/ssh'})
        t.expect((r.rc == 0) == allowed and f.tip() == (f.head() if allowed else old), f"replace: {name} branch on GitHub is {'replaced' if allowed else 'refused'}", r.err)


def tag(t: Section) -> None:
    """The command that vial-deliver gives for a tag, run as it stands there."""
    text = Path(t.root, 'skills/vial-deliver/SKILL.md').read_text()
    line = next(x for x in text.splitlines() if '**A tag that the user asked for:**' in x)
    given = next(x for x in line.split('`') if 'git push' in x)
    for name, more, goes in (('to the intended repository', (), True), ('a second push address', ('--add',), False), ('another push address', (), False)):
        f = Repo(t, 'tag-' + name.replace(' ', '-'))
        other = t.path('tag-elsewhere-' + name.replace(' ', '-'))
        f.git('init', '-q', '--bare', other)
        if not goes:
            if more:
                f.git('config', '--add', 'remote.origin.pushurl', f.remote)
            f.git('config', *more, 'remote.origin.pushurl', other)
        f.git('tag', 'v1', 'main'), f.git('tag', 'v2', 'main')
        f.git('config', 'remote.origin.push', '+refs/tags/v1:refs/tags/else')   # the command says where the tag goes, not this
        r = t.run([shutil.which('bash'), '-c', given.replace('<tag>', 'v1').replace('<expected-origin-URL>', f.remote)], env=ENV, cwd=f.path)
        there = f.git('tag', cwd=f.remote)
        t.expect((r.rc == 0) == goes and there == ('v1' if goes else '') and not f.git('for-each-ref', cwd=other) and ('refs/tags/v1' in r.out) == goes,
                 f"tag: {name}: {'that tag alone arrives, and it is shown' if goes else 'nothing goes anywhere'}", given + r.out + r.err)


def vault(t: Section) -> None:
    """The Agent Vault that setup recorded, on its default branch, as its own lines allow."""
    setup = read(os.path.join(t.root, 'skills/vial-setup/scripts/setup.sh'))
    old = re.search(r"local old='(.*)'", setup).group(1)
    yes, no = re.search(r"push_yes='(.*)'", setup).group(1), re.search(r"autopush:\*\) printf '%s' '(.*)' ;;", setup).group(1)
    for name, prefs, recorded, allowed in (("setup's yes", yes, True, True), ('a line in other words', '- Agent Vault: push the Agent Vault to its private remote.', True, True),
                                           ("setup's no", no, True, False), ('no line', '- Use tabs.', True, False), ('a yes, but not the recorded vault', yes, False, False)):
        f = Repo(t, name.replace(' ', '-').replace("'", ''), **{'user/preferences.md': prefs + '\n'})
        home = f.path + '-home'
        Path(home, 'vial').mkdir(parents=True), Path(home, 'vial/agent-vault').write_text((f.path if recorded else t.tmp) + '\n')
        f.git('checkout', '-q', 'main'), f.by_hand('a.md', 'note\n')
        r = f.push(branch='main', env={'XDG_CONFIG_HOME': home})
        t.expect((r.rc == 0) == allowed and (f.tip('main') == f.head()) == allowed and not f.git('config', 'branch.main.merge', ok=False),
                 f"vault: {name}: {'pushed, its upstream left alone' if allowed else 'refused'}", r.err)
        if name == "setup's yes":   # the 1.0.0 guide's private backup beside an existing origin
            before = f.tip('main')
            f.git('remote', 'add', 'backup', f.path + '-backup'), f.by_hand('b.md', 'private\n')
            r = f.push(branch='main', env={'XDG_CONFIG_HOME': home})
            t.expect(r.rc != 0 and f.tip('main') == before and 'several remotes' in r.err, 'vault: with a second remote, nothing is pushed', r.err)
    # Gitleaks cannot run: the new line does not mind, the one from before 1.1.0 does.
    for name, prefs, allowed in (("setup's yes", yes, True), ('the older yes, after a passing scan only', old, False)):
        f = Repo(t, 'unscanned-' + str(allowed), **{'user/preferences.md': prefs + '\n'})
        home = f.path + '-home'
        Path(home, 'vial').mkdir(parents=True), Path(home, 'vial/agent-vault').write_text(f.path + '\n')
        f.git('checkout', '-q', 'main'), f.by_hand('a.md', 'note\n')
        stub(f.path + '-bin/gitleaks', 'echo "FTL broken" >&2; exit 1\n')
        r = f.push(branch='main', env={'XDG_CONFIG_HOME': home}, path=[f.path + '-bin'])
        t.expect((r.rc == 0) == allowed and (f.tip('main') == f.head()) == allowed and UNSCANNED in r.err and ('only after a passing secret scan' in r.err) != allowed,
                 f"vault: without a scan, {name}: {'pushed, and it says so' if allowed else 'refused'}", r.err)
        if not allowed and shutil.which('gitleaks'):
            r = f.push(branch='main', env={'XDG_CONFIG_HOME': home})
            t.expect(r.rc == 0 and f.tip('main') == f.head(), 'vault: and pushed once it is scanned', r.err)
