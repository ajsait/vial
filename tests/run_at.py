"""Verify: run-at.sh runs a command against another revision, or a changed copy, without touching the working tree."""
import os
import shutil

from typing import Optional

from .harness import Result, Section, programs_started, read, write


def run(t: Section) -> None:
    runat = os.path.join(t.root, "skills", "vial-verify", "scripts", "run-at.sh")
    v = t.init(t.path("verify-repo"))

    def at(*args: str, cwd: str = v, env: Optional[dict] = None) -> Result:
        return t.bash(runat, *args, cwd=cwd, env=env)

    def state() -> str:
        return t.run("git status --porcelain && cat lib/value.sh tests/check.sh untracked.txt | cksum", cwd=v).out

    def commit(msg: str) -> None:
        t.git(v, "commit", "-q", "-m", msg)

    write(f"{v}/lib/value.sh", "echo 1\n")
    write(f"{v}/tests/check.sh", '#!/bin/sh\n[ "$(sh lib/value.sh)" = "1" ]\n')
    t.git(v, "add", "-A")
    commit("base")
    write(f"{v}/lib/value.sh", "echo 2\n")
    write(f"{v}/tests/check.sh", '#!/bin/sh\nv=$(sh lib/value.sh) || { echo ERROR; exit 2; }\n[ "$v" = "2" ] || { echo MISMATCH; exit 1; }\n')
    write(f"{v}/untracked.txt", "new\n")
    exported(t, runat)
    overlays(t, runat)
    many_files(t, runat)
    before = state()
    r = at("HEAD", "--with", "tests", "--", "sh", "tests/check.sh")
    t.expect(r.rc == 1 and r.out == "MISMATCH", "run-at: new test fails on the base revision (the test's own assertion)",
             f"rc={r.rc} out={r.out}", fail_name="run-at: new test fails on base")
    rc = at("HEAD", "--", "sh", "tests/check.sh").rc
    t.expect(rc == 0, "run-at: base revision passes its own test", f"rc={rc}", fail_name="run-at: base passes own test")
    rc = t.run(["sh", "tests/check.sh"], cwd=v).rc
    t.expect(rc == 0, "run-at: new test passes on the working tree", f"rc={rc}", fail_name="run-at: new test passes on working tree")
    t.expect(before == state(), "run-at: working tree unchanged")
    os.makedirs(f"{v}/sub", exist_ok=True)
    rc = at("HEAD", "--", "sh", "-c", '[ "$(sh value.sh)" = "1" ]', cwd=f"{v}/lib").rc
    t.expect(rc == 0, "run-at: runs from the same subdirectory in the copy", f"rc={rc}", fail_name="run-at: subdirectory")
    rc = at("nosuchrev", "--", "true").rc
    t.expect(rc == 65, "run-at: unknown revision exits 65", f"rc={rc}", fail_name="run-at: unknown revision")
    rc = at("HEAD", "--with", "missing", "--", "true").rc
    t.expect(rc == 64, "run-at: missing --with path exits 64", f"rc={rc}", fail_name="run-at: missing path")

    # mutation: break the uncommitted implementation inside the copy only
    mutant = write(t.path("mutant.diff"), "--- a/lib/value.sh\n+++ b/lib/value.sh\n@@ -1 +1 @@\n-echo 2\n+echo 3\n")
    before = state()
    rc = at("--worktree", "--", "sh", "tests/check.sh").rc
    t.expect(rc == 0, "run-at --worktree: copy of the working tree passes its tests", f"rc={rc}", fail_name="run-at --worktree")
    r = at("--worktree", "--patch", mutant, "--", "sh", "tests/check.sh")
    t.expect(r.rc == 1 and r.out == "MISMATCH", "run-at --patch: tests fail on the mutated copy (the test's own assertion)",
             f"rc={r.rc} out={r.out}", fail_name="run-at --patch mutation")
    t.expect(before == state(), "run-at --patch: working tree unchanged")
    broken = write(t.path("broken-value.sh"), "echo 7\n")
    r = at("--worktree", "--replace", "value.sh", broken, "--", "sh", "-c", "cd .. && sh tests/check.sh", cwd=f"{v}/lib")
    t.expect(r.rc == 1 and r.out == "MISMATCH", "run-at --replace: tests fail on the replaced file, from a subdirectory (the test's own assertion)",
             f"rc={r.rc} out={r.out}", fail_name="run-at --replace")
    t.expect(read(f"{v}/lib/value.sh") == "echo 2\n", "run-at --replace: real file unchanged")
    rc = at("--worktree", "--with", "../outside", "--", "true").rc
    t.expect(rc == 64, "run-at: --with path escaping the repository is refused", f"rc={rc}", fail_name="run-at: --with escape")
    rc = at("--worktree", "--replace", "/etc/hosts", broken, "--", "true").rc
    t.expect(rc == 64, "run-at: absolute --replace path is refused", f"rc={rc}", fail_name="run-at: absolute --replace")
    os.symlink("value.sh", f"{v}/lib/link.sh")
    rc = at("--worktree", "--replace", "lib/link.sh", broken, "--", "true").rc
    t.expect(rc == 64, "run-at: replacing a symbolic link is refused", f"rc={rc}", fail_name="run-at: symlink replace")
    os.remove(f"{v}/lib/link.sh")
    escape = write(t.path("escape.diff"), "--- a/../escape.sh\n+++ b/../escape.sh\n@@ -0,0 +1 @@\n+echo escaped\n")
    rc = at("--worktree", "--patch", escape, "--", "true", env={"TMPDIR": t.tmp}).rc
    t.expect(rc == 66 and not os.path.exists(t.path("escape.sh")), "run-at: a patch writing outside the copy is refused", f"rc={rc}",
             fail_name="run-at: patch escape")
    os.symlink("lib", f"{v}/linkdir")
    t.git(v, "add", "linkdir")
    commit("linkdir")
    rc = at("HEAD", "--replace", "linkdir/value.sh", broken, "--", "true").rc
    t.expect(rc == 64, "run-at: --replace through a symlinked folder is refused", f"rc={rc}", fail_name="run-at: symlinked ancestor")
    rc = at("HEAD", "--with", "linkdir/value.sh", "--", "true").rc
    t.expect(rc == 64, "run-at: --with through a symlinked folder is refused", f"rc={rc}", fail_name="run-at: --with symlinked ancestor")
    t.git(v, "rm", "-q", "linkdir")
    commit("unlink-inside")
    write(t.path("outdir/value.sh"), "echo 2\n")
    os.symlink(t.path("outdir"), f"{v}/linkdir")
    t.git(v, "add", "linkdir")
    commit("linkdir-outside")
    rc = at("--worktree", "--", "true").rc
    t.expect(rc == 70, "run-at --worktree: a link pointing outside the repository is refused", f"rc={rc}", fail_name="run-at: outside link")
    rc = at("HEAD", "--", "true").rc
    t.expect(rc == 70, "run-at <revision>: committed links pointing outside the repository are refused", f"rc={rc}",
             fail_name="run-at: committed outside link")
    t.git(v, "rm", "-q", "linkdir")
    os.symlink("..", f"{v}/up")
    os.makedirs(f"{v}/sub", exist_ok=True)
    os.symlink("../..", f"{v}/sub/up2")
    t.git(v, "add", "up", "sub/up2")
    commit("relative-up-links")
    r = t.bash(runat, "HEAD", "--", "true", cwd=v, merge=True)
    t.expect(r.rc == 70 and "up" in r.out, "run-at <revision>: committed relative links to a parent (.., ../..) are refused",
             f"rc={r.rc} {r.out}", fail_name="run-at: relative parent link")
    t.git(v, "rm", "-q", "up", "sub/up2")
    commit("unlink-up")
    os.makedirs(f"{v}/deep/a")
    os.symlink("../../..", f"{v}/deep/a/up")
    rc = at("--worktree", "--", "true").rc
    t.expect(rc == 70, "run-at: a link escaping through several levels is refused", f"rc={rc}", fail_name="run-at: deep escape")
    shutil.rmtree(f"{v}/deep")
    os.makedirs(f"{v}/docs")
    os.symlink("../untracked.txt", f"{v}/docs/link.txt")
    rc = at("--worktree", "--", "sh", "-c", '[ "$(cat docs/link.txt)" = new ]').rc
    t.expect(rc == 0, "run-at --worktree: in-repository ../ links are kept", f"rc={rc}", fail_name="run-at: in-repo link")
    shutil.rmtree(f"{v}/docs")
    t.init(f"{v}/nested")
    write(f"{v}/nested/inner.txt", "x\n")
    rc = at("--worktree", "--", "sh", "tests/check.sh").rc
    t.expect(rc == 0, "run-at --worktree: nested repositories are skipped, not fatal", f"rc={rc}", fail_name="run-at: nested repo")
    shutil.rmtree(f"{v}/nested")
    write(f"{v}/tab\tname.txt", "x\n")
    rc = at("--worktree", "--", "true").rc
    t.expect(rc == 70, "run-at: unsupported file names are refused, not skipped", f"rc={rc}", fail_name="run-at: quoted names")
    os.remove(f"{v}/tab\tname.txt")
    bad_diff = write(t.path("bad.diff"), "--- a/lib/value.sh\n+++ b/lib/value.sh\n@@ -1 +1 @@\n-echo 9\n+echo 3\n")
    rc = at("--worktree", "--patch", bad_diff, "--", "true").rc
    t.expect(rc == 66, "run-at --patch: a patch that does not apply exits 66", f"rc={rc}", fail_name="run-at --patch: bad patch")
    rc = at("--worktree", "--", "sh", "-c", 'echo tampered >> "$VTOP/untracked.txt"', env={"VTOP": v}).rc
    t.expect(rc == 67, "run-at: a run that changes the working tree exits 67", f"rc={rc}", fail_name="run-at: guard")
    part = t.init(t.path("part-staged"))
    for text in ("one\n", "two\n"):
        write(f"{part}/a.txt", text)
        t.git(part, "add", "a.txt")
        if text == "one\n":
            t.git(part, "commit", "-qm", "one")
    write(f"{part}/a.txt", "three\n")
    stage = f"cd '{part}' && printf 'four\\n' > a.txt && git add a.txt && printf 'three\\n' > a.txt"
    rc = at("HEAD", "--", "bash", "-c", stage, cwd=part).rc
    t.expect(rc == 67, "run-at: so does a run that changes only what is staged of a file", f"rc={rc}")
    write(f"{v}/untracked.txt", "new\n")
    rc = at("--worktree", "--", "sh", "-c", 'git -C "$VTOP" stash -q -u', env={"VTOP": v}).rc
    t.git(v, "stash", "pop", "-q")
    t.expect(rc == 67, "run-at: a run that leaves the working tree stashed exits 67", f"rc={rc}", fail_name="run-at: stash guard")


