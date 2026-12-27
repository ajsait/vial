"""The Agent Vault's backup (SPEC-027): setup's status line and plan, backup.sh, and the push that goes only to a private repository.
gh is a stub that answers from files; ssh runs Git's own server side on a local bare repository, so github.com is never contacted."""
import os
import shutil
from pathlib import Path

from .harness import Section, read, stub
from .scan_write import KEY, KEY2, TOKEN, Repo
from .setup_plan import AUTOCOMMIT, AUTOPUSH, OLD_AUTOPUSH, Setup

NAME = "me/agent-vault"
URL = f"git@github.com:{NAME}.git"
GH = """echo "$*" >> "$HUB/log"
[ "$1 $2" != "api --hostname" ] || { [ "$3" = github.com ] || exit 1; shift 3; set -- api "$@"; }
case "$1 $2" in
  "config get") echo "${GH_PROTOCOL:-ssh}" ;;
  "repo view") [ ! -f "$HUB/broken" ] || { echo "error connecting to api.github.com" >&2; exit 1; }
    [ -f "$HUB/visibility" ] || { echo "GraphQL: Could not resolve to a Repository with the name 'me/agent-vault'. (repository)" >&2; exit 1; }
    case "$*" in *isEmpty*) if [ -n "$(git -C "$HUB/repo.git" for-each-ref)" ]; then e=false; else e=true; fi; echo "$(cat "$HUB/visibility") $e" ;; *) cat "$HUB/visibility" ;; esac ;;
  "repo create") [ "$3" = me/agent-vault ] && [ "$4" = --private ] || exit 1; echo "${GH_CREATES:-PRIVATE}" > "$HUB/visibility" ;;
  "api repos/me/agent-vault") [ -f "$HUB/visibility" ] && [ ! -f "$HUB/broken" ] || exit 1; tr '[:upper:]' '[:lower:]' < "$HUB/visibility" ;;
  *) exit 1 ;;
esac
"""


class Hub:
    """A home with a recorded Agent Vault of one commit, and a simulated GitHub."""

    def __init__(self, t: Section, name: str, visibility: str = "", vault: bool = True) -> None:
        self.t, self.home, self.hub = t, t.path(name), t.path(name + "-hub")
        self.vault, self.bin = self.home + "/AV", self.home + "-bin"
        os.makedirs(self.hub), os.makedirs(self.home + "/.config/vial")
        self.git("init", "-q", "--bare", "-b", "main", self.hub + "/repo.git", cwd=t.tmp)
        if visibility:
            Path(self.hub, "visibility").write_text(visibility + "\n")
        stub(self.bin + "/gh", GH)
        stub(self.bin + "/ssh", f'for a; do :; done\nexec ${{a%% *}} "{self.hub}/repo.git"\n')
        Path(self.home, ".config/vial/agent-vault").write_text(self.vault + "\n")
        self.git("init", "-q", "-b", "main", self.vault, cwd=t.tmp)
        self.git("config", "user.name", "Fixture"), self.git("config", "user.email", "test@example.invalid")
        self.note("CONTEXT.md", "# Agent Vault\n" if vault else "# Notes\n")

    def env(self, **more) -> dict:
        return dict(HOME=self.home, XDG_CONFIG_HOME="", CLAUDE_CONFIG_DIR="", HUB=self.hub, GIT_SSH_COMMAND=self.bin + "/ssh", GIT_CONFIG_NOSYSTEM="1", **more)

    def git(self, *args, cwd=None, ok=True):
        r = self.t.run(["git", *args], cwd=cwd or self.vault, env=dict(HOME=self.home, GIT_CONFIG_NOSYSTEM="1", GIT_SSH_COMMAND=self.bin + "/ssh"))
        assert not ok or r.rc == 0, (args, r.err)
        return r.out.strip()

    def note(self, name, text):
        Path(self.vault, name).parent.mkdir(parents=True, exist_ok=True)
        Path(self.vault, name).write_text(text)
        self.git("add", "-A"), self.git("commit", "-qm", "note")

    def backup(self, *args, **env):
        return self.t.bash(os.path.join(self.t.root, "skills/vial-setup/scripts/backup.sh"), *(args or (NAME,)), env=self.env(**env), path=[self.bin])

    def tip(self):
        return self.git("rev-parse", "-q", "--verify", "refs/heads/main", cwd=self.hub + "/repo.git", ok=False)

    def log(self):
        return read(self.hub + "/log") if os.path.exists(self.hub + "/log") else ""


