"""The test harness: a Section records PASS, FAIL, NOT RUN and OPTIONAL NOT RUN lines and runs commands.

Sections run in parallel threads, so nothing here changes the process's own state: every command gets its working
folder and environment passed explicitly, and each section has its own temporary folder.
"""
from __future__ import annotations

import atexit
import ctypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Command = Union[str, Sequence[str]]


class Result:
    """A finished command: its exit code, and its output with trailing newlines removed (as `$(...)` does in a shell)."""

    def __init__(self, rc: int, out: str, err: str) -> None:
        self.rc, self.out, self.err = rc, out.rstrip("\n"), err

    @property
    def lines(self) -> List[str]:
        return self.out.split("\n") if self.out else []

    def last(self) -> str:
        """The last line of the output (a run folder, in most engine commands)."""
        return self.lines[-1] if self.lines else ""

    def tail(self, n: int = 2) -> str:
        return " ".join(self.lines[-n:])


class Section:
    """One area's checks. Child sections (see parallel) keep their own lines and are folded back in order."""

    def __init__(self, name: str, tmp: str, root: str = ROOT) -> None:
        self.name, self.tmp, self.root = name, tmp, root
        self.lines: List[str] = []
        self.counts = {"PASS": 0, "FAIL": 0, "NOT RUN": 0, "OPTIONAL NOT RUN": 0}

    # --- results
    def _add(self, kind: str, name: str, detail: str = "") -> None:
        self.counts[kind] += 1
        self.lines.append(f"{kind}  {name}" + (f": {detail}" if detail else ""))

    def ok(self, name: str) -> None:
        self._add("PASS", name)

    def bad(self, name: str, detail: object = "") -> None:
        self._add("FAIL", name, " ".join(str(detail).split()) if detail else "")

    def skip(self, name: str, detail: str = "") -> None:
        self._add("NOT RUN", name, detail)

    def optional_skip(self, name: str, detail: str = "") -> None:
        self._add("OPTIONAL NOT RUN", name, detail)

    def expect(self, cond: object, name: str, detail: object = "", fail_name: Optional[str] = None) -> bool:
        """PASS name when cond holds, else FAIL (under fail_name if given) with detail."""
        if cond:
            self.ok(name)
        else:
            self.bad(fail_name or name, detail)
        return bool(cond)

    # --- commands
    def env(self, extra: Optional[Mapping[str, str]] = None, unset: Iterable[str] = (), path: Sequence[str] = ()) -> Dict[str, str]:
        """This process's environment with extra set, unset removed and path folders put first on PATH."""
        env = dict(os.environ)
        for k in unset:
            env.pop(k, None)
        env.update(extra or {})
        if path:
            env["PATH"] = os.pathsep.join(list(path) + [env.get("PATH", "")])
        return env

    def run(self, cmd: Command, cwd: Optional[str] = None, env: Optional[Mapping[str, str]] = None,
            unset: Iterable[str] = (), path: Sequence[str] = (), input: Optional[str] = None, merge: bool = False,
            timeout: float = 600) -> Result:
        """Run cmd (a list, or a string for sh -c) in cwd (default: this section's folder) and return its Result.

        env adds variables to this process's environment; merge sends standard error into the output, as `2>&1`."""
        argv = ["sh", "-c", cmd] if isinstance(cmd, str) else list(cmd)
        try:
            p = subprocess.run(argv, cwd=cwd or self.tmp, env=self.env(env, unset, path), input=input, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else subprocess.PIPE,
                               stdin=None if input is not None else subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            return Result(124, out, f"timed out after {timeout} s")
        return Result(p.returncode, p.stdout, p.stderr or "")

    def bash(self, script: str, *args: str, **kw: object) -> Result:
        """Run one of Vial's shipped bash scripts."""
        return self.run(["bash", script, *args], **kw)  # type: ignore[arg-type]

    def py(self, code: str, *args: str, cwd: Optional[str] = None, **kw: object) -> Result:
        """Run a Python snippet in a fresh interpreter, from the repository root by default."""
        return self.run(["python3", "-c", code, *args], cwd=cwd or self.root, **kw)  # type: ignore[arg-type]

    def evals(self, *args: str, **kw: object) -> Result:
        """Run `python3 -m evals ...` from the repository root."""
        kw.setdefault("cwd", self.root)
        return self.run(["python3", "-m", "evals", *args], **kw)  # type: ignore[arg-type]

    def git(self, repo: str, *args: str, ok: bool = True) -> str:
        """git -C repo ..., as a test user; its output. A failure raises unless ok=False."""
        r = self.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *args])
        if r.rc and ok:
            raise RuntimeError(f"git {' '.join(args)} in {repo}: {r.err.strip()}")
        return r.out

    def init(self, path: str, commit: Optional[str] = None, bare: bool = False) -> str:
        """git init path (with an empty commit if commit is a message); path."""
        self.run(["git", "init", "-q", "-b", "main", *(["--bare"] if bare else []), path])   # plain Git would call it master
        if commit:
            self.git(path, "commit", "-q", "--allow-empty", "-m", commit)
        return path

    def path(self, *parts: str) -> str:
        return os.path.join(self.tmp, *parts)

    # --- parallel parts
    def parallel(self, parts: Sequence[Callable[["Section"], None]]) -> None:
        """Run independent parts at once, each with its own child section and folder; fold their lines back in order."""
        children = []
        for i, _ in enumerate(parts):
            folder = os.path.join(self.tmp, f"part{i}")
            os.makedirs(folder, exist_ok=True)
            children.append(Section(f"{self.name}[{i}]", folder, self.root))
        with ThreadPoolExecutor(max_workers=len(parts) or 1) as pool:
            list(pool.map(lambda pc: guarded(pc[0], pc[1]), zip(parts, children)))
        for child in children:
            self.lines += child.lines
            for k, v in child.counts.items():
                self.counts[k] += v


