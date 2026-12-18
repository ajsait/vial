"""Skills follow the Agent Skills format: the name matches the folder; the description is 1 to 1024 characters."""
import glob
import os

from .harness import Section, read


def front(text: str, key: str) -> str:
    """The value of key: in the front matter (the lines before the second ---)."""
    for i, line in enumerate(text.split("\n")):
        if i > 0 and line == "---":
            break
        if line.startswith(key + ":"):
            return line[len(key) + 1:].lstrip(" ")
    return ""


def run(t: Section) -> None:
    for s in sorted(glob.glob(os.path.join(t.root, "skills", "*", "SKILL.md"))):
        folder = os.path.basename(os.path.dirname(s))
        text = read(s)
        t.expect(front(text, "name") == folder, f"skill {folder}: name matches folder")
        n = len(front(text, "description").encode())
        t.expect(0 < n <= 1024, f"skill {folder}: description 1-1024 chars", n, fail_name=f"skill {folder}: description length")
