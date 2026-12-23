"""Vial proposals: dated status changes through proposal.sh, open proposals in locate.sh --show,
and older proposals kept readable and migrated without losing their text."""
import os
import re

from .harness import Section, has, read, snap, write

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "vial-learn", "templates", "proposal.md")
NEW = (read(TEMPLATE).replace("{{YYYY-MM-DD}}", "2026-12-01").replace("{{Proposed change in one line}}", "Shorter records")
       .replace("{{the Vial skill, script or instruction to change}}", "vial-task").replace("{{the evidence: task, correction, failure}}", "task X"))
LEGACY = "---\nstatus: adopted (vial-dev PR #45, 19 Dec)\ntarget: x\ndate: 2026-12-19\n---\n# Old adopted idea\n\nBody kept  \nexactly"


def run(t: Section) -> None:
    helper = os.path.join(t.root, "skills", "vial-learn", "scripts", "proposal.sh")
    loc = os.path.join(t.root, "skills", "vial-task", "scripts", "locate.sh")
    v = t.path("vault")
    props = f"{v}/proposals"
    repo = t.init(t.path("repo"), "first")
    write(f"{v}/proj/CONTEXT.md", "---\nrepo: %s\nrepo-root: %s\n---\n# proj\n"
          % (os.path.realpath(repo + "/.git"), t.git(repo, "rev-list", "--max-parents=0", "HEAD")))

    def prop(name: str, text: str = NEW) -> str:
        return write(f"{props}/{name}.md", text)

    def set_(path: str, status: str, source: str = "maintainer: \"ok\""):
        return t.bash(helper, "set", path, status, source)

    def history(path: str) -> list:
        return re.findall(r"^- \S+ .+$", read(path).split("## Status history", 1)[-1], re.M)

    # AC-1: create (template), approve, adopt; decline another; each change adds one dated line, nothing else changes.
    a = prop("a")
    body = read(a).split("---\n", 2)[2]
    r1, r2 = set_(a, "approved"), set_(a, "adopted", "https://example.invalid/pull/7")
    text = read(a)
    t.expect(r1.rc == 0 and r2.rc == 0 and re.search(r"^status: adopted$", text, re.M) and len(history(a)) == 3
             and re.search(r"^- \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4} approved — maintainer: \"ok\"$", text, re.M)
             and history(a)[-1].endswith("adopted — https://example.invalid/pull/7") and re.search(r"^updated: \d{4}-", text, re.M)
             and text.split("---\n", 2)[2].startswith(body.split("## Status history")[0]),
             "proposals: approve then adopt; each change adds one dated history line with its source", text)
    b = prop("b")
    r = set_(b, "declined", "maintainer: \"no, not needed\"")
    t.expect(r.rc == 0 and re.search(r"^status: declined$", read(b), re.M), "proposals: declining closes a proposal", r.err)

    # Refusals leave the file unchanged.
    c = prop("c")
    approve_c = set_(c, "approved")
    os.makedirs(t.path("elsewhere/proposals"))
    foreign = write(t.path("elsewhere/notes.md"), NEW)
    os.symlink(c, f"{props}/linked.md")
    before = snap(v)
    bad = {
        "unknown status": set_(c, "done"),
        "missing source": set_(c, "adopted", " "),
        "closed to open": set_(a, "approved"),
        "closed to closed": set_(b, "adopted", "PR #8"),
        "approve twice": set_(c, "approved", "again"),
        "adopted without what settled it": set_(c, "adopted", "ok"),
        "adopted in part without what remains": set_(c, "adopted in part", "PR #3"),
        "adopted in part with an empty remainder": set_(c, "adopted in part", "PR #3; remaining:"),
        "adopted with words, not a reference": set_(c, "adopted", "no PR yet"),
        "adopted on APPROVED": set_(c, "adopted", "APPROVED"),
        "a symbolic link": set_(f"{props}/linked.md", "approved"),
        "outside a proposals folder": set_(foreign, "approved"),
    }
    t.expect(approve_c.rc == 0 and all(x.rc != 0 for x in bad.values()) and snap(v) == before and read(foreign) == NEW,
             "proposals: unknown status, missing source, reopening, closed changes, repeats, links and foreign paths are refused",
             {k: (x.rc, x.err.strip()) for k, x in bad.items()})

    d = prop("d")
    steps = [set_(d, "approved"), set_(d, "adopted in part", "PR #4; remaining: the locator part"),
             set_(d, "adopted in part", "PR #5; remaining: docs"), set_(d, "adopted", "PR #6")]
    t.expect(all(x.rc == 0 for x in steps) and len(history(d)) == 5 and re.search(r"^status: adopted$", read(d), re.M),
             "proposals: partial adoption can be updated, then closed as adopted", [x.err for x in steps])
    os.remove(d)

    # AC-2: --show lists open proposals one line each; closed ones are not listed; nothing without proposals.
    out = t.bash(loc, v, "--show", repo).out
    lines = [ln for ln in out.splitlines() if ln.startswith("proposal: ")]
    t.expect(len(lines) == 1 and f"proposal: {c} | status: approved | updated: " in lines[0] and lines[0].endswith("| Shorter records")
             and "proposal:" not in t.bash(loc, v, repo).out,
             "proposals: locate.sh --show lists each open proposal on one line, not closed ones, and only with --show", lines)
    set_(c, "superseded", "SPEC-099")
    t.expect(not [ln for ln in t.bash(loc, v, "--show", repo).out.splitlines() if ln.startswith("proposal: ")],
             "proposals: nothing is listed when every proposal is closed")
    for i in range(150):
        prop(f"many-{i:03d}")
    many = t.bash(loc, v, "--show", repo)
    plines = [ln for ln in many.out.splitlines() if ln.startswith("proposal")]
    t.expect(many.rc == 0 and len(plines) == 21 and plines[-1] == f"proposals: 130 more open in {v}/proposals"
             and f"===== {v}/proj/CONTEXT.md" in many.out,
             "proposals: at most 20 open proposals are listed, then a count; the rest of --show follows", (many.rc, plines[-2:]))
    for i in range(150):
        os.remove(f"{props}/many-{i:03d}.md")

    # AC-4: an older proposal is listed (recorded status, no date) and migrates with its text kept byte for byte.
    old = prop("old", LEGACY)
    line = [ln for ln in t.bash(loc, v, "--show", repo).out.splitlines() if ln.startswith("proposal: ")]
    m = t.bash(helper, "migrate", old)
    migrated = read(old)
    again = t.bash(helper, "migrate", old)
    gone = [ln for ln in t.bash(loc, v, "--show", repo).out.splitlines() if ln.startswith("proposal: ")]
    t.expect(line == [f"proposal: {old} | status: adopted (vial-dev PR #45, 19 Dec) | updated: - | Old adopted idea"]
             and m.rc == 0 and "# Old adopted idea\n\nBody kept  \nexactly\n" in migrated and re.search(r"^created: 2026-12-19$", migrated, re.M)
             and "status recorded before dated history" in migrated and again.rc != 0 and not gone,
             "proposals: an older proposal is listed until migrated; migration keeps its text and runs once",
             (line, m.err, migrated[-300:], gone))
    deco = prop("deco", LEGACY.replace("adopted (vial-dev PR #45, 19 Dec)", "proposed (awaiting review)"))
    md, ad = t.bash(helper, "migrate", deco), set_(deco, "approved")
    direct = prop("direct", LEGACY.replace("adopted (vial-dev PR #45, 19 Dec)", "approved (maintainer, 19 Dec)"))
    dr = set_(direct, "adopted", "PR #9")
    odd = prop("odd", LEGACY.replace("adopted (vial-dev PR #45, 19 Dec)", "adopted? pending confirmation"))
    t.bash(helper, "migrate", odd)
    shown = t.bash(loc, v, "--show", repo).out
    t.expect(md.rc == 0 and ad.rc == 0 and dr.rc == 0 and len(history(direct)) == 2
             and "approved (maintainer, 19 Dec) — status recorded before dated history" in read(direct)
             and f"proposal: {odd} | status: adopted? pending confirmation" in shown,
             "proposals: a decorated older status can be approved after migration; a direct change keeps the old status as "
             "history; an unrecognised status stays listed", (md.err, ad.err, dr.err, read(direct)[-200:]))
