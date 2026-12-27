"""Locator behaviour: skills/vial-task/scripts/locate.sh finds the project, lists open task records, exits by cause."""
import os
import shutil

from .harness import Section, has, programs_started, stub, write


def run(t: Section) -> None:
    loc = os.path.join(t.root, "skills", "vial-task", "scripts", "locate.sh")
    vault = t.path("agent vault")
    os.makedirs(vault)
    repo_a, repo_b, wt_a = t.path("repo-a"), t.path("repo-b"), t.path("wt-a")
    t.init(repo_a, "init")
    t.init(repo_b)
    t.git(repo_a, "worktree", "add", "-q", wt_a, "-b", "feature")
    common_a = os.path.realpath(os.path.join(repo_a, ".git"))
    root_a = t.git(repo_a, "rev-list", "--max-parents=0", "HEAD")
    write(f"{vault}/alpha/CONTEXT.md", f"---\nrepo: {common_a}\nrepo-root: {root_a}\n---\n# Alpha\n")
    write(f"{vault}/alpha-old/CONTEXT.md", "---\nrepo: /nonexistent/.git\n---\n# Old\n")
    write(f"{vault}/alpha/tasks/2026-01-01-fix.md", "---\nstatus: in-progress\nbranch: feature\n---\n# Fix paging\n")
    write(f"{vault}/alpha/tasks/2025-12-01-old.md", "---\nstatus: done\nbranch: main\n---\n# Old work\n")

    r = t.bash(loc, vault, repo_a)
    t.expect(r.rc == 0 and has(r.out, f"^project: {vault}/alpha$"), "locator: single match", f"rc={r.rc}")
    t.expect(has(r.out, "open: .*2026-01-01-fix.md \\| status: in-progress \\| branch: feature \\| Fix paging"), "locator: lists open record")
    t.expect(not has(r.out, "2025-12-01-old"), "locator: hides done record")
    for state in ("pending", "paused", "cancelled"):
        path = f"{vault}/alpha/tasks/{state}.md"
        write(path, f"---\nstatus: {state}\n---\n# Test\n")
        listed = t.bash(loc, vault, repo_a)
        t.expect(listed.rc == 0 and (path in listed.out) == (state != 'cancelled'), f"locator: visibility of {state}")
        os.remove(path)
    # v1-sweep ticket 39: the scope is in front of the agent before its next vault command, right after the project.
    t.expect(r.out.split("\n")[1:2] == ["scope: never list or search the vault root or other projects' folders unless the user asks; open other vault files only by the exact paths Vial gives"],
             "locator: prints the project's scope after the project line", r.out[:200], fail_name="locator: scope line")
    r = t.bash(loc, vault, wt_a)
    t.expect(r.rc == 0 and has(r.out, f"^project: {vault}/alpha$"), "locator: linked worktree resolves to same project", f"rc={r.rc}",
             fail_name="locator: linked worktree")
    r = t.bash(loc, vault, "--show", repo_a)
    t.expect(r.rc == 0 and has(r.out, "^===== .*alpha/CONTEXT.md$") and has(r.out, "^# Fix paging$"),
             "locator --show: prints project context and the single open record", f"rc={r.rc}", fail_name="locator --show")
    # Linked specs and decisions (ticket 20): IDs and relative links, once each; never archives, outside or symlinks.
    a = f"{vault}/alpha"
    write(f"{a}/specs/SPEC-003-rounding.md", "SPEC-BODY current\n")
    write(f"{a}/specs/archive/SPEC-003-rounding.r2.md", "SPEC-ARCHIVED\n")
    write(f"{a}/decisions/ADR-002-cents.md", "ADR-BODY integer cents\n")
    write(f"{a}/decisions/ADR-0021-other.md", "ADR-WRONG-ID\n")
    write(f"{vault}/beta/decisions/ADR-007-outside.md", "ADR-OUTSIDE\n")
    write(f"{vault}/secret.md", "SECRET\n")
    os.symlink(f"{vault}/secret.md", f"{a}/decisions/ADR-005-link.md")
    write(f"{a}/tasks/2026-01-01-fix.md", "---\nstatus: in-progress\nbranch: feature\n---\n# Fix paging\n\n"
          "- Spec: `../specs/SPEC-003-rounding.md` (r3), also SPEC-003.\n- ADR-002: integer cents.\n"
          "- Old: [r2](../specs/archive/SPEC-003-rounding.r2.md). Other: `../../beta/decisions/ADR-007-outside.md`, ADR-005.\n")
    out = t.bash(loc, vault, "--show", repo_a).out
    t.expect(has(out, f"^===== {a}/specs/SPEC-003-rounding.md$") and "SPEC-BODY current" in out
             and has(out, f"^===== {a}/decisions/ADR-002-cents.md$") and "ADR-BODY integer cents" in out,
             "locator --show: prints the specs and decisions the open record refers to", fail_name="locator --show: linked documents")
    t.expect(out.count("SPEC-BODY current") == 1 and out.count("ADR-BODY") == 1, "locator --show: each linked document once",
             fail_name="locator --show: linked documents once")
    t.expect(not any(m in out for m in ("SPEC-ARCHIVED", "ADR-WRONG-ID", "ADR-OUTSIDE", "SECRET")),
             "locator --show: no archived revision, other ID, outside file or symbolic link", fail_name="locator --show: linked document limits")
    t.expect("ADR-BODY" not in t.bash(loc, vault, repo_a).out, "locator: linked documents only with --show",
             fail_name="locator: linked documents only with --show")
    # A relative link to a file without an ID; a file name with a newline must not print a path outside the project.
    write(f"{a}/decisions/cents-notes.md", "NOTES-BODY no ID\n")
    write(f"{a}/decisions/ADR-008-a\nleak.md", "ODD-NAME\n")
    write(f"{t.tmp}/leak.md", "LEAK-BODY\n")
    with open(f"{a}/tasks/2026-01-01-fix.md", "a") as f:
        f.write("- Notes: [cents](../decisions/cents-notes.md); ADR-008.\n")
    out = t.bash(loc, vault, "--show", repo_a).out
    t.expect(has(out, f"^===== {a}/decisions/cents-notes.md$") and "NOTES-BODY" in out,
             "locator --show: prints a relatively linked decision without an ID", fail_name="locator --show: relative link")
    t.expect("LEAK-BODY" not in out and not has(out, "^===== leak.md$"),
             "locator --show: prints only linked paths inside the project", fail_name="locator --show: linked path guard")
    write(f"{a}/policy.md", "# Delivery policy\n- POLICY-BODY independent review\n")
    out = t.bash(loc, vault, "--show", repo_a).out
    t.expect(has(out, f"^===== {a}/policy.md$") and "POLICY-BODY" in out, "locator --show: prints the project's policy",
             fail_name="locator --show: policy")
    t.expect("POLICY-BODY" not in t.bash(loc, vault, repo_a).out, "locator: policy only with --show",
             fail_name="locator: policy only with --show")
    write(f"{vault}/alpha/tasks/2026-01-02-second.md", "---\nstatus: blocked\nbranch: other\n---\n# Second task\n")
    r = t.bash(loc, vault, "--show", repo_a)
    t.expect(r.rc == 0 and not has(r.out, "^# Fix paging$") and "ADR-BODY" not in r.out and has(r.out, "open: .*second.md"),
             "locator --show: lists but does not print records when several are open", f"rc={r.rc}", fail_name="locator --show with several open")
    rc = t.bash(loc, vault, repo_b).rc
    t.expect(rc == 2, "locator: not onboarded exits 2", f"rc={rc}", fail_name="locator: not onboarded")
    rc = t.bash(loc, vault, t.tmp).rc
    t.expect(rc == 3, "locator: not a checkout exits 3", f"rc={rc}", fail_name="locator: not a checkout")
    rc = t.bash(loc, t.path("missing"), repo_a).rc
    t.expect(rc == 1, "locator: missing vault exits 1", f"rc={rc}", fail_name="locator: missing vault")
    odd_notes(t, loc, vault, repo_a)
    os.makedirs(f"{vault}/alpha-copy")
    shutil.copy(f"{vault}/alpha/CONTEXT.md", f"{vault}/alpha-copy/CONTEXT.md")
    rc = t.bash(loc, vault, repo_a).rc
    t.expect(rc == 4, "locator: ambiguous exits 4", f"rc={rc}", fail_name="locator: ambiguous")


