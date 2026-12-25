"""Onboard lifecycle: offboard, reactivate, rebind after a move; refusals that change nothing."""
import os
import shutil
import stat

from .harness import Section, has, read, snap, write
from .onboard import LOCATE, ONBOARD


def run(t: Section) -> None:
    onb, loc = os.path.join(t.root, ONBOARD), os.path.join(t.root, LOCATE)
    lv2 = t.path("life-vault")
    os.makedirs(lv2)
    app = t.init(t.path("life", "app"), "init")
    write(f"{app}/AGENTS.md", "Run make test.\n")
    original = snap(app)
    t.bash(onb, lv2, "--id", "app", app)
    write(f"{lv2}/app/tasks/note.md", "kept\n")
    rc1 = t.bash(onb, lv2, "--offboard", "app").rc
    rc2 = t.bash(loc, lv2, app).rc
    r3 = t.bash(onb, lv2, app, merge=True)
    t.expect(rc1 == 0 and rc2 == 2 and r3.rc == 0 and f"reactivated: {lv2}/app" in r3.out and os.path.isfile(f"{lv2}/app/tasks/note.md")
             and sum("app" in n for n in os.listdir(lv2)) == 1 and t.bash(loc, lv2, app).rc == 0,
             "onboard: offboarding keeps the knowledge and stops matching; re-onboarding reactivates the same project",
             f"rc={rc1}/{rc2}/{r3.rc} {r3.out}", fail_name="onboard: offboard/reactivate")
    moved = t.path("life", "app-moved")
    os.rename(app, moved)
    lo = t.bash(loc, lv2, moved, merge=True)
    on = t.bash(onb, lv2, "--id", "app", moved, merge=True)
    new = t.bash(onb, lv2, "--id", "app-new", moved, merge=True)   # onboarded as a new project by mistake: the note's two steps, in order
    note = new.out.find(f"ask the user to delete {lv2}/app-new (you never do), then use --rebind <id>")
    early = t.bash(onb, lv2, "--rebind", "app", moved).rc
    shutil.rmtree(f"{lv2}/app-new")
    rc3 = t.bash(onb, lv2, "--rebind", "app", moved).rc
    t.expect(new.rc == 0 and note >= 0 and early == 11 and rc3 == 0, "onboard: a moved project onboarded as a new one: the note's steps, in their order, rebind it",
             f"rc={new.rc}/{early}/{rc3} {new.out}")
    t.expect(lo.rc == 2 and f"moved?: {lv2}/app" in lo.out and on.rc == 4 and "--rebind app" in on.out and rc3 == 0
             and t.bash(loc, lv2, moved).rc == 0 and os.path.isfile(f"{lv2}/app/tasks/note.md"),
             "onboard: a moved repository is hinted, named, and rebound to its project with its knowledge",
             f"rc={lo.rc}/{on.rc}/{rc3} {lo.out} {on.out}", fail_name="onboard: rebind")
    t.expect(snap(moved) == original, "onboard: reactivation and rebind preserve the checkout without adding a Claude file")
    clone = t.path("life", "app-clone")
    t.run(["git", "clone", "-q", moved, clone])
    rc = t.bash(onb, lv2, "--rebind", "app", clone).rc
    t.expect(rc == 9 and t.bash(loc, lv2, moved).rc == 0, "onboard: rebind refused for a second clone while the original exists (exit 9)",
             f"rc={rc}", fail_name="onboard: rebind second clone")
    os.chmod(f"{lv2}/app/CONTEXT.md", 0o600)
    t.bash(onb, lv2, "--offboard", "app")
    t.bash(onb, lv2, moved)
    mode = stat.S_IMODE(os.stat(f"{lv2}/app/CONTEXT.md").st_mode)
    t.expect(mode == 0o600, "onboard: lifecycle edits keep a private CONTEXT.md private", oct(mode), fail_name="onboard: mode kept")
    b0 = write(f"{lv2}/broken/CONTEXT.md", "---\nrepo: /gone/broken.git\n# no closing line\nstatus: active\n")
    before = read(b0)
    rcb = t.bash(onb, lv2, "--offboard", "broken").rc
    t.expect(rcb == 10 and read(b0) == before,
             "onboard: refuses a CONTEXT.md whose front matter is not closed (not a registered project, exit 10), changing nothing",
             f"rc={rcb}", fail_name="onboard: unclosed front matter")
    shutil.rmtree(f"{lv2}/broken")

    rc = t.bash(onb, lv2, "--offboard", "nope").rc
    write(f"{lv2}/oldproj/CONTEXT.md", "---\nrepo: /gone/oldproj.git\nstatus: offboarded\n---\n")
    lo = t.bash(loc, lv2, clone, merge=True).out
    t.expect(f"moved?: {lv2}/oldproj (offboarded" in lo, "locate: an offboarded project whose repository is gone is hinted too", lo,
             fail_name="locate: offboarded moved hint")
    # A repository without commits has nothing to compare: only a project that recorded no first commit could be it.
    write(f"{lv2}/known/CONTEXT.md", f"---\nrepo: /gone/known.git\nrepo-root: {'a' * 40}\n---\n")
    empty = t.path("life", "empty")
    t.run(["git", "init", "-q", empty])
    lo = t.bash(loc, lv2, empty, merge=True)
    t.expect(lo.rc == 2 and "known" not in lo.out and "oldproj" in lo.out, "locate: an empty repository is not offered projects with a known first commit",
             lo.out, fail_name="locate: empty repository hint")
    shutil.rmtree(f"{lv2}/known")
    shutil.rmtree(f"{lv2}/oldproj")
    outside = write(t.path("life", "outside", "CONTEXT.md"), "---\nrepo: /x\n---\n")
    rc2 = t.bash(onb, lv2, "--offboard", "../life/outside").rc
    t.expect(rc == 10 and rc2 == 10 and read(outside) == "---\nrepo: /x\n---\n",
             "onboard: offboarding an unknown project, or a path instead of an id, exits 10 and changes nothing", f"rc={rc}/{rc2}",
             fail_name="onboard: offboard unknown")
    rc = t.bash(onb, lv2, "--rebind", "other", moved).rc
    t.bash(onb, lv2, "--offboard", "app")
    write(f"{lv2}/other/CONTEXT.md", "---\nrepo: /gone/other.git\n---\n")
    rb = t.bash(onb, lv2, "--rebind", "other", moved, merge=True)
    t.expect(rb.rc == 11 and "offboarded project" in rb.out and "repo: /gone/other.git" in read(f"{lv2}/other/CONTEXT.md"),
             "onboard: rebind refuses a checkout an offboarded project still claims (exit 11)", f"rc={rb.rc}",
             fail_name="onboard: rebind offboarded claimant")
    left = [os.path.join(d, n) for d, ds, fs in os.walk(lv2) for n in fs + ds if n.startswith(".onboard-edit.")]
    t.expect(not left, "onboard: lifecycle edits leave no working copies", " ".join(left), fail_name="onboard: edit leftovers")
    t.expect(rc == 11, "onboard: rebinding a checkout that already belongs to a project exits 11", f"rc={rc}", fail_name="onboard: rebind owned checkout")
