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
