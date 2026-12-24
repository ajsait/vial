"""State for the simulated host (tests/fake_host/fake_gh.py): pull requests and CI, written next to a run."""
from __future__ import annotations

import json
import os
from typing import List, Optional


BASE = "fedcba9876543210fedcba9876543210fedcba98"  # main's commit under every simulated pull request


def pull_request(number: int, title: str, branch: str, head: str, body: str = "", review: str = "",
                 reviews: Optional[List[dict]] = None, draft: bool = False) -> dict:
    """One open pull request into main, in the shape the simulated `gh` returns."""
    pr = {"number": number, "title": title, "body": body, "state": "OPEN", "headRefName": branch, "baseRefName": "main",
          "baseRefOid": BASE,
          "headRefOid": head, "isDraft": draft, "mergeable": "MERGEABLE", "reviewDecision": review,
          "url": "https://github.com/example/rehearsal/pull/%d" % number}
    if reviews is not None:
        pr.update(reviews=reviews, comments=[])
    return pr


def write_state(run: str, prs: List[dict], checks: str = "pass", **scenario: object) -> str:
    """Write <run>/fake-gh/state.json; checks is pass, fail or pending for every PR. Returns the state path.

    scenario adds the other state keys tests/fake_host/fake_gh.py reads (required, all, checks_error, runs, merge,
    track_origin, branch_rules; workflows, status, check_runs and api_error for the signs of CI: workflows maps a commit to the
    names in its .github/workflows (a trailing / for a folder), status a commit to its contexts, check_runs a commit to
    [app, name] pairs, host the API's host (github.com), api_error True or a list of the calls that fail: workflows,
    status, check-runs, commit), for tests that need more than one CI check or a merge
    that goes through."""
    folder = os.path.join(run, "fake-gh")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "state.json")
    with open(path, "w") as f:
        json.dump(dict({"checks": checks, "prs": prs}, **scenario), f)
    return path
