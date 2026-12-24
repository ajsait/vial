"""Checked spec revisions (vial-spec scripts/revise.sh): the approved bytes are archived unchanged before the spec is
replaced, and a stale draft, a moved spec, a competing writer or an interruption never loses either revision."""
import os
import re

from .harness import Section, read, snap, stub, write

SPEC = ("---\nid: SPEC-003\nstatus: approved\nrevision: 2\napproved-on: 2026-01-02\n---\n# Late fees\n\n"
        "- REQ-1: charge 5% \u00e9t\u00e9 after 30 days.  \n- AC-1: 31 days charges a fee.")   # trailing spaces, no final newline
NEXT = SPEC.replace("revision: 2", "revision: 3").replace("5%", "7%") + "\n## Changes\n\n- r3: 7%, the user asked.\n"
NAME = "SPEC-003-late-fees.md"


def run(t: Section) -> None:
    script = f"{t.root}/skills/vial-spec/scripts/revise.sh"
    tmpdir = t.path("tmp")
    os.makedirs(tmpdir)

    def project(name: str, text: str = SPEC) -> str:
        p = t.path(name)
        write(f"{p}/specs/{NAME}", text)
        write(f"{p}/specs/SPEC-004-refunds.md", text.replace("SPEC-003", "SPEC-004"))
        write(f"{p}/notes/other.md", "unrelated\n")
        return p

    def revise(*args: str, path=()):
        return t.bash(script, *args, path=path, env={"TMPDIR": tmpdir})

    source = {}
    spec_default = ""

    def draft(spec: str, text: str = NEXT) -> str:
        """A draft copy edited into text ('' leaves it unchanged); its path, or the refusal."""
        r = revise("draft", spec)
        m = re.search(r"copied to (\S+)", r.out)
        if not m:
            return "REFUSED " + r.err
        if text:
            write(m.group(1), text)
        source[m.group(1)] = spec
        return m.group(1)

    def apply(d: str, spec: str = "", path=()):
        return revise("apply", spec or source.get(d, spec_default), d, path=path)

    def archived(p: str) -> list:
        return sorted(os.listdir(f"{p}/specs/archive")) if os.path.isdir(f"{p}/specs/archive") else []

    # Normal revision, a retry of the same completed change, then a retry after a later edit.
    p = project("normal")
    spec, archive = f"{p}/specs/{NAME}", f"{p}/specs/archive/SPEC-003-late-fees.r2.md"
    d = draft(spec)
    r1 = apply(d)
    r2 = apply(d)
    folder = os.path.dirname(d)
    t.expect(r1.rc == 0 and read(archive) == SPEC and read(spec) == NEXT and r2.rc == 0 and "already done" in r2.out
             and archived(p) == [os.path.basename(archive)] and not os.path.exists(spec + ".revise-lock")
             and os.path.dirname(folder) == tmpdir and (os.stat(folder).st_mode & 0o077) == 0,
             "spec revise: the approved bytes are archived exactly (Unicode, trailing spaces, no final newline), the spec "
             "replaced from a private draft; a retry changes nothing", (d, r1.out + r1.err, r2.out + r2.err))
    write(spec, NEXT + "teammate note\n")
    r3 = apply(d)
    t.expect(r3.rc == 3 and "already archived" in r3.err and "rather than redo" in r3.err and "changed since the draft" not in r3.err
             and read(spec) == NEXT + "teammate note\n",
             "spec revise: a retry after a later edit says revision 2 is already archived and not to redo the change", r3.err)
    p = project("mode")
    spec = f"{p}/specs/{NAME}"
    os.chmod(spec, 0o664)
    d = draft(spec)
    r = t.run(["sh", "-c", 'umask 022; exec "$@"', "sh", "bash", script, "apply", spec, d], cwd=p)
    t.expect(r.rc == 0 and os.stat(spec).st_mode & 0o777 == 0o664, "spec revise: the spec keeps its permissions", (r.err, oct(os.stat(spec).st_mode)))
    p = project("status")
    spec = f"{p}/specs/{NAME}"
    built = project("implemented", SPEC.replace("status: approved", "status: implemented"))
    bspec = f"{built}/specs/{NAME}"
    kept = apply(draft(bspec, NEXT.replace("status: approved", "status: implemented")))
    t.expect(kept.rc == 1 and "still says implemented" in kept.err and "revision: 2" in read(bspec) and archived(built) == [],
             "spec revise: a new revision cannot start out implemented; nothing written", kept.err)
    twice = apply(draft(bspec, NEXT.replace("status: approved", "status: implemented\nstatus: implemented")))
    t.expect(twice.rc == 1 and "exactly one status" in twice.err and archived(built) == [], "spec revise: a repeated status is refused", twice.err)
    moved = apply(draft(bspec))
    t.expect(moved.rc == 0 and read(bspec) == NEXT and "status: implemented" in read(f"{built}/specs/archive/SPEC-003-late-fees.r2.md"),
             "spec revise: an implemented spec is revised to approved, its old revision archived as it was", moved.err)
    r = apply(draft(spec, NEXT.replace("status: approved", "status: draft")))
    t.expect(r.rc == 0 and "status: draft" in read(spec),
             "spec revise: the draft's status is kept as written (the script never sets or infers approval)", r.err)
    for label, fname, text in (("a slug starting with a digit", "SPEC-007-2fa-login.md", SPEC.replace("SPEC-003", "SPEC-007")),
                               ("CRLF front matter", NAME, SPEC.replace("\n", "\r\n"))):
        p = t.path("form-" + fname + str(len(text)))
        spec = write(f"{p}/specs/{fname}", text)
        new = NEXT.replace("SPEC-003", fname[:8]).replace("\n", "\r\n" if "\r" in text else "\n")
        r = apply(draft(spec, new))
        with open(spec, "rb") as f:   # bytes: text mode would translate CRLF
            t.expect(r.rc == 0 and f.read() == new.encode(), f"spec revise: accepts {label}", r.err)

    # Two projects revising specs with the same file name at once each get their own draft (an evaluation run had
    # two agents write the same /tmp/SPEC-001-r2.md, and one project received the other's revision).
    a, b = project("same-a"), project("same-b", SPEC.replace("Late fees", "Reminders"))
    da, db = draft(f"{a}/specs/{NAME}", NEXT), draft(f"{b}/specs/{NAME}", NEXT.replace("Late fees", "Reminders"))
    ra, rb = apply(da), apply(db)
    t.expect(da != db and ra.rc == 0 and rb.rc == 0 and "Late fees" in read(f"{a}/specs/{NAME}") and "Reminders" in read(f"{b}/specs/{NAME}"),
             "spec revise: concurrent drafts of same-named specs in two projects never share a file", (da, db, ra.err, rb.err))

    # AC-1: identity, revision, location and stale drafts are refused with nothing written.
    p = project("ident")
    spec = f"{p}/specs/{NAME}"
    other = project("other")
    os.symlink(f"{other}/specs/{NAME}", f"{p}/specs/SPEC-005-linked.md")
    linked = t.path("linked-specs")
    os.makedirs(linked)
    os.symlink(f"{other}/specs", f"{linked}/specs")
    stale = draft(spec)
    write(f"{p}/notes/edit.md", "x")
    plain = write(t.path("plain/SPEC-003-late-fees.md"), NEXT)
    damaged = draft(spec)
    write(os.path.join(os.path.dirname(damaged), ".revise"), "garbage\n")
    renamed = draft(spec)
    os.rename(renamed, os.path.join(os.path.dirname(renamed), "SPEC-003-other.md"))
    renamed = os.path.join(os.path.dirname(renamed), "SPEC-003-other.md")
    moved = draft(f"{other}/specs/SPEC-004-refunds.md", NEXT.replace("SPEC-003", "SPEC-004"))
    before, other_before = snap(p), snap(other)
    os.rename(other, other + "-moved")
    os.symlink(other + "-moved", other)
    cases = {
        "wrong id": ("apply", draft(spec, NEXT.replace("SPEC-003", "SPEC-004"))),
        "wrong revision": ("apply", draft(spec, NEXT.replace("revision: 3", "revision: 2"))),
        "skipped revision": ("apply", draft(spec, NEXT.replace("revision: 3", "revision: 4"))),
        "an unchanged draft": ("apply", draft(spec, "")),
        "a file that is not a draft": ("apply", plain),
        "a damaged draft record": ("apply", damaged),
        "a renamed draft": ("apply", renamed),
        "a spec reached through a link since the draft": ("apply", moved),
    }
    spec_default = spec
    got = {k: apply(a[1]) for k, a in cases.items()}
    os.remove(other)
    os.rename(other + "-moved", other)
    unchanged = snap(p) == before
    write(spec, SPEC + "\nteammate edit\n")
    got["a stale draft"] = apply(stale)
    refused = {"a linked specs folder": draft(f"{linked}/specs/{NAME}"), "a linked spec file": draft(f"{p}/specs/SPEC-005-linked.md")}
    t.expect(unchanged and all(r.rc != 0 for r in got.values()) and got["a stale draft"].rc == 3 and read(spec) == SPEC + "\nteammate edit\n"
             and snap(other) == other_before and not os.path.exists(f"{p}/specs/archive") and not os.path.exists(f"{other}/specs/archive")
             and "real specs folder" in refused["a linked specs folder"] and "symbolic link" in refused["a linked spec file"]
             and "moved since the draft" in got["a spec reached through a link since the draft"].err,
             "spec revise: wrong id or revision, an unchanged, foreign, damaged or renamed draft, a spec moved since the draft, "
             "a stale draft and linked folders or files are refused, nothing written",
             ({k: (r.rc, r.err.strip()) for k, r in got.items()}, refused))
    # The destination is named at apply time: another project's draft, a record redirected to another project and
    # malformed records are refused, neither project changed.
    a2, b2 = project("dest-a"), project("dest-b")
    sa, sb = f"{a2}/specs/{NAME}", f"{b2}/specs/{NAME}"
    da2 = draft(sa)
    redirected = draft(sa)
    meta = os.path.join(os.path.dirname(redirected), ".revise")
    lines = read(meta).split("\n")
    write(meta, "\n".join([os.path.realpath(sb)] + lines[1:]))
    extra = draft(sa)
    write(os.path.join(os.path.dirname(extra), ".revise"), read(os.path.join(os.path.dirname(extra), ".revise")) + "more\n")
    cut_off = draft(sa)
    write(os.path.join(os.path.dirname(cut_off), ".revise"), read(os.path.join(os.path.dirname(cut_off), ".revise")).rstrip("\n"))
    sa_before, sb_before = snap(a2), snap(b2)
    dest = {"another project's draft": apply(da2, sb), "a redirected record": apply(redirected, sa),
            "extra record lines": apply(extra, sa), "an unterminated record": apply(cut_off, sa)}
    t.expect(all(r.rc == 1 for r in dest.values()) and snap(a2) == sa_before and snap(b2) == sb_before,
             "spec revise: another project's draft, a redirected record and malformed records are refused, neither project changed",
             {k: r.err.strip() for k, r in dest.items()})
    draft_spec = project("draft", SPEC.replace("status: approved", "status: draft"))
    r = draft(f"{draft_spec}/specs/{NAME}")
    t.expect(r.startswith("REFUSED") and "edit a draft spec directly" in r and not os.path.exists(f"{draft_spec}/specs/archive"),
             "spec revise: a draft-status spec is not drafted or archived (edit it directly)", r)

    # AC-2: a failed or short copy, an existing different archive, and an archive appearing mid-run.
    def faulty(name: str, body: str) -> str:
        bin_ = t.path(name + "-bin")
        stub(f"{bin_}/cp", body)
        return bin_

    p = project("short")
    spec = f"{p}/specs/{NAME}"
    d = draft(spec)
    short = faulty("short", 'for a; do last=$a; done\ncase "$last" in *.tmp) head -c 20 "$2" > "$last"; exit 0;; esac\nexec /bin/cp "$@"\n')
    refuse = faulty("refuse", 'for a; do last=$a; done\ncase "$last" in *.tmp) exit 1;; esac\nexec /bin/cp "$@"\n')
    rs, rr = apply(d, path=[short]), apply(d, path=[refuse])
    t.expect(rs.rc == 4 and rr.rc == 4 and read(spec) == SPEC and archived(p) == [],
             "spec revise: a refused or short archive copy leaves the spec and no archive file, partial or canonical", (rs.err, rr.err))
    p = project("exists")
    spec, archive = f"{p}/specs/{NAME}", f"{p}/specs/archive/SPEC-003-late-fees.r2.md"
    write(archive, "someone else's r2\n")
    r = apply(draft(spec))
    t.expect(r.rc == 4 and read(archive) == "someone else's r2\n" and read(spec) == SPEC,
             "spec revise: an existing different archive is kept and the spec not replaced", r.err)
    p = project("race")
    spec, archive = f"{p}/specs/{NAME}", f"{p}/specs/archive/SPEC-003-late-fees.r2.md"
    d = draft(spec)
    late = faulty("late", f'for a; do last=$a; done\ncase "$last" in *.tmp) printf "competing" > "{archive}";; esac\nexec /bin/cp "$@"\n')
    r = apply(d, path=[late])
    t.expect(r.rc == 4 and read(archive) == "competing" and read(spec) == SPEC and archived(p) == [os.path.basename(archive)],
             "spec revise: an archive created after the first check is not overwritten; no partial file is left", r.err)

    # AC-3: competing changes from one original, a live edit after archiving, and independent specs.
    p = project("compete")
    spec = f"{p}/specs/{NAME}"
    first_d, second_d = draft(spec), draft(spec, NEXT.replace("7%", "9%"))
    os.mkdir(spec + ".revise-lock")
    busy = apply(first_d)
    other_spec = f"{p}/specs/SPEC-004-refunds.md"
    indep = apply(draft(other_spec, NEXT.replace("SPEC-003", "SPEC-004")))
    os.rmdir(spec + ".revise-lock")
    first, second = apply(first_d), apply(second_d)
    t.expect(busy.rc == 5 and first.rc == 0 and second.rc == 3 and read(spec) == NEXT and indep.rc == 0
             and "SPEC-004" in read(other_spec) and "7%" in read(other_spec),
             "spec revise: one revision per spec at a time; a second draft from the same original is refused, the first kept; other specs are independent",
             (busy.err, first.out + first.err, second.err, indep.err))
    p = project("live-edit")
    spec, archive = f"{p}/specs/{NAME}", f"{p}/specs/archive/SPEC-003-late-fees.r2.md"
    d = draft(spec)
    edit = t.path("edit-bin")
    stub(f"{edit}/ln", f'/bin/ln "$@" || exit 1\nprintf "\\nteammate edit\\n" >> "{spec}"\n')
    r = apply(d, path=[edit])
    t.expect(r.rc == 3 and read(spec) == SPEC + "\nteammate edit\n" and read(archive) == SPEC and "rather than redo" in r.err,
             "spec revise: a live edit made after archiving is kept, the spec not replaced, and the agent told not to redo the change", r.err)

    # AC-4: interrupted after archiving, resumed once, then retried; a failed final check keeps a later edit.
    p = project("resume")
    spec, archive = f"{p}/specs/{NAME}", f"{p}/specs/archive/SPEC-003-late-fees.r2.md"
    d = draft(spec)
    stop = t.path("stop-bin")
    stub(f"{stop}/ln", '/bin/ln "$@" || exit 1\nkill -TERM $PPID\nsleep 1\n')
    cut = apply(d, path=[stop])
    mid = read(spec) == SPEC and read(archive) == SPEC and not os.path.exists(spec + ".revise-lock") and archived(p) == [os.path.basename(archive)]
    again, repeat = apply(d), apply(d)
    t.expect(cut.rc == 6 and mid and again.rc == 0 and repeat.rc == 0 and "already done" in repeat.out and read(spec) == NEXT
             and read(archive) == SPEC and archived(p) == [os.path.basename(archive)],
             "spec revise: interrupted after archiving (uncertain), one resume completes it, a repeat changes nothing; one archive, one revision",
             (cut.rc, mid, again.out + again.err, repeat.out))
    p = project("uncertain")
    spec = f"{p}/specs/{NAME}"
    d = draft(spec)
    after = t.path("after-bin")
    stub(f"{after}/mv", f'/bin/mv "$@" || exit 1\nprintf "\\nlater edit\\n" >> "{spec}"\n')
    r = apply(d, path=[after])
    t.expect(r.rc == 6 and "inspect" in r.err and read(spec) == NEXT + "\nlater edit\n",
             "spec revise: a failed final check reports uncertainty and keeps the later edit (nothing restored)", r.err)
