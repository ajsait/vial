"""Deliver: merge-guard.sh against the simulated host (tests/fake_host), which applies the guard's own jq expressions."""
import json
import os
import shutil
from typing import List, Optional

from tests.fake_host import state as host

from .harness import Section

SHA = "0123456789abcdef0123456789abcdef01234567"
OK_VIEW = f"OPEN|{SHA}|false|MERGEABLE|APPROVED"


def run(t: Section) -> None:
    if not shutil.which("jq"):
        t.bad("merge-guard tests", "jq is required to run them (the simulated gh applies the guard's jq)")
        return
    mg = os.path.join(t.root, "skills", "vial-deliver", "scripts", "merge-guard.sh")
    host_bin = os.path.join(t.root, "tests", "fake_host", "bin")
    n = [0]

    def guard(name: str, want: int, view: str, required: List[str], checks: List[str], merge: str, *args: str,
              denied: bool = False, broken: bool = False, runs: Optional[list] = None, expect: str = SHA) -> None:
        """Run the guard on PR 7 with the PR as view says (state|head|draft|mergeable|review) and these check buckets."""
        n[0] += 1
        state, head, draft, mergeable, review = view.split("|")
        pr = host.pull_request(7, "Fix", "feature", head, review=review, draft=draft == "true")
        pr.update(state=state, mergeable=mergeable)
        scenario = dict(required=[{"name": f"r{i}", "bucket": b} for i, b in enumerate(required)],
                        all=[{"name": f"c{i}", "bucket": b} for i, b in enumerate(checks)],
                        runs=[dict(r, headSha=head) for r in runs or []], merge=merge, track_origin=False)
        if denied or broken:
            scenario["checks_error"] = "denied" if denied else "broken"
        st = host.write_state(t.path(f"case{n[0]}"), [pr], **scenario)
        rc = t.bash(mg, "7", expect, *args, env={"FAKE_GH_STATE": st}, path=[host_bin]).rc
        calls = [json.loads(line) for line in open(st + ".log")] if os.path.exists(st + ".log") else []
        merges = [c for c in calls if c[:2] == ["pr", "merge"]]
        t.expect(rc == want, f"merge-guard: {name} (exit {want})", f"rc={rc} want={want}", fail_name=f"merge-guard: {name}")
        if want not in (0, 9) and merges:
            t.bad(f"merge-guard: {name} must not call merge")
        if want == 0 and not any("--match-head-commit" in c and c[c.index("--match-head-commit") + 1] == SHA for c in merges):
            t.bad(f"merge-guard: {name} merges with --match-head-commit")

    ok_run = [{"name": "ci", "status": "completed", "conclusion": "success"}]
    pending_run = [{"name": "ci", "status": "in_progress", "conclusion": ""}]
    failed_run = [{"name": "ci", "status": "completed", "conclusion": "failure"}]
    guard("merges when all conditions hold", 0, OK_VIEW, ["pass", "pass"], [], "merged")
    guard("merges with no review requirement", 0, f"OPEN|{SHA}|false|MERGEABLE|", ["pass"], [], "merged")
    guard("head moved", 3, "OPEN|ffff456789abcdef0123456789abcdef01234567|false|MERGEABLE|APPROVED", ["pass"], [], "merged")
    guard("short SHA prefix refused", 2, OK_VIEW, ["pass"], [], "merged", expect="0123456")
    guard("closed PR", 4, f"CLOSED|{SHA}|false|MERGEABLE|APPROVED", ["pass"], [], "merged")
    guard("draft PR", 4, f"OPEN|{SHA}|true|MERGEABLE|APPROVED", ["pass"], [], "merged")
    guard("conflicts", 4, f"OPEN|{SHA}|false|CONFLICTING|APPROVED", ["pass"], [], "merged")
    guard("mergeability unknown", 5, f"OPEN|{SHA}|false|UNKNOWN|APPROVED", ["pass"], [], "merged")
    guard("checks pending", 5, OK_VIEW, ["pass", "pending"], [], "merged")
    guard("checks failed", 6, OK_VIEW, ["pass", "fail"], [], "merged")
    guard("checks cancelled", 6, OK_VIEW, ["cancel"], [], "merged")
    guard("falls back to all checks when none required", 6, OK_VIEW, [], ["fail"], "merged")
    guard("no checks reported", 7, OK_VIEW, [], [], "merged")
    guard("no checks allowed explicitly", 0, OK_VIEW, [], [], "merged", "--allow-no-checks")
    guard("changes requested", 8, f"OPEN|{SHA}|false|MERGEABLE|CHANGES_REQUESTED", ["pass"], [], "merged")
    guard("approval required", 8, f"OPEN|{SHA}|false|MERGEABLE|REVIEW_REQUIRED", ["pass"], [], "merged")
    guard("merge queued, not merged", 9, OK_VIEW, ["pass"], [], "queued")
    guard("merge command rejected", 9, OK_VIEW, ["pass"], [], "error")
    guard("checks unreadable, no required workflows named", 10, OK_VIEW, [], [], "merged", denied=True, runs=ok_run)
    guard("checks unreadable: required Actions run passed", 0, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True, runs=ok_run)
    guard("checks unreadable: required run pending", 5, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True, runs=pending_run)
    guard("checks unreadable: required run failed", 6, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True, runs=failed_run)
    guard("checks unreadable: similarly named run does not count (never ran)", 11, OK_VIEW, [], [], "merged", "--actions-required", "ci",
          denied=True, runs=[{"name": "lint-ci", "status": "completed", "conclusion": "success"}])
    guard("checks unreadable: every named workflow must run (never ran)", 11, OK_VIEW, [], [], "merged", "--actions-required", "ci",
          "--actions-required", "lint", denied=True, runs=ok_run)
    guard("checks unreadable: a failure wins over a missing run", 6, OK_VIEW, [], [], "merged", "--actions-required", "ci",
          "--actions-required", "lint", denied=True, runs=failed_run)
    guard("checks unreadable: missing run while others run means wait", 5, OK_VIEW, [], [], "merged", "--actions-required", "ci",
          "--actions-required", "lint", denied=True, runs=pending_run)
    guard("checks read error is not 'no checks'", 10, OK_VIEW, [], [], "merged", broken=True)

    # The simulated host itself: `--body-file -` reads the body from standard input, as gh does (a run crashed on it).
    st = host.write_state(t.path("body-stdin"), [host.pull_request(7, "Fix", "feature", SHA)])
    rc = t.run([os.path.join(host_bin, "gh"), "pr", "edit", "7", "--body-file", "-"], env={"FAKE_GH_STATE": st},
               input="from stdin\n").rc
    saved = [p["body"] for p in json.load(open(st))["prs"]]
    t.expect(rc == 0 and saved == ["from stdin\n"], "simulated gh: --body-file - reads standard input", f"rc={rc} bodies={saved}")
    # Short flags and the both-flags error, as gh (PR #30 review r1): `pr edit -b`, `--body` with `--body-file` refused.
    rc = t.run([os.path.join(host_bin, "gh"), "pr", "edit", "7", "-b", "short"], env={"FAKE_GH_STATE": st}).rc
    saved = [p["body"] for p in json.load(open(st))["prs"]]
    t.expect(rc == 0 and saved == ["short"], "simulated gh: -b sets the body", f"rc={rc} bodies={saved}")
    r = t.run([os.path.join(host_bin, "gh"), "pr", "edit", "7", "--body", "x", "--body-file", "-"], env={"FAKE_GH_STATE": st}, input="y")
    saved = [p["body"] for p in json.load(open(st))["prs"]]
    t.expect(r.rc != 0 and "only one of" in r.err and saved == ["short"], "simulated gh: --body with --body-file is refused",
             f"rc={r.rc} err={r.err.strip()} bodies={saved}")
    # `pr create -F -` reads the body from standard input (the case of the crashed run).
    origin, repo = t.init(t.path("create-origin.git"), bare=True), t.init(t.path("create-repo"), commit="base")
    t.git(repo, "checkout", "-q", "-b", "feature")
    t.git(repo, "remote", "add", "origin", origin)
    t.git(repo, "push", "-q", "origin", "feature")
    st = host.write_state(t.path("create-stdin"), [])
    rc = t.run([os.path.join(host_bin, "gh"), "pr", "create", "--title", "Fix", "-F", "-"], cwd=repo, env={"FAKE_GH_STATE": st},
               input="created from stdin\n").rc
    saved = [p["body"] for p in json.load(open(st))["prs"]]
    t.expect(rc == 0 and saved == ["created from stdin\n"], "simulated gh: pr create -F - reads standard input", f"rc={rc} bodies={saved}")
