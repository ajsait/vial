"""vial-learn: review.sh, the read-only Agent Vault review, on a fixture vault with one planted case per group."""
import hashlib
import os
from pathlib import Path

from .harness import Section, write

OLD, NEW = '2025-01-02', '2099-01-01'


def digest(root: str) -> str:
    h = hashlib.sha256()
    for top, dirs, files in sorted(os.walk(root)):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(top, f)
            h.update(p.encode() + b'\0' + (open(p, 'rb').read() if os.access(p, os.R_OK) else b'?'))
    return h.hexdigest()


def lesson(applies, title, verified):
    return f'---\nstatus: active\nscope: project\napplies-when: {applies}\nsource: test\nverified: {verified}\n---\n# {title}\n\nBody.\n'


def task(status, updated):
    return f'---\nbranch: none\nas-of-commit: none\nstatus: {status}\nupdated: {updated}T09:00:00+0000\n---\n# Task\n'


def run(t: Section) -> None:
    script = os.path.join(t.root, 'skills', 'vial-learn', 'scripts', 'review.sh')
    v = t.path('vault')
    files = {
        'shop/CONTEXT.md': '---\nrepo: /x/.git\n---\n# shop\n\nSee [policy](policy.md) and [gone](notes/missing.md) and [web](https://example.com/a) '
                           'and [outside](../../elsewhere/x.md) and [anchor](notes/map.md#top).\n',
        'shop/policy.md': '# Policy\n\nSee [theirs](../other/notes/secret.md) and [gone](../other/notes/never-there.md).\n',
        'shop/notes/map.md': '# Map\n\n## Pricing rules\n\nSee [lesson](../lessons/cents.md).\n',
        'shop/notes/pricing.md': '# Pricing\n\n## Pricing rules\n\nUnique text.\n\n## Only here\n',
        'shop/lessons/cents.md': lesson('changing prices', 'Prices are integer cents', OLD),
        'shop/lessons/cents-again.md': lesson('changing prices', 'Store prices as cents', NEW),
        'shop/lessons/orphan-old.md': lesson('shipping', 'An old unreferenced lesson', OLD),
        'shop/lessons/orphan-new.md': lesson('refunds', 'A recent unreferenced lesson', NEW),
        'shop/tasks/stale.md': task('paused', OLD),
        'shop/tasks/fresh.md': task('in-progress', NEW),
        'shop/tasks/queued.md': task('pending', OLD),
        'shop/tasks/finished.md': task('done', OLD),
        'proposals/old-open.md': f'---\nstatus: proposed\nupdated: {OLD}\n---\n# Old proposal\n',
        'proposals/old-part.md': f'---\nstatus: adopted in part\nupdated: {OLD}\n---\n# Part\n',
        'proposals/old-part-older.md': f'---\nstatus: adopted in part; remaining: docs\nupdated: {OLD}\n---\n# Part, older wording\n',
        'proposals/old-closed.md': f'---\nstatus: adopted\nupdated: {OLD}\n---\n# Closed\n',
        'proposals/new-open.md': f'---\nstatus: approved\nupdated: {NEW}\n---\n# New\n',
        'user/preferences.md': '# Preferences\n\n- see [missing user note](notes.md)\n',
        'other/notes/secret.md': '# Other project\n\n[broken in other](nowhere.md)\n\n## Pricing rules\n',
        'other/lessons/cents.md': lesson('changing prices', 'Prices are integer cents', OLD),
    }
    for p, text in files.items():
        write(os.path.join(v, p), text)
    locked = os.path.join(v, 'shop', 'notes', 'locked.md')
    write(locked, '# Locked\n')
    os.chmod(locked, 0)
    before = digest(v)
    r = t.bash(script, v, 'shop')
    t.expect(r.rc == 0 and digest(v) == before, 'vault review: writes nothing', r.err)
    os.chmod(locked, 0o644)
    before = digest(v)
    out = r.out

    def group(title):
        part = r.out.split('== ' + title, 1)[1] if '== ' + title in out else ''
        return part.split('\n== ', 1)[0]

    t.expect('shop/notes/locked.md: cannot be read' in group('Unreadable'), 'vault review: unreadable files are listed', out[:300])
    links = group('Broken relative links')
    t.expect('shop/CONTEXT.md: notes/missing.md' in links and 'user/preferences.md' not in links
             and 'policy.md' not in links.replace('notes/missing.md', '') and 'example.com' not in links and 'elsewhere' not in links
             and 'map.md' not in links, 'vault review: broken links found; working, web, outside-vault and anchor links not', links)
    dups = group('Possible duplicate lessons')
    t.expect('shop/lessons/cents.md' in dups and 'shop/lessons/cents-again.md' in dups and 'orphan' not in dups,
             'vault review: lessons with the same applies-when are flagged together', dups)
    orphans = group('Lessons nothing refers to')
    t.expect('orphan-old.md' in orphans and 'orphan-new.md' not in orphans and 'cents.md' not in orphans,
             'vault review: only old unreferenced lessons are listed', orphans)
    tasks = group('Open tasks')
    t.expect('shop/tasks/stale.md: paused' in tasks and 'shop/tasks/queued.md: pending' in tasks and 'fresh' not in tasks and 'finished' not in tasks,
             'vault review: stale open tasks only', tasks)
    props = group('Proposals still open')
    t.expect('proposals/old-open.md: proposed' in props and 'proposals/old-part.md: adopted in part' in props and 'proposals/old-part-older.md: adopted in part; remaining: docs' in props and 'old-closed' not in props and 'new-open' not in props,
             'vault review: only old open proposals', props)
    heads = group('The same section heading')
    t.expect('shop/notes/map.md: "Pricing rules"' in heads and 'shop/notes/pricing.md: "Pricing rules"' in heads and 'Only here' not in heads,
             'vault review: repeated headings across notes', heads)
    t.expect('other/' not in out and 'secret.md' not in out and 'never-there' not in out, 'vault review: another project is never read, nor its files looked up', out)
    for args in (['shop/../other'], ['../vault'], ['missing'], []):
        r = t.bash(script, v, *args)
        t.expect(r.rc != 0 and digest(v) == before, 'vault review: refuses project ' + (' '.join(args) or '(none)'), r.err)

    # Review r1: never read outside the vault, report incomplete scans, Markdown details, exact references.
    outside = t.path('outside')
    write(os.path.join(outside, 'tasks', 'x.md'), task('paused', OLD))
    write(os.path.join(outside, 'lessons', 'ext.md'), lesson('external trigger', 'External lesson', OLD))
    write(os.path.join(outside, 'private.md'), '# Private\n')
    os.symlink(os.path.join(outside, 'tasks', 'x.md'), os.path.join(v, 'shop', 'tasks', 'linked.md'))
    os.makedirs(os.path.join(v, 'shared'), exist_ok=True)
    os.symlink(os.path.join(outside, 'lessons'), os.path.join(v, 'shared', 'lessons'))
    os.symlink(outside, os.path.join(v, 'shop', 'notes', 'imported'))
    nl = os.path.join(v, 'shop', 'notes', 'draft\n')
    os.makedirs(os.path.join(nl, 'tmp'))
    write(os.path.join(nl, 'tmp', 'n.md'), '# n\n')
    write(os.path.join(v, 'shop', 'notes', 'md.md'), '# Md\n\n[through](imported/private.md) [dotdot](missing/../../shop/policy.md) '
          '[space](pricing%20rules.md) [titled](absent.md "A title")\n\n```\n[example](not-real.md)\n```\n\n## \x1b[31mInjected\n')
    write(os.path.join(v, 'shop', 'notes', 'pricing rules.md'), '# Spaces\n\n## \x1b[31mInjected\n')
    write(os.path.join(v, 'shop', 'lessons', 'rules.md'), lesson('discount rules', 'Rules lesson', OLD))
    write(os.path.join(v, 'shop', 'notes', 'refs.md'), '# Refs\n\nSee discount-rules.md for details.\n')
    shut = os.path.join(v, 'shop', 'notes', 'shut')
    write(os.path.join(shut, 'inner.md'), '# x\n')
    os.chmod(shut, 0)
    r = t.bash(script, v, 'shop')
    os.chmod(shut, 0o755)
    out = r.out
    t.expect(r.rc == 0 and 'linked.md' not in out and 'ext.md' not in out and 'External' not in out and 'tmp/n.md' not in out,
             'vault review: symlinked files, folders and newline names never lead outside the vault', out[-800:])
    links = group('Broken relative links')
    t.expect('imported/private.md (through a symbolic link, not followed)' in links and 'missing/../../shop/policy.md' in links
             and 'pricing%20rules.md' not in links and 'absent.md' in links and 'not-real.md' not in links,
             'vault review: link walk refuses symlinks, checks each folder, reads %20, titles and skips code', links)
    t.expect('shut' in group('Unreadable'), 'vault review: an unreadable folder is reported, not silently skipped', group('Unreadable'))
    t.expect('shop/lessons/rules.md' in group('Lessons nothing refers to'), 'vault review: references match whole file names', group('Lessons nothing refers to'))
    t.expect('\x1b' not in out and 'Injected' in out, 'vault review: control characters from vault text are stripped', repr(out[-300:]))
    # Review r2: a symlinked ancestor inside the vault (shared -> another project) is not read.
    v2 = t.path('vault2')
    write(os.path.join(v2, 'shop', 'CONTEXT.md'), '# shop\n')
    write(os.path.join(v2, 'other', 'lessons', 'private.md'), lesson('private trigger', 'Private lesson', OLD))
    os.symlink(os.path.join(v2, 'other'), os.path.join(v2, 'shared'))
    r2 = t.bash(script, v2, 'shop')
    t.expect(r2.rc == 0 and 'private' not in r2.out.lower(), 'vault review: shared lessons and other projects are not read', r2.out[-500:])
    r3 = t.bash(script, v2 + '\n', 'shop')
    t.expect(r3.rc != 0, 'vault review: a vault path with a line break is refused', r3.err)
    nlv = t.path('nl-vault\n')
    write(os.path.join(nlv, 'shop', 'CONTEXT.md'), '# shop\n')
    os.symlink(nlv, t.path('plain-link'))
    r4 = t.bash(script, t.path('plain-link'), 'shop')
    t.expect(r4.rc != 0 and 'line breaks' in r4.err, 'vault review: a link to a vault whose real path has a line break is refused', r4.err + r4.out[:200])
