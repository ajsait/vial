"""Bash 3.2 (ADR-0008): every shipped script parses with the system bash and uses no newer features."""
import os
import re
import subprocess

from .harness import Section, read

# Bash 4 features: associative arrays, case changes in expansions, mapfile/readarray, |& and ;;&.
NEWER = re.compile(r"declare -A|local -A|typeset -A|\$\{[A-Za-z_][A-Za-z0-9_]*(,,|\^\^)|(^|[^a-z])(mapfile|readarray) |\|&|;;&")
SHEBANG = "#!/usr/bin/env bash"


def run(t: Section) -> None:
    b32 = "/bin/bash" if os.access("/bin/bash", os.X_OK) else "bash"
    files = subprocess.run(["git", "ls-files"], cwd=t.root, capture_output=True, text=True, check=True).stdout.splitlines()
    scripts = [f for f in files if os.path.isfile(os.path.join(t.root, f)) and any(ln.startswith(SHEBANG) for ln in read(os.path.join(t.root, f)).split("\n"))]
    problems = []
    for f in scripts + ["hooks/vault-location.sh"]:
        path = os.path.join(t.root, f)
        if subprocess.run([b32, "-n", path], capture_output=True).returncode:
            problems.append(f"{f}(parse)")
        if any(NEWER.search(ln) and not ln.lstrip().startswith("#") for ln in read(path).split("\n")):
            problems.append(f"{f}(feature)")
    for f in files:
        if f.endswith(".sh") and f.startswith(("skills/", "hooks/", "tests/")) and f != "hooks/vault-location.sh":
            if read(os.path.join(t.root, f)).split("\n")[0] != SHEBANG:
                problems.append(f"{f}(shebang)")
    version = subprocess.run([b32, "-c", 'echo "bash $BASH_VERSION"'], capture_output=True, text=True).stdout.strip()
    t.expect(not problems, f"bash 3.2: every script parses with {version} and uses no bash 4 features", " ".join(problems), fail_name="bash 3.2")
