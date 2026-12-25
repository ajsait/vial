"""vial-setup edge cases: an edited or damaged block, Claude Code entries one by one, refused locations, a dotfiles
repository at home, the XDG location, and the writable_roots reader's forms."""
import os
import shutil

from .harness import Section, has, read, stub, write
from .setup_plan import Setup

OK_ROOTS = "ok       Codex: Agent Vault writable"


def edited_block(t: Section, s: Setup) -> None:
    s2 = t.path("su2")
    write(f"{s2}/.codex/AGENTS.md", "MY RULE")
    s.agent_does(s2, f"{s2}/AV")
    lines = []
    for ln in ("MY RULE\n" + s.block(s2)).split("\n")[:-1]:
        lines.append(ln)
        if ln.startswith("At the start of every session"):
            lines.append("MY EXTRA RULE")
    write(f"{s2}/.codex/AGENTS.md", "\n".join(lines) + "\n")
    p, so = s.st(s2, "plan").out, s.st(s2, "status").out
    t.expect("keeping any lines of the user's own" in p and has(so, "^warning  Codex: Vial's block .* is not exactly setup's"),
             "vial-setup: an edited block is an edit that keeps the user's lines, and status warns", f"{p} | {so}", fail_name="vial-setup: edited block")
    write(f"{s2}/.codex/AGENTS.md", "X\n<!-- vial:begin (managed by the vial-setup skill; its remove step takes this out) -->\nhalf\n")
    r = s.st(s2, "plan")
    t.expect(r.rc == 2 and "damaged Vial markers" in r.out, "vial-setup: refuses damaged block markers", f"rc={r.rc} {r.out}", fail_name="vial-setup: damaged")


def claude_entries_and_refusals(t: Section, s: Setup) -> None:
    s3 = t.path("su3")
    write(f"{s3}/.claude/settings.json", '{ "permissions": { "allow": ["Edit(/%s/AV/**)"] } }\n' % s3)
    p = s.st(s3, "plan", "--vault", f"{s3}/AV", "--codex", "no").out
    t.expect(f'add "{s3}/AV" to "additionalDirectories" (create' in p and 'to "allow"' not in p, "vial-setup: Claude Code entries are checked one by one", p,
             fail_name="vial-setup: claude entries")
    # An entry counts only where Claude Code grants with it: a denied or asked rule is not a permission.
    denied = t.path("su-deny")
    write(f"{denied}/.claude/settings.json", '{ "permissions": { "additionalDirectories": ["%s/AV"], "deny": ["Edit(/%s/AV/**)"] } }\n' % (denied, denied))
    p = s.st(denied, "plan", "--vault", f"{denied}/AV", "--codex", "no").out
    t.expect(f'add "Edit(/{denied}/AV/**)" to "allow"' in p, "vial-setup: a denied Edit rule is not taken for a granted one", p, fail_name="vial-setup: denied rule")
    os.makedirs(f"{denied}/.config/vial")
    write(f"{denied}/.config/vial/agent-vault", f"{denied}/AV\n")
    write(f"{denied}/.claude/settings.json", '{ "permissions": { "additionalDirectories": ["%s/AV"], "allow": ["Edit(/%s/AV/**)"], "ask": ["Edit(/%s/AV/**)"] } }\n' % (denied, denied, denied))
    p, so = s.st(denied, "plan", "--vault", f"{denied}/AV", "--codex", "no").out, s.st(denied, "status").out
    t.expect("wins over" in p and "wins over allow" in so and "may edit the Agent Vault" not in so, "vial-setup: an Edit rule both allowed and asked for is reported", f"{p} | {so}",
             fail_name="vial-setup: refused and allowed")
    os.makedirs(f"{denied}/AV/user", exist_ok=True)
    write(f"{denied}/AV/CONTEXT.md", read(os.path.join(os.path.dirname(s.script), "../../vial-onboard/templates/vault-CONTEXT.md")))
    write(f"{denied}/AV/user/preferences.md", "# User preferences\n\n- Agent Vault: do not commit Agent Vault changes; I commit them myself.\n- Agent Vault: do not push the Agent Vault; I push it myself.\n")
    p = s.st(denied, "plan", "--vault", f"{denied}/AV", "--codex", "no", "--git", "no").out
    t.expect("wins over" in p and "Nothing required" not in p, "vial-setup: a refused Edit rule is never called set up", p, fail_name="vial-setup: refused, nothing required")
    stub(t.path("no-python", "python3"), "exit 1\n")
    so = t.bash(s.script, "status", env=s.env(denied), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[t.path("no-python"), s.bin], merge=True).out
    t.expect("not checked where" in so and "may edit the Agent Vault" not in so, "vial-setup: without python3 the Claude Code permission is not called granted", so,
             fail_name="vial-setup: unknown permission")
    p = t.bash(s.script, "plan", "--vault", f"{denied}/AV", "--codex", "no", env=s.env(denied), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[t.path("no-python"), s.bin], merge=True).out
    t.expect('must be in the "allow" list' in p, "vial-setup: without python3 the plan asks to look where the Claude Code permission stands", p, fail_name="vial-setup: unknown permission in the plan")
    write(t.path("su-ctx", "CONTEXT.md"), "# Domain glossary\n")
    r = s.st(s3, "plan", "--vault", t.path("su-ctx"))
    t.init(t.path("su-proj"), "x")
    r2 = s.st(s3, "plan", "--vault", t.path("su-proj"))
    r3 = s.st(s3, "plan", "--vault", t.path("su-proj", "sub"))
    r4 = s.st(s3, "plan", "--vault", f'{s3}/A"V')
    t.expect(r.rc == 2 and r2.rc == 2 and r3.rc == 2 and r4.rc == 1 and "not an Agent Vault's" in r.out and "looks like a project" in r2.out
             and "inside the Git repository" in r3.out,
             "vial-setup: refuses a foreign CONTEXT.md, a project repository, a folder inside a repository, and a path unsafe for JSON or TOML",
             f"{r.rc}/{r2.rc}/{r3.rc}/{r4.rc}", fail_name="vial-setup: refusals")


