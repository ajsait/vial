"""The command checks (SPEC-022): hooks/command-check.sh as Claude Code calls it, and pi/command-check.ts."""
import json
import os
import shutil
from pathlib import Path

from .harness import Section, stub, write

T = "python3 -m unittest discover -s tests 2>&1 | tail -1"
NOT_RUN, STASHED = "Vial command check: not run", "a stash entry that this command made is still there"
# The two commands that went wrong (19 and 20 December 2026), shortened.
HIDDEN = ('S=/x/scripts; git add shop && git diff --cached --stat && bash $S/scan-write.sh commit raise-tee-price "Raise tee price\n\nCo-Authored-By: a (b)" '
          f"&& SHA=$(git rev-parse HEAD) && echo $SHA && {T} && bash $S/scan-write.sh push raise-tee-price $SHA https://example.invalid/r.git main && git ls-remote origin raise-tee-price")
STRANDED = ("python3 - <<'EOF'\np='it''s (';s=\"\"\"x\nEOF\n" + T + "\n# overlap: test both changes together\ngit fetch -q origin f && git stash -q && git checkout -q -b tmp-overlap && git stash apply -q "
            f"&& git commit -qam tmp && git merge -q origin/f; {T}; git checkout -q fix && git branch -D tmp-overlap -q && git stash pop -q && git status --short")
REFUSED = {
    "a hidden test failure that was pushed": HIDDEN,
    "git push": f"{T} && git push", "a line break in the chain": f"{T} &&\n  git push -q origin x 2>&1 | tail -1", "gh pr merge": "npm test | tee log && gh pr merge 5",
    "another test that passes": f"{T} && python3 -m unittest tests.other && git push", "a copy in between": "pytest --cov | tail && cp -r htmlcov /tmp/ && git push",
    "a test in a copy": f"d=$(mktemp -d); cp -r . $d; cd $d && {T} && git push", "run-at.sh elsewhere": f"bash v/run-at.sh main -- npm test; {T} && git push", "a log file": "log=$(mktemp); pytest | tee $log && git push",
    "a line break after the pipe": "pytest |\n  tail -3 && git push", "pipefail only in a message": f"git commit -m 'Fix pipefail detection' && {T} && git push",
    "pipefail only in a comment": f"# set -o pipefail\n{T} && git push", "after a function": f"f() {{\n  ls\n}}\n{T} && git push",
    "merge-guard.sh": f"cd app && {T} && git status && bash /v/merge-guard.sh 5 abc",
}
RUN = {
    "pipefail": f"set -o pipefail; {T} && git push", "tests alone": T, "tests, then push": f"{T}; git push", "a test whose result counts": "python3 -m unittest && git push",
    "zsh's pipefail": f"setopt PIPE_FAIL; {T} && git push", "pipefail with other options": f"set -euo pipefail\n{T} && git push", "a commit only": f"{T} && git commit -m x", "a chain that is broken": f"{T} && echo ok; git push",
    "grep -q as the check": "npm test 2>&1 | grep -q passed && git push", "a dry run": f"{T} && git push --dry-run", "a short dry run": f"{T} && git push -n", "a function that is only defined": f"publish() {{\n  {T} && git push\n}}",
    "a function on one line": f"publish() {{ {T} && git push; }}; ls", "run-at.sh, which is no test runner": f"bash v/run-at.sh main -- {T} && git push",
    "PIPESTATUS": f"{T} && (( PIPESTATUS[0] == 0 )) && git push", "zsh's pipestatus": f"{T} && [ \"$pipestatus[1]\" = 0 ] && git push",
    "a subshell": f"(cd /x && {T}) && git push",
    "quoted text": f'echo "{T} && git push"', "single quotes": f"echo '{T} && git push && git stash && x && git stash pop'", "a comment": f"ls # {T} && git push",
    "a heredoc": f"cat > notes.md <<'EOF'\n{T} && git push\ngit stash && x && git stash pop\nEOF\nls", "a heredoc in a message": f"git commit -m \"$(cat <<'EOF'\nit's {T} && git push (\nEOF\n)\" && git push",
    "a stash around tests": "git stash && make test && git stash pop", "a stash around a pull": "git stash && git pull --rebase && git stash pop", "a stash around a merge and tests": STRANDED,
    "stash without a pop": "git stash && git switch main", "an unclosed quote": f'echo "x && {T} && git push', "a case statement": f"case x in a) {T} && git push;; esac",
}


