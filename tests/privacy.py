"""Privacy: no personal paths or private material in repository files (both modes)."""
import re
import subprocess

from .harness import Section

# Built from parts so this file does not match itself.
PRIVATE = re.compile("/" + "Users/|/home/[a-z]|vial-" + "private|Maintainer " + "annex")


def run(t: Section) -> None:
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=t.root, capture_output=True,
                           text=True, check=True).stdout.splitlines()
    leaks = []
    for f in files:
        try:
            with open(f"{t.root}/{f}", "rb") as fh:
                if PRIVATE.search(fh.read().decode("utf-8", "replace")):
                    leaks.append(f)
        except (FileNotFoundError, IsADirectoryError):
            pass
    t.expect(not leaks, "no private paths in repository files", " ".join(leaks))
