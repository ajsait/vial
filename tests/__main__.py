"""Repository tests: python3 -m tests [section ...] from the repository root.

Runs every section (or the named ones) in parallel and prints their lines in a fixed order, then the summary
`PASS n  FAIL n  NOT RUN n  OPTIONAL NOT RUN n`; exits 1 when anything failed.
VIAL_TESTS=quick: the documentation and privacy checks only (for commits that change only .scratch/ or docs/).
VIAL_PSTACK_SKILLS=<pinned checkout>/pstack/skills also compares the vendored principles with upstream.
VIAL_TESTS_JOBS=n: at most n sections at once (default: the number of processors).
Without evals/ or release/ (an exported product tree, ADR-0011), the sections testing them are not part of the suite.
"""
from __future__ import annotations

import importlib
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List

from .harness import Section, guarded

# In output order. Quick mode runs QUICK only. TOOLING sections test development tooling (the folder named), which a
# product tree exported without it (ADR-0011) does not hold: they run only where that folder exists.
SECTIONS = [
    "entry", "skills_format", "locator", "task_history", "lessons", "proposals", "vault_review", "spec_revise", "run_at", "onboard", "onboard_lifecycle", "onboard_identity",
    "merge_guard", "scan_write", "logs", "agent_sessions", "agent_runner", "engines", "affected", "catalogue", "sandbox", "live", "live_admission", "live_topics", "live_tools", "review",
    "packages", "command_check", "setup_plan", "setup_homes", "setup_edges", "bash32", "release", "privacy",
]
TOOLING = dict({n: "evals" for n in ("logs", "agent_sessions", "agent_runner", "engines", "affected", "catalogue", "sandbox", "live", "live_admission", "live_topics", "live_tools", "review")},
               release="release")
# Test modules and fixtures only the TOOLING sections use (left out of an exported product tree with them).
TOOLING_SUPPORT = ["tests/live_fake.py", "tests/fixtures/logs/"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECTIONS = [s for s in SECTIONS if s not in TOOLING or os.path.isdir(os.path.join(ROOT, TOOLING[s]))]
QUICK = [s for s in SECTIONS if s in ("entry", "skills_format", "catalogue", "privacy")]


def main(argv: List[str]) -> int:
    quick = os.environ.get("VIAL_TESTS", "full") == "quick"
    names = argv or (QUICK if quick else SECTIONS)
    unknown = [n for n in names if n not in SECTIONS]
    if unknown:
        print("unknown section: " + ", ".join(unknown) + "\nsections: " + " ".join(SECTIONS), file=sys.stderr)
        return 2
    base = tempfile.mkdtemp(prefix="vial-tests.")
    sections = [Section(n, os.path.join(base, n)) for n in names]
    started = time.time()
    timings = {}

    def one(t: Section) -> None:
        os.makedirs(t.tmp)
        t0 = time.time()
        guarded(importlib.import_module("tests." + t.name).run, t)
        timings[t.name] = time.time() - t0

    try:
        jobs = int(os.environ.get("VIAL_TESTS_JOBS", "0")) or os.cpu_count() or 4
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(one, t) for t in sections]
            for t, f in zip(sections, futures):  # print in order, each section as soon as it and those before are done
                f.result()
                for line in t.lines:
                    print(line, flush=True)
    finally:
        shutil.rmtree(base, ignore_errors=True)
    total = {k: sum(t.counts[k] for t in sections) for k in sections[0].counts}
    if os.environ.get("VIAL_TESTS_TIMES"):
        for n, s in sorted(timings.items(), key=lambda kv: -kv[1]):
            print(f"time {s:6.1f} s  {n}", file=sys.stderr)
        print(f"time {time.time() - started:6.1f} s  total", file=sys.stderr)
    print("---")
    print(f"PASS {total['PASS']}  FAIL {total['FAIL']}  NOT RUN {total['NOT RUN']}  OPTIONAL NOT RUN {total['OPTIONAL NOT RUN']}")
    return 1 if total["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