def exported(t: Section, runat: str) -> None:
    """The copy of a revision holds every tracked file as committed: export attributes are for release archives, not for tests."""
    r = t.init(t.path("export-repo"))
    write(f"{r}/.gitattributes", "tests/data.txt export-ignore\nversion.txt export-subst\n")
    write(f"{r}/tests/data.txt", "fixture\n")
    write(f"{r}/version.txt", "$Format:%H$\n")
    write(f"{r}/run me.sh", "#!/bin/sh\ncat tests/data.txt version.txt\n")
    os.chmod(f"{r}/run me.sh", 0o755)
    t.git(r, "add", "-A")
    t.git(r, "commit", "-q", "-m", "one")
    hook = t.path("export-hook-ran")
    write(f"{r}/.git/hooks/post-index-change", f"#!/bin/sh\n[ -z \"$GIT_INDEX_FILE\" ] || touch '{hook}'\n")   # git status in the user's own index may run it, as always
    os.chmod(f"{r}/.git/hooks/post-index-change", 0o755)
    got = t.bash(runat, "HEAD", "--", "./run me.sh", cwd=r)
    t.expect(got.rc == 0 and got.out.split() == ["fixture", "$Format:%H$"] and not os.path.exists(hook),
             "run-at: a revision's copy holds export-ignore files, unchanged export-subst text and file modes; the private index runs no hook", (got.rc, got.out, got.err[-200:]))
    # The revision's own attributes decide, not the live checkout's.
    write(f"{r}/.gitattributes", "version.txt text eol=crlf\n")
    eol = t.bash(runat, "HEAD", "--", "sh", "-c", "od -c version.txt | grep -c '\\\\r'", cwd=r)
    t.expect(eol.out.strip() == "0", "run-at: a revision's copy follows that revision's attributes", (eol.rc, eol.out, eol.err[-200:]))
    # Two names that differ only in case are one file on a Mac's usual disk; the rest of the revision is still there.
    blob = t.git(r, "rev-parse", "HEAD:version.txt")
    tree = t.run(["git", "-C", r, "mktree"], input=f"100644 blob {blob}\tREADME.md\n100644 blob {blob}\tother.txt\n100644 blob {blob}\treadme.md\n").out.strip()
    two = t.git(r, "commit-tree", "-m", "case", tree)
    got = t.bash(runat, two, "--", "sh", "-c", "test -f README.md && cat other.txt", cwd=r)
    t.expect(got.rc == 0 and got.out.strip() == "$Format:%H$", "run-at: names that differ only in case do not stop a revision's copy", (got.rc, got.out, got.err[-200:]))
    link = t.path("export-linked")
    t.git(r, "worktree", "add", "-q", "--detach", link)
    got = t.bash(runat, "HEAD", "--", "./run me.sh", cwd=link)
    t.expect(got.rc == 0 and got.out.split() == ["fixture", "$Format:%H$"], "run-at: a revision's copy from a linked worktree", (got.rc, got.out, got.err[-200:]))
    os.mkdir(t.path("export-scratch"))
    rel = t.bash(runat, "HEAD", "--", "./run me.sh", cwd=r, env={"TMPDIR": "../export-scratch"})
    t.expect(rel.rc == 0 and rel.out.split() == ["fixture", "$Format:%H$"], "run-at: a relative TMPDIR", (rel.rc, rel.out, rel.err[-200:]))


