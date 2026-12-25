"""Deliver: merge-guard.sh against the simulated host (tests/fake_host), which applies the guard's own jq expressions."""
import json
import os
import re
import shutil
from typing import List, Optional

from tests.fake_host import state as host

from .harness import Section, read, stub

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
              denied: bool = False, broken: bool = False, runs: Optional[list] = None, expect: str = SHA,
              merge_args: Optional[List[str]] = None, ci: Optional[dict] = None, pr_fields: Optional[dict] = None, says: str = "",
              base: Optional[str] = "main") -> None:
        """Run the guard on PR 7 with the PR as view says (state|head|draft|mergeable|review) and these check buckets."""
        n[0] += 1
        state, head, draft, mergeable, review = view.split("|")
        pr = host.pull_request(7, "Fix", "feature", head, review=review, draft=draft == "true")
        pr.update(state=state, mergeable=mergeable)
        pr.update(pr_fields or {})
        if ci and "host" in ci:
            pr["url"] = pr["url"].replace("github.com", ci["host"])
        scenario = {**dict(required=[{"name": f"r{i}", "bucket": b} for i, b in enumerate(required)],
                        all=[{"name": f"c{i}", "bucket": b} for i, b in enumerate(checks)],
                        runs=[dict(r, headSha=head) for r in runs or []], merge=merge, track_origin=False), **(ci or {})}
        if denied or broken:
            scenario["checks_error"] = "denied" if denied else "broken"
        st = host.write_state(t.path(f"case{n[0]}"), [pr], **scenario)
        named = [] if base is None else ["--base", base]
        r = t.bash(mg, "7", expect, *named, *args, env={"FAKE_GH_STATE": st}, path=[host_bin])
        rc = r.rc
        calls = [json.loads(line) for line in open(st + ".log")] if os.path.exists(st + ".log") else []
        merges = [c for c in calls if c[:2] == ["pr", "merge"]]
        # Two readings could differ: a check that appears in between must not be seen and then ignored.
        if sum(c[:2] == ["pr", "checks"] and "--required" not in c for c in calls) > 1:
            t.bad(f"merge-guard: {name} must read all checks only once")
        t.expect(rc == want and says in r.err, f"merge-guard: {name} (exit {want})", f"rc={rc} want={want} {r.err}", fail_name=f"merge-guard: {name}")
        if want not in (0, 9) and merges:
            t.bad(f"merge-guard: {name} must not call merge")
        if want == 0 and not any("--match-head-commit" in c and c[c.index("--match-head-commit") + 1] == SHA for c in merges):
            t.bad(f"merge-guard: {name} merges with --match-head-commit")
        if merge_args is not None and not any(all(a in c for a in merge_args) and
                                              all(c[c.index(a) + 1] == merge_args[i + 1] for i, a in enumerate(merge_args) if a == "--subject")
                                              for c in merges):
            t.bad(f"merge-guard: {name} passes {merge_args} to gh pr merge", str(merges))

    ok_run = [{"name": "ci", "status": "completed", "conclusion": "success"}]
    pending_run = [{"name": "ci", "status": "in_progress", "conclusion": ""}]
    failed_run = [{"name": "ci", "status": "completed", "conclusion": "failure"}]
    guard("merges when all conditions hold", 0, OK_VIEW, ["pass", "pass"], [], "merged")
    guard("merges with no review requirement", 0, f"OPEN|{SHA}|false|MERGEABLE|", ["pass"], [], "merged")
    guard("head moved", 3, "OPEN|ffff456789abcdef0123456789abcdef01234567|false|MERGEABLE|APPROVED", ["pass"], [], "merged")
    # The user approved a merge into one branch; GitHub retargets a stacked PR when its parent's branch goes.
    guard("the PR now targets another branch", 14, OK_VIEW, ["pass"], [], "merged", base="release", says="PR 7 targets main, not release")
    guard("branch names are compared exactly", 14, OK_VIEW, ["pass"], [], "merged", pr_fields={"baseRefName": "main2"}, says="targets main2, not main")
    guard("a target named by the caller other than main", 0, OK_VIEW, ["pass"], [], "merged", pr_fields={"baseRefName": "release/1.x"}, base="release/1.x")
    guard("no target named", 2, OK_VIEW, ["pass"], [], "merged", base=None, says="--base")
    guard("an empty target", 2, OK_VIEW, ["pass"], [], "merged", base="")
    guard("retargeted while the guard read the checks", 14, OK_VIEW, ["pass"], [], "merged", ci={"retarget_after_checks": "release"}, says="targets release, not main")
    guard("retargeted while it merged", 9, OK_VIEW, ["pass"], [], "merged", ci={"retarget": "release"}, says="into release, not main")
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
    # --allow-no-checks takes the user's word only while they have answered for every sign of CI the host shows, by name.
    base, flow = host.BASE, ".github/workflows/"
    no_ci, both = {"workflows": {SHA: ["release.yml"]}}, {"workflows": {SHA: ["ci.yml", "release.yml"], base: ["release.yml"]}}
    released = ("--allow-no-checks", "--not-pr-ci", flow + "release.yml")
    for where, ci, sign in (("a workflow file on the head", no_ci, flow + "release.yml"),
                            ("a workflow file on the base", {"workflows": {base: ["old one.yaml"]}}, flow + "old one.yaml"),
                            ("a status on the base", {"status": {base: ["ci/circle"]}}, "ci/circle"),
                            ("a check run on the base from another app", {"check_runs": {base: [["buildkite", "build, test"]]}}, "build, test"),
                            ("a sign after the first page", {"status": {base: ["ci/circle"]}, "check_runs": {base: [["github-actions", "x"]] * 100 + [["other", "late"]]}}, "late"),
                            ("a workflow on the PR's own host", dict(no_ci, host="ghe.example.com"), flow + "release.yml")):
        named = ["--allow-no-checks"] + [a for c in ci.get("status", {}).get(base, []) for a in ("--not-pr-ci", c) if c != sign]
        guard(f"no checks allowed, but {where}", 12, OK_VIEW, [], [], "merged", *named, ci=ci, says=f"checks pull requests:\n{sign}\n")
        guard(f"no checks allowed, and the user answered for {where}", 0, OK_VIEW, [], [], "merged", *named, "--not-pr-ci", sign, ci=ci)
    guard("a second workflow file brings the question back, for that one only", 12, OK_VIEW, [], [], "merged", *released, ci=both,
          says=f"checks pull requests:\n{flow}ci.yml\n")
    guard("every workflow file named", 0, OK_VIEW, [], [], "merged", *released, "--not-pr-ci", flow + "ci.yml", ci=both)
    for near in ("release.yml", flow + "Release.yml", flow + "release.y*", flow + "release.yml "):
        guard(f"names are compared exactly: {near!r}", 12, OK_VIEW, [], [], "merged", "--allow-no-checks", "--not-pr-ci", near, ci=no_ci)
    guard("an Actions check run on the base comes from the named workflow", 0, OK_VIEW, [], [], "merged", *released,
          ci=dict(no_ci, check_runs={base: [["github-actions", "publish"]]}))
    guard("a named workflow does not cover an external status", 12, OK_VIEW, [], [], "merged", *released,
          ci=dict(no_ci, status={base: ["ci/circle"]}), says="checks pull requests:\nci/circle\n")
    for bucket, want in (("fail", 6), ("cancel", 6), ("pending", 5)):
        guard(f"every sign named does not excuse a check on the PR: {bucket}", want, OK_VIEW, [], [bucket], "merged", *released, ci=no_ci)
    guard("--not-pr-ci needs --allow-no-checks", 2, OK_VIEW, ["pass"], [], "merged", "--not-pr-ci", flow + "release.yml")
    guard("--not-pr-ci with an empty name", 2, OK_VIEW, [], [], "merged", "--allow-no-checks", "--not-pr-ci", "")
    guard("every sign must be read: a later call fails", 10, OK_VIEW, [], [], "merged", *released, ci=dict(no_ci, api_error=["status"]))
    guard("a workflow name with a line break is refused", 10, OK_VIEW, [], [], "merged", *released, ci={"workflows": {SHA: ["x\nrelease.yml"]}})
    guard("a listing at the 1,000-entry limit may hide a name", 10, OK_VIEW, [], [], "merged", *released, ci={"workflows": {SHA: "many+release.yml"}})
    guard("no checks allowed, workflows folder without workflows", 0, OK_VIEW, [], [], "merged", "--allow-no-checks",
          ci={"workflows": {SHA: [".gitkeep", "README.md", "old/"]}})
    guard("no checks allowed, the PR's own host asked", 0, OK_VIEW, [], [], "merged", "--allow-no-checks",
          ci={"host": "ghe.example.com"})
    guard("no checks allowed, host cannot tell", 10, OK_VIEW, [], [], "merged", "--allow-no-checks", ci={"api_error": True})
    for call in ("workflows", "status", "check-runs"):
        guard(f"no checks allowed, the {call} call fails", 10, OK_VIEW, [], [], "merged", "--allow-no-checks",
              ci={"api_error": [call]})
    guard("no checks allowed, a workflows listing at the 1,000-entry limit", 10, OK_VIEW, [], [], "merged",
          "--allow-no-checks", ci={"workflows": {SHA: "many"}})
    guard("no checks allowed, a commit unreadable (its 404 is not 'no workflows')", 10, OK_VIEW, [], [], "merged",
          "--allow-no-checks", ci={"api_error": ["commit"]})
    guard("signs of CI ignored when checks ran", 0, OK_VIEW, ["pass"], [], "merged", "--allow-no-checks",
          ci={"workflows": {SHA: ["ci.yml"]}})
    guard("changes requested", 8, f"OPEN|{SHA}|false|MERGEABLE|CHANGES_REQUESTED", ["pass"], [], "merged")
    guard("approval required", 8, f"OPEN|{SHA}|false|MERGEABLE|REVIEW_REQUIRED", ["pass"], [], "merged")
    guard("null means no review decision", 0, OK_VIEW, ["pass"], [], "merged", pr_fields={"reviewDecision": None})
    for decision in ("UNRECOGNISED", False, "APPROVED|extra", "APPROVED\nextra"):
        guard(f"invalid review decision {decision!r}", 8, OK_VIEW, ["pass"], [], "merged",
              pr_fields={"reviewDecision": decision})
    guard("no CI does not excuse an unknown review decision", 8, OK_VIEW, [], [], "merged", "--allow-no-checks",
          pr_fields={"reviewDecision": "UNRECOGNISED"})
    guard("malformed mergeability cannot mask required review", 4, OK_VIEW, ["pass"], [], "merged",
          pr_fields={"mergeable": "MERGEABLE|APPROVED", "reviewDecision": "REVIEW_REQUIRED"})
    guard("merge queued, not merged", 9, OK_VIEW, ["pass"], [], "queued")
    guard("merge command rejected", 9, OK_VIEW, ["pass"], [], "error")
    guard("checks unreadable, no required workflows named", 10, OK_VIEW, [], [], "merged", denied=True, runs=ok_run)
    guard("checks unreadable: required Actions run passed", 0, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True, runs=ok_run)
    guard("checks readable: a workflow named as required is not ignored", 10, OK_VIEW, ["pass"], [], "merged", "--actions-required", "deploy")
    # A PR given by its address: the checkout's repository can hold the same commit and workflow.
    guard("checks unreadable: the runs of the PR's own repository count, not the checkout's", 6, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True,
          runs=ok_run + [dict(failed_run[0], repo="other/project")], pr_fields={"url": "https://github.com/other/project/pull/7"})
    guard("checks unreadable: more than 20 runs on one commit", 0, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True,
          runs=[dict(ok_run[0], name=f"w{i}") for i in range(25)] + ok_run)
    guard("an empty workflow name", 2, OK_VIEW, [], [], "merged", "--actions-required", "", denied=True, runs=ok_run)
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
    for conclusion in ("skipped", "neutral"):
        run_ = [{"name": "ci", "status": "completed", "conclusion": conclusion}]
        guard(f"checks unreadable: a required run that was {conclusion} is not a pass", 13, OK_VIEW, [], [], "merged", "--actions-required", "ci",
              denied=True, runs=run_, says="skipped or neutral, not passed: ci")
        guard(f"checks unreadable: a {conclusion} run beside a passing one of the same workflow", 0, OK_VIEW, [], [], "merged", "--actions-required", "ci",
              denied=True, runs=run_ + ok_run)
    # Named checks must have passed; other skipped checks are listed and do not stop the merge.
    guard("a skipped check is listed, and does not stop the merge", 0, OK_VIEW, [], ["pass", "skipping"], "merged", says="skipped checks: c1")
    guard("so is one that the host does not require", 0, OK_VIEW, ["pass"], ["pass", "skipping"], "merged", says="skipped checks: c1")
    guard("every check was skipped", 13, OK_VIEW, [], ["skipping", "skipping"], "merged", says="no check passed on this head")
    guard("every required check was skipped and no other passed", 13, OK_VIEW, ["skipping"], ["skipping"], "merged", says="no check passed on this head")
    guard("every check was skipped, on the user's yes", 0, OK_VIEW, [], ["skipping"], "merged", "--allow-untested", says="skipped checks: c0")
    guard("nothing passed and another check failed: said before the question", 13, OK_VIEW, ["skipping"], ["skipping", "fail"], "merged", says="other checks not passed: c1 (fail)")
    guard("no check ran, on the user's yes", 0, OK_VIEW, [], [], "merged", "--allow-untested")
    guard("no check ran, although the project has CI, on the user's yes", 0, OK_VIEW, [], [], "merged", "--allow-untested", ci={"workflows": {host.BASE: ["ci.yml"]}})
    guard("the yes to merge untested does not replace a named check", 13, OK_VIEW, [], [], "merged", "--allow-untested", "--require-check", "ci")
    guard("the yes for skipped checks does not cover a failed one", 6, OK_VIEW, [], ["skipping", "fail"], "merged", "--allow-untested")
    guard("every check was skipped but one is pending", 5, OK_VIEW, [], ["skipping", "pending"], "merged")
    guard("every required check was skipped and another is pending", 5, OK_VIEW, ["skipping"], ["skipping", "pending"], "merged")
    guard("a skipped required check beside another that passed is listed", 0, OK_VIEW, ["skipping"], ["skipping", "pass"], "merged", says="skipped checks: c0")
    guard("a failed optional check is named", 0, OK_VIEW, ["pass"], ["pass", "fail", "pending"], "merged", says="other checks not passed: c1 (fail), c2 (pending)")
    flow_ci = {"workflows": {host.BASE: ["ci.yml"]}}
    guard("every check was skipped in a project without CI", 0, OK_VIEW, [], ["skipping"], "merged", "--allow-no-checks")
    guard("every check was skipped and a workflow nobody answered for", 12, OK_VIEW, [], ["skipping"], "merged", "--allow-no-checks", ci=flow_ci, says=".github/workflows/ci.yml")
    guard("every check was skipped and the workflow was answered for", 0, OK_VIEW, [], ["skipping"], "merged", "--allow-no-checks",
          "--not-pr-ci", ".github/workflows/ci.yml", ci=flow_ci)
    for break_ in ("\n", "\r"):
        guard("a name with a line break is not the name with a space", 13, OK_VIEW, [], [], "merged", "--require-check", "build test",
              ci={"all": [{"name": "build" + break_ + "test", "bucket": "pass"}]}, says="absent, not passed: build test")
        guard("nor two checks", 13, OK_VIEW, [], [], "merged", "--require-check", "ci",
              ci={"all": [{"name": "x" + break_ + "pass|ci", "bucket": "pass"}]}, says="absent, not passed: ci")
    guard("the yes for skipped checks does not cover one still running", 5, OK_VIEW, ["skipping"], ["skipping", "pending"], "merged", "--allow-untested")
    odd = [{"name": "ci|pass", "status": "completed", "conclusion": "failure"}, {"name": "x\npass|ci", "status": "completed", "conclusion": "failure"}]
    guard("checks unreadable: another workflow's name is not a result", 11, OK_VIEW, [], [], "merged", "--actions-required", "ci", denied=True, runs=odd)
    need = ("--require-check", "c0", "--require-check", "c1")
    guard("named checks passed", 0, OK_VIEW, [], ["pass", "pass", "skipping"], "merged", *need)
    guard("a named check was skipped", 13, OK_VIEW, [], ["pass", "skipping"], "merged", *need, says="not passed: c1")
    guard("a named check that the host does not require was skipped", 13, OK_VIEW, ["pass"], ["pass", "skipping"], "merged", *need, says="not passed: c1")
    guard("a named check is absent", 13, OK_VIEW, [], ["pass"], "merged", *need, says="absent, not passed: c1")
    guard("a named check is absent while others run", 5, OK_VIEW, [], ["pass", "pending"], "merged", "--require-check", "lint")
    guard("a named check is pending", 5, OK_VIEW, ["pass"], ["pass", "pending"], "merged", *need)
    guard("a named check failed that the host does not require", 6, OK_VIEW, ["pass"], ["pass", "fail"], "merged", *need)
    guard("a named check and no checks at all", 13, OK_VIEW, [], [], "merged", *need, "--allow-no-checks")
    guard("a named check that cannot be read", 10, OK_VIEW, [], [], "merged", *need, "--actions-required", "ci", denied=True, runs=ok_run)
    guard("checks read error is not 'no checks'", 10, OK_VIEW, [], [], "merged", broken=True)
    guard("squash by default", 0, OK_VIEW, ["pass"], [], "merged", merge_args=["--squash"])
    guard("merge commit with the project's subject", 0, OK_VIEW, ["pass"], [], "merged", "--method", "merge", "--subject", "Fix (#7)",
          merge_args=["--merge", "--subject", "Fix (#7)"])
    guard("squash commit with a subject", 0, OK_VIEW, ["pass"], [], "merged", "--subject", "Fix (#7)",
          merge_args=["--squash", "--subject", "Fix (#7)"])
    guard("subject refused with rebase", 2, OK_VIEW, ["pass"], [], "merged", "--method", "rebase", "--subject", "Fix (#7)")
    guard("empty subject refused", 2, OK_VIEW, ["pass"], [], "merged", "--subject", "")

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

    # The simulated host's answers about main's protection, as the direct-push cases need them.
    gh = os.path.join(host_bin, "gh")
    for rules, out, err in ((None, "", "unsupported"), ([], "[]", ""), ("plan", "Upgrade to GitHub Pro", "Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)"),
                            ("denied", "not accessible", "Resource not accessible by personal access token (HTTP 403)")):
        st = host.write_state(t.path(f"rules-{rules or ('none' if rules is None else 'empty')}"), [], **({} if rules is None else {"branch_rules": rules}))
        r = t.run([gh, "api", "repos/example/rehearsal/rules/branches/main"], env={"FAKE_GH_STATE": st})
        p = t.run([gh, "api", "repos/example/rehearsal/branches/main", "--jq", ".protected"], env={"FAKE_GH_STATE": st})
        t.expect((r.rc == 0) == (err == "") and out in r.out and err in r.err and (p.out.strip() == "false") == (rules is not None),
                 f"simulated host: branch rules {rules}", (r.rc, r.out, r.err, p.out))
    wait_for_merge(t)