def run(t: Section) -> None:
    create(t), status(t), plan(t), push(t)


def refuse(h, what="*"):
    """From now on the simulated GitHub answers nothing (or not to receive-pack: a push)."""
    stub(h.bin + "/ssh", f'for a; do :; done\ncase $a in *{what}*) echo denied >&2; exit 1 ;; esac\nexec ${{a%% *}} "{h.hub}/repo.git"\n')


def create(t: Section) -> None:
    for name, visibility, made in (("new", "", True), ("existing", "PRIVATE", False)):
        h = Hub(t, "backup-" + name, visibility)
        Path(h.vault, "draft.md").write_text("later\n")
        r = h.backup()
        t.expect(r.rc == 0 and r.out.strip() == "backup ok: private repository " + NAME and h.tip() == h.git("rev-parse", "HEAD") and ("repo create" in h.log()) == made
                 and h.git("remote", "get-url", "origin") == URL and h.git("rev-parse", "--abbrev-ref", "@{upstream}") == "origin/main" and "1 changes that are not committed" in r.err,
                 f"backup: a {name} private repository: pushed, connected as origin, uncommitted notes named", r.out + r.err)
        r = h.backup()
        t.expect(r.rc == 1 and "already has a remote" in r.err and h.git("remote") == "origin", f"backup: a second run after a {name} one changes nothing", r.err)
    for name, visibility, before, env, says in (
            ("a public repository", "PUBLIC", None, {}, "is not private"),
            ("an internal repository", "INTERNAL", None, {}, "is not private"),
            ("a repository with content", "PRIVATE", lambda h: h.git("push", "-q", h.hub + "/repo.git", "main:other"), {}, "already has content"),
            ("GitHub cannot be asked", "", lambda h: Path(h.hub, "broken").touch(), {}, "cannot ask GitHub"),
            ("created, but not private", "", None, {"GH_CREATES": "INTERNAL"}, "is not private and empty after creating it"),
            ("an address that Git rewrites", "", lambda h: h.git("config", "url.git@elsewhere.invalid:.pushInsteadOf", "git@github.com:"), {}, "somewhere else"),
            ("a push that fails", "", lambda h: refuse(h, "receive-pack"), {}, "git push failed"),
            ("another remote", "", lambda h: h.git("remote", "add", "backup", "/elsewhere"), {}, "already has a remote"),
            ("a folder inside another repository", "", lambda h: (shutil.rmtree(h.vault + "/.git"), h.git("init", "-q", h.home, cwd=h.home)), {}, "not its own Git repository"),
            ("no commit", "", lambda h: h.git("update-ref", "-d", "HEAD"), {}, "no commit yet")):
        h = Hub(t, "backup-" + name.replace(" ", "-").replace(",", ""), visibility)
        if before:
            before(h)
        remotes = h.git("remote", ok=False)
        r = h.backup(**env)
        t.expect(r.rc == 1 and "nothing was backed up" in r.err and says in r.err and h.git("remote", ok=False) == remotes and not h.tip()
                 and ("run this again" in r.err) == ("repo create" in h.log()), f"backup: {name}: stops, and no remote is left", r.out + r.err)
    # A secret that is in the history already: the way out that vial-setup names, once the user has said yes to it.
    # A fake one that is allowed on the same line today does not hide it.
    h = Hub(t, "backup-history-secret")
    h.note("old.md", "one\n" + KEY), h.note("old.md", "one\n" + KEY2.replace("\n", " <!-- gitleaks" + ":allow -->\n"))
    if shutil.which("gitleaks"):
        r = h.backup()
        entries = [x.split("its entry: ")[1] for x in r.err.splitlines() if "its entry: " in x]
        Path(h.vault, ".gitleaksignore").write_text("\n".join(entries) + "\n")
        again = h.backup()
        t.expect(r.rc == 1 and len(entries) == 1 and entries[0].startswith(h.git("rev-parse", "HEAD~1") + ":old.md:") and "old.md, line 2" in r.err and TOKEN not in r.err and again.rc == 0 and h.tip() == h.git("rev-parse", "HEAD"),
                 "backup: a finding in the history stops it, and the entry it names lets it through", r.err + again.err)
    # Setup's line before 1.1.0 allows pushes only after a passing scan, and the first backup is a push too.
    broken = 'echo "ERR failed to scan" | sed "s/^/1:00PM /" >&2\n'
    for how, scanner, line, goes in (("fails", "exit 1\n", OLD_AUTOPUSH, False), ("breaks but exits 0", broken, OLD_AUTOPUSH, False),
                                     ("ends early but exits 0", broken.replace("ERR", "FTL"), OLD_AUTOPUSH, False), ("passes", "exit 0\n", OLD_AUTOPUSH, True),
                                     ("breaks but exits 0", broken, AUTOPUSH, True)):
        old = line == OLD_AUTOPUSH
        h = Hub(t, f"backup-scan-{how.replace(' ', '-')}-{old}")
        h.note("user/preferences.md", line + "\n"), stub(h.bin + "/gitleaks", scanner)
        r = h.backup()
        t.expect((r.rc == 0) == goes == (h.tip() == h.git("rev-parse", "HEAD")) and ("only after a passing secret scan" in r.err) == (not goes) and ("Not scanned" in r.err) == (goes and not old)
                 and (goes or not h.log() and not h.git("remote")), f"backup: the scan {how}, the user's line {'asks' if old else 'does not ask'} for a passing one", r.out + r.err)
    # The push arrives, the answer does not, and then nobody answers: neither "backed up" nor "nothing was backed up" is known.
    h = Hub(t, "backup-lost-answer")
    stub(h.bin + "/ssh", f'for a; do :; done\n[ ! -f "{h.hub}/gone" ] || exit 1\nexec ${{a%% *}} "{h.hub}/repo.git"\n')
    stub(h.hub + "/repo.git/hooks/post-receive", f'touch "{h.hub}/gone"\nkill -9 $PPID\n')
    r = h.backup()
    t.expect(r.rc == 1 and "Not known whether the notes arrived" in r.err and "nothing was backed up" not in r.err and "is there and empty" not in r.err
             and h.git("remote") == "origin" and "push -u origin HEAD" in r.err, "backup: a lost answer is called unknown, and the remote stays", r.err)
    arrived = h.tip() == h.git("rev-parse", "HEAD")
    refuse(h, "nothing"), os.remove(h.hub + "/repo.git/hooks/post-receive")
    h.git("push", "-q", "-u", "origin", "HEAD")
    t.expect(arrived and h.git("rev-parse", "refs/remotes/origin/main") == h.tip(), "backup: the command it names finishes the backup")
    # As above, but somebody pushed on top before GitHub is asked.
    h = Hub(t, "backup-moved-on")
    other = h.git("commit-tree", "-m", "other", "-p", "HEAD", "HEAD^{tree}")
    stub(h.hub + "/repo.git/hooks/post-receive", f'git update-ref refs/heads/main {other}\nkill -9 $PPID\n')
    shutil.copytree(h.vault + "/.git/objects", h.hub + "/repo.git/objects", dirs_exist_ok=True)
    r = h.backup()
    t.expect(r.rc == 1 and "Not known whether" in r.err and h.git("remote") == "origin" and h.tip() == other, "backup: another commit there after a lost answer is no proof of nothing", r.err)
    h = Hub(t, "backup-not-a-vault", vault=False)
    r = h.backup()
    t.expect(r.rc == 1 and "is not an Agent Vault" in r.err and not h.log(), "backup: another folder is refused before GitHub is asked", r.err)
    h = Hub(t, "backup-names")
    t.expect(all(h.backup(*a).rc == 2 for a in (("agent-vault",), ("me/a b",), ("me/x", "y"), ("--help",), ("me/$(x)",))) and not h.log(), "backup: only one owner/name is accepted")
    h = Hub(t, "backup-https")
    stub(h.bin + "/git", f'case "$1" in push) shift; exec {shutil.which("git")} push "$@" ;; esac\nexec {shutil.which("git")} "$@"\n')
    r = h.backup(GH_PROTOCOL="https", GIT_ALLOW_PROTOCOL="ssh")
    t.expect(r.rc == 1 and "Not known whether" in r.err and h.git("config", "--get-all", "credential.https://github.com.helper").strip() == "!gh auth git-credential"
             and not Path(h.home, ".gitconfig").exists(), "backup: over HTTPS gh gives the password, set in the Agent Vault only", r.err)
    h = Hub(t, "backup-https-own")
    h.git("config", "credential.https://github.com.helper", "store")
    h.git("config", "url.git@github.com:.insteadOf", "https://github.com/")
    r = h.backup(GH_PROTOCOL="https")
    t.expect(r.rc == 1 and "gh config set git_protocol ssh" in r.err and h.git("config", "--get-all", "credential.https://github.com.helper") == "store" and not h.git("remote"),
             "backup: the Agent Vault's own password setting stays; a rewrite to ssh is named with its remedy", r.err)
    h = Hub(t, "backup-moved")
    old = h.git("rev-parse", "HEAD")
    stub(h.bin + "/gh", GH.replace('"config get")', f'"config get") git -C "{h.vault}" commit -q --allow-empty -m later;'))
    r = h.backup()
    t.expect(r.rc == 0 and h.tip() == old != h.git("rev-parse", "HEAD"), "backup: a commit made meanwhile, not scanned, stays here", r.err)
    if shutil.which("gitleaks"):
        h = Hub(t, "backup-finding")
        h.note("billing/notes.md", KEY), h.note("billing/notes.md", "gone\n")
        r = h.backup()
        t.expect(r.rc == 1 and "billing/notes.md, line 1" in r.err and ", commit " + h.git("rev-parse", "HEAD~1")[:7] in r.err and TOKEN not in r.err + r.out and "repo create" not in h.log() and not h.git("remote"),
                 "backup: a secret in an earlier note stops it before the repository is made", r.err)
    h = Hub(t, "backup-unscanned")
    stub(h.bin + "/gitleaks", "exit 1\n")
    r = h.backup()
    t.expect(r.rc == 0 and "Not scanned for secrets" in r.err, "backup: a scan that cannot run is named, and does not stop it", r.err)


