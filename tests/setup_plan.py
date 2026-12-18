"""vial-setup in a disposable home (stub agents): the script only reads; agent_does stands in for the agent carrying out
the steps (the end state of setup-contract.md section 1). One home taken through first plan, done, settings, move and removal."""
import os
import re
import shutil
from typing import Optional

from .harness import Result, Section, count, has, has_line, read, snap, stub, write

SCRIPT = os.path.join("skills", "vial-setup", "scripts", "setup.sh")
AUTOCOMMIT = "- Agent Vault: commit my Agent Vault changes automatically after updating it (the Agent Vault only, never my repositories)."
AUTOPUSH = "- Agent Vault: push Agent Vault commits automatically, only after a passing secret scan; never force; a failed push must not block work."
STEP = r"^[0-9]*\. "


class Setup:
    """Runs setup.sh in a home with stub agents (Codex, Claude Code and Pi report Vial installed) and a stub secret scanner."""

    def __init__(self, t: Section) -> None:
        self.t, self.script = t, os.path.join(t.root, SCRIPT)
        self.bin = t.path("setup-bin")
        stub(f"{self.bin}/codex", '[ "$*" = "plugin list --disable remote_plugin" ] || exit 1\n'
             'echo "vial@vial  installed, enabled  0.1.0"\n')
        stub(f"{self.bin}/claude", '[ "$1 $2" = "plugin list" ] && echo "  vial@vial"\nexit 0\n')
        stub(f"{self.bin}/pi", '[ "$1" = list ] && echo "  git:github.com/ajsait/vial"\nexit 0\n')
        stub(f"{self.bin}/gitleaks", "exit 0\n")  # a secret scanner, so tests do not depend on the host

    def env(self, home: str, xdg: str = "") -> dict:
        return {"HOME": home, "XDG_CONFIG_HOME": xdg}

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
    snap0, av1 = snap(s1), f"{s1}/Documents/AgentVault"
    p1 = s.st(s1, "plan")
    for c in (["status"], ["plan", "--remove"], ["show", "block"]):
        s.st(s1, *c)
    first_block_line = s.block(s1).split("\n")[0]
    t.expect(p1.rc == 0 and snap(s1) == snap0 and has(p1.out, "Copy .*vault-CONTEXT.md to " + re.escape(f"{av1}/CONTEXT.md") + " only if")
             and f'git -C "{av1}" init' in p1.out and has_line(p1.out, first_block_line) and f'add "{av1}" to writable_roots' in p1.out
             and f'"Edit(/{av1}/**)" to "allow"' in p1.out and f"as the only line of {s1}/.config/vial/agent-vault" in p1.out and count(p1.out, STEP) >= 7,
             "vial-setup: the script never writes (status, plan, plan --remove, show); a first plan lists every step of the contract's end state",
             f"rc={p1.rc} {p1.out}", fail_name="vial-setup: first plan")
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
    saved = read(prefs)
    write(prefs, saved + AUTOPUSH + "\n")
    drop_lines(prefs, "do not push the Agent Vault")
    p, r2 = s.st(s1, "plan", "--autocommit", "no").out, s.st(s1, "plan", "--git", "no", "--autocommit", "yes").rc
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
