"""Onboard identity: a project's first commit is its identity; path-only projects fail closed until confirmed."""
import os

from .harness import Section, count, has, read, write
from .onboard import LOCATE, ONBOARD


def run(t: Section) -> None:
    onb, loc = os.path.join(t.root, ONBOARD), os.path.join(t.root, LOCATE)
    lv3 = t.path("id-vault")
    os.makedirs(lv3)
    idp = lambda name: t.path("id", name)  # noqa: E731
    old = t.init(idp("old"), "A root")
    t.bash(onb, lv3, "--id", "proj", old)
    write(f"{lv3}/proj/tasks/t.md", "secret task\n")
    r0 = has(read(f"{lv3}/proj/CONTEXT.md"), "^repo-root: " + t.git(old, "rev-list", "--max-parents=0", "HEAD"))
    os.rename(old, idp("moved"))
    t.init(old, "B root")
    lo = t.bash(loc, lv3, old, merge=True)
    r2 = t.bash(onb, lv3, "--rebind", "proj", old).rc
    r3 = t.bash(onb, lv3, "--rebind", "proj", idp("moved")).rc
    t.expect(r0 and lo.rc == 2 and f"identity-mismatch: {lv3}/proj" in lo.out and "secret" not in lo.out and r2 == 12 and r3 == 0
             and t.bash(loc, lv3, idp("moved")).rc == 0 and t.bash(loc, lv3, old).rc != 0,
             "onboard: a project's first commit is its identity: a different repository at the old path never matches, the moved one rebinds",
             f"r={r0}/{lo.rc}/{r2}/{r3} {lo.out}", fail_name="onboard: identity")
    t.init(idp("other"), "D root")
    t.bash(onb, lv3, "--id", "dproj", idp("other"))
    t.run(["rm", "-rf", idp("other")])
    t.init(idp("e"), "E root")
    lo = t.bash(loc, lv3, idp("e"), merge=True).out
    t.expect(f"moved?: {lv3}/dproj" not in lo, "locate: a moved project is suggested only if its first commit is in this checkout", lo,
             fail_name="locate: moved hint by identity")

    f = t.init(idp("f"))
    t.bash(onb, lv3, "--id", "fproj", f)
    ctx = read(f"{lv3}/fproj/CONTEXT.md")
    r_a, c_a = count(ctx, "^repo-root:"), count(ctx, "^confirmed-checkout:")
    l0 = t.bash(loc, lv3, f, merge=True)
    t.git(f, "commit", "-q", "--allow-empty", "-m", "F root")
    lo = t.bash(loc, lv3, f, merge=True)
    co = t.bash(onb, lv3 + "/", "--confirm-identity", "fproj", f, merge=True)
    ctx = read(f"{lv3}/fproj/CONTEXT.md")
    t.expect(r_a == 0 and c_a == 1 and l0.rc == 0 and lo.rc == 0 and "identity: record this project's first commit" in lo.out
             and co.rc == 0 and "identity recorded" in co.out and has(ctx, "^repo-root: " + t.git(f, "rev-list", "--max-parents=0", "HEAD"))
             and not has(ctx, "^confirmed-checkout:"),
             "onboard: a project onboarded before its first commit is confirmed for that checkout, then its first commit is recorded",
             f"{r_a}/{c_a}/{l0.rc}/{lo.rc}/{co.rc} {l0.out} {lo.out} {co.out}", fail_name="onboard: identity before first commit")

    # fail closed: the same path, another repository with no first commit, is shown nothing until confirmed
    k = t.init(idp("k"))
    t.bash(onb, lv3, "--id", "kproj", k)
    write(f"{lv3}/kproj/tasks.md", "---\nstatus: open\n---\n# k secret task\n")
    os.rename(k, idp("k-moved"))
    t.init(k)
    lk = t.bash(loc, lv3, "--show", k, merge=True)
    bk = t.bash(onb, lv3, k, merge=True)
    rw = t.bash(onb, lv3 + "/", "--confirm-identity", "nope", k).rc
    rck = t.bash(onb, lv3, "--confirm-identity", "kproj", k).rc
    t.expect(lk.rc == 5 and f"unconfirmed: {lv3}/kproj" in lk.out and "project: " not in lk.out and "secret" not in lk.out
             and bk.rc == 13 and rw == 10 and rck == 0 and t.bash(loc, lv3, k).rc == 0,
             "locate: a path-only project shows nothing to another checkout at its path until the user confirms (exit 5), then matches that checkout",
             f"{lk.rc}/{bk.rc}/{rw}/{rck} {lk.out} {bk.out}", fail_name="locate: path-only fail closed")
    rpath = t.init(idp("r"))
    t.bash(onb, lv3, "--id", "rproj", rpath)
    t.bash(onb, lv3, "--offboard", "rproj")
    o1 = t.bash(onb, lv3, rpath, merge=True)
    t.bash(onb, lv3, "--offboard", "rproj")
    os.rename(rpath, idp("r-moved"))
    t.init(rpath)
    o2 = t.bash(onb, lv3, rpath, merge=True)
    t.expect(o1.rc == 0 and f"reactivated: {lv3}/rproj" in o1.out and "reactivated" not in o2.out
             and count(read(f"{lv3}/rproj/CONTEXT.md"), "^status: offboarded") == 1,
             "onboard: a project registered before its first commit is reactivated only for its confirmed checkout, never for another empty repository at the path",
             f"{o1.rc}/{o2.rc} {o1.out} | {o2.out}", fail_name="onboard: path-only reactivation")
    h = t.init(idp("h"), "h")
    oh = t.bash(onb, lv3, "--confirm-identity", "fproj", h, merge=True)
    t.expect(oh.rc == 10 and not os.path.exists(f"{lv3}/h"), "onboard: --confirm-identity refuses a checkout no project's path matches, creating nothing",
             f"{oh.rc} {oh.out}", fail_name="onboard: confirm refusals")
    g = t.init(idp("g"), "G root")
    t.bash(onb, lv3, "--id", "gproj", g)
    os.rename(g, idp("g-moved"))
    t.init(g, "other")
    lo = t.bash(loc, lv3, idp("g-moved"), merge=True).out
    t.expect(f"moved?: {lv3}/gproj" in lo, "locate: a project whose old path now holds another repository is still offered as moved", lo,
             fail_name="locate: reused path hint")

    # fail closed: an empty repository, or a shallow clone, at a project's path cannot prove it is that project
    c = t.init(idp("c"), "C root")
    t.bash(onb, lv3, "--id", "cproj", c)
    os.rename(c, idp("c-moved"))
    t.init(c)
    lo = t.bash(loc, lv3, c, merge=True)
    os.rename(idp("moved"), idp("moved2"))
    t.run(["git", "clone", "-q", "--depth", "1", "file://" + idp("moved2"), idp("shallow")])
    t.git(idp("moved2"), "commit", "-q", "--allow-empty", "-m", "two")
    t.run(["git", "clone", "-q", "--depth", "1", "file://" + idp("moved2"), idp("shallow2")])
    so = t.bash(onb, lv3, "--rebind", "proj", idp("shallow2"), merge=True)
    t.expect(lo.rc == 2 and f"identity-mismatch: {lv3}/cproj" in lo.out and so.rc == 12 and "shallow clone" in so.out,
             "onboard: identity fails closed for an empty repository at the old path and explains a shallow clone",
             f"r={lo.rc}/{so.rc} {lo.out} {so.out}", fail_name="onboard: identity fail closed")
