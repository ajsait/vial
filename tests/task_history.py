"""Observable task lifecycle, using the system shell without a checkout or host."""
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
import re

from .harness import Section, write


def run(t: Section) -> None:
    script = t.root + '/skills/vial-task/scripts/record.sh'
    record = Path(t.path('tasks', 'one task.md'))
    clock = write(t.path('bin', 'date'), '#!/bin/sh\necho "$CLOCK"\n', 0o755)
    write(t.path('bin', 'git'), '#!/bin/sh\ntouch git-used; exit 1\n', 0o755)

    def call(action, *args, at='2026-01-03T12:00:00+0000'):
        return t.bash(script, action, str(record), *args, path=[str(Path(clock).parent)], env={'CLOCK': at})

    def reject(action, *args):
        before = record.read_bytes()
        result = call(action, *args)
        return result.rc != 0 and record.read_bytes() == before

    def events():
        return re.findall(r'^- (\S+) ([a-z-]+) — (.+)$', record.read_text(), re.M)

    timeline = [('09:15', 'pending', 'Queued'), ('09:30', 'in-progress', 'Started'),
                ('09:45', 'blocked', 'Waiting for access'), ('10:15', 'in-progress', 'Access granted'),
                ('10:45', 'paused', 'User pause'), ('11:00', 'in-progress', 'Resume'), ('11:30', 'done', 'Verified')]
    expected = []
    for i, (time, state, reason) in enumerate(timeline):
        at = '2026-01-02T' + time + ':00+0000'
        result = call('set' if i else 'create', state, reason, at=at)
        if not t.expect(result.rc == 0 and record.is_file(), 'history: ' + time + ' ' + state, result.err):
            return
        expected.append((at, state, reason))
        text = record.read_text()
        t.expect(events() == expected and '\nstatus: ' + state + '\n' in text and '\nupdated: ' + at + '\n' in text
                 and '\ncreated: ' + expected[0][0] + '\n' in text, 'history: current state agrees at ' + time)
        t.expect(call('set', state, 'Retry').rc == 0 and record.read_text().replace('2026-01-03T12:00:00+0000', at) == text,
                 'history: the same status again adds no event at ' + time)
        t.expect(('\nupdated: ' + at in record.read_text()) == (state == 'done'), 'history: it refreshes the time, unless the task is closed, at ' + time)
    def instant(value):
        return datetime.strptime(value, '%Y-%m-%dT%H:%M:%S%z')

    sections(t)
    minutes = Counter()
    for (a, state, _), (b, _, _) in zip(events(), events()[1:]):
        minutes[state] += (instant(b) - instant(a)).total_seconds() / 60
    t.expect(minutes == {'pending': 15, 'in-progress': 75, 'blocked': 30, 'paused': 15} and sum(minutes.values()) == 135,
             'history: reconstructs elapsed time by state, not labour', minutes)
    t.expect(reject('create', 'pending', 'Second task') and reject('set', 'wrong', 'Bad state')
             and reject('set', 'paused', ' ') and reject('set', 'blocked', 'one\n## Two'), 'history: bad input cannot overwrite a task')
    text = record.read_text().replace('{{TITLE}}', 'Check totals') + '\n## Notes\n\nRelated PR: [#9](https://github.com/o/r/pull/9)\n'
    record.write_text(text)
    url = 'https://github.com/o/r/pull/42'
    link = 'PR: [#42](' + url + ')'
    t.expect(call('pr', url).rc == 0 and record.read_text() == text.replace('# Check totals', '# Check totals\n\n' + link),
             'history: canonical PR near title preserves related links and completion')
    linked = record.read_bytes()
    t.expect(call('pr', url).rc == 0 and record.read_bytes() == linked and events() == expected,
             'history: resuming the same PR is idempotent')
    t.expect(reject('pr', 'https://github.com/o/r/pull/9') and reject('pr', '42') and reject('pr', url + '?token=x'),
             'history: refuses conflicting links and noncanonical inputs')
    t.expect(reject('set', 'in-progress', 'Accidental reopen'), 'history: a finished record stays closed')
    for waiting in ('blocked', 'paused'):
        record = Path(t.path(waiting + '.md'))
        t.expect(call('create', 'in-progress', 'Started').rc == 0 and call('set', waiting, 'Waiting').rc == 0,
                 'history: entered ' + waiting)
        t.expect(reject('set', 'done', 'Verified'), 'history: cannot silently finish from ' + waiting)
        t.expect(call('set', 'in-progress', 'Resumed').rc == 0 and call('set', 'done', 'Verified').rc == 0
                 and [state for _, state, _ in events()] == ['in-progress', waiting, 'in-progress', 'done'],
                 'history: completion preserves resumption from ' + waiting)
    record = Path(t.path('legacy.md'))
    for declaration in ('pr: 42 (' + url + ')', 'pr: ' + url, 'PR: ' + url):
        front, body = (declaration + '\n', '') if declaration.startswith('pr:') else ('', declaration + '\n')
        record.write_text('---\nstatus: paused\n' + front + '---\n# Legacy\n\n' + body + 'Related PR: #9\n')
        t.expect(reject('pr', 'https://github.com/o/r/pull/9'), 'history: never replace ' + declaration)
        t.expect(call('pr', url).rc == 0 and record.read_text().count(url) == 1 and link in record.read_text()
                 and 'Related PR: #9' in record.read_text() and not events(), 'history: one clickable link for ' + declaration)
    delivery = '\n## Delivery\n\n- Pushed `topic`; opened ' + url + ' (draft).\n'
    record.write_text('---\nstatus: in review\npr: ' + url + '\n---\n# Legacy\n' + delivery)
    t.expect(call('pr', url).rc == 0 and record.read_text() == '---\nstatus: in review\n---\n# Legacy\n\n' + link + '\n' + delivery,
             'history: preserve live delivery evidence when moving a bare front-matter URL')
    for label in ('- PR: ', '**PR:** ', 'PR #9: '):
        record.write_text('---\nstatus: paused\n---\n# Legacy\n\n' + label + 'https://github.com/o/r/pull/9\n')
        t.expect(reject('pr', url), 'history: refuse a competing primary link labelled ' + label)
    for front, body in (('pr : 9 (https://github.com/o/r/pull/9)\n', ''),
                        ('', '  PR: [#9](https://github.com/o/r/pull/9)\n'),
                        ('', 'PR : https://github.com/o/r/pull/9\n')):
        record.write_text('---\nstatus: paused\n' + front + '---\n# Legacy\n\n' + body)
        t.expect(reject('pr', url), 'history: ambiguous PR label leaves record untouched: ' + (front or body).strip())
    record.write_text('---\nstatus: blocked\npr: 9 (' + url + ')\n---\n# Wrong number\n')
    t.expect(reject('pr', url), 'history: mismatched legacy number and URL remain untouched')
    record.write_text('---\nstatus: blocked\nbranch: topic\n---\n# Legacy\n\nstatus: prose\n')
    record.chmod(0o640)
    original = record.read_bytes()
    t.expect(call('set', 'blocked', 'Still waiting').rc == 0 and record.read_bytes() == original.replace(
        b'status: blocked\nbranch: topic\n', b'branch: topic\nstatus: blocked\nupdated: 2026-01-03T12:00:00+0000\n'),
             'history: no fabricated legacy start or blocked time')
    t.expect(call('set', 'in-progress', 'Resolved').rc == 0 and len(events()) == 1 and 'created:' not in record.read_text()
             and 'branch: topic' in record.read_text() and 'status: prose' in record.read_text(), 'history: first known transition only')
    t.expect(record.stat().st_mode & 0o777 == 0o640, 'history: preserves existing record permissions')
    # A second editor saves after snapshot but before publication.
    race = write(t.path('race', 'date'), '#!/bin/sh\necho newer >> "$TARGET"\nexec /bin/date "$@"\n', 0o755)
    original = record.read_bytes()
    conflict = t.bash(script, 'set', str(record), 'done', 'Verified', path=[str(Path(race).parent)], env={'TARGET': str(record)})
    t.expect(conflict.rc != 0 and 'record changed' in conflict.err and record.read_bytes() == original + b'newer\n',
             'history: refuses publication after a competing edit')
    record.write_text('---\nstatus: pending\nstatus: done\n---\n# Ambiguous\n')
    t.expect(reject('set', 'done', 'Verified'), 'history: ambiguous metadata refused')
    record.write_text('---\nstatus: pending\n# No closing delimiter\n')
    t.expect(reject('set', 'blocked', 'Waiting'), 'history: incomplete record not rewritten')
    record = Path(t.path('started.md'))
    reason = r'Ready: A&B \n'
    cycle = [('in-progress', reason), ('blocked', 'First'), ('in-progress', 'Midnight'), ('blocked', 'Second'), ('cancelled', 'Withdrawn')]
    times = ['2026-01-02T23:40:00+1100', '2026-01-02T23:50:00+1100', '2026-01-03T00:10:00+1000',
             '2026-01-03T00:30:00+1000', '2026-01-03T01:00:00+1000']
    results = [call('set' if i else 'create', *pair, at=times[i]) for i, pair in enumerate(cycle)]
    t.expect(all(r.rc == 0 for r in results) and events() == [(at, *pair) for at, pair in zip(times, cycle)],
             'history: immediate start, repeated blocks, offset change and cancellation without completion')
    t.expect((instant(events()[2][0]) - instant(events()[1][0])).total_seconds() == 4800,
             'history: midnight wait includes the offset change')
    folder = Path(t.path('linked'))
    folder.symlink_to(record.parent, target_is_directory=True)
    t.expect(reject('set', 'done', 'Not completed'), 'history: cannot complete a cancelled task')
    live = Path(t.path('clock.md'))
    real = t.run(['/bin/bash', script, 'create', str(live), 'pending', 'Queued'])
    t.expect(real.rc == 0 and instant(next(line.split()[1] for line in live.read_text().splitlines()
             if line.startswith('created: '))).utcoffset() is not None, 'history: system Bash and date provide a UTC offset')
    other = record
    record = folder / 'new.md'
    t.expect(call('create', 'pending', 'Wrong project').rc != 0 and not record.exists(),
             'history: refuses a symlinked tasks folder')
    record = Path(t.path('alias.md'))
    record.symlink_to(other)
    t.expect(reject('set', 'done', 'Wrong file'), 'history: no symlink rewrite')
    record = other
    Path(str(record) + '.record-lock').mkdir()
    t.expect(reject('set', 'paused', 'Busy'), 'history: another writer retains ownership')

    # create fills branch and as-of-commit from the task's checkout; agents never type them.
    marker = Path(t.path('git-used'))
    marker.unlink(missing_ok=True)
    outside = Path(t.path('nogit', 'tasks', 'none.md'))
    outside.parent.parent.mkdir(parents=True, exist_ok=True)
    r = t.bash(script, 'create', str(outside), 'pending', 'Queued', path=[str(Path(clock).parent)], env={'CLOCK': '2026-01-04T09:00:00+0000'})
    text = outside.read_text() if outside.exists() else ''
    t.expect(r.rc == 0 and '\nbranch: none\nas-of-commit: none\n' in text and '{{' not in text.split('---')[1],
             'fields: a failing or absent Git gives none, never a guess', r.err)
    t.expect(marker.exists(), 'fields: create asked Git (the stub failed)')
    marker.unlink()
    record = outside
    t.expect(call('set', 'in-progress', 'Started').rc == 0 and '\nbranch: none\nas-of-commit: none\n' in outside.read_text(),
             'fields: a status change without a checkout leaves the fields')
    marker.unlink(missing_ok=True)
    t.expect(call('pr', 'https://github.com/o/r/pull/7').rc == 0 and not marker.exists(), 'fields: linking a PR never reads Git')
    repo = Path(t.path('checkout'))
    t.run(['git', 'init', '-q', '-b', 'topic/x', str(repo)])
    t.run(['git', '-C', str(repo), '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'one'])
    head = t.run(['git', '-C', str(repo), 'rev-parse', '--short', 'HEAD']).out.strip()
    vault = Path(t.path('vault'))
    t.run(['git', 'init', '-q', str(vault)])
    def made(name, cwd):
        f = vault / 'tasks' / name
        res = t.run(['bash', script, 'create', str(f), 'in-progress', 'Started'], cwd=str(cwd))
        return res, (f.read_text() if f.exists() else '')
    res, text = made('clean.md', repo)
    t.expect(res.rc == 0 and '\nbranch: topic/x\nas-of-commit: ' + head + '\n' in text, 'fields: real branch and short HEAD', res.err + text[:200])
    write(str(repo / 'new.txt'), 'x')
    res, text = made('dirty.md', repo)
    t.expect(res.rc == 0 and '\nas-of-commit: ' + head + '+uncommitted\n' in text, 'fields: a dirty tree is marked', text[:200])
    res, text = made('in-vault.md', vault)
    t.expect(res.rc == 0 and '\nbranch: none\nas-of-commit: none\n' in text, 'fields: the Agent Vault is not the task checkout', text[:200])
    git = lambda *a, cwd=repo: t.run(['git', '-C', str(cwd), '-c', 'user.name=t', '-c', 'user.email=t@t', *a])
    (repo / 'new.txt').unlink()
    res = t.run(['bash', script, 'create', str(vault / 'tasks' / 'env.md'), 'pending', 'Queued'], cwd=str(repo),
                env={'GIT_DIR': str(repo / '.git'), 'GIT_WORK_TREE': str(repo)})
    t.expect(res.rc == 0 and '\nbranch: topic/x\n' in (vault / 'tasks' / 'env.md').read_text(),
             'fields: inherited GIT_DIR does not hide the checkout', res.err)
    git('commit', '-q', '--allow-empty', '-m', 'v', cwd=vault)
    linked = Path(t.path('vault-linked'))
    git('worktree', 'add', '-q', '-b', 'side', str(linked), cwd=vault)
    res, text = made('linked.md', linked)
    t.expect(res.rc == 0 and '\nbranch: none\nas-of-commit: none\n' in text, 'fields: a linked worktree of the Agent Vault is still the vault', text[:200])
    plain = repo / '.vault' / 'tasks' / 'plain.md'
    write(str(repo / '.gitignore'), '.vault/\n')
    git('add', '.gitignore'); git('commit', '-q', '-m', 'ignore')
    head = git('rev-parse', '--short', 'HEAD').out.strip()
    (repo / '.vault').mkdir()
    res = t.run(['bash', script, 'create', str(plain), 'in-progress', 'Started'], cwd=str(repo))
    t.expect(res.rc == 0 and '\nbranch: topic/x\nas-of-commit: ' + head + '\n' in plain.read_text(),
             'fields: a plain vault folder the project ignores does not hide the checkout', res.err + plain.read_text()[:200])
    git('checkout', '-q', '-b', 'feature'); git('commit', '-q', '--allow-empty', '-m', 'two')
    later = git('rev-parse', '--short', 'HEAD').out.strip()
    res = t.run(['bash', script, 'set', str(plain), 'blocked', 'Waiting'], cwd=str(repo))
    t.expect(res.rc == 0 and '\nbranch: feature\nas-of-commit: ' + later + '\n' in plain.read_text(),
             'fields: a status change refreshes branch and commit from the same repository', res.err)
    before = plain.read_text()
    git('checkout', '-q', '-b', 'task/y'); git('commit', '-q', '--allow-empty', '-m', 'three')
    newer = git('rev-parse', '--short', 'HEAD').out.strip()
    res = t.run(['bash', script, 'set', str(plain), 'blocked', 'Waiting still'], cwd=str(repo))
    text = plain.read_text()
    t.expect(res.rc == 0 and '\nbranch: task/y\nas-of-commit: ' + newer + '\n' in text and text.split('\n---\n')[1] == before.split('\n---\n')[1],
             'fields: the same status again refreshes them and changes nothing else', res.err + text[:200])
    git('checkout', '-q', 'feature')
    plain.write_text(before)
    other = Path(t.path('other'))
    t.run(['git', 'init', '-q', '-b', 'elsewhere', str(other)]); git('commit', '-q', '--allow-empty', '-m', 'o', cwd=other)
    res = t.run(['bash', script, 'set', str(plain), 'in-progress', 'Resumed'], cwd=str(other))
    t.expect(res.rc == 0 and '\nbranch: feature\nas-of-commit: ' + later + '\n' in plain.read_text(),
             'fields: another repository never overwrites them', res.err)
    git('checkout', '-q', '--detach')
    res, text = made('detached.md', repo)
    t.expect(res.rc == 0 and '\nbranch: none\nas-of-commit: ' + later + '\n' in text, 'fields: detached HEAD has no branch', text[:200])

    # One call creates a complete record; values verbatim; a missing one keeps its placeholder.
    full = vault / 'tasks' / 'full.md'
    objective = 'User: "fix the $PATH bug" & `run` it\\n\nsecond line'
    res = t.run(['bash', script, 'create', str(full), 'in-progress', 'Started', '--title', 'Fix #42: $HOME',
                 '--objective', objective, '--acceptance', '- tests pass\n- docs updated', '--next', 'Write the failing test'], cwd=str(vault))
    text = full.read_text() if full.exists() else ''
    t.expect(res.rc == 0 and '\n# Fix #42: $HOME\n' in text and '\n## Objective\n\n' + objective + '\n\n## Acceptance\n\n- tests pass\n- docs updated\n' in text
             and '\n## Next action\n\nWrite the failing test\n' in text and not any('## ' + s in text for s in ('Context', 'Findings', 'Running', 'Decisions')) and '{{' not in text and text.count('## Status history') == 1,
             'one call: title, objective, acceptance and next action land verbatim; no placeholder sections written', res.err + text[:400])
    part = vault / 'tasks' / 'part.md'
    res = t.run(['bash', script, 'create', str(part), 'pending', 'Queued', '--objective', 'Only this'], cwd=str(vault))
    text = part.read_text() if part.exists() else ''
    t.expect(res.rc == 0 and 'Only this' in text and '# {{TITLE}}' in text and '- {{Observable condition that means done.}}' in text,
             'one call: a missing value keeps its placeholder', res.err)
    for bad in (['--next', 'x\n## Status history'], ['--title', 'a\nb'], ['--bogus', 'x'], ['--title'], ['--objective', 'bell\x07'],
                ['--objective', 'one', '--objective', 'two'], ['--objective', '--next', 'x']):
        f = vault / 'tasks' / 'bad.md'
        res = t.run(['bash', script, 'create', str(f), 'pending', 'Queued', *bad], cwd=str(vault))
        t.expect(res.rc != 0 and not f.exists(), 'one call: refuses ' + repr(bad)[:40], res.err)
    # Legitimate Markdown and code stay verbatim, and later status changes and PR linking still work.
    life = vault / 'tasks' / 'life.md'
    body = '```sh\n# Install dependencies\npip install x\n```\n---\n## Subsection\n- PR: approved by the reviewer'
    res = t.run(['bash', script, 'create', str(life), 'in-progress', 'Started', '--next', 'Review', '--acceptance', body], cwd=str(vault))
    url = 'https://github.com/o/r/pull/5'
    ok = res.rc == 0 and body in life.read_text()
    res2 = t.run(['bash', script, 'set', str(life), 'blocked', 'Waiting'], cwd=str(vault))
    res3 = t.run(['bash', script, 'pr', str(life), url], cwd=str(vault))
    text = life.read_text()
    t.expect(ok and res2.rc == 0 and res3.rc == 0 and body in text and text.count('PR: [#5](' + url + ')') == 1
             and [m for m in re.findall(r'^- \S+ ([a-z-]+) — ', text, re.M)] == ['in-progress', 'blocked'],
             'one call: code, --- and section text survive; set and pr work on the record afterwards', res.err + res2.err + res3.err)

    # Resuming a task another session set in progress minutes ago warns (to stderr) and changes nothing else.
    busy = vault / 'tasks' / 'busy.md'
    t.run(['bash', script, 'create', str(busy), 'in-progress', 'Started'], cwd=str(vault))
    undated = lambda: re.sub(r'(?m)^updated: .*$', 'updated:', busy.read_text())  # the clock may tick between the calls
    before = undated()
    res = t.run(['bash', script, 'set', str(busy), 'in-progress', 'Resumed'], cwd=str(vault))
    t.expect(res.rc == 0 and 'already in progress' in res.err and undated() == before,
             'ownership: a recent in-progress task warns a second session', res.err)
    # A checkpoint, with a new commit or branch to record, is the session's own: no warning.
    own = vault / 'tasks' / 'own.md'
    git('checkout', '-q', 'feature')
    said = []
    t.run(['bash', script, 'create', str(own), 'in-progress', 'Started'], cwd=str(repo))
    for step in ((), ('commit', '-q', '--allow-empty', '-m', 'four'), ('checkout', '-q', '-b', 'task/z'), ()):
        if step:
            git(*step)
        said.append('already in progress' in t.run(['bash', script, 'set', str(own), 'in-progress', 'Checkpoint'], cwd=str(repo)).err)
    t.expect(said == [True, False, False, True], 'ownership: a checkpoint after a commit or a new branch does not warn; nothing new still does', said)
    os.utime(busy, (1, 1))
    res = t.run(['bash', script, 'set', str(busy), 'in-progress', 'Resumed later'], cwd=str(vault))
    t.expect(res.rc == 0 and 'already in progress' not in res.err, 'ownership: an old in-progress task resumes quietly', res.err)

    # A record created outside Git gets branch and commit at its next status change from the registered repository.
    proj = Path(t.path('vault3', 'greeter'))
    (proj / 'tasks').mkdir(parents=True)
    common = t.run(['git', '-C', str(repo), 'rev-parse', '--path-format=absolute', '--git-common-dir']).out.strip()
    first = t.run(['git', '-C', str(repo), 'rev-list', '--max-parents=0', 'HEAD']).out.split()[0]
    (proj / 'CONTEXT.md').write_text('---\nrepo: ' + common + '\nrepo-root: ' + first + '\n---\n# greeter\n')
    rec = proj / 'tasks' / 'later.md'
    t.run(['bash', script, 'create', str(rec), 'pending', 'Queued'], cwd=t.path('nogit'))
    t.expect('\nbranch: none\nas-of-commit: none\n' in rec.read_text(), 'fields: created outside Git with none')
    git('checkout', '-q', 'feature')
    head = git('rev-parse', '--short', 'HEAD').out.strip()
    res = t.run(['bash', script, 'set', str(rec), 'in-progress', 'Started'], cwd=str(repo))
    t.expect(res.rc == 0 and '\nbranch: feature\nas-of-commit: ' + head in rec.read_text(),
             'fields: none is filled from the registered repository at the next status change', res.err + rec.read_text()[:200])
    rec2 = proj / 'tasks' / 'other.md'
    t.run(['bash', script, 'create', str(rec2), 'pending', 'Queued'], cwd=t.path('nogit'))
    res = t.run(['bash', script, 'set', str(rec2), 'in-progress', 'Started'], cwd=str(other))
    t.expect(res.rc == 0 and '\nbranch: none\nas-of-commit: none\n' in rec2.read_text(),
             'fields: an unregistered repository never fills them', rec2.read_text()[:200])
    # A record from before the first commit gets its commit at the next status change on that branch.
    fresh = Path(t.path('fresh'))
    t.run(['git', 'init', '-q', '-b', 'main', str(fresh)])
    fproj = Path(t.path('vault4', 'fresh'))
    (fproj / 'tasks').mkdir(parents=True)
    first_rec = fproj / 'tasks' / 'first.md'
    t.run(['bash', script, 'create', str(first_rec), 'in-progress', 'Started'], cwd=str(fresh))
    begun = first_rec.read_text()
    git('commit', '-q', '--allow-empty', '-m', 'first', cwd=fresh)
    froot = git('rev-parse', 'HEAD', cwd=fresh).out.strip()
    fgit = t.run(['git', '-C', str(fresh), 'rev-parse', '--path-format=absolute', '--git-common-dir']).out.strip()
    (fproj / 'CONTEXT.md').write_text('---\nrepo: ' + fgit + '\nrepo-root: ' + froot + '\n---\n# fresh\n')
    res = t.run(['bash', script, 'set', str(first_rec), 'in-progress', 'Skeleton committed'], cwd=str(fresh))
    t.expect('\nbranch: main\nas-of-commit: none\n' in begun and '\nbranch: main\nas-of-commit: ' + froot[:7] in first_rec.read_text(),
             'fields: a record from before the first commit gets it at the next status change', res.err + first_rec.read_text()[:200])
    # The recorded commit is gone (squash merge, then a fresh clone): the registered repository still refreshes, another one says so.
    lost = '\nbranch: old\nas-of-commit: deadbee\n'
    stale = proj / 'tasks' / 'stale.md'
    stale.write_text('---' + lost + 'status: paused\n---\n# Stale\n')
    res = t.run(['bash', script, 'set', str(stale), 'in-progress', 'Resumed'], cwd=str(other))
    t.expect(res.rc == 0 and lost in stale.read_text() and 'deadbee' in res.err and 'not refreshed' in res.err,
             'fields: a recorded commit this repository lacks is left alone, and said', res.err)
    res = t.run(['bash', script, 'set', str(stale), 'paused', 'Waiting'], cwd=str(repo))
    t.expect(res.rc == 0 and '\nbranch: feature\nas-of-commit: ' + head in stale.read_text() and 'not refreshed' not in res.err,
             'fields: a lost commit is replaced from the registered repository', res.err + stale.read_text()[:200])
    # Review regressions: a half-filled record is not overwritten; an unclosed or relative registration does not count.
    half = proj / 'tasks' / 'half.md'
    half.write_text('---\nstatus: pending\nbranch: topic/x\nas-of-commit: none\n---\n# Half\n')
    t.run(['bash', script, 'set', str(half), 'in-progress', 'Started'], cwd=str(repo))
    t.expect('\nbranch: topic/x\nas-of-commit: none\n' in half.read_text(), 'fields: a record with a branch but no commit is left alone', half.read_text()[:150])
    for ctx in ('---\nrepo: ' + common + '\n# no closing line\n', '---\nrepo: .git\n---\n'):
        (proj / 'CONTEXT.md').write_text(ctx)
        loose = proj / 'tasks' / 'loose.md'
        loose.unlink(missing_ok=True)
        t.run(['bash', script, 'create', str(loose), 'pending', 'Queued'], cwd=t.path('nogit'))
        t.run(['bash', script, 'set', str(loose), 'in-progress', 'Started'], cwd=str(repo))
        t.expect('\nbranch: none\nas-of-commit: none\n' in loose.read_text(), 'fields: invalid registration does not fill: ' + ctx[:24].replace('\n', ' '))
    future = vault / 'tasks' / 'future.md'
    t.run(['bash', script, 'create', str(future), 'in-progress', 'Started'], cwd=str(vault))
    os.utime(future, (4102444800, 4102444800))
    res = t.run(['bash', script, 'set', str(future), 'in-progress', 'Resumed'], cwd=str(vault))
    t.expect('already in progress' not in res.err, 'ownership: a future modification time gives no warning', res.err)
    # Identity: a registration whose first commit is not this repository's does not fill the fields.
    (proj / 'CONTEXT.md').write_text('---\nrepo: ' + common + '\nrepo-root: ' + 'f' * 40 + '\n---\n# greeter\n')
    wrong = proj / 'tasks' / 'wrong-root.md'
    t.run(['bash', script, 'create', str(wrong), 'pending', 'Queued'], cwd=t.path('nogit'))
    t.run(['bash', script, 'set', str(wrong), 'in-progress', 'Started'], cwd=str(repo))
    t.expect('\nbranch: none\nas-of-commit: none\n' in wrong.read_text(), 'fields: a registration with another first commit does not fill them', wrong.read_text()[:150])
    # Entering blocked writes the reason under Blockers; nothing else in the section is ever removed (the agent updates it on resume).
    def sec(text, name):
        m = re.search(r'^## ' + name + r'\n(.*?)(?=^## |\Z)', text, re.M | re.S)
        return m.group(1).strip() if m else None
    blk = vault / 'tasks' / 'blk.md'
    t.run(['bash', script, 'create', str(blk), 'in-progress', 'Started', '--title', 'Dry run'], cwd=str(vault))
    t.run(['bash', script, 'set', str(blk), 'blocked', 'Needs de/ja texts from localisation'], cwd=str(vault))
    text = blk.read_text()
    t.expect(sec(text, 'Blockers') == '- Needs de/ja texts from localisation' and text.count('## Blockers') == 1
             and 'blocked — Needs de/ja texts from localisation' in text, 'blockers: blocked writes the reason under Blockers', text[-400:])
    t.run(['bash', script, 'set', str(blk), 'paused', 'User pause'], cwd=str(vault))
    t.expect(sec(blk.read_text(), 'Blockers') == '- Needs de/ja texts from localisation', 'blockers: a pause keeps them')
    t.run(['bash', script, 'set', str(blk), 'blocked', 'Still waiting'], cwd=str(vault))
    again = t.run(['bash', script, 'set', str(blk), 'blocked', 'Needs sign-off'], cwd=str(vault))
    t.expect(again.rc == 0 and 'already blocked' in again.err and 'under Blockers' in again.err and 'sign-off' not in blk.read_text(),
             'blockers: a new reason on a blocked task is not dropped silently', again.err)
    blk.write_text(blk.read_text().replace('status: blocked', 'status:  blocked '))
    loose = t.run(['bash', script, 'set', str(blk), 'blocked', 'Needs sign-off'], cwd=str(vault))
    t.expect(loose.rc == 0 and 'already blocked' in loose.err and not list(blk.parent.glob('*lock*')), 'blockers: said for a loosely written status too', loose.err)
    t.run(['bash', script, 'set', str(blk), 'in-progress', 'Texts arrived'], cwd=str(vault))
    text = blk.read_text()
    t.expect(sec(text, 'Blockers') == '- Needs de/ja texts from localisation\n- Still waiting' and '\nstatus: in-progress\n' in text,
             'blockers: blocking again adds the new reason; resuming leaves the section to the agent', text[-500:])
    own = vault / 'tasks' / 'own.md'
    own.write_text('---\nstatus: in-progress\n---\n# Own\n\n## Next action\n\nAsk.\n\n## Status history\n\n- 2026-01-01T00:00:00+0000 in-progress — x\n\n## Blockers\n\n- Waiting for the API key\n')
    t.run(['bash', script, 'set', str(own), 'blocked', 'Sign-off missing'], cwd=str(vault))
    text = own.read_text()
    t.expect(sec(text, 'Blockers') == '- Waiting for the API key\n- Sign-off missing' and text.count('## Blockers') == 1
             and 'blocked — Sign-off missing' in sec(text, 'Status history'), 'blockers: kept after the history, existing ones kept', text)
    bare = vault / 'tasks' / 'bare.md'
    bare.write_text('---\nstatus: in-progress\n---\n# Bare\n\n## Next action\n\nAsk.\n')
    t.run(['bash', script, 'set', str(bare), 'blocked', 'No access'], cwd=str(vault))
    text = bare.read_text()
    t.expect(sec(text, 'Blockers') == '- No access' and text.index('## Blockers') < text.index('## Status history'),
             'blockers: a record without the section gets one', text)
    # A fenced example of the heading is text; a duplicate real section is refused; a pause then resume clears too.
    fen = vault / 'tasks' / 'fence.md'
    body = '---\nstatus: in-progress\n---\n# Fence\n\n## Objective\n\nKeep this example:\n\n```md\n## Blockers\n\nexample text\n```\n\nRequirement A.\n\n## Blockers\n\nNone.\n'
    fen.write_text(body)
    t.run(['bash', script, 'set', str(fen), 'blocked', 'No key'], cwd=str(vault))
    t.run(['bash', script, 'set', str(fen), 'in-progress', 'Key arrived'], cwd=str(vault))
    text = fen.read_text()
    t.expect('```md\n## Blockers\n\nexample text\n```\n\nRequirement A.' in text and text.count('\n## Blockers\n\n- No key\n') == 1,
             'blockers: a fenced example heading and the text after it survive', text)
    dup = vault / 'tasks' / 'dup.md'
    dup.write_text('---\nstatus: in-progress\n---\n# Dup\n\n## Blockers\n\nNone.\n\n## Objective\n\n## Blockers\n\nRequirement B.\n')
    before = dup.read_bytes()
    res = t.run(['bash', script, 'set', str(dup), 'blocked', 'No key'], cwd=str(vault))
    t.expect(res.rc != 0 and dup.read_bytes() == before and 'duplicate Blockers' in res.err, 'blockers: duplicate sections refused, record untouched', res.err)
    pz = vault / 'tasks' / 'pz.md'
    t.run(['bash', script, 'create', str(pz), 'in-progress', 'Started'], cwd=str(vault))
    for st, why in (('blocked', 'No access'), ('paused', 'Holiday'), ('in-progress', 'Back'), ('done', 'Verified')):
        t.run(['bash', script, 'set', str(pz), st, why], cwd=str(vault))
    t.expect(sec(pz.read_text(), 'Blockers') == '- No access', 'blockers: later status changes never remove a blocker')
    # Nested fences: a shorter inner fence does not close a longer outer one, so the Objective after it survives.
    nest = vault / 'tasks' / 'nest.md'
    nest.write_text('---\nstatus: in-progress\n---\n# Nest\n\n## Blockers\n\nNone.\n\n````markdown\n```\n````\n\n## Objective\n\nRequirement A.\n')
    t.run(['bash', script, 'set', str(nest), 'blocked', 'No key'], cwd=str(vault))
    before = nest.read_text()
    res = t.run(['bash', script, 'set', str(nest), 'in-progress', 'Key arrived'], cwd=str(vault))
    t.expect('## Objective\n\nRequirement A.' in nest.read_text() and (res.rc != 0 or '````markdown\n```\n````' in nest.read_text()),
             'blockers: nested fences never lose the following section', res.err + nest.read_text())
    odd = vault / 'tasks' / 'odd.md'
    odd.write_text('---\nstatus: blocked\n---\n# Odd\n\n## Blockers\n\nWaiting on legal; see the thread.\n\nRequirement C.\n')
    before = odd.read_bytes()
    res = t.run(['bash', script, 'set', str(odd), 'in-progress', 'Cleared'], cwd=str(vault))
    text = odd.read_text()
    t.expect(res.rc == 0 and 'Waiting on legal; see the thread.\n\nRequirement C.' in text and '\nstatus: in-progress\n' in text,
             'blockers: prose in the section is kept as written', res.err + text)
    # Indented text after the section, or any line it did not write, is never removed on resume.
    ind = vault / 'tasks' / 'indent.md'
    ind.write_text('---\nstatus: in-progress\n---\n# Indent\n\n## Blockers\n\nNone.\n\n  ## Objective\n\n  Requirement A.\n')
    t.run(['bash', script, 'set', str(ind), 'blocked', 'No key'], cwd=str(vault))
    res = t.run(['bash', script, 'set', str(ind), 'in-progress', 'Key arrived'], cwd=str(vault))
    t.expect('  ## Objective\n\n  Requirement A.' in ind.read_text(), 'blockers: indented content after the section survives', res.err + ind.read_text())
    mine = vault / 'tasks' / 'mine.md'
    t.run(['bash', script, 'create', str(mine), 'in-progress', 'Started'], cwd=str(vault))
    t.run(['bash', script, 'set', str(mine), 'blocked', 'No key'], cwd=str(vault))
    mine.write_text(mine.read_text().replace('- No key\n', '- No key\n- Legal sign-off too\n'))
    res = t.run(['bash', script, 'set', str(mine), 'in-progress', 'Key arrived'], cwd=str(vault))
    t.expect('- Legal sign-off too' in mine.read_text(), 'blockers: a blocker the agent added by hand is kept on resume', res.err)
    # Only the status history's own blocked events count: a look-alike line elsewhere does not let a reset remove text.
    look = vault / 'tasks' / 'look.md'
    look.write_text('---\nstatus: in-progress\n---\n# Look\n\n## Notes\n\n- Example blocked — Legal sign-off\n\n## Blockers\n\n- Legal sign-off\n\n## Status history\n\n```\n- 2026-01-01T00:00:00+0000 blocked — Legal sign-off\n```\n')
    t.run(['bash', script, 'set', str(look), 'paused', 'Taking a break'], cwd=str(vault))
    t.run(['bash', script, 'set', str(look), 'in-progress', 'Resuming'], cwd=str(vault))
    t.expect(re.search(r'## Blockers\n\n- Legal sign-off\n', look.read_text()) is not None, 'blockers: look-alike events outside the history do not count', look.read_text())
    h1 = vault / 'tasks' / 'h1.md'
    h1.write_text('---\nstatus: paused\n---\n# H1\n\n## Blockers\n\n- Legal sign-off\n\n## Status history\n\n- 2026-01-01T00:00:00+0000 paused — Waiting\n\n# Notes\n\n- 2026-01-01T00:00:00+0000 blocked — Legal sign-off\n')
    t.run(['bash', script, 'set', str(h1), 'in-progress', 'Resuming'], cwd=str(vault))
    t.expect(re.search(r'## Blockers\n\n- Legal sign-off\n', h1.read_text()) is not None, 'blockers: the history ends at any top-level heading', h1.read_text())
    # Entering blocked replaces only a lone "None."; other text in the section stays verbatim.
    keep = vault / 'tasks' / 'keep.md'
    keep.write_text('---\nstatus: in-progress\n---\n# Keep\n\n## Blockers\n\nNone.\nAlso see notes.\n\n## Next action\n\nAsk.\n')
    t.run(['bash', script, 'set', str(keep), 'blocked', 'No key'], cwd=str(vault))
    t.expect(sec(keep.read_text(), 'Blockers') == 'None.\nAlso see notes.\n- No key', 'blockers: only a lone None. is replaced', keep.read_text())
    code = vault / 'tasks' / 'code.md'
    code.write_text('---\nstatus: in-progress\n---\n# Code\n\n## Blockers\n\n    ## Status history\n\n## Status history\n\n- 2026-01-01T00:00:00+0000 in-progress — x\n')
    t.run(['bash', script, 'set', str(code), 'blocked', 'No key'], cwd=str(vault))
    res = t.run(['bash', script, 'set', str(code), 'in-progress', 'Back'], cwd=str(vault))
    t.expect(res.rc == 0 and '## Blockers\n\n    ## Status history\n- No key\n' in code.read_text(), 'blockers: existing text kept verbatim, indentation included', res.err + code.read_text())
    # A Status history heading inside a code block is text: neither moved out of the block nor used as the history.
    hf = vault / 'tasks' / 'history-fence.md'
    block = '## Blockers\n\n```text\n## Status history\n```\n'
    hf.write_text('---\nstatus: in-progress\n---\n# HF\n\n' + block + '\n## Next action\n\nAsk.\n')
    t.run(['bash', script, 'set', str(hf), 'blocked', 'No key'], cwd=str(vault))
    res = t.run(['bash', script, 'set', str(hf), 'in-progress', 'Back'], cwd=str(vault))
    text = hf.read_text()
    t.expect(res.rc == 0 and block + '- No key\n\n## Next action\n\nAsk.\n' in text and text.count('\n## Status history\n') == 2
             and text.rstrip().endswith('in-progress — Back'), 'history: a heading inside a code block stays in place and is not the history', res.err + text)
    hf.write_text('---\nstatus: in-progress\n---\n# HF\n\n```text\nnever closed\n')
    before = hf.read_bytes()
    res = t.run(['bash', script, 'set', str(hf), 'blocked', 'No key'], cwd=str(vault))
    t.expect(res.rc != 0 and hf.read_bytes() == before and 'unclosed code block' in res.err, 'history: an unclosed code block is refused, record untouched', res.err)
    # A PR line inside a code block is an example: linking the task's PR leaves it in place.
    pf = vault / 'tasks' / 'pr-fence.md'
    pf.write_text('---\nstatus: in-progress\n---\n# PF\n\n```text\nPR: https://github.com/o/r/pull/42\n```\n\n## Next action\n\nAsk.\n')
    for _ in range(2):
        res = t.run(['bash', script, 'pr', str(pf), 'https://github.com/o/r/pull/42'], cwd=str(vault))
    t.expect(res.rc == 0 and '```text\nPR: https://github.com/o/r/pull/42\n```\n' in pf.read_text() and pf.read_text().count('PR: [#42]') == 1,
             'pr: a PR line inside a code block stays in place', res.err + pf.read_text())


SECTIONED = """---
status: in-progress
branch: none
as-of-commit: none
updated: x
---
# T

## Objective

Do it: `status: done` is text here.

```
## Evidence
```

## Evidence

| Check | Result | Commit |
|---|---|---|
| old | pass | abc |

## Next action

Old step
over two lines

## Blockers

None.

## Status history

- 2026-01-01T00:00:00+0000 in-progress — Started
"""


def sections(t: Section) -> None:
    """set writes findings, decisions, evidence and the next action where they belong, in the call that changes the status."""
    script = t.root + '/skills/vial-task/scripts/record.sh'
    rec = Path(t.path('sections', 'tasks', 'a.md'))
    rec.parent.mkdir(parents=True)

    def put(*args, text=None):
        if text is not None:
            rec.write_text(text)
        return t.run(['bash', script, 'set', str(rec), *args], cwd=t.path('sections'))

    odd = "- Root cause: `a` & 'b' \\n %s $HOME \\1 *x*"
    got = put('done', 'Verified', '--finding', odd, '--decision', '- Keep both', '--evidence', '- tests: 4 OK (abc)\n- old code: fails', '--next', 'None.', text=SECTIONED)
    text = rec.read_text()
    heads = re.findall(r'^## (.+)$', text, re.M)
    t.expect(got.rc == 0 and heads == ['Objective', 'Evidence', 'Findings', 'Decisions', 'Evidence', 'Next action', 'Blockers', 'Status history'],
             'sections: missing ones are added in the template order, a heading in a code block is text', (got.err, heads))
    t.expect('## Findings\n\n' + odd + '\n\n## Decisions\n\n- Keep both\n\n## Evidence\n\n| Check' in text
             and '| old | pass | abc |\n\n- tests: 4 OK (abc)\n- old code: fails\n\n## Next action\n\nNone.\n\n## Blockers' in text,
             'sections: values verbatim; evidence after what is there; the next action replaced', text)
    t.expect('\nstatus: done\n' in text.split('# T')[0], 'sections: the status changes in the same call', text[:120])
    t.expect(text.rstrip().endswith('done — Verified') and 'Old step' not in text and '```\n## Evidence\n```' in text, 'sections: the history stays last, and nothing else is touched', text[-200:])
    before = rec.read_text()
    shut = put('done', 'Again', '--next', 'More')
    t.expect(shut.rc != 0 and 'closed task' in shut.err and rec.read_text() == before, 'sections: a closed record takes nothing', shut.err)
    first = put('in-progress', 'Checkpoint', '--finding', '- one', text=SECTIONED)
    again = put('in-progress', 'Checkpoint', '--finding', '- two', '--next', 'Then this')
    text = rec.read_text()
    t.expect(first.rc == again.rc == 0 and '## Findings\n\n- one\n- two\n\n' in text and text.count('## Findings') == 1 and '\nThen this\n' in text
             and text.count('in-progress — ') == 1, 'sections: a checkpoint adds to the same section and no history line', text)
    stuck = put('blocked', 'No access', '--evidence', '- check: NOT RUN', '--next', 'Ask Kim', text=SECTIONED)
    text = rec.read_text()
    t.expect(stuck.rc == 0 and '## Blockers\n\n- No access\n' in text and '- check: NOT RUN' in text and 'Ask Kim' in text, 'sections: with a blocker too', text[-400:])
    bare = put('in-progress', 'Go', '--evidence', '- x', '--next', 'y', text='---\nstatus: pending\nupdated: x\n---\n# T\n\nBody.\n')
    text = rec.read_text()
    t.expect(bare.rc == 0 and re.findall(r'^## (.+)$', text, re.M) == ['Evidence', 'Next action', 'Status history'], 'sections: an older record without any gets them', text)
    for name, args, needle in (('an unknown option', ['--title', 'x'], 'set FILE'), ('an option twice', ['--next', 'a', '--next', 'b'], 'twice'), ('an empty value', ['--finding', ' '], 'needs a value'),
                               ('a missing value', ['--finding', '--next'], 'needs a value'), ('two options in one argument', ['--finding --decision', 'x'], 'set FILE'), ('a heading', ['--finding', '- a\n## Next action\nx'], 'without #'),
                               ('a code fence', ['--evidence', '```\nx'], 'code fences'), ('a control character', ['--next', 'a\x1b[31m'], 'control characters')):
        r = put('in-progress', 'x', *args, text=SECTIONED)
        t.expect(r.rc != 0 and needle in r.err and rec.read_text() == SECTIONED and not list(rec.parent.glob('*lock*')), 'sections: refuses ' + name + ', changing nothing', r.err)
    broken = SECTIONED.replace('## Evidence\n```\n', '## Evidence\n')
    r = put('in-progress', 'x', '--next', 'y', text=broken)
    t.expect(r.rc != 0 and 'unclosed code block' in r.err and rec.read_text() == broken, 'sections: refuses an unclosed code block', r.err)
    # Replacing the next action takes only its own text; older records keep everything else.
    odd = SECTIONED.replace('over two lines\n', 'over two lines\n\n  ## Decisions\n\n- Must stay\n').replace('## Evidence\n\n|', '## Evidence (abc123)\n\n|') + '\n## Notes\n\nKeep me\n'
    r = put('in-progress', 'x', '--next', 'New step', '--evidence', '- more', text=odd)
    text = rec.read_text()
    t.expect(r.rc == 0 and '- Must stay' in text and 'Keep me' in text and 'Old step' not in text and text.count('## Next action') == 1
             and text.count('New step') == 1 and text.index('- more') < text.index('## Next action\n\nNew step\n') < text.index('  ## Decisions') < text.index('## Status history'), 'sections: only the old next action goes', text)
    # An indented heading is a section too, for adding as for replacing.
    put('in-progress', 'x', '--evidence', '- mine', '--decision', '- d', text=SECTIONED.replace('| old | pass | abc |\n', '| old | pass | abc |\n\n  ## Decisions\n\n- Must stay\n'))
    text = rec.read_text()
    t.expect('| old | pass | abc |\n\n- mine\n\n  ## Decisions\n\n- Must stay\n- d\n\n## Next action' in text and text.count('Decisions') == 1, 'sections: an indented heading counts as one', text)
    # A name that appears first inside a code block is not the section.
    fenced = SECTIONED.replace('## Evidence\n```', '## Findings\n```')
    put('in-progress', 'x', '--finding', '- real', text=fenced)
    text = rec.read_text()
    t.expect('```\n## Findings\n```\n\n## Findings\n\n- real\n\n## Evidence' in text, 'sections: a heading in a code block is not the section', text)
    # A request that carries the record's own headings must not lose them later.
    new = rec.parent / 'b.md'
    made = lambda text: t.run(['bash', script, 'create', str(new), 'in-progress', 'Go', '--objective', text], cwd=t.path('sections'))  # noqa: E731
    bad = made('Do this:\n\n## Next action\n\nKeep the API')
    t.expect(bad.rc != 0 and '###' in bad.err and not new.exists(), "sections: create refuses the record's own headings in a value", bad.err)
    good = made('Do this:\n\n### Next action\n\nKeep the API\n\n## Rollout')
    t.expect(good.rc == 0 and '### Next action\n\nKeep the API\n\n## Rollout' in new.read_text(), 'sections: other headings are kept', good.err)
    quiet = t.run(['bash', script, 'set', str(new), 'in-progress', 'x', '--finding', '- f'], cwd=t.path('sections'))
    loud = t.run(['bash', script, 'set', str(new), 'in-progress', 'x'], cwd=t.path('sections'))
    t.expect('already in progress' not in quiet.err and 'already in progress' in loud.err, 'sections: a checkpoint is no second session', (quiet.err, loud.err))
    for line in ('---', '==='):
        r = put('in-progress', 'x', '--next', 'New step', text=SECTIONED.replace('Old step', f'Old step\n\nHandoff notes\n{line}\nMust stay too'))
        text = rec.read_text()
        t.expect(r.rc == 0 and 'Old step' not in text and f'New step\n\nHandoff notes\n{line}\nMust stay too' in text,
                 f'sections: an underlined heading ({line}) under the old next action is kept with its text', text)
    two = SECTIONED.replace('Do it:', 'Do it.\n\n## Next action\n\nKeep the API\n\nAlso:')
    r = put('in-progress', 'x', '--next', 'y', text=two)
    t.expect(r.rc != 0 and 'two Next action' in r.err and rec.read_text() == two, 'sections: two next actions are refused, nothing lost', r.err)
    r = put('in-progress', 'x', '--finding', '- f', text=two)
    t.expect(r.rc == 0 and 'Keep the API' in rec.read_text(), 'sections: a finding can still be added there', r.err)