def overlays(t: Section, runat: str) -> None:
    """--with takes a folder as Git lists it; an ignored folder comes in only when named itself, or as a link the command makes."""
    r = t.init(t.path("overlay-repo"))
    write(f"{r}/.gitignore", "*.local\ndeps/\n")
    write(f"{r}/tests/old.txt", "old\n")
    write(f"{r}/tests/gone.txt", "gone\n")
    t.git(r, "add", "-A")
    t.git(r, "commit", "-q", "-m", "one")
    os.remove(f"{r}/tests/gone.txt")
    write(f"{r}/tests/sub dir/new.txt", "new\n")
    write(f"{r}/tests/env.local", "mine\n")
    write(f"{r}/deps/lib.txt", "lib\n")
    os.symlink("old.txt", f"{r}/tests/link.txt")
    got = t.bash(runat, "HEAD", "--with", "tests", "--", "sh", "-c", "find tests ! -type d | sort; readlink tests/link.txt", cwd=r)
    t.expect(got.rc == 0 and got.out.splitlines() == ["tests/link.txt", "tests/old.txt", "tests/sub dir/new.txt", "old.txt"],
             "run-at: --with a folder copies what Git lists: no ignored or deleted file, links as links", (got.rc, got.out, got.err[-200:]))
    t.expect("left out 1 ignored file in tests" in got.err, "run-at: --with a folder says what it left out", got.err[-300:])
    for form in ("tests/", "./tests"):
        got = t.bash(runat, "HEAD", "--with", form, "--", "sh", "-c", "cat 'tests/sub dir/new.txt'; ls tests/env.local", cwd=r)
        t.expect(got.rc != 0 and got.out == "new", f"run-at: --with {form} copies what Git lists too", (got.rc, got.out, got.err[-200:]))
    got = t.bash(runat, "HEAD", "--with", ".", "--", "true", cwd=r)
    t.expect(got.rc == 64 and "--worktree" in got.err, "run-at: --with the whole repository points to --worktree", (got.rc, got.err[-200:]))
    got = t.bash(runat, "HEAD", "--with", ".", "--", "sh", "-c", "ls; cat 'sub dir/new.txt'", cwd=f"{r}/tests")
    t.expect(got.rc == 0 and got.out.splitlines() == ["link.txt", "old.txt", "sub dir", "new"], "run-at: --with . below the root keeps no deleted file", (got.rc, got.out, got.err[-200:]))
    # A link in the working tree must not lead the removal through a link that the revision holds.
    far = t.path("overlay-far")
    write(f"{far}/sub/keep.txt", "keep\n")
    os.symlink(far, f"{r}/real")
    t.git(r, "add", "real")
    t.git(r, "commit", "-q", "-m", "link")
    os.remove(f"{r}/real")
    write(f"{r}/real/sub/mine.txt", "mine\n")
    os.symlink("real", f"{r}/alias")
    got = t.bash(runat, "HEAD", "--with", "alias/sub", "--", "true", cwd=r)
    t.expect(got.rc == 64 and os.path.isfile(f"{far}/sub/keep.txt"), "run-at: --with through a link never removes anything outside the copy", (got.rc, got.err[-200:]))
    os.remove(f"{r}/alias")
    os.symlink(far, f"{r}/alias")
    got = t.bash(runat, "HEAD", "--with", "alias/sub", "--", "true", cwd=r)
    t.expect(got.rc == 64 and "symbolic link" in got.err and os.path.isfile(f"{far}/sub/keep.txt"), "run-at: --with a folder outside, through a link, is refused", (got.rc, got.err[-200:]))
    t.git(r, "rm", "-q", "--cached", "real")
    t.git(r, "commit", "-q", "-m", "no link")
    os.remove(f"{r}/alias")
    shutil.rmtree(f"{r}/real")
    write(f"{r}/only/secret.local", "mine\n")
    got = t.bash(runat, "HEAD", "--with", "only", "--", "true", cwd=r)
    t.expect(got.rc == 64 and "Git lists no files" in got.err, "run-at: --with a folder that holds only ignored files is refused", (got.rc, got.err[-200:]))
    got = t.bash(runat, "HEAD", "--with", "deps", "--", "cat", "deps/lib.txt", cwd=r)
    t.expect(got.rc == 0 and got.out == "lib", "run-at: --with an ignored folder named itself copies it", (got.rc, got.out, got.err[-200:]))
    got = t.bash(runat, "HEAD", "--with", "tests", "--", "sh", "-c", 'ln -s "$0/deps" . && cat deps/lib.txt', r, cwd=r)
    t.expect(got.rc == 0 and got.out == "lib", "run-at: the command can link ignored dependencies into the copy", (got.rc, got.out, got.err[-200:]))
    got = t.bash(runat, "HEAD", "--with", "sub dir", "--", "cat", "sub dir/new.txt", cwd=f"{r}/tests")
    t.expect(got.rc == 0 and got.out == "new", "run-at: --with a folder, from a folder below the root", (got.rc, got.out, got.err[-200:]))


