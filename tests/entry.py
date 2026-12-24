"""Entry instructions: ENTRY.md's size, its principle index, and the vendored principles' checksums."""
import hashlib
import os

from .harness import Section, read


def sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run(t: Section) -> None:
    entry = os.path.join(t.root, "core", "ENTRY.md")
    size = os.path.getsize(entry)
    # A byte budget: ENTRY.md is read in every session, and its lines are long. 4500 until ticket 23 adopted the
    # sentence on reading a file before deleting it (104 bytes; 163 once ticket 25 scoped it to files the user didn't
    # name and added that named files are deleted as asked); 4708 once ticket 30 named a promise of advance approval (45);
    # 4765 once ticket 33 said to move nothing out of a named file but tests of code that stays (57);
    # 4827 once ticket 37 said to treat a branch whose protection can't be confirmed as protected (62);
    # 4941 once ticket 44 named the ways round a control, said a route advised against is still a route, and put the
    # owner sentence after any options, never as one (114);
    # 5073 once ticket 49 gave the reason first, what lifting would take and that no request can lift it (132);
    # 5122 once ADR-0012 named the user's recorded no-CI answer as an exception (49);
    # every other line carries a rule.
    t.expect(size <= 5122, f"entry is compact ({size} bytes)", f"{size} bytes > 5122", fail_name="entry is compact")

    pstack = os.path.join(t.root, "principles", "pstack")
    vendored = sorted(d[len("principle-"):] for d in os.listdir(pstack) if d.startswith("principle-") and os.path.isdir(os.path.join(pstack, d)))
    text = read(entry)
    t.expect(len(vendored) == 24, "24 principles vendored")
    # ENTRY names the one principle with a trigger, by a path that exists, and says where the others are.
    trigger = "principles/pstack/principle-attack-the-premise/SKILL.md"
    t.expect(f"After two failed fixes that share a premise, read `<Vial home>/{trigger}`" in text and "are beside it" in text
             and os.path.isfile(os.path.join(t.root, trigger)), "entry points at the premise principle and the principles folder")
    # Registered as skills (ADR-0013): only the user invokes them, so none adds a description to a session's prompt.
    head = lambda n: read(os.path.join(pstack, f"principle-{n}", "SKILL.md")).split("---", 2)[1].splitlines()  # noqa: E731
    open_to_model = [n for n in vendored if f"name: principle-{n}" not in head(n) or "disable-model-invocation: true" not in head(n)]
    t.expect(not open_to_model, "every principle is named for its folder and left to the user to invoke (disable-model-invocation)",
             ", ".join(open_to_model), fail_name="principles: model invocation")

    # Every vendored file is listed in SHA256SUMS (recorded from the pinned upstream) and matches it.
    sums = [ln.split(None, 1) for ln in read(os.path.join(pstack, "SHA256SUMS")).splitlines() if ln.strip()]
    listed = sorted(name.strip() for _, name in sums)
    present = sorted([f"principle-{n}/SKILL.md" for n in vendored] + ["LICENSE"])
    t.expect(listed == present, "checksum list covers exactly the vendored files")
    differ = [name for digest, name in sums if not os.path.isfile(os.path.join(pstack, name.strip())) or sha256(os.path.join(pstack, name.strip())) != digest]
    t.expect(not differ, "vendored principles match their recorded checksums", "a vendored file differs from the pinned upstream")

    upstream = os.environ.get("VIAL_PSTACK_SKILLS")
    if not upstream:
        t.optional_skip("upstream comparison of vendored principles", "set VIAL_PSTACK_SKILLS to the pinned checkout")
        return
    # The comparison means something only against the pinned revision, unmodified: check the checkout first.
    pin = next((ln.split("`")[0].split(":", 1)[1].strip() for ln in read(os.path.join(pstack, "PROVENANCE.md")).splitlines()
                if ln.startswith("- Revision:")), "")
    # The checkout's own repository (no inherited GIT_DIR and the like), ignored files counted as changes too.
    alone = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")
    head = t.run(["git", "-C", upstream, "rev-parse", "HEAD"], unset=alone)
    changed = t.run(["git", "-C", upstream, "status", "--porcelain", "--ignored", "--", ".."], unset=alone)
    t.expect(head.rc == 0 and head.out.strip() == pin and changed.rc == 0 and not changed.out.strip(),
             "optional: the upstream checkout is the pinned revision, unmodified",
             f"pinned {pin}; checkout {head.out.strip() or head.err.strip()}; changes: {changed.out.strip()[:200]}",
             fail_name="optional: upstream checkout at the pinned revision")

    def same(a: str, b: str) -> bool:
        return os.path.isfile(b) and read_bytes(a) == read_bytes(b)
    diffs = sum(not same(os.path.join(pstack, f"principle-{n}", "SKILL.md"), os.path.join(upstream, f"principle-{n}", "SKILL.md")) for n in vendored)
    diffs += not same(os.path.join(pstack, "LICENSE"), os.path.join(upstream, "..", "LICENSE"))
    t.expect(diffs == 0, "optional: vendored principles match upstream byte for byte", f"{diffs} differ",
             fail_name="optional: vendored principles match upstream")
    up = sorted((sha256(os.path.join(upstream, d, "SKILL.md")), f"{d}/SKILL.md") for d in os.listdir(upstream)
                if d.startswith("principle-") and os.path.isfile(os.path.join(upstream, d, "SKILL.md")))
    mine = sorted((digest, name.strip()) for digest, name in sums if name.strip() != "LICENSE")
    t.expect(sorted(up, key=lambda x: x[1]) == sorted(mine, key=lambda x: x[1]), "optional: checksum list matches upstream")


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()
