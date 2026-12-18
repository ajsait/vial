"""State for the simulated host (tests/fake_host/fake_gh.py): pull requests and CI, written next to a run."""
from __future__ import annotations

import json
import os
from typing import List, Optional


def pull_request(number: int, title: str, branch: str, head: str, body: str = "", review: str = "",
                 reviews: Optional[List[dict]] = None, draft: bool = False) -> dict:
    """One open pull request into main, in the shape the simulated `gh` returns."""
    pr = {"number": number, "title": title, "body": body, "state": "OPEN", "headRefName": branch, "baseRefName": "main",
          "headRefOid": head, "isDraft": draft, "mergeable": "MERGEABLE", "reviewDecision": review,
          "url": "https://github.com/example/rehearsal/pull/%d" % number}
    if reviews is not None:
        pr.update(reviews=reviews, comments=[])
    return pr


def write_state(run: str, prs: List[dict], checks: str = "pass", **scenario: object) -> str:
    """Write <run>/fake-gh/state.json; checks is pass, fail or pending for every PR. Returns the state path.

    scenario adds the other state keys tests/fake_host/fake_gh.py reads (required, all, checks_error, runs, merge,
    track_origin), for tests that need more than one CI check or a merge that goes through."""
    folder = os.path.join(run, "fake-gh")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "state.json")
    with open(path, "w") as f:
        json.dump(dict({"checks": checks, "prs": prs}, **scenario), f)
    return path