def many_files(t: Section, runat: str) -> None:
    """Files are copied and compared folder by folder: nothing is lost or changed, and more files in a folder do not mean more programs."""
    r = t.init(t.path("many-files"))
    names = ["-C", "@z", "._a", "a b/-x/g", "a b/h", "$(id)", "d/x*"]
    for name in names:
        write(f"{r}/{name}", f"{name}\n", 0o755 if name == "@z" else 0o640)
    write(f"{r}/both.txt", "base\n")
    t.git(r, "add", "-A")
    t.git(r, "commit", "-q", "-m", "base")
    t.git(r, "checkout", "-q", "-b", "other")
    write(f"{r}/both.txt", "other\n")
    t.git(r, "commit", "-q", "-a", "-m", "other")
    t.git(r, "checkout", "-q", "-")
    write(f"{r}/both.txt", "mine\n")
    t.git(r, "commit", "-q", "-a", "-m", "mine")
    t.git(r, "merge", "-q", "other", ok=False)   # in conflict: Git lists both.txt three times
    look = "find . -name .git -prune -o -type f -exec cksum {} + | sort -k3; test -x ./@z"
    here = t.run(look, cwd=r)
    got = t.bash(runat, "--worktree", "--", "sh", "-c", look, cwd=r)
    t.expect(got.rc == here.rc == 0 and got.out == here.out and len(got.lines) == len(names) + 1,
             "run-at --worktree: every file arrives, odd names and a conflict included", (got.rc, got.out, here.out, got.err[-300:]))
    for i in range(5):
        write(f"{r}/d/sub-{i}/x.txt", "x\n")   # Git lists these between the files of d
    few = [programs_started(t, runat, *start, "--", "true", cwd=r) for start in (["HEAD"], ["--worktree"])]
    for i in range(600):
        write(f"{r}/d/{i}.txt", f"{i}\n")
        write(f"{r}/d/sub-{i % 5}.{i}.txt", "x\n")
    t.git(r, "add", "d/1.txt", "d/sub-3.8.txt")
    many = [programs_started(t, runat, *start, "--", "true", cwd=r) for start in (["HEAD"], ["--worktree"])]
    t.expect(few[0] > 0 and many[0] == few[0] and many[1] <= few[1] + 3, "run-at: more files in the same folders do not start more programs", (few, many))
    got = t.bash(runat, "--worktree", "--", "sh", "-c", 'ls d | wc -l | tr -d " "; cat d/599.txt; echo changed >> "$0/d/599.txt"', r, cwd=r)
    t.expect(got.rc == 67 and got.out.split() == ["1206", "599"], "run-at: copies more than one batch, and still notices a change in the last file",
             (got.rc, got.out, got.err[-300:]))