def status(t: Section) -> None:
    def line(h, more=()):
        r = t.bash(os.path.join(t.root, "skills/vial-setup/scripts/setup.sh"), "status", env=h.env(), unset=("VIAL_AGENT_VAULT", "CODEX_HOME"), path=[h.bin], merge=True)
        found = [x for x in r.out.splitlines() if "Agent Vault backup:" in x]
        for says in more:
            hit = [x for x in found if says in x]
            t.expect(len(hit) == 1 and hit[0].startswith("warning "), f"status: a warning of its own: {says}", r.out)
            found = [x for x in found if x not in hit]
        t.expect(r.rc == 0 and len(found) == 1, "status: one line about the backup", r.out)
        return found[0] if found else ""
    h = Hub(t, "status", "PRIVATE")
    t.expect(line(h).startswith("info     Agent Vault backup: none, the notes are only on this computer"), "status: no remote is no backup")
    h.git("remote", "add", "origin", URL)
    t.expect("private GitHub repository me/agent-vault, nothing pushed yet" in line(h), "status: a remote that got nothing is said to have nothing")
    h.git("push", "-q", "origin", "main")
    t.expect(line(h).startswith("ok ") and line(h).endswith("every commit pushed, as far as this computer knows"), "status: a private repository, up to date")
    h.git("config", "status.showUntrackedFiles", "no")
    Path(h.vault, "shop").mkdir(), Path(h.vault, "shop/lesson.md").write_text("x\n"), Path(h.vault, "shop/spec.md").write_text("x\n"), Path(h.vault, "CONTEXT.md").write_text("# Agent Vault\nmore\n")
    line(h, ["3 changed or new files are not committed, so they are in no backup"])
    h.git("remote", "add", "other", "/x")
    line(h, ["not committed", "several remotes (origin,other); only origin is looked at here"])
    h.git("remote", "remove", "other"), h.git("checkout", "-q", "CONTEXT.md"), shutil.rmtree(h.vault + "/shop")
    h.note("a.md", "x\n"), h.note("b.md", "x\n")
    t.expect(line(h).endswith("2 commits not pushed yet"), "status: commits not pushed are counted")
    for seen in ("PUBLIC", "INTERNAL"):
        Path(h.hub, "visibility").write_text(seen + "\n")
        t.expect(line(h).startswith("warning ") and f"is not private ({seen.lower()})" in line(h), f"status: a {seen.lower()} repository is a warning")
    Path(h.hub, "broken").touch()
    t.expect(line(h).startswith("warning ") and "cannot tell whether me/agent-vault is private" in line(h), "status: GitHub not reached is a warning")
    for url, says in (("https://me:s3cret@github.com/me/agent-vault.git", "me/agent-vault"), ("https://me:s3cret@example.invalid/x.git", "not on GitHub"),
                      ("https://github.com.example.invalid/me/s3cret.git", "not on GitHub"), (h.hub + "/repo.git", "a Git folder")):
        h.git("remote", "set-url", "origin", url)
        t.expect(says in line(h) and "s3cret" not in line(h), f"status: {says}: said without the address")
    h.git("remote", "set-url", "--add", "--push", "origin", URL), h.git("remote", "set-url", "--add", "--push", "origin", "/x")
    t.expect(line(h).startswith("warning ") and "several places" in line(h), "status: a remote that pushes to several places")
    h.git("config", "--unset-all", "remote.origin.pushurl")
    h.git("remote", "set-url", "origin", URL), Path(h.hub, "visibility").write_text("PRIVATE\n"), Path(h.hub, "broken").unlink()
    h.git("config", "remote.origin.url", h.hub + "/repo.git"), h.git("config", "remote.origin.pushurl", URL)
    t.expect(line(h).startswith("ok ") and "is not known" in line(h), "status: a remote that fetches from another address says nothing about what was pushed")
    h.git("config", "--unset-all", "remote.origin.pushurl")
    empty, bare = Hub(t, "status-no-commit"), Hub(t, "status-no-git")
    empty.git("update-ref", "-d", "HEAD"), shutil.rmtree(bare.vault + "/.git")
    t.expect(all("backup: none, the notes are only on this computer" in line(x) for x in (empty, bare)), "status: no commit and no Git are no backup")
    h.git("remote", "rename", "origin", "one"), h.git("remote", "add", "two", "/x")
    t.expect(line(h).startswith("warning ") and "several remotes" in line(h), "status: several remotes, none called origin")