def run(t: Section) -> None:
    script = os.path.join(t.root, "hooks", "command-check.sh")
    home = t.path("config")

    def check(command, event="PreToolUse", cwd=t.tmp, ident="toolu_1", raw=None):
        data = dict(session_id="s", cwd=cwd, hook_event_name=event, tool_name="Bash", tool_input=dict(command=command, description="d"), tool_use_id=ident)
        if event == "PostToolUse":
            data["tool_response"] = dict(stdout="FAILED (failures=1)\npushed\n", stderr="")
        elif event == "PostToolUseFailure":
            data["error"] = "Exit code 1\nFAILED (failures=1)\npushed\n"
        r = t.run(["/bin/bash", script], input=raw or json.dumps(data), env={"XDG_CONFIG_HOME": home, "TMPDIR": t.tmp}, merge=True)
        if r.rc:
            return f"exit {r.rc}: {r.out}"
        if not r.out:
            return ""
        out = json.loads(r.out)["hookSpecificOutput"]
        assert out["hookEventName"] == event
        return out.get("additionalContext") or (out["permissionDecision"] == "deny" and out["permissionDecisionReason"])

    for name, command in REFUSED.items():
        got = check(command)
        t.expect(got.startswith(NOT_RUN) and "Safe forms" in got, "command check: refused: " + name, got)
    for name, command in RUN.items():
        got = check(command)
        t.expect(got == "", "command check: runs: " + name, got)
    for raw in ("", "not json push", '{"hook_event_name":"PreToolUse","tool_input":{"command":"git push'):
        got = check("", raw=raw or "\n")
        t.expect(got == "", f"command check: input it cannot read runs: {raw!r}", got)

    got = check(f"{T}; git push", "PostToolUse") + check(HIDDEN, "PostToolUseFailure")
    t.expect(got == "", "command check: what a command printed is not judged", got)

    # The stash: only an entry that this command created and left.
    repo = t.init(t.path("repo"), "first")
    write(repo + "/a.txt", "one\n"), t.git(repo, "add", "."), t.git(repo, "commit", "-qm", "a")

    def stash(command, cwd=repo):
        write(repo + "/a.txt", os.urandom(8).hex())
        assert check(command, cwd=cwd) == ""
        t.run(["bash", "-c", command], cwd=cwd, env=dict(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
        got = check(command, "PostToolUse", cwd=cwd)
        t.git(repo, "checkout", "-q", "--", "a.txt")
        return got
    got = stash("git stash -q; git stash pop -q")
    t.expect(got == "", "command check: no note when the edits are back", got)
    got = stash("git stash -q && true")
    t.expect(STASHED in got, "command check: edits left in the stash are noted", got)
    got = stash("git stash -q; git stash pop -q")
    t.expect(got == "", "command check: an older entry is not", got)
    # A merge conflict stops the command before its pop.
    for branch, text in (("other", "theirs"), ("main2", "ours")):
        t.git(repo, "checkout", "-q", "-B", branch, "HEAD" if branch == "other" else "other~1"), write(repo + "/b.txt", text), t.git(repo, "add", "."), t.git(repo, "commit", "-qm", branch)
    got = stash("git stash -q && git merge -q other && git stash pop -q")
    t.expect(STASHED in got and t.git(repo, "diff", "--name-only", "--diff-filter=U") == "b.txt", "command check: edits left in the stash by a merge conflict are noted", got)
    t.git(repo, "merge", "--abort")
    got = stash(f"cd {repo} && git stash push -q -m later", cwd=t.tmp)
    t.expect(STASHED in got, "command check: also after cd to the repository", got)
    got = check("git stash", cwd=t.tmp) + check("git stash", "PostToolUse", cwd=t.tmp)
    t.expect(got == "", "command check: no Git repository, no note", got)
    left = [f for f in os.listdir(t.tmp) if f.startswith("vial-stash")]
    t.expect(not left, "command check: nothing is left behind", left)

    write(home + "/vial/command-checks", "off\n")
    got = check(HIDDEN) + check("git stash", cwd=repo)
    t.run(["git", "stash", "-q"], cwd=repo)
    got += check("git stash", "PostToolUse", cwd=repo)
    t.expect(got == "", "command check: off means no refusal and no note", got)
    os.remove(home + "/vial/command-checks")

    hooks = json.loads(Path(t.root, "hooks", "claude-hooks.json").read_text())["hooks"]
    want = {"type": "command", "command": 'bash "${CLAUDE_PLUGIN_ROOT}/hooks/command-check.sh" || true', "timeout": 3}
    t.expect(all(hooks[e] == [{"matcher": "Bash", "hooks": [want]}] for e in ("PreToolUse", "PostToolUse", "PostToolUseFailure")), "command check: Claude Code runs it before and after each Bash command")
    for name, body in (("missing", None), ("with a syntax error", "if (\n"), ("that exits 2", "echo broken >&2; exit 2\n")):
        folder = t.path("claude-" + name.replace(" ", "-"))
        if body:
            stub(folder + "/hooks/command-check.sh", body)
        r = t.run(want["command"], env={"CLAUDE_PLUGIN_ROOT": folder}, input=json.dumps(dict(tool_input=dict(command=HIDDEN))))
        t.expect(r.rc == 0 and not r.out, f"command check: on Claude Code a script {name} blocks nothing", f"{r.rc} {r.out}")

    if not shutil.which("node") or t.run(["node", "-e", "process.exit(process.features.typescript ? 0 : 1)"]).rc:
        t.optional_skip("command check: the Pi extension", "requires Node with native TypeScript support")
        return
    for kind, body in (("works", None), ("off", None), ("missing", ""), ("broken", "echo '{\"x\"'; exit 1\n"), ("failing after an answer", 'echo \'{"hookSpecificOutput":{"permissionDecisionReason":"no","additionalContext":"no"}}\'; exit 1\n'), ("slow", "sleep 20\n")):
        folder = t.path("pi-" + kind.replace(" ", "-"))
        shutil.copytree(os.path.join(t.root, "pi"), folder + "/pi"), os.makedirs(folder + "/hooks")
        if body is None:
            # The real script, which also counts its starts.
            head, rest = open(script).read().split("\n", 1)
            write(folder + "/hooks/command-check.sh", head + '\n[ -z "${CHECK_CALLS-}" ] || printf x >> "$CHECK_CALLS"\n' + rest)
        elif body:
            stub(folder + "/hooks/command-check.sh", body)
        if kind == "off":
            write(folder + "/config/vial/command-checks", "off\n")
        write(repo + "/a.txt", kind)
        r = t.run(["node", os.path.join(t.root, "tests/fixtures/pi-command-check.mjs"), folder + "/pi/command-check.ts", repo, kind],
                  env={"XDG_CONFIG_HOME": folder + "/config", "CHECK_CALLS": folder + "/calls"}, merge=True)
        t.expect(r.rc == 0, f"command check: the Pi extension, script {kind}" + ("" if kind == "works" else ": commands and results are untouched"), r.out)
    # After an update the folder it was loaded from may be gone: it uses the current one.
    gone = t.path("pi-gone")
    shutil.copytree(os.path.join(t.root, "pi"), gone + "/pi")
    write(repo + "/a.txt", "updated")
    r = t.run(["node", os.path.join(t.root, "tests/fixtures/pi-command-check.mjs"), gone + "/pi/command-check.ts", repo, "works"],
              env={"XDG_CONFIG_HOME": gone + "/config", "UPDATED_HOME": t.path("pi-works"), "CHECK_CALLS": gone + "/calls"}, merge=True)
    t.expect(r.rc == 0, "command check: the Pi extension, after an update that removed its old folder", r.out)
