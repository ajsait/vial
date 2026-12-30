"""vial-setup in a disposable home (stub agents): the script only reads; agent_does stands in for the agent carrying out
the steps (the end state of setup-contract.md section 1). One home taken through first plan, done, settings, move and removal."""
import os
import re
import shutil
from typing import Optional

from .harness import Result, Section, count, has, has_line, read, snap, stub, write

SCRIPT = os.path.join("skills", "vial-setup", "scripts", "setup.sh")
AUTOCOMMIT = "- Agent Vault: commit my Agent Vault changes automatically after updating it (the Agent Vault only, never my repositories)."
AUTOPUSH = "- Agent Vault: push Agent Vault commits automatically; never force; a failed push must not block work."
OLD_AUTOPUSH = AUTOPUSH.replace("automatically;", "automatically, only after a passing secret scan;")  # setup's line before 1.1.0
STEP = r"^[0-9]*\. "


class Setup:
    """Runs setup.sh in a home with stub agents (Codex, Claude Code and Pi report Vial installed) and a stub Gitleaks."""

    def __init__(self, t: Section) -> None:
        self.t, self.script = t, os.path.join(t.root, SCRIPT)
        self.bin = t.path("setup-bin")
        stub(f"{self.bin}/codex", '[ "$*" = "plugin list --disable remote_plugin" ] || exit 1\n'
             'echo "vial@vial  installed, enabled  0.1.0"\n')
        stub(f"{self.bin}/claude", '[ "$1 $2" = "plugin list" ] && echo "  vial@vial"\nexit 0\n')
        stub(f"{self.bin}/pi", '[ "$1" = list ] && echo "  git:github.com/itsavial/vial"\nexit 0\n')
        stub(f"{self.bin}/gitleaks", "exit 0\n")

    def env(self, home: str, xdg: str = "") -> dict:
        return {"HOME": home, "XDG_CONFIG_HOME": xdg, "CLAUDE_CONFIG_DIR": ""}   # never the settings of whoever runs the tests

    def st(self, home: str, *args: str, xdg: str = "", merge: bool = True) -> Result:
        """setup.sh args, as the skill runs it, in this home."""
        return self.t.bash(self.script, *args, env=self.env(home, xdg), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[self.bin], merge=merge)

    def shell(self, home: str, command: str, cwd: Optional[str] = None) -> Result:
        """A command line the script printed, run by bash in this home."""
        return self.t.run(["bash", "-c", command], cwd=cwd, env=self.env(home), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[self.bin], merge=True)

    def block(self, home: str) -> str:
        return self.st(home, "show", "block", merge=False).out + "\n"

    def agent_does(self, home: str, vault: str) -> None:
        """The full end state for both agents: Git on, both preferences no."""
        t = self.t
        for d in (f"{vault}/user", f"{home}/.codex", f"{home}/.claude", f"{home}/.config/vial"):
            os.makedirs(d, exist_ok=True)
        shutil.copy(os.path.join(t.root, "skills", "vial-onboard", "templates", "vault-CONTEXT.md"), f"{vault}/CONTEXT.md")
        write(f"{vault}/user/preferences.md", "# User preferences\n\n- Agent Vault: do not commit Agent Vault changes; I commit them myself.\n"
              "- Agent Vault: do not push the Agent Vault; I push it myself.\n")
        t.init(vault)
        t.git(vault, "add", "-A")
        t.git(vault, "commit", "-q", "-m", "init")
        with open(f"{home}/.codex/AGENTS.md", "a") as f:
            f.write(self.block(home))
        write(f"{home}/.codex/config.toml", f'[sandbox_workspace_write]\nwritable_roots = ["{vault}"]\n')
        write(f"{home}/.claude/settings.json", '{\n  "permissions": {\n    "additionalDirectories": ["%s"],\n    "allow": ["Edit(/%s/**)"]\n  }\n}\n'
              % (vault, vault))
        write(f"{home}/.config/vial/agent-vault", vault + "\n")


