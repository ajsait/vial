"""Packages (ADR-0007): the manifests agree, the Claude Code hook (its vault location and output size) and the Pi
extension."""
import json
import os
import shutil

from .harness import Section, read, write


def manifests_agree(root: str) -> bool:
    j = lambda p: json.load(open(os.path.join(root, p)))  # noqa: E731
    version = read(os.path.join(root, "VERSION")).strip()
    cp, cm, xp = j(".claude-plugin/plugin.json"), j(".claude-plugin/marketplace.json"), j(".codex-plugin/plugin.json")
    xm, pk = j(".agents/plugins/marketplace.json"), j("package.json")
    hk = j(cp["hooks"])
    return (cp["version"] == xp["version"] == pk["version"] == version and cp["name"] == xp["name"] == pk["name"] == "vial"
            and cm["plugins"][0]["name"] == "vial" and xm["plugins"][0]["name"] == "vial" and xp["skills"] == "./skills/"
            and pk["pi"]["skills"] == ["./skills", "./principles/pstack"] and cp["skills"] == ["./skills/", "./principles/pstack/"] and all(os.path.exists(os.path.join(root, e)) for e in pk["pi"]["extensions"])
            and "session-start.sh" in json.dumps(hk))


def run(t: Section) -> None:
    root = t.root
    try:
        agree = manifests_agree(root)
    except (OSError, ValueError, KeyError, IndexError) as e:
        agree = f"{type(e).__name__}: {e}"
    t.expect(agree is True, "packages: Claude Code, Codex and Pi manifests parse, name vial, share VERSION, point at existing files, and register the principles for Claude Code and Pi (ADR-0013)", agree,
             fail_name="packages: manifests")
    t.expect(not os.path.exists(f"{root}/hooks/hooks.json"), "packages: no hooks/hooks.json (Codex would read it and ask to trust a hook)",
             fail_name="packages: hooks.json present")

    pk = t.path("pkg")
    for d in ("h/.config/vial", "AV1", "AV2"):
        os.makedirs(f"{pk}/{d}")
    app = t.init(f"{pk}/app", "a")
    t.bash(f"{root}/skills/vial-onboard/scripts/onboard.sh", f"{pk}/AV1", app)
    write(f"{pk}/h/.config/vial/agent-vault", f"{pk}/AV2\n")
    hook = f"{root}/hooks/session-start.sh"
    unset = ("VIAL_AGENT_VAULT",)

    def session_start(payload: str, home: str, **env: str) -> str:
        return t.bash(hook, input=payload, unset=unset, env=dict({"HOME": home, "XDG_CONFIG_HOME": "", "CLAUDE_PLUGIN_ROOT": root}, **env)).out

    ho = session_start(json.dumps({"session_id": "s", "cwd": app, "source": "startup"}, separators=(",", ":")), f"{pk}/h", VIAL_AGENT_VAULT=f"{pk}/AV1")
    second = lambda s: (s.split("\n") + ["", ""])[1]  # noqa: E731
    hf = second(session_start(json.dumps({"cwd": app}, separators=(",", ":")), f"{pk}/h"))
    hn = second(session_start(json.dumps({"cwd": app}, separators=(",", ":")), f"{pk}/none"))
    # Recorded, but the folder is gone (renamed, or its drive is not connected): not the same as never set up.
    write(f"{pk}/gone/.config/vial/agent-vault", f"{pk}/AV gone\n")
    hg = second(session_start(json.dumps({"cwd": app}, separators=(",", ":")), f"{pk}/gone"))
    t.expect(hg.startswith(f"Agent Vault: missing: {pk}/AV gone is recorded") and "only if" in hg and "not set up" not in hg,
             "packages: the session hook names a recorded Agent Vault that is not there", hg)
    lines = ho.split("\n")
    t.expect(f"Vial home: {root}" in lines and "Vial adds durable task state" in ho and any(ln.startswith("project: ") and ln.endswith("AV1/app") for ln in lines)
             and "locator exit: 0" in ho and hf == f"Agent Vault: {os.path.realpath(pk + '/AV2')}" and "not set up" in hn,
             "packages: the session hook prints Vial home, the Agent Vault (env, then the recorded file, else not set up), ENTRY.md and the locator's output",
             f"{hf} | {hn}", fail_name="packages: hook")
    # Claude Code replaces hook output over about 10,000 characters with a 2 KB preview (cutting ENTRY.md short): a long
    # open task record falls back to the locator's summary and the command to run, within the hook's 9,500 bytes.
    entry = read(f"{root}/core/ENTRY.md").rstrip("\n")
    write(f"{pk}/AV1/app/tasks/2026-01-01-long.md", "---\nstatus: in-progress\nbranch: long\n---\n# Long task\n\n"
          + "Evidence line that makes the record long.\n" * 200)
    long = session_start(json.dumps({"cwd": app}), f"{pk}/h", VIAL_AGENT_VAULT=f"{pk}/AV1")
    t.expect(len(long.encode()) <= 9500 and entry in long and "summary only" in long and "--show" in long
             and "open: " in long and "2026-01-01-long.md" in long and "Evidence line" not in long and "locator exit: 0" in long,
             "packages: a long --show output falls back to the locator's summary, ENTRY.md whole, within 9,500 bytes",
             len(long.encode()), fail_name="packages: hook size")
    # Even the summary too long (many open records): only the command, quoted for a vault path with a space.
    spaced, app2 = f"{pk}/Agent Vault", t.init(f"{pk}/app2", "a")
    os.makedirs(spaced)
    t.bash(f"{root}/skills/vial-onboard/scripts/onboard.sh", spaced, app2)
    for i in range(120):
        write(f"{spaced}/app2/tasks/2026-01-01-task-{i:03d}.md", "---\nstatus: in-progress\nbranch: b%d\n---\n# %s\n" % (i, "Title " * 12))
    only = session_start(json.dumps({"cwd": app2}), f"{pk}/h", VIAL_AGENT_VAULT=spaced)
    command = only.rstrip("\n").rsplit("yourself: `", 1)[-1].split("`")[0]
    ran = t.run(command, cwd=app2)
    t.expect(len(only.encode()) <= 9500 and entry in only and "open: " not in only and "exit code" not in only
             and ran.rc == 0 and "open: " in ran.out and "locator exit" not in only,
             "packages: a too-long summary falls back to the command alone, which runs for a vault path with a space",
             f"{len(only.encode())} | {command} | rc={ran.rc}", fail_name="packages: hook command only")
    ts = read(f"{root}/pi/vial.ts")
    t.expect("VIAL_AGENT_VAULT" in ts and '"vial", "agent-vault"' in ts and "ENTRY.md" in ts and "before_agent_start" in ts,
             "packages: the Pi extension reads the same vault location and adds ENTRY.md before each run", fail_name="packages: pi extension")
    if not shutil.which("node") or t.run(["node", "-e", "process.exit(process.features.typescript ? 0 : 1)"]).rc:
        t.optional_skip("packages: Pi callback recovery", "requires Node with native TypeScript support")
        return
    result = t.run(["node", f"{root}/tests/fixtures/pi-recovery.mjs"], cwd=pk,
                   env={"HOME": f"{pk}/h", "VIAL_AGENT_VAULT": f"{pk}/AV1"}, merge=True)
    t.expect(result.rc == 0, "packages: Pi callback handles changed installations on repeated prompts", result.out)