def wait_for_merge(t: Section) -> None:
    """The loop that vial-deliver gives for waiting on the user's own merge, as written, in the shells that agents use."""
    text = read(os.path.join(t.root, "skills", "vial-deliver", "SKILL.md"))
    loops = [x for x in re.findall(r"`([^`]+)`", text) if x.startswith("end=$((SECONDS")]
    if not t.expect(len(loops) == 1, "vial-deliver: one loop that waits for the user's merge", str(len(loops))):
        return
    bin_ = t.path("wait-bin")
    stub(bin_ + "/sleep", "exit 0\n")
    stub(bin_ + "/gh", 'n=$(cat "$ANSWERS.n" 2>/dev/null || echo 1); echo $((n + 1)) > "$ANSWERS.n"; sed -n "${n}p" "$ANSWERS"\n')
    mine = loops[0].replace("|APPROVED", "")
    for shell in ("bash", "zsh"):
        if not shutil.which(shell):
            continue
        for name, loop, states, want in (
                ("goes on when somebody approves", loops[0], ["OPEN REVIEW_REQUIRED main a ", "OPEN APPROVED main a ", "MERGED APPROVED main a b"], "MERGED APPROVED main a b"),
                ("ends at the approval when the agent is to merge", mine, ["OPEN REVIEW_REQUIRED main a ", "OPEN APPROVED main a ", "MERGED APPROVED main a b"], "OPEN APPROVED main a"),
                ("ends when changes are requested", loops[0], ["OPEN REVIEW_REQUIRED main a ", "OPEN CHANGES_REQUESTED main a ", "MERGED"], "OPEN CHANGES_REQUESTED main a"),
                ("ends when the pull request is closed", loops[0], ["OPEN APPROVED main a ", "CLOSED APPROVED main a "], "CLOSED APPROVED main a")):
            answers = t.path(f"wait-{shell}-{name.replace(' ', '-')}")
            with open(answers, "w") as f:
                f.write("\n".join(states) + "\n")
            r = t.run([shell, "-c", loop.replace("<pr>", "7")], env={"ANSWERS": answers}, path=[bin_])
            t.expect(r.out.strip() == want, f"vial-deliver: the wait for the user's merge {name} ({shell})", r.out + r.err)