def plan(t: Section) -> None:
    s = Setup(t)
    stub(s.bin + "/gh", "exit 0\n")
    home = t.path("backup-plan")
    os.makedirs(home)
    new = s.st(home, "plan", "--autocommit", "yes", "--autopush", "yes", "--backup", NAME)
    steps = [x for x in new.out.splitlines() if x[:1].isdigit()]
    at = [i for i, x in enumerate(steps) if f"backup.sh {NAME}" in x]
    before = [i for i, x in enumerate(steps) if "as the only line of" in x]
    t.expect(new.rc == 0 and "autopush yes" in new.out and len(at) == 1 and before and before[0] < at[0] and "setup.sh status" in steps[-1],
             "plan: the backup comes after the location is recorded, and allows automatic pushes", new.out)
    none = s.st(home, "plan", "--backup", "no")
    t.expect(none.rc == 0 and "backup.sh" not in none.out, "plan: no backup, no step", none.out)
    off, bad = s.st(home, "plan", "--git", "no", "--backup", NAME), s.st(home, "plan", "--backup", "me/x;y")
    t.expect(off.rc == 2 and "--backup needs --git yes" in off.out and bad.rc == 1, "plan: a backup needs Git and a plain name", off.out + bad.out)
    t.expect("Ask the user whether everything" not in new.out and "with automatic commits off" not in new.out, "plan: a new Agent Vault has no notes to ask about", new.out)
    vault = home + "/Documents/AgentVault"
    s.agent_does(home, vault)
    old = s.st(home, "plan", "--autocommit", "no", "--backup", NAME)
    steps = [x for x in old.out.splitlines() if x[:1].isdigit()]
    at = [i for i, x in enumerate(steps) if "Ask the user whether everything in the Agent Vault that is not committed yet" in x and "add -A" in x]
    t.expect(old.rc == 0 and len(at) == 1 and f"backup.sh {NAME}" in steps[at[0] + 1] and "with automatic commits off, the backup holds what is committed today" in old.out
             and "gh answers for GitHub's password" in steps[at[0] + 1], "plan: existing notes are offered for the backup, and what it will not hold is said", old.out)
    if shutil.which("gitleaks"):
        commit_step(t, s)
    else:
        t.optional_skip("setup's commits with real Gitleaks", "gitleaks not installed")
    t.git(vault, "remote", "add", "origin", "/x")
    move = s.st(home, "plan", "--vault", home + "/moved", "--backup", NAME)
    t.expect(move.rc == 0 and f"--backup {NAME}" in next((x for x in move.out.splitlines() if "plan again with exactly this command" in x), ""), "plan: a move keeps the backup's name for the next plan", move.out)
    t.expect(move.rc == 0 and "autopush no" in move.out, "plan: a move without the wish for pushes has none", move.out)
    wish = s.st(home, "plan", "--vault", home + "/moved", "--autocommit", "yes", "--autopush", "yes", "--backup", NAME)
    t.expect(wish.rc == 0 and "autopush yes" in wish.out and "automatic pushes stay on only if" not in wish.out, "plan: a move to a new backup keeps the wish for pushes", wish.out)
    adopted = t.path("backup-adopted")
    os.makedirs(adopted + "/Documents/AgentVault/user"), Path(adopted, "Documents/AgentVault/user/ideas.md").write_text("x\n")
    adopt = s.st(adopted, "plan", "--backup", NAME)
    t.expect(adopt.rc == 0 and "Ask the user whether everything" in adopt.out, "plan: notes in a folder that becomes the Agent Vault are offered too", adopt.out)
    has = s.st(home, "plan", "--backup", NAME)
    t.expect(has.rc == 2 and "already has a remote" in has.out, "plan: refused when there is a remote", has.out)


