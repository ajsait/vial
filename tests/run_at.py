"""Verify: run-at.sh runs a command against another revision, or a changed copy, without touching the working tree."""
import os
import shutil

from typing import Optional

from .harness import Result, Section, read, write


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
    write(f"{v}/untracked.txt", "new\n")
    rc = at("--worktree", "--", "sh", "-c", 'git -C "$VTOP" stash -q -u', env={"VTOP": v}).rc
    t.git(v, "stash", "pop", "-q")
    t.expect(rc == 67, "run-at: a run that leaves the working tree stashed exits 67", f"rc={rc}", fail_name="run-at: stash guard")