def guarded(fn: Callable[[Section], None], t: Section) -> None:
    """Run fn; an exception is a FAIL naming the section and the line it stopped at (its later checks did not run)."""
    try:
        fn(t)
    except Exception as e:  # noqa: BLE001 - any crash must show as a failure, never as silence
        where = traceback.extract_tb(e.__traceback__)[-1]
        t.bad(f"{t.name}: stopped early", f"{type(e).__name__}: {e} ({os.path.basename(where.filename)}:{where.lineno})")


# --- copies of the checkout
_master: Dict[str, str] = {}
_master_lock = threading.Lock()


def copy_tree(src: str, dest: str) -> None:
    """dest as an independent copy of the folder src. On APFS one call clones the whole tree (files share their blocks until
    one side changes them); elsewhere the files are copied."""
    try:
        done = sys.platform == "darwin" and ctypes.CDLL(None).clonefile(os.fsencode(src), os.fsencode(dest), 0) == 0
    except (OSError, AttributeError):
        done = False
    if not done:
        shutil.copytree(src, dest, symlinks=True)


def checkout_copy(root: str, dest: str) -> None:
    """dest as a checkout of its own: root's files (uncommitted edits included) over an independent clone at the same commit.
    Never a copy of .git: in a linked worktree that is a pointer to the real repository. Made once per process, then cloned."""
    with _master_lock:
        if root not in _master:
            base = tempfile.mkdtemp(prefix="vial-tests-checkout.")
            atexit.register(shutil.rmtree, base, ignore_errors=True)
            tree = os.path.join(base, "tree")
            shutil.copytree(root, tree, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            for cmd in (["clone", "-q", "--no-checkout", root, os.path.join(base, "clone")], ["-C", root, "rev-parse", "HEAD"]):
                head = subprocess.run(["git", *cmd], stdout=subprocess.PIPE, text=True, check=True).stdout.strip()
            shutil.move(os.path.join(base, "clone", ".git"), os.path.join(tree, ".git"))
            subprocess.run(["git", "-C", tree, "reset", "-q", head], check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["git", "-C", tree, "repack", "-adq"], check=True)   # one file for the history, not a thousand to clone
            _master[root] = tree
    copy_tree(_master[root], dest)


# --- text helpers (grep-like)
def has(text: str, pattern: str) -> bool:
    """grep -q -E: the pattern matches somewhere, ^ and $ at line ends."""
    return re.search(pattern, text, re.M) is not None


def has_line(text: str, line: str) -> bool:
    """grep -q -x -F: some line is exactly this."""
    return line in text.split("\n")


def count(text: str, pattern: str) -> int:
    """grep -c -E: lines matching pattern."""
    return sum(1 for ln in text.split("\n") if re.search(pattern, ln))


def read(path: str) -> str:
    """A file's text; "" when it does not exist (as grep on a missing file finds nothing)."""
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


def write(path: str, text: str, mode: Optional[int] = None) -> str:
    """Write text to path (making its folder); set mode if given; path."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if mode is not None:
        os.chmod(path, mode)
    return path


def stub(path: str, body: str) -> str:
    """A small executable sh script (a test stand-in for a program on PATH)."""
    return write(path, "#!/bin/sh\n" + body, 0o755)


def snap(folder: str) -> str:
    """A content snapshot of a folder (names, types, modes, contents), to prove a step changed nothing."""
    import hashlib
    out = []
    for dirpath, dirs, files in os.walk(folder):
        for n in sorted(dirs + files):
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, folder)
            st = os.lstat(p)
            if os.path.islink(p):
                out.append(f"L {rel} {os.readlink(p)}")
            elif os.path.isdir(p):
                out.append(f"D {rel} {oct(st.st_mode)}")
            else:
                out.append(f"F {rel} {oct(st.st_mode)} {hashlib.sha256(open(p, 'rb').read()).hexdigest()}")
    return "\n".join(sorted(out))


def programs_started(t: "Section", script: str, *args: str, cwd: str) -> int:
    """How many outside programs the script starts, those of xargs included: stand-ins on PATH log a line and run the real one."""
    folder = t.path("counting")
    log = os.path.join(folder, "log")
    os.makedirs(folder, exist_ok=True)
    for name in "awk basename cat cksum cp cut date dirname find git grep head mkdir mktemp mv readlink rm sed sort tail tr wc xargs".split():
        stub(os.path.join(folder, name), f'echo {name} >> "{log}"\nexec "{shutil.which(name)}" "$@"\n')
    write(log, "")
    r = t.bash(script, *args, cwd=cwd, path=[folder])
    if r.rc:
        raise RuntimeError(f"{script} failed while counting: {r.err.strip()}")
    return len(read(log).splitlines())