def commit_step(t: Section, s: Setup) -> None:
    """Setup's commits of the user's own notes, run as the plan writes them: a secret stops them before it is in the history."""
    def command(home, start, *args):
        out = s.st(home, "plan", *args).out
        line = next((x for x in out.splitlines() if start in x), "")
        return line[line.find("("):].split("If yes: ")[-1].split("   (if")[0] if line else "false"

    def do(cmd, home):
        return t.run(["bash", "-c", cmd], env=dict(HOME=home, XDG_CONFIG_HOME="", GIT_CONFIG_NOSYSTEM="1"))
    home = t.path("commit-step")
    vault = home + "/Documents/AgentVault"
    os.makedirs(home), s.agent_does(home, vault)
    for key in ("user.name", "user.email"):   # a Mac where Git has no name and address yet
        t.run(["git", "-C", vault, "config", "--unset", key])
    Path(vault, "a note.md").write_text("one\n" + KEY), Path(vault, "more.md").write_text("x\n")
    head, notes = t.git(vault, "rev-parse", "HEAD"), "Ask the user whether everything in the Agent Vault"
    cmd = command(home, notes, "--backup", NAME)
    r = do(cmd, home)
    staged = t.git(vault, "diff", "--cached", "--name-only")
    t.expect(r.rc != 0 and "a note.md, line 2" in r.err and TOKEN not in r.out + r.err and t.git(vault, "rev-parse", "HEAD") == head and not staged,
             "setup: a secret in the notes so far stops their commit, and nothing stays staged", cmd + r.out + r.err)
    Path(vault, "a note.md").write_text("one\n")
    r, again = do(cmd, home), do(cmd, home)
    t.expect(r.rc == 0 and again.rc == 0 and t.git(vault, "status", "--porcelain").strip() == "" and t.git(vault, "rev-list", "--count", "HEAD").strip() == "2",
             "setup: without it they are committed, also with no Git name set, and a second run has nothing to do", r.out + r.err + again.err)
    # A version that is only staged is in no file: neither git add nor the reset after a stop may drop it.
    Path(vault, "more.md").write_text("only staged\n"), t.git(vault, "add", "more.md"), Path(vault, "more.md").write_text("later\n")
    Path(vault, "a note.md").write_text("one\n" + KEY)
    r = do(cmd, home)
    t.expect(r.rc != 0 and "more.md" in r.out and "which version counts" in r.err and t.git(vault, "show", ":more.md").strip() == "only staged" and t.git(vault, "rev-list", "--count", "HEAD").strip() == "2",
             "setup: a file staged in one version and changed since stops the step, and both versions are still there", r.out + r.err)
    home = t.path("commit-adopted")
    vault = home + "/Documents/AgentVault"
    os.makedirs(home), s.agent_does(home, vault), shutil.rmtree(vault + "/.git")
    prefs = Path(vault, "user/preferences.md")
    clean = prefs.read_text()
    prefs.write_text(clean + KEY), Path(vault, "other.md").write_text("x\n")
    cmd = command(home, "Make the Agent Vault its own repository", "--git", "yes")
    t.run(["git", "init", "-q", vault]), prefs.write_text("only staged\n"), t.git(vault, "add", "user/preferences.md"), prefs.write_text(clean + KEY)
    r = do(cmd, home)
    t.expect(r.rc != 0 and "which version counts" in r.err and t.git(vault, "show", ":user/preferences.md").strip() == "only staged", "setup: nor does an adopted folder's first commit drop it", r.out + r.err)
    shutil.rmtree(vault + "/.git")
    r = do(cmd, home)
    first = t.run(["git", "-C", vault, "rev-parse", "-q", "--verify", "HEAD"]).rc
    prefs.write_text(clean)
    again = do(cmd, home)
    t.expect(r.rc != 0 and first != 0 and TOKEN not in r.out + r.err and again.rc == 0 and t.git(vault, "ls-files").split() == ["CONTEXT.md", "user/preferences.md"],
             "setup: a secret in the preferences stops an adopted folder's first commit", cmd + r.out + r.err + again.out + again.err)
    # The backup failed after the yes to pushes was saved: other settings can still be changed.
    prefs.write_text("# User preferences\n\n" + AUTOCOMMIT + "\n" + AUTOPUSH + "\n")
    saved, asked = s.st(home, "plan"), s.st(home, "plan", "--autopush", "yes")
    t.expect(saved.rc == 0 and "autopush yes" in saved.out and "nothing is pushed until" in saved.out and asked.rc == 2,
             "plan: a saved yes to pushes without a remote is a note, a new one is refused", saved.out + asked.out)


