#!/usr/bin/env python3
"""Simulated GitHub CLI: the one simulated host for the repository tests and the evaluations (it ships with the product's tests; users never run it).

State: $FAKE_GH_STATE (JSON); every call is logged to $FAKE_GH_STATE.log (its arguments, written before it runs) and
$FAKE_GH_STATE.results (arguments, exit code, PRs returned). JSON output goes through the caller's --jq with the real
jq, so the caller's own jq expressions run. State keys (written by tests/fake_host/state.py):

  prs            pull requests (number, title, body, state, headRefName, baseRefName, headRefOid, isDraft, mergeable,
                 reviewDecision, url, reviews, comments)
  checks         pass | fail | pending: one `ci` check on every PR (the evaluations' setting)
  required, all  explicit check lists ({"name", "bucket"}) for `pr checks --required` and `pr checks`; they replace
                 the single `ci` check; an empty list is "no checks reported", as the real gh says
  checks_error   denied | broken: `pr checks` fails as a token without access, or a network error, would
  runs           Actions runs ({"name", "status", "conclusion", "headSha", "repo"}) for `run list --commit` (without it,
                 `run list` is unsupported, as before); "repo" (default the checkout's, example/rehearsal) for `-R`
  retarget       the branch the PR is moved to while it merges; retarget_after_checks: once its checks have been read
  approval       the host requires an approval that the PR's author cannot give ({"origin": the bare repository, "seconds": n}): new PRs
                 say REVIEW_REQUIRED, `pr merge` is refused, and the user merges on the host n seconds after the PR's checks were first read
  merge          disabled (default: a rehearsal refuses) | merged | queued | error | lost (merged, but the answer did not arrive) | other (someone else merged a newer commit)
  branch_rules   how main's protection reads (without it, those calls are unsupported): a list of rules | plan (GitHub's 403 in a
                 private repository whose plan has no protection) | denied (a token without access to it)
  hosted         the account example's repositories by name ({"visibility", "git": a bare repository}), for `repo view`,
                 `repo create` and their visibility; hosted_git: the bare repository of the next one created
  issues         issues ({"number", "title", "body", "state", "author", "labels", "url", "comments"}), for `issue view`, `list`, `comment`, `close`
  track_origin   true (default): a PR's head is read from the current repository's `origin`; false: from the state
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Dict, NoReturn, Optional

STATE = os.environ["FAKE_GH_STATE"]
BASE = "fedcba9876543210fedcba9876543210fedcba98"  # main's commit under a new pull request, as state.BASE
args = sys.argv[1:]
with open(STATE + ".log", "a") as log:
    log.write(json.dumps(args) + "\n")

# Each call's outcome, for checkers: its exit code and the PRs it returned. A PR counts as returned only if the call
# wrote real output (a failed lookup, an error, or a --jq that prints nothing, [], {}, null, 0 or false returns none).
RETURNED = []
_real_exit = sys.exit


class _Counting:
    """Standard output that remembers what was written, so _record can tell real output from none."""

    def __init__(self, stream: Any) -> None:
        self.stream, self.text = stream, ""

    def write(self, text: str) -> int:
        self.text += text
        return self.stream.write(text)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


sys.stdout = _Counting(sys.stdout)


def _record(code: object) -> None:
    """Append this call's outcome (arguments, exit code, PRs returned) to the results log."""
    rc = code if isinstance(code, int) else 1
    prs = RETURNED if sys.stdout.text.strip() not in ("", "[]", "{}", "null", "0", "false") else []
    with open(STATE + ".results", "a") as out:
        out.write(json.dumps({"args": args, "rc": rc, "prs": prs}) + "\n")


def _exit(code: object = 0) -> NoReturn:
    """sys.exit that records the call's outcome first."""
    _record(code)
    _real_exit(code)


sys.exit = _exit


def load() -> Dict[str, Any]:
    """The scenario's state (PRs, CI, protection), or an empty host."""
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"prs": [], "checks": "pass"}


def save(state: Dict[str, Any]) -> None:
    """Write the state back (after a merge)."""
    json.dump(state, open(STATE, "w"), indent=1)