def dotfiles_and_xdg(t: Section, s: Setup) -> None:
    s4 = t.init(t.path("su4"))
    r = s.st(s4, "plan", "--codex", "no", "--claude", "no")
    t.expect(r.rc == 0 and "inside the Git repository at your home folder" in r.out, "vial-setup: a dotfiles repository at the home folder is a note, not a refusal",
             f"rc={r.rc} {r.out}", fail_name="vial-setup: dotfiles")
    s5 = t.path("su5")
    os.makedirs(f"{s5}/xdg")
    p = s.st(s5, "plan", xdg=f"{s5}/xdg").out
    t.expect(f"one line of {s5}/xdg/vial/agent-vault" in p and f"only line of {s5}/xdg/vial/agent-vault" in p,
             "vial-setup: the Codex block names the exact file the location goes in", p, fail_name="vial-setup: xdg")


def roots_reader(t: Section, s: Setup) -> None:
    s7 = t.path("su7")
    av = f"{s7}/AVx"
    os.makedirs(f"{av}/user")
    shutil.copy(os.path.join(t.root, "skills", "vial-onboard", "templates", "vault-CONTEXT.md"), f"{av}/")
    write(f"{s7}/.config/vial/agent-vault", av + "\n")
    write(f"{s7}/.codex/AGENTS.md", s.block(s7))
    read_ok = ['[sandbox_workspace_write]\n  writable_roots = [\n    # "/old",\n    "%s",\n  ]\n', 'sandbox_workspace_write = { writable_roots = ["%s"] }\n',
               '  [ "sandbox_workspace_write" ]  # mine\nwritable_roots = ["%s"]  # mine\n']
    ignored = ['[profiles.x.sandbox_workspace_write]\nwritable_roots = ["%s"]\n', '[profiles.x]\nsandbox_workspace_write.writable_roots = ["%s"]\n']
    wrong = []
    for form, want in [(f, True) for f in read_ok] + [(f, False) for f in ignored]:
        write(f"{s7}/.codex/config.toml", form % av)
        if has(s.st(s7, "status").out, "^" + OK_ROOTS) != want:
            wrong.append(form)
    t.expect(not wrong, "vial-setup: status reads writable_roots in indented, inline and quoted forms, skips comments, ignores profile tables", wrong,
             fail_name="vial-setup: roots reader")


def run(t: Section) -> None:
    t.parallel([lambda c, f=f: f(c, Setup(c)) for f in (edited_block, claude_entries_and_refusals, dotfiles_and_xdg, roots_reader)])