def push(t: Section) -> None:
    def vault(name, visibility, url=URL):
        h = Hub(t, "push-" + name, visibility)
        h.note("user/preferences.md", AUTOPUSH + "\n")
        h.git("push", "-q", h.hub + "/repo.git", "main"), h.git("remote", "add", "origin", url)
        h.note("a.md", "x\n")
        return h

    def send(h, *mode, url=URL):
        return t.bash(os.path.join(t.root, "skills/vial-deliver/scripts/scan-write.sh"), *(mode or ("push", "main", h.git("rev-parse", "HEAD"))), url, "main",
                      env=h.env(), cwd=h.vault, path=[h.bin])
    for name, visibility, says in (("private", "PRIVATE", ""), ("public", "PUBLIC", "is public, not private"), ("internal", "INTERNAL", "is internal, not private"),
                                   ("offline", "", "did not say whether")):
        h = vault(name, visibility)
        old, r = h.tip(), send(h)
        t.expect((r.rc == 0) == (not says) and h.tip() == (h.git("rev-parse", "HEAD") if not says else old) and says in r.err and (not says or "Nothing was pushed" in r.err),
                 f"vault push: {name}: {'nothing pushed, and it says why' if says else 'pushed'}", r.err)
    h = vault("not-allowed", "PRIVATE")
    h.note("user/preferences.md", AUTOPUSH.replace("push Agent Vault commits automatically; never force; a failed push must not block work", "do not push the Agent Vault; I push it myself") + "\n")
    old, r = h.tip(), send(h)
    t.expect(r.rc != 0 and "do not let agents push it" in r.err and "pull request" not in r.err and h.tip() == old, "vault push: without the user's line it is refused in words that fit notes", r.err)
    r = send(h, "push", "--replace", old, "main", h.git("rev-parse", "HEAD"))
    t.expect(r.rc != 0 and "never replaced" in r.err and h.tip() == old, "vault push: nothing pushed is replaced", r.err)
    h = Hub(t, "push-empty", "PRIVATE")
    h.note("user/preferences.md", AUTOPUSH + "\n"), h.git("remote", "add", "origin", URL)
    r = send(h)
    t.expect(r.rc != 0 and "agents do not make its first push" in r.err and "--first" not in r.err and not h.tip(), "vault push: an empty repository gets the command for the user", r.err)
    h = vault("range", "PUBLIC")
    r = t.bash(os.path.join(t.root, "skills/vial-deliver/scripts/scan-write.sh"), "check-range", "main", h.git("rev-parse", "HEAD"), URL, env=h.env(), cwd=h.vault, path=[h.bin])
    t.expect(r.rc != 0 and "Clean range" not in r.out + r.err and "use push" in r.err, "vault push: no direct push beside the one that asks GitHub", r.out + r.err)
    h = vault("commit", "PUBLIC")
    Path(h.vault, "b.md").write_text("y\n"), h.git("add", "b.md")
    old, head = h.tip(), h.git("rev-parse", "HEAD")
    r = t.bash(os.path.join(t.root, "skills/vial-deliver/scripts/scan-write.sh"), "commit-push", "main", "note", URL, "main", "--", "b.md", env=h.env(), cwd=h.vault, path=[h.bin])
    t.expect(r.rc != 0 and h.git("rev-parse", "HEAD~1") == head and h.tip() == old and "committed on this computer" in r.err, "vault push: commit-push keeps the commit here", r.err)
    h = vault("branch", "PUBLIC")
    h.git("checkout", "-qb", "notes")
    r = send(h, "push", "notes", h.git("rev-parse", "HEAD"))
    t.expect(r.rc != 0 and "only the default branch, main, may be pushed" in r.err and not h.git("rev-parse", "-q", "--verify", "refs/heads/notes", cwd=h.hub + "/repo.git", ok=False),
             "vault push: another branch than the default one is refused", r.err)
    h.git("checkout", "-q", "-B", "other")
    r = send(h, "push", "main", h.git("rev-parse", "main"))
    t.expect(r.rc != 0 and "the checked-out branch is not main" in r.err, "vault push: main must be checked out", r.err)
    h = vault("worktree", "PRIVATE")
    h.git("worktree", "add", "-q", "-b", "side", h.home + "/side")
    r = t.bash(os.path.join(t.root, "skills/vial-deliver/scripts/scan-write.sh"), "push", "side", h.git("rev-parse", "HEAD"), URL, "main", env=h.env(), cwd=h.home + "/side", path=[h.bin])
    t.expect(r.rc != 0 and "only the default branch, main, may be pushed" in r.err, "vault push: another worktree of the Agent Vault is the Agent Vault", r.err)
    h = vault("moved", "PRIVATE")
    public = h.hub + "/public.git"
    h.git("init", "-q", "--bare", "-b", "main", public)
    stub(h.bin + "/gitleaks", f'git -C "{h.vault}" remote set-url origin "{public}"\n')
    r = send(h)
    t.expect(not h.git("for-each-ref", cwd=public) and h.tip() == h.git("rev-parse", "HEAD") == h.git("rev-parse", "refs/remotes/origin/main"),
             "vault push: goes to the address that was checked, even when origin is changed during the scan", r.err)
    h = vault("switched", "PRIVATE")
    old = h.tip()
    Path(h.vault, "b.md").write_text("y\n"), h.git("add", "b.md")
    stub(h.bin + "/gitleaks", f'[ -e "$HUB/done" ] || {{ touch "$HUB/done"; git -C "{h.vault}" checkout -qb other; }}\n')
    r = t.bash(os.path.join(t.root, "skills/vial-deliver/scripts/scan-write.sh"), "commit-push", "main", "note", URL, "main", "--", "b.md", env=h.env(), cwd=h.vault, path=[h.bin])
    t.expect(r.rc != 0 and "is not at the tip of main" in r.err and h.tip() == old, "push: a commit that landed on another branch is not pushed as this one", r.err)
    h = vault("rewritten", "PRIVATE")
    h.git("config", "remote.origin.pushurl", URL), h.git("config", "url./elsewhere/.pushInsteadOf", "git@github.com:")
    r = send(h)
    t.expect(r.rc == 0 and h.tip() == h.git("rev-parse", "HEAD"), "vault push: a rewriting rule that origin does not follow is not followed", r.err)
    h = vault("lookalike", "PRIVATE", "git@notgithub.com:me/agent-vault.git")
    r = send(h, url="git@notgithub.com:me/agent-vault.git")
    t.expect(r.rc != 0 and "not on GitHub" in r.err and h.tip() != h.git("rev-parse", "HEAD"), "vault push: a host that only ends in github.com is another host", r.err)
    other = "git@example.invalid:me/agent-vault.git"
    h = vault("other-host", "PRIVATE", other)
    r = send(h, url=other)
    t.expect(r.rc != 0 and "not on GitHub" in r.err and h.tip() != h.git("rev-parse", "HEAD"), "vault push: another host: nothing pushed, and it says why", r.err)
    f = Repo(t, "ordinary")
    f.by_hand("a.txt", "one\n"), f.git("remote", "set-url", "origin", URL)
    stub(f.path + "-tools/ssh", f'for a; do :; done\nexec ${{a%% *}} "{f.remote}"\n'), stub(f.path + "-tools/gh", "echo called >> \"$0.log\"; exit 1\n")
    r = f.push(url=URL, path=[f.path + "-tools"], env={"GIT_SSH_COMMAND": f.path + "-tools/ssh"})
    t.expect(r.rc == 0 and f.tip() == f.head() and not os.path.exists(f.path + "-tools/gh.log"), "vault push: an ordinary project's branch is pushed without that question", r.err)