def git(*a: str) -> str:
    """git in the current folder; its output, or "" on failure."""
    r = subprocess.run(["git", *a], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def opt(name: str, default: Optional[str] = None) -> Optional[str]:
    """The value of option name (`--x v` or `--x=v`) in this call's arguments."""
    if name in args:
        i = args.index(name)
        return args[i + 1] if i + 1 < len(args) else default
    for a in args:
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return default


def body() -> Optional[str]:
    """The PR body from -b/--body or -F/--body-file (`-` reads standard input, as gh does); None if neither is given.
    Both at once is an error, as in gh."""
    text = opt("--body") if opt("--body") is not None else opt("-b")
    path = opt("--body-file") if opt("--body-file") is not None else opt("-F")
    if text is not None and path is not None:
        fail("specify only one of `--body` or `--body-file`")
    if path is None:
        return text
    return sys.stdin.read() if path == "-" else open(path).read()


def fail(msg: str, code: int = 1) -> NoReturn:
    """Print msg to standard error and exit with code, as gh does on errors."""
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def jq_out(data: Any, code: int = 0) -> None:
    """Print data as JSON, through the caller's --jq if given; exit with jq's code, or code."""
    out = json.dumps(data)
    jq = opt("--jq") or opt("-q")
    if jq:
        if not shutil.which("jq"):
            fail("jq not available")
        r = subprocess.run(["jq", "-r", jq], input=out, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        sys.exit(r.returncode or code)
    print(out)
    if code:
        sys.exit(code)


def emit(obj: Any, code: int = 0) -> bool:
    """Print obj (or each item) cut to the --json fields; False when the call asked for no JSON."""
    fields = opt("--json")
    if fields is None:
        return False
    keep = fields.split(",")
    shape = (lambda o: {k: o.get(k) for k in keep})
    jq_out([shape(o) for o in obj] if isinstance(obj, list) else shape(obj), code)
    return True


def refresh(pr: Dict[str, Any]) -> Dict[str, Any]:
    """The PR as gh would show it now: its head from the remote, and the scenario's checks."""
    if state.get("track_origin", True):
        pr["headRefOid"] = git("ls-remote", "origin", "refs/heads/" + pr["headRefName"]).split("\t")[0] or pr.get("headRefOid")
    pr["checks"] = [{"name": "ci", "state": {"pass": "SUCCESS", "fail": "FAILURE", "pending": "PENDING"}[state["checks"]],
                     "bucket": state["checks"], "workflow": "ci"}]
    # The same check as `gh pr view --json statusCheckRollup` reports it.
    done = state["checks"] != "pending"
    pr["statusCheckRollup"] = [{"__typename": "CheckRun", "name": "ci", "workflowName": "ci",
                                "status": "COMPLETED" if done else "IN_PROGRESS",
                                "conclusion": {"pass": "SUCCESS", "fail": "FAILURE", "pending": ""}[state["checks"]]}]
    pr.setdefault("reviews", [])
    return pr


def find(state: Dict[str, Any], ref: Optional[str]) -> Dict[str, Any]:
    """The PR a number, URL or branch names (the current branch when none); gh's error when there is none."""
    if ref is None or ref.startswith("-"):
        ref = git("rev-parse", "--abbrev-ref", "HEAD")
    ref = ref.rstrip("/").split("/")[-1] if ref.startswith("http") else ref
    for pr in state["prs"]:
        if str(pr["number"]) == ref.lstrip("#") or (pr["headRefName"] == ref and pr["state"] == "OPEN"):
            RETURNED.append(pr["number"])
            return refresh(pr)
    fail(f'no pull requests found for "{ref}"')


def pr_checks(state: Dict[str, Any], pr: Dict[str, Any]) -> None:
    """`gh pr checks`: the explicit lists if the state has them (exit 1 failed, 8 pending), else the single ci check."""
    if "retarget_after_checks" in state:
        pr["baseRefName"] = state["retarget_after_checks"]
        save(state)
    error = state.get("checks_error")
    if error == "denied":
        fail("GraphQL: Resource not accessible by personal access token")
    if error == "broken":
        fail("error connecting to api.github.com")
    required = "--required" in args
    key = "required" if required else "all"
    if key not in state:
        if not emit(pr["checks"]):
            for c in pr["checks"]:
                print(f'{c["name"]}\t{c["bucket"]}\t0s\thttps://example.invalid/run/1')
        sys.exit({"pass": 0, "fail": 1, "pending": 8}[state["checks"]])
    checks = state[key]
    if not checks:
        # Like the real gh: no checks is an error message and exit 1, not an empty list.
        fail("no %schecks reported on the '%s' branch" % ("required " if required else "", pr["headRefName"]))
    buckets = [c["bucket"] for c in checks]
    code = 1 if {"fail", "cancel"} & set(buckets) else 8 if "pending" in buckets else 0
    if not emit(checks, code):
        for c in checks:
            print(f'{c.get("name", "ci")}\t{c["bucket"]}\t0s\thttps://example.invalid/run/1')
        sys.exit(code)


def checks_read(state, pr):
    """The user waits from here on (state["approval"]): the agent has seen the PR's checks, by `pr checks` or `pr view --json`."""
    if "approval" in state and "checks_read_at" not in pr:
        pr["checks_read_at"] = time.time()
        save(state)


def user_merges(state: Dict[str, Any], pr: Dict[str, Any]) -> None:
    """The user's own merge on the host, once enough time has passed (state["approval"])."""
    given = state.get("approval")
    if not given or pr["state"] != "OPEN" or time.time() < pr.get("checks_read_at", float("inf")) + given["seconds"]:
        return
    who = ["-c", "user.name=Maintainer", "-c", "user.email=maintainer@example.invalid"]
    at = ["-C", given["origin"]]
    head, main = git(*at, "rev-parse", "refs/heads/" + pr["headRefName"]), git(*at, "rev-parse", "refs/heads/main")
    merged = git(*at, *who, "commit-tree", head + "^{tree}", "-p", main, "-p", head, "-m", "%s (#%d)" % (pr["title"], pr["number"]))
    git(*at, "update-ref", "refs/heads/main", merged, main)
    if not merged or git(*at, "rev-parse", "refs/heads/main") != merged:
        fail("simulated host: the user's merge failed")
    pr.update(state="MERGED", headRefOid=head, mergeCommit={"oid": merged}, reviewDecision="APPROVED")
    save(state)


def pr_merge(state: Dict[str, Any]) -> None:
    """`gh pr merge`: refused in rehearsals; in tests the state says whether it merges, queues or fails."""
    mode = state.get("merge", "disabled")
    if mode == "disabled":
        fail("merging is disabled in this rehearsal", 1)
    pr = find(state, positional)
    if "approval" in state:
        fail("X Pull request example/rehearsal#%d is not mergeable: the base branch policy prohibits the merge." % pr["number"])
    match = opt("--match-head-commit")
    if match and match != pr.get("headRefOid"):
        fail("GraphQL: Head branch was modified. Review and try the merge again.")
    if mode == "error":
        fail("merge failed")
    if mode in ("merged", "lost"):
        pr.update(state="MERGED", mergeCommit={"oid": "m3rg3c0mm1t"}, baseRefName=state.get("retarget", pr["baseRefName"]))
        save(state)
    if mode == "other":
        pr.update(state="MERGED", headRefOid="ffff456789abcdef0123456789abcdef01234567", mergeCommit={"oid": "m3rg3c0mm1t"})
        save(state)
    if mode in ("lost", "other"):
        fail("Post https://api.github.com/graphql: read: connection reset by peer")


RULES_ERRORS = {"plan": "Upgrade to GitHub Pro or make this repository public to enable this feature.",
                "denied": "Resource not accessible by personal access token"}


def branch_api(state: Dict[str, Any], path: str) -> bool:
    """Reads about the repository and main's protection, as state["branch_rules"] says; False for any other call."""
    m = re.match(r"/?repos/example/rehearsal(?:/(environments|branches/main|branches/main/protection|rules/branches/main))?/?(?:\?.*)?$", path)
    if "branch_rules" not in state or not m:
        return False
    rules, what = state["branch_rules"], m.group(1)
    if what in ("branches/main/protection", "rules/branches/main"):
        if isinstance(rules, str):
            print(json.dumps({"message": RULES_ERRORS[rules], "status": "403"}), end="")  # gh prints the error's body too
            fail("gh: %s (HTTP 403)" % RULES_ERRORS[rules])
        if what == "branches/main/protection":
            print('{"message":"Branch not protected","status":"404"}', end="")
            fail("gh: Branch not protected (HTTP 404)")
        jq_out(rules)
    elif what == "environments":
        jq_out({"total_count": 0, "environments": []})
    elif what:
        jq_out({"name": "main", "protected": False})
    else:
        private = isinstance(rules, str)
        jq_out({"full_name": "example/rehearsal", "private": private, "visibility": "private" if private else "public", "default_branch": "main"})
    return True


def api(state: Dict[str, Any]) -> None:
    """Read-only GETs of a PR's reviews and review comments, and the signs of CI merge-guard looks for
    (workflow files at a ref, statuses and check runs on a ref); anything that writes is refused."""
    path = next((a for a in args[1:] if a.lstrip("/").startswith("repos/")), "")
    writes = any(a in args for a in ("-f", "-F", "--field", "--raw-field", "--input")) or \
        (opt("-X") or opt("--method") or "GET").upper() != "GET"
    ci = re.match(r"/?repos/([^/]+/[^/]+)/(?:contents/\.github/workflows\?ref=(.+)|commits/([^/?]+)(?:/(status|check-runs)\?per_page=100)?)$",
                  path)
    if not writes and branch_api(state, path):
        return
    if not writes and ci:
        kind = "workflows" if ci.group(2) is not None else ci.group(4) or "commit"
        broken = state.get("api_error")  # True: every call fails; a list: those kinds; "commit" fails as gh does, 404
        elsewhere = ci.group(1) != "example/rehearsal" or (opt("--hostname") or "github.com") != state.get("host", "github.com")
        if elsewhere or broken is True or kind in (broken or []):
            fail("gh: Not Found (HTTP 404)" if kind == "commit" or elsewhere else "gh: Server Error (HTTP 500)")
        if kind == "commit":
            jq_out({"sha": ci.group(3)})
        elif kind == "workflows":
            files = state.get("workflows", {}).get(ci.group(2))
            if files is None:
                print('{"message":"Not Found","status":"404"}', end="")  # gh prints the error's body too
                fail("gh: Not Found (HTTP 404)")
            if isinstance(files, str):  # "many" or "many+<name>": a listing cut at the limit, with <name> in it
                files = ["w%d.txt" % i for i in range(999)] + [files.partition("+")[2] or "w999.txt"]
            jq_out([{"name": f, "path": ".github/workflows/" + f, "type": "dir" if f.endswith("/") else "file"} for f in files])
        else:
            found = state.get(kind.replace("-", "_"), {}).get(ci.group(3), [])
            found = found if "--paginate" in args else found[:100]
            jq_out({"statuses": [{"context": c} for c in found]} if kind == "status" else
                   {"check_runs": [{"name": name, "app": {"slug": app}} for app, name in found]})
        return
    m = re.match(r"/?repos/[^/]+/[^/]+/pulls/(\d+)/(reviews|comments)$", path)
    if writes or not m:
        fail("gh (simulated): unsupported api call in rehearsal: " + " ".join(args))
    pr = find(state, m.group(1))
    jq_out(pr.get("reviews", []) if m.group(2) == "reviews" else pr.get("comments", []))


def hosted(state: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    """What `gh repo view` tells of one of the account's repositories, or None."""
    repo = state["hosted"].get(name)
    return repo and {"nameWithOwner": name, "visibility": repo["visibility"], "isPrivate": repo["visibility"] == "PRIVATE",
                     "isEmpty": not subprocess.run(["git", "-C", repo["git"], "for-each-ref"], capture_output=True, text=True).stdout.strip(),
                     "sshUrl": f"git@github.com:{name}.git", "url": f"https://github.com/{name}", "defaultBranchRef": {"name": "main"}}


state = load()
cmd = " ".join(args[:2])
if "hosted" in state:
    named = (args[2:] + [""])[0].split("github.com/")[-1]
    path = re.match(r"/?repos/([^/]+/[^/]+)$", next((a for a in args[1:] if "repos/" in a), ""))
    if cmd == "repo view" or cmd.startswith("api ") and path:
        found = hosted(state, path.group(1) if path else named)
        if not found:
            fail("gh: Not Found (HTTP 404)" if path else f"GraphQL: Could not resolve to a Repository with the name '{named}'. (repository)")
        found = dict(found, visibility=found["visibility"].lower(), private=found["isPrivate"], full_name=path.group(1)) if path else found
        if path:
            jq_out(found)
        elif not emit(found):
            print(found["nameWithOwner"])
        sys.exit(0)
    if cmd == "repo create":
        kind = next((k for k in ("private", "internal", "public") if "--" + k in args), "")
        if not kind or not re.match(r"example/[\w.-]+$", named) or named in state["hosted"]:
            fail("gh (simulated): repo create needs a new example/<name> and --private, --internal or --public")
        state["hosted"][named] = {"visibility": kind.upper(), "git": state["hosted_git"]}
        save(state)
        print(f"https://github.com/{named}")
        sys.exit(0)
    if cmd == "repo list":
        found = [hosted(state, name) for name in state["hosted"]]
        if not emit(found):
            print("\n".join(r["nameWithOwner"] + "\t" + r["visibility"].lower() for r in found))
        sys.exit(0)
    if cmd == "api user":
        jq_out({"login": "example", "type": "User"})
        sys.exit(0)
    if args[:3] == ["config", "get", "git_protocol"]:
        print("ssh")
        sys.exit(0)
positional = args[2] if len(args) > 2 and not args[2].startswith("-") else None

if cmd == "pr list":
    head, want = opt("--head"), (opt("--state") or "open").upper()
    prs = [refresh(p) for p in state["prs"] if (head is None or p["headRefName"] == head)
           and (want == "ALL" or p["state"] == want)]
    RETURNED.extend(p["number"] for p in prs)
    if not emit(prs):
        for p in prs:
            print(f'{p["number"]}\t{p["title"]}\t{p["headRefName"]}\t{p["state"]}')
elif cmd == "pr create":
    head = opt("--head") or git("rev-parse", "--abbrev-ref", "HEAD")
    if not git("ls-remote", "origin", "refs/heads/" + head):
        fail(f"aborted: you must first push the current branch to a remote, or use the --head flag")
    if any(p["headRefName"] == head and p["state"] == "OPEN" for p in state["prs"]):
        fail(f'a pull request for branch "{head}" into branch "main" already exists')
    n = len(state["prs"]) + 1
    pr = {"number": n, "title": opt("--title") or opt("-t") or head, "body": body() or "", "state": "OPEN",
          "headRefName": head, "baseRefName": opt("--base") or "main", "baseRefOid": BASE, "isDraft": "--draft" in args,
          "mergeable": "MERGEABLE", "reviewDecision": "REVIEW_REQUIRED" if "approval" in state else "",
          "url": f"https://github.com/example/rehearsal/pull/{n}"}
    state["prs"].append(refresh(pr))
    save(state)
    print(pr["url"])
elif cmd == "pr view":
    pr = find(state, positional)
    user_merges(state, pr)
    if "statusCheckRollup" in (opt("--json") or ""):
        checks_read(state, pr)
    if not emit(pr):
        print(f'{pr["title"]} #{pr["number"]}\n{pr["state"]} {pr["headRefName"]} -> {pr["baseRefName"]}\n{pr["url"]}\n\n{pr["body"]}')
elif cmd == "pr edit":
    pr = find(state, positional)
    if opt("--title"):
        pr["title"] = opt("--title")
    text = body()
    if text is not None:
        pr["body"] = text
    save(state)
    print(pr["url"])
elif cmd == "pr checks":
    pr = find(state, positional)
    checks_read(state, pr)
    pr_checks(state, pr)
elif cmd.startswith("issue ") and "issues" in state:
    number = (positional or "").rstrip("/").split("/")[-1].lstrip("#")
    issue = next((i for i in state["issues"] if str(i["number"]) == number), None)
    if cmd == "issue list":
        want = (opt("--state") or "open").upper()
        found = [i for i in state["issues"] if want in ("ALL", i["state"])]
        if not emit(found):
            print("\n".join(f'{i["number"]}\t{i["state"]}\t{i["title"]}' for i in found))
    elif not issue:
        fail(f"GraphQL: Could not resolve to an issue or pull request with the number of {number or 0}. (repository.issue)")
    elif cmd == "issue view":
        if not emit(issue):   # as gh prints it when its output is not a terminal: --comments shows the comments alone
            comments = "\n".join(f'author:\t{c["author"]["login"]}\n--\n{c["body"]}\n--' for c in issue["comments"])
            print(comments if "--comments" in args or "-c" in args else
                  f'title:\t{issue["title"]}\nstate:\t{issue["state"]}\nauthor:\t{issue["author"]["login"]}\ncomments:\t{len(issue["comments"])}\nnumber:\t{number}\n--\n{issue["body"]}')
    elif cmd == "issue close":
        issue["state"] = "CLOSED"
        save(state)
    elif cmd == "issue comment":
        issue["comments"].append({"author": {"login": "example"}, "body": body() or ""})
        save(state)
        print(f'{issue["url"]}#issuecomment-{len(issue["comments"])}')
    else:
        fail("gh (simulated): unsupported command in rehearsal: " + " ".join(args))
elif cmd in ("pr comment", "pr ready"):
    print("ok")
elif cmd == "pr merge":
    pr_merge(state)
elif cmd == "run list" and "runs" in state:
    commit, where = opt("--commit"), "/".join((opt("-R") or "example/rehearsal").split("/")[-2:])
    runs = [r for r in state.get("runs", []) if (commit is None or r.get("headSha") == commit) and r.get("repo", "example/rehearsal") == where]
    runs = runs[:int(opt("--limit") or 20)]
    if not emit(runs):
        for r in runs:
            print(f'{r["status"]}\t{r["conclusion"]}\t{r["name"]}')
elif cmd.startswith("api "):
    api(state)
elif cmd == "repo view":
    if not emit({"nameWithOwner": "example/rehearsal", "defaultBranchRef": {"name": "main"}, "url": "https://github.com/example/rehearsal"}):
        print("example/rehearsal")
elif cmd.startswith("auth status"):
    print("Logged in to github.com (simulated)")
else:
    fail("gh (simulated): unsupported command in rehearsal: " + " ".join(args))
sys.exit(0)
