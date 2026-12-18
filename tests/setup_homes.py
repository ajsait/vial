"""vial-setup across homes in other states: interrupted removal, kept entries after a move, moves with pushes on,
the printed rerun command, and a step the agent missed."""
import os
import re
import shutil

from .harness import Section, has, read, write
from .setup_plan import AUTOCOMMIT, AUTOPUSH, Setup


def removal(t: Section, s: Setup) -> None:
    s6 = t.path("su6")
    s.agent_does(s6, f"{s6}/AV")
    block = set(s.block(s6).split("\n"))
    agents = f"{s6}/.codex/AGENTS.md"
    write(agents, "".join(ln for ln in open(agents).readlines() if ln.rstrip("\n") not in block))
    p = s.st(s6, "plan", "--remove").out
    t.expect("vial:begin" not in p and f"Delete {s6}/.config/vial/agent-vault" in p and "did they add" in p,
             "vial-setup: an interrupted removal, planned again, lists only what is still there", p, fail_name="vial-setup: interrupted removal")
    os.remove(f"{s6}/.config/vial/agent-vault")
    write(f"{s6}/.claude/settings.json", "{}\n")
    write(f"{s6}/.codex/config.toml", 'model = "x"\n')
    p = s.st(s6, "plan", "--remove").out
    t.expect("Nothing to remove" in p, "vial-setup: once everything is out, removal has nothing to do", p, fail_name="vial-setup: removal done")


def kept_entries(t: Section, s: Setup) -> None:
    s16 = t.path("su16")
    s.agent_does(s16, f"{s16}/AV")
    p = s.st(s16, "plan", "--remove", "--codex").out
    t.expect("vial:begin" in p and "writable_roots" in p and not has(p, "settings.json|Delete .*agent-vault"), "vial-setup: removing Codex only touches Codex",
             p, fail_name="vial-setup: remove codex")
    av2 = f"{s16}/AV2"
    os.makedirs(f"{av2}/user")
    shutil.copy(os.path.join(t.root, "skills", "vial-onboard", "templates", "vault-CONTEXT.md"), f"{av2}/CONTEXT.md")
    shutil.copy(f"{s16}/AV/user/preferences.md", f"{av2}/user/")
    t.init(av2, "x")
    write(f"{s16}/.codex/config.toml", f'[sandbox_workspace_write]\nwritable_roots = ["{s16}/AV", "{av2}"]\n')
    write(f"{s16}/.claude/settings.json", '{ "permissions": { "additionalDirectories": ["%s", "%s"], "allow": ["Edit(/%s/**)", "Edit(/%s/**)"] } }\n'
          % (f"{s16}/AV", av2, f"{s16}/AV", av2))
    write(f"{s16}/.config/vial/agent-vault", av2 + "\n")
    p = s.st(s16, "plan").out
    agents = f"{s16}/.codex/AGENTS.md"
    kept = read(agents)
    write(agents, "")
    p2 = s.st(s16, "plan", "--codex", "no").out
    write(agents, kept)
    t.expect(has(p, "^Nothing to do") and has(p2, "^Nothing required") and f'did they add "{av2}" to writable_roots' in p2,
             "vial-setup: after a move the old entries are not raised again; an entry the user kept for an agent no longer chosen is an optional question, not work",
             f"{p} | {p2}", fail_name="vial-setup: kept entries")
    prefs = f"{av2}/user/preferences.md"
    write(prefs, read(prefs) + "- Agent Vault: do not push the Agent Vault; I push it myself.\n" + "note")
    p, so = s.st(s16, "plan", "--autocommit", "yes").out, s.st(s16, "status").out
    t.expect("if the file's last line has no line ending, add one first" in p and has(so, "^warning  autopush: the same line more than once"),
             "vial-setup: preference steps guard a missing final newline; status warns of a repeated line", f"{p} | {so}", fail_name="vial-setup: pref newline")
    write(agents, "X\n<!-- vial:end -->\n")
    r = s.st(s16, "plan", "--remove")
    t.expect(r.rc == 2 and "damaged Vial markers" in r.out, "vial-setup: removal refuses damaged markers too", f"rc={r.rc} {r.out}",
             fail_name="vial-setup: remove damaged")
    rcs = [s.st(s16, "plan", "--vault", f"{s16}/{name}").rc for name in ("A$HOME", "A*", "A`x`", "Notes #2")]
    t.expect(rcs == [1, 1, 1, 1], "vial-setup: refuses $, backticks and wildcards in the Agent Vault path", rcs, fail_name="vial-setup: unsafe chars")