def odd_notes(t: Section, loc: str, vault: str, repo: str) -> None:
    """All notes are read in one go: each keeps its own values, and more notes do not mean more programs."""
    tasks, lessons, proposals = (f"{vault}/{d}" for d in ("alpha/tasks", "alpha/lessons", "proposals"))
    write(f"{tasks}/a empty.md", "")
    write(f"{tasks}/b=c.md", "---\nstatus:\nstatus: done\nbranch: x: y\nbranch: z\n---\n# First\n# Second\n")
    write(f"{tasks}/d open block.md", "---\nstatus: done\n# In the block\n")
    write(f"{tasks}/e body.md", "# No block\nstatus: done\n")
    write(f"{tasks}/f windows.md", "---\nstatus: done \r\nbranch: q\n---\n# Hidden\n")
    os.symlink(f"{tasks}/e body.md", f"{tasks}/g link.md")
    write(f"{lessons}/a.md", "---\nstatus: active\napplies-when: a | \"b\" \\n $(id)\n---\n")
    write(f"{lessons}/b.md", "---\nstatus: superseded\napplies-when: never\n---\n")
    write(f"{lessons}/c.md", "---\napplies-when: c\nstatus: active\n---\n")
    for name, text in {"open": "status: proposed\nupdated: 1", "part": "status: adopted in part; x\nupdated: 1", "old": "status: adopted",
                       "closed": "status: adopted (PR 1)\nupdated: 1"}.items():
        write(f"{proposals}/{name}.md", f"---\n{text}\n---\n")
    write(f"{proposals}/none.md", "status: proposed\n")
    out = t.bash(loc, vault, "--show", repo).out
    rows = [line.split("tasks/", 1)[1] for line in out.splitlines() if line.startswith("open: ") and line.split("tasks/", 1)[1][1] in " ="]
    t.expect(rows == ["a empty.md | status: unknown | branch:  | ", "b=c.md | status: unknown | branch: x: y | First",
                      "d open block.md | status: unknown | branch:  | In the block", "e body.md | status: unknown | branch:  | No block"],
             "locator: odd records keep their own status, branch and title", rows)
    found = [line.rsplit("lessons/", 1)[1] for line in out.splitlines() if line.startswith("lesson: ")]
    t.expect(found == ['a.md | a | "b" \\n $(id)', "c.md | c"], "locator: each lesson has its own trigger, as written", found)
    t.expect(has(out, "^proposals: 3 open"), "locator: counts the open proposals", [line for line in out.splitlines() if line.startswith("proposals")])
    # A note in an old encoding, or one that cannot be read, never stops the others.
    with open(f"{lessons}/d.md", "wb") as f:
        f.write(b"---\nstatus: active\napplies-when: caf\xe9 \xff\n---\n")
    write(f"{lessons}/e.md", "---\nstatus: active\napplies-when: e\n---\n")
    write(f"{lessons}/f.md", "---\nstatus: active\napplies-when: f\n---\n")
    with open(f"{proposals}/latin.md", "wb") as f:
        f.write(b"---\nstatus: adopted caf\xe9\nupdated: 1\n---\n")
    os.chmod(f"{lessons}/e.md", 0)
    r = t.run(["bash", "-c", '"$@" 2>&1 | LC_ALL=C tr -d "\\377\\351"', "-", "bash", loc, vault, "--show", repo], env={"LC_ALL": "en_US.UTF-8"})
    os.chmod(f"{lessons}/e.md", 0o600)
    found = [line.rsplit("lessons/", 1)[1] for line in r.out.splitlines() if line.startswith("lesson: ")]
    t.expect([x[:4] for x in found if os.geteuid() or "e.md" not in x] == ["a.md", "c.md", "d.md", "f.md"] and "proposals: 3 open" in r.out and (not os.geteuid() or "cannot read: " + f"{lessons}/e.md" in r.out),
             "locator: a note in another encoding or without read permission does not hide the others", r.out)
    os.remove(f"{lessons}/d.md"), os.remove(f"{proposals}/latin.md")
    write(f"{vault}/alpha/policy.md", "- Checks: ci\n")
    os.chmod(f"{vault}/alpha/policy.md", 0)
    r = t.bash(loc, vault, "--show", repo)
    os.remove(f"{vault}/alpha/policy.md")
    t.expect(not os.geteuid() or r.rc == 1 and "could not be read" in r.err, "locator: a policy that cannot be read is no success", r.err)
    os.chmod(f"{vault}/alpha/CONTEXT.md", 0)
    r = t.bash(loc, vault, repo, merge=True)
    os.chmod(f"{vault}/alpha/CONTEXT.md", 0o600)
    t.expect(not os.geteuid() or r.rc == 1 and f"cannot read: {vault}/alpha/CONTEXT.md" in r.out and "not-onboarded" not in r.out,
             "locator: a project note that cannot be read is named, and is not 'not onboarded'", r.out)
    write(f"{vault}/other/CONTEXT.md", "---\nrepo: /elsewhere\n---\n")
    os.chmod(f"{vault}/other/CONTEXT.md", 0)
    r = t.bash(loc, vault, repo)
    shutil.rmtree(f"{vault}/other")
    t.expect(r.rc == 0, "locator: another project's note that cannot be read does not hide this one", r.err)
    # Git before 2.31 prints an option of rev-parse that it does not know, and goes on.
    stub(t.path("old-git") + "/git", f"""for x; do shift; if [ "$x" = --path-format=absolute ]; then echo "$x"; else set -- "$@" "$x"; fi; done
exec {shutil.which("git")} "$@"
""")
    before = sorted(os.listdir(vault))
    for script, args in ((loc, (vault, "--show", repo)), (os.path.join(t.root, "skills/vial-onboard/scripts/onboard.sh"), (vault, "--id", "again", repo))):
        r = t.bash(script, *args, path=[t.path("old-git")])
        t.expect(r.rc == 1 and "needs Git 2.31 or later" in r.err and "not-onboarded" not in r.err and sorted(os.listdir(vault)) == before,
                 f"{os.path.basename(script)}: an older Git is named, and nothing is registered", r.err)
    few = programs_started(t, loc, vault, "--show", repo, cwd=repo)
    for i in range(60):
        write(f"{tasks}/many-{i}.md", "---\nstatus: done\n---\n")
        write(f"{lessons}/many-{i}.md", "---\nstatus: active\napplies-when: x\n---\n")
        write(f"{proposals}/many-{i}.md", "---\nstatus: proposed\n---\n")
    many = programs_started(t, loc, vault, "--show", repo, cwd=repo)
    t.expect(0 < few == many, "locator: more notes do not start more programs", (few, many))
    for i in range(1000):   # over two batches of 500, each lesson with a trigger of its own
        write(f"{lessons}/n-{i:04}.md", f"---\nstatus: active\napplies-when: only {i}\n---\n")
    rows = [line.rsplit("lessons/n-", 1)[1] for line in t.bash(loc, vault, repo).out.splitlines() if "lessons/n-" in line]
    t.expect(rows == [f"{i:04}.md | only {i}" for i in range(1000)], "locator: more than one batch, and each note keeps its own values", rows[498:502])