def drop_lines(path: str, containing: str) -> None:
    """sed '/containing/d' path."""
    write(path, "".join(ln for ln in open(path).readlines() if containing not in ln))


def run(t: Section) -> None:
    s = Setup(t)
    s1 = t.path("su1")
    os.makedirs(s1)
    status = s.st(s1, "status")
    os.remove(f"{s.bin}/gitleaks")
    bare = s.st(s1, "status")
    t.expect(status.rc == 0 and "ok       Gitleaks: scans" in status.out and (shutil.which("gitleaks") or "info     Gitleaks not installed" in bare.out),
             "vial-setup: status says whether Gitleaks is there", status.out + bare.out)
    snap0, av1 = snap(s1), f"{s1}/Documents/AgentVault"
    p1 = s.st(s1, "plan")
    for c in (["status"], ["plan", "--remove"], ["show", "block"]):
        s.st(s1, *c)
    first_block_line = s.block(s1).split("\n")[0]
    fresh = re.search(r"^1\. Create the Agent Vault with this one command, run on its own, .*?: (.*)$", p1.out, re.M)
    t.expect(p1.rc == 0 and snap(s1) == snap0 and fresh and "vault-CONTEXT.md" in fresh.group(1) and f"git -C '{av1}' init" in fresh.group(1)
             and "do not commit Agent Vault changes" in fresh.group(1) and "do not push the Agent Vault" in fresh.group(1)
             and has_line(p1.out, first_block_line) and f'add "{av1}" to writable_roots' in p1.out
             and f'"Edit(/{av1}/**)" to "allow"' in p1.out and f"as the only line of {s1}/.config/vial/agent-vault" in p1.out and count(p1.out, STEP) >= 5,
             "vial-setup: the script never writes (status, plan, plan --remove, show); a first plan lists every step of the contract's end state",
             f"rc={p1.rc} {p1.out}", fail_name="vial-setup: first plan")
    scratch = t.path("fresh-run")
    os.makedirs(scratch)
    av_f = f"{scratch}/Documents/AgentVault"
    cmd = fresh.group(1).replace(av1, av_f) if fresh else "false"
    r1, r2 = t.run(cmd, env={"HOME": scratch}), t.run(cmd, env={"HOME": scratch})
    prefs_text = ("# User preferences\n\n- Agent Vault: do not commit Agent Vault changes; I commit them myself.\n"
                  "- Agent Vault: do not push the Agent Vault; I push it myself.\n")
    t.expect(r1.rc == 0 and r1.out.strip().endswith("vault ok") and read(f"{av_f}/user/preferences.md") == prefs_text
             and read(f"{av_f}/CONTEXT.md").startswith("# Agent Vault") and len(t.git(av_f, "log", "--oneline").splitlines()) == 1
             and t.git(av_f, "show", "--name-only", "--format=", "HEAD").split() == ["CONTEXT.md", "user/preferences.md"]
             and r2.rc != 0 and "vault ok" not in r2.out and read(f"{av_f}/user/preferences.md") == prefs_text,
             "vial-setup: a new Agent Vault is created by one command (folder, CONTEXT.md, both preference lines, first commit); a rerun changes nothing",
             (r1.rc, r1.out[-200:], r1.err[-200:], r2.rc))
    # Git off, an existing empty folder, an apostrophe and spaces in the path, and a preferences-only collision.
    odd = t.path("odd home")
    os.makedirs(f"{odd}/it's here/AV")
    po = s.st(odd, "plan", "--vault", f"{odd}/it's here/AV", "--git", "no")
    c2 = re.search(r"^1\. Create the Agent Vault with this one command, run on its own, .*?: (.*)$", po.out, re.M)
    r3 = t.run(c2.group(1), env={"HOME": odd}) if c2 else None
    coll = t.path("collision")
    os.makedirs(f"{coll}/Documents/AgentVault/user")
    pc = s.st(coll, "plan")
    c3 = re.search(r"^1\. Create the Agent Vault with this one command, run on its own, .*?: (.*)$", pc.out, re.M)
    write(f"{coll}/Documents/AgentVault/user/preferences.md", "mine\n")
    r4 = t.run(c3.group(1), env={"HOME": coll}) if c3 else None
    gitdir = t.path("decoy-repo")
    t.init(gitdir, "decoy")
    late = t.path("late git")
    os.makedirs(late)
    pl = s.st(late, "plan")
    c4 = re.search(r"^1\. Create the Agent Vault with this one command, run on its own, .*?: (.*)$", pl.out, re.M)
    r5 = t.run(c4.group(1), env={"HOME": late, "GIT_DIR": gitdir + "/.git"}) if c4 else None
    t.expect(c4 and r5.rc == 0 and os.path.isdir(f"{late}/Documents/AgentVault/.git") and len(t.git(gitdir, "log", "--oneline").splitlines()) == 1,
             "vial-setup: the one command ignores an inherited GIT_DIR and commits only to the new Agent Vault", (r5 and r5.err))
    t.expect(c2 and r3.rc == 0 and "git -C" not in c2.group(1) and not os.path.exists(f"{odd}/it's here/AV/.git")
             and read(f"{odd}/it's here/AV/user/preferences.md") == prefs_text
             and c3 and r4.rc != 0 and read(f"{coll}/Documents/AgentVault/user/preferences.md") == "mine\n"
             and not os.path.exists(f"{coll}/Documents/AgentVault/CONTEXT.md") and "one at a time" in p1.out,
             "vial-setup: the one command works without Git, in an existing empty folder and with an apostrophe in the path; "
             "a file that appears before it runs is never overwritten",
             (po.out[-300:], r3 and r3.err, r4 and (r4.rc, r4.err)))
    s.agent_does(s1, av1)
    p, so = s.st(s1, "plan").out, s.st(s1, "status").out
    t.expect("Nothing to do" in p and "codex yes; claude yes" in p and not has(so, "^(missing|warning)") and has(so, "^not run  discovery"),
             "vial-setup: once the steps are done, plan says nothing to do and status is all ok; a rerun keeps what is set up", f"{p} | {so}",
             fail_name="vial-setup: done state")
    stub(f"{s.bin}/codex", '[ "$*" = "plugin list" ] || exit 1\n'
         'echo "vial@vial  installed, enabled  0.1.0"\necho "superpowers@other  installed, enabled  1"\n')
    legacy = s.st(s1, "status").out
    t.expect("Codex: Vial plugin installed" in legacy and "Codex plugin: superpowers@other" in legacy,
             "vial-setup: older Codex fallback still checks Vial and other installed skill packs", legacy)
    p = s.st(s1, "plan", "--autocommit", "yes").out
    t.expect("- Agent Vault: commit my Agent Vault changes automatically" in p and "The opposite line" in p
             and has(p, r"Keep a copy first \(run it on its own\): .*preferences.md.* && echo \"copy ok\"$") and count(p, STEP) == 3,
             "vial-setup: changing one setting lists only that line (copy first, add it, drop the opposite) and a status check", p, fail_name="vial-setup: one setting")
    prefs = f"{av1}/user/preferences.md"
    copy = re.search(r"Keep a copy first \(run it on its own\): (.*)", p).group(1)
    backups = f"{s1}/.config/vial/backups"
    before = set(os.listdir(backups)) if os.path.isdir(backups) else set()
    ok = s.shell(s1, copy)
    copies = [os.path.join(backups, n) for n in set(os.listdir(backups)) - before] if os.path.isdir(backups) else []
    if os.path.isdir(backups):
        shutil.move(backups, backups + ".kept")
    write(backups, "a file where the backups folder goes\n")
    blocked = s.shell(s1, copy)
    os.remove(backups)
    if os.path.isdir(backups + ".kept"):
        shutil.move(backups + ".kept", backups)
    t.expect(ok.rc == 0 and ok.out.strip() == "copy ok" and len(copies) == 1 and read(copies[0]) == read(prefs)
             and blocked.rc != 0 and "copy ok" not in blocked.out,
             "vial-setup: the copy command prints copy ok only after a true copy, and not when the copy cannot be made", f"{ok.out}\n{blocked.out}",
             fail_name="vial-setup: copy ok")
    write(prefs, read(prefs) + AUTOCOMMIT + "\n")
    r, so = s.st(s1, "plan", "--autopush", "yes"), s.st(s1, "status").out
    t.expect(r.rc == 2 and "needs a remote" in r.out and not has(r.out, r"^1\. ") and has(so, "^warning  autocommit: both"),
             "vial-setup: refusals list no steps; status warns of contradicting preference lines", f"rc={r.rc} {r.out}", fail_name="vial-setup: refusal")
    t.git(av1, "init", "-q"), t.git(av1, "remote", "add", "backup", t.path("backup.git"))
    r = s.st(s1, "plan", "--autocommit", "yes", "--autopush", "yes")
    before = read(prefs)
    write(prefs, AUTOCOMMIT + "\n" + AUTOPUSH + "\n")
    fix = f"git -C {av1} remote rename backup origin"
    warned = s.st(s1, "status").out
    fixed = t.run(fix), s.st(s1, "status").out
    t.git(av1, "remote", "remove", "origin")
    none = s.st(s1, "status").out
    t.git(av1, "remote", "add", "origin", t.path("shared.git")), t.git(av1, "remote", "add", "backup", t.path("backup.git"))
    both, plan = s.st(s1, "status").out, s.st(s1, "plan", "--autocommit", "yes", "--autopush", "yes")
    t.expect(has(both, "^warning  automatic pushes stop while the Agent Vault has several remotes") and "remote rename" not in both and plan.rc == 2,
             "vial-setup: with automatic pushes and a second remote, status warns and a plan refuses", both + plan.out)
    t.git(av1, "remote", "remove", "backup")
    write(prefs, before)
    t.expect("run setup again, which can create its private backup" in none and "remote rename" not in none and "remote add" not in none,
             "vial-setup: with automatic pushes and no remote at all, status names setup's backup", none)
    t.expect(has(warned, "^warning  automatic pushes need a remote called origin") and fix in warned and fixed[0].rc == 0 and "remote called origin" not in fixed[1],
             "vial-setup: status warns of automatic pushes without origin, and its command fixes it", warned + fixed[1])
    r2 = s.st(s1, "plan", "--autocommit", "yes", "--autopush", "yes")
    t.expect(r.rc == 2 and "needs a remote called origin" in r.out and r2.rc == 0 and "autopush yes" in r2.out,
             "vial-setup: automatic pushes need a remote called origin", r.out + r2.out)
    t.git(av1, "remote", "remove", "origin")
    saved = read(prefs)
    write(prefs, saved + AUTOPUSH + "\n")
    drop_lines(prefs, "do not push the Agent Vault")
    p, r2 = s.st(s1, "plan", "--autocommit", "no").out, s.st(s1, "plan", "--git", "no", "--autocommit", "yes").rc
    drop_lines(prefs, "push Agent Vault commits")
    write(prefs, read(prefs) + OLD_AUTOPUSH + "\n")
    old, st = s.st(s1, "plan").out, s.st(s1, "status").out
    t.expect("autopush yes" in old and AUTOPUSH not in old and has(st, "^info     autopush: yes"), "vial-setup: a yes to pushes from before 1.1.0 is kept as it is", old + st)
    write(prefs, saved)
    t.expect("autocommit no; autopush no" in p and r2 == 2, "vial-setup: turning automatic commits off turns automatic pushes off", p,
             fail_name="vial-setup: autocommit off")
    drop_lines(prefs, "do not commit Agent Vault changes")
    os.makedirs(f"{s1}/NewAV")
    p = s.st(s1, "plan", "--vault", f"{s1}/NewAV").out
    t.expect("git yes; autocommit yes" in p and has(p, r"^1\. Ask the user whether to move the notes .* If yes: first keep a copy of .*agent-vault by running this on its own: .* && echo \"copy ok\"; once it prints copy ok, move everything .* then write .* then stop, and plan again with exactly this command")
             and f'add "{s1}/NewAV" to writable_roots' in p and f'Ask the user: did they add "{av1}" to writable_roots' in p
             and f'Ask the user: did they add "{av1}" to "additionalDirectories"' in p and f'Ask the user: did they add "Edit(/{av1}/**)" to "allow"' in p
             and "as the only line of" in p,
             "vial-setup: moving keeps each preference and the Git choice, stops for a rerun if the notes are moved, and asks about each old entry", p,
             fail_name="vial-setup: move")
    p = s.st(s1, "plan", "--codex", "no").out
    t.expect("delete the lines from the vial:begin line to the vial:end line (Codex is not chosen)" in p and f'did they add "{av1}" to writable_roots' in p
             and "settings.json" not in p,
             "vial-setup: choosing Codex no lists taking out its block and asking about its entry, and nothing for Claude Code", p, fail_name="vial-setup: codex no")
    p = s.st(s1, "plan", "--remove").out
    t.expect("delete the lines from the vial:begin" in p and f"Delete {s1}/.config/vial/agent-vault" in p and f'did they add "Edit(/{av1}/**)"' in p
             and has(p, r"Keep a copy first \(run it on its own\): .*agent-vault") and f"Agent Vault ({av1}) stays" in p,
             "vial-setup: plan --remove lists the block, the location, and the entries to ask about; the Agent Vault stays", p, fail_name="vial-setup: remove plan")
    p = s.st(s1, "plan", "--remove", "--claude").out
    t.expect("vial:begin" not in p and not has(p, "Delete .*agent-vault") and "settings.json" in p, "vial-setup: removing one agent touches only that agent", p,
             fail_name="vial-setup: remove one")
    sn = snap(s1)
    for c in (["status"], ["plan"], ["plan", "--git", "no"], ["plan", "--vault", f"{s1}/Elsewhere"], ["plan", "--remove"], ["plan", "--remove", "--codex"],
              ["show", "block"]):
        s.st(s1, *c)
    t.expect(snap(s1) == sn, "vial-setup: on a set-up home too, no command writes anything", fail_name="vial-setup: writes on a set-up home")
    p = s.st(s1, "plan", "--git", "no").out
    t.expect("git no; autocommit no; autopush no" in p and "stays a Git repository: setup never deletes history" in p,
             "vial-setup: turning Git off turns automatic commits and pushes off and keeps the history", p, fail_name="vial-setup: git off")
    # Separate copies of Vial's own skills: flagged in every agent's skills folder, including Pi's; a
    # link into this installation is not.
    sk = t.path("skill copies")
    for d in (".agents/skills/vial-task", ".pi/agent/skills/principle-alt", ".claude/skills/vial-deliver", ".pi/agent/skills/vial-spec",
              ".codex/skills/vial-learn"):
        os.makedirs(f"{sk}/{d}")
    write(f"{sk}/.agents/skills/vial-notes.md", "not a skill\n")
    os.symlink(f"{t.root}/skills/vial-verify", f"{sk}/.agents/skills/vial-verify")
    so = s.st(sk, "status").out
    t.expect(f"{sk}/.agents/skills/vial-task (a separate copy of a Vial skill" in so and f"{sk}/.claude/skills/vial-deliver (a separate copy" in so
             and f"{sk}/.pi/agent/skills/principle-alt (possibly a standalone Pstack principle)" in so and "skills/vial-verify (" not in so
             and f"{sk}/.pi/agent/skills/vial-spec (a separate copy" in so and f"{sk}/.codex/skills/vial-learn (a separate copy" in so
             and "vial-notes.md" not in so,
             "vial-setup status: flags separate copies of Vial skills and standalone principles in every agent's skills folder, not links into this installation",
             so[-600:])
