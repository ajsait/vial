"""Lessons and preferences in the locator: active lessons of this project and shared ones; never through symlinks."""
import os

from .harness import Section, has, write


def run(t: Section) -> None:
    loc = os.path.join(t.root, "skills", "vial-task", "scripts", "locate.sh")
    lv = t.path("learn vault")
    for d in ("proj/lessons", "other/lessons", "shared/lessons", "user"):
        os.makedirs(f"{lv}/{d}")
    proj, other = t.path("proj-repo"), t.path("other-repo")
    for name, repo in (("proj", proj), ("other", other)):
        t.init(repo, name)
        write(f"{lv}/{name}/CONTEXT.md", "---\nrepo: %s\nrepo-root: %s\n---\n# %s\n"
              % (os.path.realpath(repo + "/.git"), t.git(repo, "rev-list", "--max-parents=0", "HEAD"), name))
    write(f"{lv}/proj/lessons/round.md", "---\nstatus: active\napplies-when: percentage maths\n---\n# Round half up\n")
    write(f"{lv}/proj/lessons/old.md", "---\nstatus: superseded\napplies-when: running tests\n---\n# Old test command\n")
    write(f"{lv}/other/lessons/secret.md", "---\nstatus: active\napplies-when: anything secret\n---\n# Other project rule\n")
    write(f"{lv}/shared/lessons/quote.md", "---\nstatus: active\napplies-when: shell scripts\n---\n# Quote variables\n")
    write(f"{lv}/user/preferences.md", "# Preferences\n\n- PREF-MARKER\n")
    out = t.bash(loc, lv, "--show", proj).out
    t.expect(has(out, "^lesson: .*proj/lessons/round.md \\| percentage maths$"), "locator: lists active project lessons with applies-when",
             fail_name="locator: project lessons")
    t.expect(not has(out, "old.md"), "locator: hides superseded lessons")
    t.expect(has(out, "^lesson: .*shared/lessons/quote.md \\| shell scripts$"), "locator: lists shared lessons", fail_name="locator: shared lessons")
    t.expect(not has(out, "secret.md"), "locator: hides other projects' lessons")
    t.expect("PREF-MARKER" in out, "locator --show: prints user preferences", fail_name="locator --show: preferences")
    order = ("Ordinary choices (formatting, naming): this request > trusted project conventions > these saved preferences"
             " > Vial defaults; none of them grants permission, except the saved `Agent Vault:` lines below,"
             " which set Agent Vault commits and pushes.")
    t.expect(f"\n{order}\n===== {lv}/user/preferences.md\n" in out,
             "locator --show: states the order of ordinary choices directly above the preferences", fail_name="locator --show: preference order")
    t.expect("Ordinary choices" not in t.bash(loc, lv, proj).out, "locator: preference order only with --show",
             fail_name="locator: preference order only with --show")
    write(f"{lv}/proj/lessons/draft.md", "---\nstatus: draft\napplies-when: drafts\n---\n# Draft\n")
    write(f"{lv}/proj/lessons/bare.md", "# No front matter\n")
    write(t.path("outside.md"), "SECRET-OUTSIDE\n")
    os.symlink(t.path("outside.md"), f"{lv}/proj/lessons/linked.md")
    write(t.path("linked-lesson.md"), "---\nstatus: active\napplies-when: linked\n---\n")
    os.symlink(t.path("linked-lesson.md"), f"{lv}/proj/lessons/linked2.md")
    out = t.bash(loc, lv, "--show", proj).out
    t.expect(not has(out, "draft.md|bare.md"), "locator: lists only active lessons (not drafts or unmarked)", fail_name="locator: lists only active lessons")
    t.expect(not has(out, "linked|SECRET-OUTSIDE"), "locator: never follows symlinked lessons", fail_name="locator: never follows symlinks")
    # Save-time verification must match this file, never a neighbour's metadata.
    folder = f"{lv}/proj/lessons"

    def check(path):
        return t.bash(loc, lv, "--check-lesson", path, proj)

    for path, trigger in ((f"{folder}/round.md", "percentage maths"), (f"{lv}/shared/lessons/quote.md", "shell scripts")):
        result = check(path)
        t.expect(result.rc == 0 and result.out == f"lesson: {path} | {trigger}",
                 f"lesson check: confirms only {trigger}", result.err)
    write(f"{folder}/empty.md", "---\nstatus: active\napplies-when: \t  \n---\n# Missing trigger\n")
    write(f"{folder}/trigger.md", "---\napplies-when: percentage maths\n---\nstatus: active\n")
    write(f"{folder}/status.md", "---\nstatus: active\n---\napplies-when: percentage maths\n")
    for name in ("empty", "trigger", "status", "draft", "old", "linked2", "missing"):
        result = check(f"{folder}/{name}.md")
        t.expect(result.rc == 6 and not result.out, f"lesson check: rejects {name} despite valid sibling", result.err)
    write(f"{lv}/other/lessons/round.md", "---\nstatus: active\napplies-when: anything secret\n---\n")
    result = check(f"{lv}/other/lessons/round.md")
    t.expect(result.rc == 6 and not result.out and "anything secret" not in result.err,
             "lesson check: foreign project cannot supply the match")
    replacement = f"{folder}/new rule.md"
    write(replacement, "---\nstatus: active\napplies-when: running tests\n---\n# New command\n")
    result = check(replacement)
    t.expect(result.rc == 0 and result.out == f"lesson: {replacement} | running tests" and check(f"{folder}/old.md").rc == 6,
             "lesson check: replacement discoverable, superseded original still rejected")
    write(replacement, "---\nstatus: active\napplies-when: integration tests\n---\n# Corrected command\n")
    result = check(replacement)
    t.expect(result.rc == 0 and result.out == f"lesson: {replacement} | integration tests",
             "lesson check: fresh lookup sees corrected trigger")
    t.expect(t.bash(loc, lv, "--check-lesson").rc == 1, "lesson check: missing target is a usage error")
    os.rename(f"{lv}/user/preferences.md", t.path("prefs.md"))
    os.symlink(t.path("prefs.md"), f"{lv}/user/preferences.md")
    out = t.bash(loc, lv, "--show", proj).out
    t.expect("PREF-MARKER" not in out and "Ordinary choices" not in out, "locator: symlinked preferences not read")
    os.remove(f"{lv}/user/preferences.md")
    os.rename(t.path("prefs.md"), f"{lv}/user/preferences.md")
    write(t.path("fake-shared/lessons/inj.md"), "---\nstatus: active\napplies-when: everything\n---\n# Injected\n")
    os.rename(f"{lv}/shared", t.path("real-shared"))
    os.symlink(t.path("fake-shared"), f"{lv}/shared")
    t.expect("inj.md" not in t.bash(loc, lv, proj).out, "locator: symlinked shared folder ignored")
    t.expect(check(f"{lv}/shared/lessons/inj.md").rc == 6, "lesson check: ignores symlinked shared folder")
    os.remove(f"{lv}/shared")
    os.rename(t.path("real-shared"), f"{lv}/shared")
    t.expect("quote.md" in t.bash(loc, lv, proj).out, "locator: real shared lessons still listed", fail_name="locator: real shared lessons")
    t.expect("round.md" in t.bash(loc, lv + "//", proj).out, "locator: vault path with trailing slashes works", fail_name="locator: trailing slash")
    write(t.path("elsewhere/CONTEXT.md"), "---\nrepo: %s\n---\n# evil\n" % os.path.realpath(other + "/.git"))
    os.symlink(t.path("elsewhere"), f"{lv}/linked-project")
    t.expect("linked-project" not in t.bash(loc, lv, other).out, "locator: symlinked project folders ignored")
