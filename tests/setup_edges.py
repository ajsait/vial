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


def recorded_but_gone(t: Section, s: Setup) -> None:
    """The recorded folder was renamed, or its drive is not connected: a new, empty Agent Vault only after a question."""
    home = t.path("su-gone")
    s.agent_does(home, f"{home}/AV")
    asks = "Ask the user first: the recorded Agent Vault"
    before = s.st(home, "plan").out
    os.rename(f"{home}/AV", f"{home}/Notes")
    so, p, moved = s.st(home, "status").out, s.st(home, "plan").out, s.st(home, "plan", "--vault", f"{home}/Notes").out
    t.expect(f"{home}/AV is recorded, but not there" in so and f"{home}/AV (run setup)" not in so, "vial-setup: status names a recorded Agent Vault that is not there", so)
    t.expect("(run setup)" not in so and "only on this computer" not in so and "cannot tell while it is not there" in so,
             "vial-setup: status claims nothing about the backup or preferences of an Agent Vault that is not there", so)
    t.expect(has(p, "^1\\. " + asks) and asks not in before + moved, "vial-setup: the plan first asks where it went", p)
    t.expect("Create the Agent Vault" not in moved and f"{home}/Notes as the only line of" in moved, "vial-setup: with its new folder the plan only records that", moved)
    # Every other way to an empty one asks too, and nobody is told to move notes out of a folder that is not there.
    config = f"{home}/.config/vial/agent-vault"
    elsewhere = s.st(home, "plan", "--vault", f"{home}/Other").out
    write(f"{home}/AV", "a file")
    file_status, file_plan = s.st(home, "status").out, s.st(home, "plan", "--vault", f"{home}/Other").out
    os.remove(f"{home}/AV")
    t.expect("AV is recorded, but not there" in file_status and has(file_plan, "^1\\. " + asks), "vial-setup: a file in its place counts as not there", f"{file_status}\n----\n{file_plan}")
    write(config, f"{home}/AV/\n")
    slash = s.st(home, "plan").out
    write(config, "~/AV\n")
    tilde = s.st(home, "plan").out
    t.expect(all(has(o, "^1\\. " + asks) and "whether to move the notes" not in o and "the notes stay in" not in o and "; git yes;" in o for o in (elsewhere, slash, tilde)),
             "vial-setup: the plan asks as well with --vault, a trailing slash or ~", "\n----\n".join((elsewhere, slash, tilde)))


def gone_with_permissions(t: Section, s: Setup) -> None:
    """The agents' settings still name the Agent Vault that is not there: status neither calls it writable nor suggests setup."""
    home = t.path("su-gone-perm")
    s.agent_does(home, f"{home}/AV")
    full = s.st(home, "status").out
    os.rename(f"{home}/AV", f"{home}/Notes")
    gone = s.st(home, "status").out
    write(f"{home}/.claude/settings.json", '{"permissions": {"allow": ["Edit(/%s/AV/**)"]}}' % home)
    write(f"{home}/.codex/config.toml", "")
    part = s.st(home, "status").out
    t.expect("Codex: Agent Vault writable" in full and "may edit the Agent Vault" in full, "vial-setup: with the Agent Vault there, status names both permissions", full)
    t.expect(all("writable" not in o and "may edit" not in o and "(run setup)" not in o for o in (gone, part)),
             "vial-setup: status says nothing about permissions for an Agent Vault that is not there", f"{gone}\n----\n{part}")


def parent_not_enterable(t: Section, s: Setup) -> None:
    """A folder that exists but cannot be entered: the plan keeps the recorded path, never one at the root of the disk."""
    home = t.path("su-shut")
    write(f"{home}/.config/vial/agent-vault", f"{home}/shut/AV\n")
    os.makedirs(f"{home}/shut")
    os.chmod(f"{home}/shut", 0)
    try:
        p = s.st(home, "plan").out
    finally:
        os.chmod(f"{home}/shut", 0o700)
    t.expect(f"Agent Vault {home}/shut/AV;" in p and "Agent Vault /AV;" not in p, "vial-setup: a parent folder that cannot be entered does not change the path", p)


def claude_config_dir(t: Section, s: Setup) -> None:
    """Claude Code reads its settings from CLAUDE_CONFIG_DIR when that is set."""
    home = t.path("su-ccd")
    os.makedirs(home)
    run = lambda *a: t.bash(s.script, *a, env=dict(s.env(home), CLAUDE_CONFIG_DIR=f"{home}/cc"), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[s.bin], merge=True).out  # noqa: E731
    p = run("plan", "--vault", f"{home}/AV", "--claude", "yes")
    t.expect(f"In {home}/cc/settings.json" in p and f"{home}/.claude/settings.json" not in p, "vial-setup: Claude Code's own settings folder is used", p)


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
    t.parallel([lambda c, f=f: f(c, Setup(c)) for f in (edited_block, claude_entries_and_refusals, dotfiles_and_xdg, recorded_but_gone, gone_with_permissions, parent_not_enterable, claude_config_dir, roots_reader)])