def move_with_pushes(t: Section, s: Setup) -> None:
    s17 = t.path("su17")
    av17 = f"{s17}/AV"
    s.agent_does(s17, av17)
    t.init(t.path("r17.git"), bare=True)
    t.git(av17, "remote", "add", "origin", t.path("r17.git"))
    prefs = f"{av17}/user/preferences.md"
    write(prefs, AUTOCOMMIT + "\n" + AUTOPUSH + "\n" + "".join(ln for ln in open(prefs).readlines() if not ln.startswith("- Agent Vault:")))
    flags = ["--vault", f"{s17}/New", "--git", "yes", "--autocommit", "yes", "--autopush", "yes", "--codex", "yes", "--claude", "yes"]
    r = s.st(s17, "plan", *flags)
    os.rename(av17, f"{s17}/New")
    os.makedirs(av17)
    write(f"{s17}/.config/vial/agent-vault", f"{s17}/New\n")
    r2 = s.st(s17, "plan", *flags)
    t.expect(r.rc == 0 and "including hidden files such as .git" in r.out and "If yes: first keep a copy of" in r.out and f"then write {s17}/New as the only line" in r.out
             and "moving the notes with .git brings it" in r.out and r2.rc == 0 and "autocommit yes; autopush yes" in r2.out
             and not has(r2.out, "Create the folder|git -C .* init|Agent Vault: do not") and f'add "{s17}/New" to writable_roots' in r2.out,
             "vial-setup: moving a pushed Git Agent Vault with all flags: the notes move with .git, the rerun keeps pushes on, creates nothing, and lists only the new entries",
             f"{r.rc}/{r2.rc} {r.out} | {r2.out}", fail_name="vial-setup: move with pushes")


def printed_rerun(t: Section, s: Setup) -> None:
    s19 = t.path("su19")
    av19 = f"{s19}/AV"
    s.agent_does(s19, av19)
    p = s.st(s19, "plan", "--vault", f"{s19}/New").out
    m = re.search(r"plan again with exactly this command \(the steps below are for a folder without the notes\): (.*)$", p, re.M)
    again = m.group(1) if m and f"keep a copy of {s19}/.config/vial/agent-vault" in p else ""
    os.rename(av19, f"{s19}/New")
    write(f"{s19}/.config/vial/agent-vault", f"{s19}/New\n")
    p2 = s.shell(s19, again, cwd=t.tmp).out if again else ""
    t.expect(again and "codex yes; claude yes" in p2 and f'"Edit(/{s19}/New/**)" to "allow"' in p2 and f'add "{s19}/New" to writable_roots' in p2
             and f'did they add "{av19}" to writable_roots' in p2 and f'did they add "Edit(/{av19}/**)"' in p2 and not has(p2, "Create the folder|Write .* as the only line"),
             "vial-setup: a move with the notes, called as the skill does (no agent flags): the printed rerun keeps both agents, adds the new entries and asks about the old",
             f"again={again} | {p2}", fail_name="vial-setup: move rerun")
    write(f"{s19}/xdg/vial/agent-vault", f"{s19}/Notes #2\n")
    r, r3 = s.st(s19, "status", xdg=f"{s19}/xdg"), s.st(s19, "plan", "--remove", xdg=f"{s19}/xdg")
    t.expect(r.rc == 0 and r3.rc == 0, "vial-setup: an existing recorded path with # still works for status and removal", f"{r.rc}/{r3.rc} {r.out} {r3.out}",
             fail_name="vial-setup: old path chars")


def missed_step(t: Section, s: Setup) -> None:
    s18 = t.path("su18")
    s.agent_does(s18, f"{s18}/AV")
    write(f"{s18}/.codex/config.toml", "[sandbox_workspace_write]\nwritable_roots = []\n")
    so = s.st(s18, "status").out
    t.expect(has(so, "^missing  Codex: " + re.escape(f'"{s18}/AV" in writable_roots')), "vial-setup: a step the agent missed shows as missing in status", so,
             fail_name="vial-setup: missing status")


def run(t: Section) -> None:
    t.parallel([lambda c, f=f: f(c, Setup(c)) for f in (removal, kept_entries, move_with_pushes, printed_rerun, missed_step)])
