"""Locator behaviour: skills/vial-task/scripts/locate.sh finds the project, lists open task records, exits by cause."""
import os
import shutil

from .harness import Section, has, write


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
    os.makedirs(f"{vault}/alpha-copy")
    shutil.copy(f"{vault}/alpha/CONTEXT.md", f"{vault}/alpha-copy/CONTEXT.md")
    rc = t.bash(loc, vault, repo_a).rc
    t.expect(rc == 4, "locator: ambiguous exits 4", f"rc={rc}", fail_name="locator: ambiguous")
